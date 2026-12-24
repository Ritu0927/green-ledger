import json
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from document_intelligence.evaluation import export
from document_intelligence.generate import dump, generate
from document_intelligence.models import (
    Asset,
    Client,
    Config,
    Engagement,
    GroundTruth,
    Prediction,
)
from document_intelligence.render import MARK, METHODS, rotated
from document_intelligence.report import report
from document_intelligence.validate import inspect_pdf, read, validate


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    root = tmp_path_factory.mktemp("data") / "test"
    cfg = Config(clients=15, wages=22, interest=22, scans=9)
    generate(cfg, root)
    return root


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    path = tmp_path_factory.mktemp("demo") / "case"
    generate(Config(mode="avery", clients=1, wages=2, interest=2, scans=0), path)
    validate(path)
    return (
        read(path)[1][0],
        read(path)[2],
        json.loads((path / "scenarios/avery.json").read_text()),
    )


def test_corpus(corpus):
    validate(corpus)
    stats = report(corpus)
    assert stats["counts"]["original"] == 44
    assert set(stats["charts"]["Capture methods"]) == {"native", *METHODS}
    assert stats["clients"] == {"dev": 3, "heldout": 3, "train": 9}


def test_deterministic(tmp_path, corpus):
    other = tmp_path / "copy"
    generate(read(corpus)[0], other)

    def files(path):
        return {
            p.relative_to(path): sha256(p.read_bytes()).digest()
            for p in path.rglob("*")
            if p.is_file() and "reports" not in p.parts
        }

    assert files(other) == files(corpus)


def test_different_seed(tmp_path):
    for i in [1, 2]:
        generate(
            Config(seed=i, clients=1, wages=1, interest=0, scans=0), tmp_path / str(i)
        )
    assert read(tmp_path / "1")[2][0].file_hash != read(tmp_path / "2")[2][0].file_hash


@pytest.mark.parametrize(
    "args",
    [
        {"clients": 0},
        {"wages": -1},
        {"interest": -1},
        {"scans": 501},
        {"clients": 501},
        {"mode": "avery"},
    ],
)
def test_invalid_config(args):
    with pytest.raises(ValidationError):
        Config(**args)


def test_synthetic_identifiers():
    with pytest.raises(ValidationError):
        Client(name="Sample", synthetic_client_id="f" * 24, identifier="123456789")


def test_field_contract(demo):
    f = next(
        f
        for a in demo[1]
        for f in a.fields
        if f.canonical_field_name == "interest" and f.normalized_value == 128412
    )
    assert f.raw_display_value in ("1284.12", "$1,284.12", "USD 1,284.12")
    for change in [
        dict(normalized_value=1284.12),
        dict(bounding_box=(0.0, 0.0, 613.0, 44.0)),
        dict(bounding_box=(25.0, 2.0, 3.0, 4.0)),
        dict(normalized_value=None),
    ]:
        with pytest.raises(ValidationError):
            GroundTruth(**(f.model_dump() | change))


def test_distinct_blank_zero_and_repeated(corpus):
    fields = [f for a in read(corpus)[2] for f in a.fields]
    assert any(f.normalized_value == 0 and f.raw_display_value for f in fields)
    assert any(f.normalized_value is None and not f.raw_display_value for f in fields)
    assert any(f.occurrence == 1 and f.box_number == "12b" for f in fields)


def test_avery_wages(demo):
    e, assets, stages = demo
    r = e.expected[0]
    assert {c.cents for c in r.contributions} == {8940000, 3520000}
    assert r.cents == 12460000 == stages["stages"][0]["cents"]
    copy = next(a for a in assets if a.duplicate_of_document_id)
    assert copy.contribution is None and copy.file_hash == next(
        a.file_hash for a in assets if a.document_id == copy.duplicate_of_document_id
    )
    assert len({c.source_document_version_id for c in r.contributions}) == 2


def test_avery_supersession(demo):
    e, assets, manifest = demo
    old = next(a for a in assets if a.document_status == "superseded")
    new = next(a for a in assets if a.supersedes_document_version_id)
    assert new.supersedes_document_version_id == old.document_version_id
    assert new.document_id == old.document_id and old.contribution is None
    assert new.contribution.cents == 41649
    assert (
        next(f.normalized_value for f in old.fields if f.box_number == "1") + 128412
        == manifest["stages"][2]["interest"]
        == 149861
    )
    assert e.expected[1].cents == 170061 and e.expected[1].rounded_dollars == 1701


def test_retention(demo):
    e, _, manifest = demo
    assert [o.cents for o in e.observations] == [128472, 128472]
    assert e.accepted[0].cents == 128412 == manifest["stages"][4]["retained"]
    assert [d.decision for d in e.decisions] == ["correct", "retain"]
    assert set(x.rule_id for x in e.exceptions) == {"X08", "X11", "X18", "X20"}


def test_partition_and_identifiers(corpus):
    _, es, assets = read(corpus)
    assert len({a.asset_id for a in assets}) == len(assets)
    parts = {x: e.split for e in es for x in e.asset_ids}
    versions = {a.document_version_id: parts[a.asset_id] for a in assets}
    for a in assets:
        assert parts[a.asset_id] == versions[a.document_version_id]
        assert all(
            versions[r.target_version_id] == parts[a.asset_id] for r in a.relationships
        )
        if a.template_id.endswith("-2"):
            assert parts[a.asset_id] == "heldout"
        if a.transformation:
            assert parts[a.transformation.source_asset_id] == parts[a.asset_id]


def test_leak_rejected(tmp_path):
    path = tmp_path / "leak"
    generate(Config(clients=5, wages=5, interest=0, scans=0), path)
    dump(
        path / "splits/train.json",
        json.loads((path / "splits/heldout.json").read_text()),
    )
    with pytest.raises(ValueError, match="split leakage"):
        validate(path)


def test_raster_geometry(corpus):
    _, _, assets = read(corpus)
    scan = next(
        a for a in assets if a.transformation and a.transformation.method == "rotate"
    )
    parent = next(
        a for a in assets if a.asset_id == scan.transformation.source_asset_id
    )
    assert scan.fields[0].bounding_box != parent.fields[0].bounding_box
    assert rotated((306, 396, 316, 416), 90) == (306, 386, 326, 396)
    assert scan.contribution is None


def test_bad_hash(corpus):
    with pytest.raises(ValueError, match="hash"):
        inspect_pdf(read(corpus)[2][0], b"bad")


def test_pdfs_and_marking(corpus):
    import pypdfium2 as pdf

    for a in read(corpus)[2]:
        with pdf.PdfDocument(corpus / "documents" / (a.asset_id + ".pdf")) as doc:
            page = doc[0]
            t = page.get_textpage()
            if a.transformation:
                assert t.count_chars() == 0
            else:
                assert MARK in t.get_text_bounded()
            t.close()
            page.close()


def test_schemas():
    for model in [Config, Asset, Engagement, Prediction]:
        path = Path(__file__).parents[1] / "schemas" / (model.__name__ + ".json")
        assert json.loads(path.read_text()) == model.model_json_schema()


def test_export(corpus, tmp_path):
    dest = tmp_path / "blind"
    export(corpus, "dev", dest)
    key = json.loads((dest / "private_key.json").read_text())
    assert sorted(key.values()) == json.loads((corpus / "splits/dev.json").read_text())
    assert {f.name for f in (dest / "inbox").iterdir()} == {k + ".pdf" for k in key}
    assert not set(key) & set(key.values())
