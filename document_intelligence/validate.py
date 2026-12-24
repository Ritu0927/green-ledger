"""Independent file and linkage checks. No OCR or model predictions."""

import hashlib
import json
import re
from decimal import Decimal

import pypdfium2 as pdf

from . import models as m
from .generate import splits
from .render import MARK, rotated, transform


def read(root):
    cfg = m.Config.model_validate_json((root / "manifests/config.json").read_bytes())
    engagements = [
        m.Engagement.model_validate_json(json.dumps(row))
        for row in json.loads((root / "scenarios/engagements.json").read_bytes())
    ]
    assets = [
        m.Asset.model_validate_json(line)
        for line in (root / "annotations/assets.jsonl").read_bytes().splitlines()
    ]
    return cfg, engagements, assets


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inspect_pdf(asset, data, source=None):
    require(hashlib.sha256(data).hexdigest() == asset.file_hash, "hash")
    with pdf.PdfDocument(data) as doc:
        require(len(doc) == 1, "page count")
        page = doc[0]
        require(page.get_size() == (612, 792), "page dimensions")
        text = page.get_textpage()
        if asset.transformation:
            require(
                text.count_chars() == 0
                and len(list(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])))
                == 1,
                "scan layer",
            )
            t = asset.transformation
            rebuilt, profile = transform(
                t.source_asset_id, source, t.method, t.noise_seed
            )
            require(t == profile and data == rebuilt, "raster or transform mismatch")
        else:
            full = text.get_text_bounded()
            require(
                MARK in full and asset.document_type in full, "missing marking or type"
            )
            for f in asset.fields:
                x, y, u, v = f.bounding_box
                actual = text.get_text_bounded(x, 792 - v, u, 792 - y).strip()
                require(
                    actual == f.raw_display_value,
                    f"{asset.asset_id} {f.canonical_field_name}: {actual!r} vs {f.raw_display_value!r}",
                )
        text.close()
        page.close()


