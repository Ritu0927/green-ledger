import ast, json, subprocess, sys
from io import BytesIO
import pytest
from pydantic import ValidationError
from reportlab.pdfgen.canvas import Canvas
from PIL import Image
from document_intelligence.native import extract_document, ProviderConfig, Result
from document_intelligence.native.normalize import normalize
from document_intelligence.run_native import run, command, HERE
from document_intelligence.benchmark import align, field_metrics, saved


def pdf(lines=(), image=False, encrypt=None):
    b = BytesIO()
    c = Canvas(b, encrypt=encrypt)
    if image:
        c.drawInlineImage(Image.new("RGB", (12, 15), "gray"), 10, 10)
    for x, y, t in lines:
        c.drawString(x, y, t)
    c.showPage()
    c.save()
    return b.getvalue()


HEAD = [
    (40, 730, "W-2"),
    (40, 700, "Employer's name"),
    (300, 700, "Test Orchard"),
    (40, 670, "Employee's name"),
    (300, 670, "Fictional Sample"),
]
WAGE = (40, 610, "1 Wages, tips, other compensation")


def obs(r, key):
    return next(o for o in r.observations if o.canonical_field_name == key)


@pytest.mark.parametrize(
    "raw,value",
    [
        ("$1,205.49", 120549),
        ("USD 300", 30000),
        ("0.00", 0),
        ("  ", None),
        ("($15.06)", -1506),
        ("-$7", -700),
        ("$-1.08", -108),
    ],
)
def test_money(raw, value):
    assert normalize(raw, "cents") == value


@pytest.mark.parametrize("s", ["1,2", "1O.45", "-($4)", "1.001", "3 000", "+$-3"])
def test_bad_money(s):
    with pytest.raises(ValueError):
        normalize(s, "cents")


def test_identifiers():
    assert normalize("XX-***-109", "id") == "XX-***-109"
    assert normalize("Alpha  Beta", "name") == "Alpha Beta"
    assert normalize("2025", "year") == 2025


@pytest.mark.parametrize(
    "content,status",
    [
        (b"", "INVALID_PDF"),
        (b"%PDF-abc", "INVALID_PDF"),
        (pdf(), "INSUFFICIENT_EVIDENCE"),
        (pdf(image=True), "OCR_REQUIRED"),
        (pdf(HEAD, image=True), "MIXED_CONTENT"),
        (pdf(HEAD, encrypt="pass"), "ENCRYPTED_PDF"),
        (
            pdf([(30, 600, "Invoice for imaginary plant store order")]),
            "UNSUPPORTED_DOCUMENT",
        ),
    ],
)
def test_routing(content, status):
    r = extract_document(content)
    assert r.processing_status == status
    if status == "OCR_REQUIRED":
        assert not r.observations and r.predicted_document_type == "Insufficient"


def test_limits():
    assert (
        extract_document(pdf(HEAD), ProviderConfig(max_bytes=10)).processing_status
        == "INVALID_PDF"
    )
    assert (
        extract_document(pdf(HEAD), ProviderConfig(max_chars=2)).processing_status
        == "INVALID_PDF"
    )


@pytest.mark.parametrize("method", ["text", "layout"])
def test_fields(method):
    r = extract_document(
        pdf(
            HEAD
            + [
                WAGE,
                (330, 610, "$301.00"),
                (40, 570, "3 Social security wages"),
                (330, 570, "$301.00"),
            ]
        ),
        ProviderConfig(provider=method),
    )
    assert r.predicted_document_type == "W-2"
    a, b = obs(r, "wages"), obs(r, "ss_wages")
    assert a.normalized_value == b.normalized_value == 30100
    assert a.bounding_box[1] < b.bounding_box[1] and a.bounding_box[0] > 300
    assert a.source_text == "$301.00" and a.label_box[0] < 100
    assert obs(r, "medicare_tax").extraction_status == "MISSING"
    assert Result.model_validate_json(r.model_dump_json()) == r
    with pytest.raises(ValidationError):
        Result.model_validate(r.model_dump() | dict(verified=True))


def test_neighbors():
    r = extract_document(
        pdf(
            HEAD
            + [
                WAGE,
                (40, 580, "2 Federal income tax withheld"),
                (340, 580, "$40"),
                (340, 610, "$390"),
            ]
        )
    )
    assert (
        obs(r, "wages").normalized_value == 39000
        and obs(r, "federal").normalized_value == 4000
    )


def test_competition():
    r = extract_document(pdf(HEAD + [WAGE, (275, 610, "40.00"), (365, 610, "60.00")]))
    o = obs(r, "wages")
    assert (
        o.extraction_status == "AMBIGUOUS"
        and o.normalized_value is None
        and o.review_required
        and len(o.alternative_candidates) == 2
    )


def test_zero_and_blank():
    r = extract_document(
        pdf(
            [
                (40, 700, "1099-INT"),
                (40, 660, "Payer's TIN"),
                (40, 620, "1 Interest income"),
                (300, 620, "0.00"),
                (40, 580, "2 Early withdrawal penalty"),
            ]
        )
    )
    assert (
        r.predicted_document_type == "1099-INT"
        and obs(r, "interest").normalized_value == 0
    )
    assert obs(r, "penalty").normalized_value is None


def test_ambiguous():
    r = extract_document(
        pdf(HEAD + [(40, 550, "1099-INT Payer's name interest income")])
    )
    assert r.predicted_document_type == "Ambiguous" and not r.observations