def validate(root):
    cfg, engagements, rows = read(root)
    require(
        json.loads((root / "annotations/assets.json").read_text())
        == [a.model_dump(mode="json") for a in rows],
        "JSON/JSONL disagreement",
    )
    assets = {a.asset_id: a for a in rows}
    native = {a.document_version_id: a for a in rows if not a.transformation}
    require(
        len(native) + cfg.scans == len(assets) == len(rows),
        "asset or version collision",
    )
    require(
        len({e.client.synthetic_client_id for e in engagements})
        == len({e.engagement_id for e in engagements})
        == len(engagements)
        == cfg.clients,
        "client collision",
    )
    require([e.split for e in engagements] == splits(cfg), "split mismatch")
    require(
        sorted(x for e in engagements for x in e.asset_ids) == sorted(assets),
        "asset ownership",
    )
    require(
        {p.stem for p in (root / "documents").glob("*.pdf")} == set(assets),
        "PDF inventory",
    )
    require(
        json.loads((root / "manifests/files.json").read_text())
        == {x: a.file_hash for x, a in assets.items()},
        "manifest",
    )
    for part in {e.split for e in engagements}:
        ids = sorted(x for e in engagements if e.split == part for x in e.asset_ids)
        require(
            ids == json.loads((root / f"splits/{part}.json").read_text()),
            "split leakage",
        )
    unseen = sorted(
        x
        for e in engagements
        if e.split == "heldout"
        for x in e.asset_ids
        if assets[x].template_id.endswith("-2")
    )
    require(
        unseen == json.loads((root / "splits/unseen.json").read_text()), "challenge"
    )
    for kind, expected in [("W-2", cfg.wages), ("1099-INT", cfg.interest)]:
        require(
            sum(
                a.document_type == kind and not a.relationships for a in native.values()
            )
            == expected,
            "original count",
        )
    owners = {}
    field_ids = set()
    events = set()

    def content(x):
        return (root / "documents" / f"{x}.pdf").read_bytes()

    for e in engagements:
        local = [assets[x] for x in e.asset_ids]
        issuers = {i.issuer_id: i for i in e.issuers}
        contributions = {"1a": {}, "2b": {}}
        for a in local:
            require(
                a.engagement_id == e.engagement_id
                and a.synthetic_client_id == e.client.synthetic_client_id,
                "owner",
            )
            for key in (a.document_id, a.file_hash):
                require(
                    owners.setdefault(key, e.engagement_id) == e.engagement_id,
                    "cross-client linkage",
                )
            require(
                e.split not in ("train", "dev") or not a.template_id.endswith("-2"),
                "unseen layout",
            )
            fs = {f.canonical_field_name: f for f in a.fields}
            require(
                fs["issuer_id"].normalized_value == issuers[a.issuer_id].identifier
                and fs["issuer_name"].normalized_value
                == a.issuer_name
                == issuers[a.issuer_id].issuer_name,
                "issuer",
            )
            require(
                re.fullmatch(
                    r"TEST-P-[0-9A-F]{10}", fs["recipient_id"].raw_display_value
                )
                and (fs["recipient_id"].normalized_value != e.client.identifier)
                == (a.document_status == "identity")
                and fs["recipient"].normalized_value
                == e.client.name
                + (" + Joint Test" if a.document_status == "joint" else ""),
                "recipient",
            )
            require(
                fs["tax_year"].normalized_value == a.tax_year
                and (a.tax_year != 2025) == (a.document_status == "wrong_year"),
                "year",
            )
            if a.document_type == "W-2":
                wage = fs["wages"].normalized_value
                require(
                    wage
                    == fs["ss_wages"].normalized_value
                    == fs["medicare_wages"].normalized_value
                    and fs["ss_tax"].normalized_value
                    == int(Decimal(wage * 62) / 1000 + Decimal("0.5"))
                    and fs["medicare_tax"].normalized_value
                    == int(Decimal(wage * 145) / 10000 + Decimal("0.5")),
                    "wage consistency",
                )
            if a.document_type == "1099-INT":
                require(
                    re.fullmatch(
                        r"DEMO-XX-[0-9A-F]{7}", fs["account"].raw_display_value
                    ),
                    "account",
                )
            require(
                sorted(a.exception_ids)
                == sorted(
                    x.example_id
                    for x in e.exceptions
                    if a.document_version_id in x.affected_versions
                ),
                "issues",
            )
            for i, f in enumerate(a.fields):
                require(
                    f.source_document_version_id == a.document_version_id,
                    "field version",
                )
                if not a.transformation:
                    require(f.field_id not in field_ids, "field collision")
                    field_ids.add(f.field_id)
                if f.data_type == "cents" and f.normalized_value is not None:
                    require(
                        Decimal(
                            f.raw_display_value.replace("$", "")
                            .replace(",", "")
                            .removeprefix("USD ")
                        )
                        * 100
                        == f.normalized_value,
                        "cents",
                    )
                x, y, u, v = f.bounding_box
                for other in a.fields[:i]:
                    l, t, r, b = other.bounding_box
                    require(x >= r or u <= l or y >= b or v <= t, "overlap")
            t = a.transformation
            if t:
                parent = native[a.document_version_id]
                require(
                    parent.asset_id == t.source_asset_id
                    and parent.template_id == a.template_id,
                    "scan parent",
                )
                for f, g in zip(a.fields, parent.fields, strict=True):
                    require(
                        f
                        == g.model_copy(
                            update=dict(bounding_box=rotated(g.bounding_box, t.angle))
                        ),
                        "scan box",
                    )
            inspect_pdf(
                a, content(a.asset_id), content(t.source_asset_id) if t else None
            )
            for edge in a.relationships:
                target = native[edge.target_version_id]
                require(
                    target.engagement_id == e.engagement_id
                    and target.issuer_id == a.issuer_id
                    and target.document_type == a.document_type,
                    "edge",
                )
                if edge.relation == "duplicate":
                    require(
                        a.duplicate_of_document_id == target.document_id
                        and a.file_hash == target.file_hash
                        and a.document_status == "duplicate",
                        "duplicate",
                    )
                if edge.relation == "supersedes":
                    require(
                        a.document_id == target.document_id
                        and a.supersedes_document_version_id
                        == target.document_version_id
                        and target.document_status == "superseded",
                        "lineage",
                    )
                if edge.relation == "conflicts":
                    require(
                        a.document_status == target.document_status == "conflict"
                        and a.file_hash != target.file_hash,
                        "conflict",
                    )
            include = a.document_status == "active" and not t
            require(
                include == a.expected_inclusion == bool(a.contribution), "inclusion"
            )
            if include:
                line = "1a" if a.document_type == "W-2" else "2b"
                f = fs["wages" if line == "1a" else "interest"]
                require(
                    f.box_number == "1"
                    and (
                        a.contribution.field_id,
                        a.contribution.cents,
                        a.contribution.source_document_version_id,
                        a.contribution.line,
                    )
                    == (f.field_id, f.normalized_value, a.document_version_id, line),
                    "contribution",
                )
                contributions[line][f.field_id] = a.contribution
        require([r.line for r in e.expected] == ["1a", "2b"], "line inventory")
        for r in e.expected:
            expected = contributions[r.line]
            require(
                list(expected.values()) == r.contributions
                and sum(c.cents for c in expected.values()) == r.cents
                and r.rounded_dollars == (r.cents + 50) // 100,
                "aggregate",
            )
        for event in e.exceptions:
            require(
                event.example_id not in events
                and all(
                    native[v].engagement_id == e.engagement_id
                    for v in event.affected_versions
                ),
                "exception",
            )
            events.add(event.example_id)
            if event.rule_id == "X07":
                require(
                    event.evidence["found"]
                    != event.evidence["expected"]
                    == e.client.identifier,
                    "ownership mismatch",
                )
            if event.rule_id == "X22":
                require(
                    event.evidence["entered_cents"] != event.evidence["expected_cents"],
                    "false discrepancy",
                )
        for fact in e.accepted:
            obs = [o for o in e.observations if o.field_id == fact.field_id]
            require(
                [o.run for o in obs] == [1, 2]
                and e.decisions[fact.decision_index].observation_id
                == obs[0].observation_id
                and all(o.cents != fact.cents for o in obs)
                and fact.cents
                == next(
                    f.normalized_value
                    for a in local
                    for f in a.fields
                    if f.field_id == fact.field_id
                ),
                "review",
            )
    print(
        f"Validated {len(assets)} PDFs, {len(field_ids)} native fields and {len(events)} cases"
    )