def test_blind_append_only(tmp_path):
    data = pdf(HEAD)
    source = tmp_path / "1099-INT.pdf"
    source.write_bytes(data)
    a, b = tmp_path / "a", tmp_path / "b"
    run(source, a, "layout")
    run(source, b, "layout")

    def read(p):
        return next(iter(saved(p)[1].values()))["result"]

    x, y = read(a), read(b)
    assert x["predicted_document_type"] == y["predicted_document_type"] == "W-2"
    assert x["extraction_run_id"] != y["extraction_run_id"]
    with pytest.raises(FileExistsError):
        run(source, a, "layout")
    assert read(a) == x


def test_native_dependencies():
    for path in (HERE / "native").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                refs = (
                    [node.module]
                    if isinstance(node, ast.ImportFrom)
                    else [n.name for n in node.names]
                )
                assert all(
                    x.split(".")[-1]
                    not in (
                        "render",
                        "generate",
                        "models",
                        "evaluation",
                        "benchmark",
                        "validate",
                    )
                    for x in refs
                )


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt only")
def test_worker_denied(tmp_path):
    canary = tmp_path / "labels.json"
    canary.write_text("test")
    for path in (
        canary,
        HERE / "generate.py",
        HERE / "render.py",
        HERE / "evaluation.py",
    ):
        args = command("text")[:-2] + ["-c", f"open({str(path)!r}).read()"]
        r = subprocess.run(args, capture_output=True)
        assert r.returncode and b"PermissionError" in r.stderr


def test_metrics():
    def field(key, v, box, idx=0):
        return dict(
            canonical_field_name=key,
            normalized_value=v,
            occurrence=idx,
            page_number=1,
            bounding_box=box,
            data_type="cents",
            detected_label="test",
        )

    l = [1, 2, 4, 6]
    r = [9, 2, 12, 6]
    asset = dict(
        document_type="W-2",
        fields=[
            field("wages", 100, l),
            field("ss_wages", 200, r),
            field("code_amount", None, l),
            field("code_amount", 500, l, 1),
        ],
    )
    pred = dict(
        predicted_document_type="W-2",
        observations=[
            field("wages", 200, r),
            field("ss_wages", 200, r),
            field("code_amount", None, l),
        ],
    )
    metrics = field_metrics(align(asset, pred))
    assert (
        metrics["expected"] == 3
        and metrics["attempts"] == 2
        and metrics["misassociated"] == 1
    )
    assert (
        metrics["precision"] == 0.5
        and metrics["recall"] == 1 / 3
        and metrics["f1"] == 0.4
        and metrics["mean_iou"] == 1 / 3
    )
    pred["observations"].append(pred["observations"][0])
    with pytest.raises(ValueError):
        align(asset, pred)


def test_long_gap_needs_column_support():
    from reportlab.pdfbase.pdfmetrics import stringWidth

    data = HEAD + [(35, 600, "15 State"), (543, 600, "NY")]

    def state(lines):
        return obs(
            extract_document(pdf(lines), ProviderConfig(provider="layout-column")),
            "state",
        )

    assert state(data).normalized_value is None
    for i, v in enumerate(["410.00", "3499.00", "211.00"]):
        data.append(
            (
                543
                + stringWidth("NY", "Helvetica", 12)
                - stringWidth(v, "Helvetica", 12),
                500 - 30 * i,
                v,
            )
        )
    assert state(data).normalized_value == "NY"
    assert (
        obs(
            extract_document(pdf(data), ProviderConfig(provider="layout")), "state"
        ).normalized_value
        is None
    )


def test_embedded_metadata_is_ignored():
    buf = BytesIO()
    c = Canvas(buf)
    c.setTitle("W-2 Social security wages Medicare wages Employer's name")
    c.drawString(30, 640, "Unrelated education notice for tomorrow morning")
    c.save()
    result = extract_document(buf.getvalue())
    assert result.predicted_document_type == "Unsupported" and not result.matched


def test_non_matching_region():
    # Coincidentally correct value has wrong evidence and receives no localization credit.
    a = dict(
        canonical_field_name="wages",
        occurrence=0,
        page_number=1,
        normalized_value=100,
        data_type="cents",
        bounding_box=[0, 0, 8, 8],
    )
    row = align(
        dict(document_type="W-2", fields=[a]),
        dict(
            predicted_document_type="W-2",
            observations=[
                a | dict(detected_label="Wages", bounding_box=[10, 0, 18, 8])
            ],
        ),
    )[0]
    assert row["correct"] and row["error"] == "localization" and not row["iou"]


def test_read_only_reference_filter(tmp_path):
    from document_intelligence.benchmark import select, load_truth

    source = json.loads(
        (HERE.parent / "docs/document-intelligence/sample/annotations.json").read_text()
    )[0]
    path = tmp_path / "allowlist.jsonl"
    path.write_text(
        "invalid\n" + json.dumps(source, separators=(",", ":")) + "\ninvalid\n"
    )
    assert list(select(path, [source["asset_id"]]))[0]["asset_id"] == source["asset_id"]
    with pytest.raises(ValueError):
        load_truth("unrecognized", [])


def test_observation_repetition_and_identity():
    r = extract_document(
        pdf(HEAD + [(40, 600, "12a Code DD"), (40, 570, "12b Code W")]),
        ProviderConfig(provider="text"),
    )
    codes = [o for o in r.observations if o.canonical_field_name == "code"]
    assert [
        (o.occurrence, o.detected_box_number, o.normalized_value) for o in codes
    ] == [(0, "12a", "DD"), (1, "12b", "W")]
    assert len({o.observation_id for o in r.observations}) == len(r.observations)
    assert all(o.document_content_hash == r.document_content_hash for o in codes)


def test_uncertain_and_metadata_status():
    r = extract_document(pdf([(20, 600, "W-2 Social security wages")]))
    assert r.processing_status == "INSUFFICIENT_EVIDENCE"
    assert not r.observations
