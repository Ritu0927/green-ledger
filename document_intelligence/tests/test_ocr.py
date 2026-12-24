"""Synthetic, independently authored fixtures. Only installed-engine tests need weights."""

import ast
import hashlib
import json
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from document_intelligence.hybrid import merge, read, retry, route
from document_intelligence.native import ProviderConfig, extract_document
from document_intelligence.ocr.associate import associate
from document_intelligence.ocr_predict import predict, read_raw
from document_intelligence.ocr_run import HERE, run, worker_command


def sample(mixed=False):
    output = BytesIO()
    c = Canvas(output, pagesize=(400, 380), invariant=1)
    c.setFont("Helvetica", 19)
    for i, line in enumerate(
        [
            "1099-INT",
            "Payer name",
            "Recipient name",
            "Interest income",
            "Early withdrawal penalty",
        ]
    ):
        c.drawString(24, 340 - i * 53, line)
    c.drawString(250, 181, "$150.25")
    if mixed:
        c.showPage()
        c.drawImage(ImageReader(Image.new("RGB", (40, 40), "gray")), 0, 0, 400, 380)
    c.save()
    return output.getvalue()


def mockrow(value="12.00", skew=0):
    strings = [
        "1099-INT",
        "Payer's name",
        "Recipient's name",
        "1 Interest income",
        "2 Early withdrawal penalty",
    ]
    words = []

    def add(text, x, y):
        words.append(
            dict(
                text=text,
                box=[x, y, x + len(text) * 5, y + 10],
                score=93,
                warnings=[],
                order=len(words),
            )
        )

    for i, line in enumerate(strings):
        add(line, 20, i * 48)
    if value:
        add(value, 185, 144)
    return dict(
        digest="f" * 64,
        pages=[
            dict(
                size=[400, 350],
                rotation=0,
                number=1,
                model="fixture",
                quality={"skew": skew},
                words=words,
            )
        ],
    )


def observed(value):
    result, w = associate(mockrow(value), "tess", 2)
    return dict(
        result.model_dump(), warnings=w, calls=1, rss=10, ms=1, history=["fixture"]
    )


def native():
    return dict(
        observed(""),
        processing_status="OCR_REQUIRED",
        predicted_document_type="Insufficient",
        observations=[],
        pages=[],
        calls=0,
    )


def interest(row):
    return next(
        o for o in row["observations"] if o["canonical_field_name"] == "interest"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("$0.00", 0),
        ("1,023.40", 102340),
        ("15025", None),
        ("1O.00", None),
        ("15.0", None),
        ("", None),
    ],
)
def test_evidence_and_abstention(text, expected):
    o = interest(observed(text))
    assert o["normalized_value"] == expected
    if expected is None:
        assert o["review_required"]
    if text:
        assert o["raw_value"] == text and o["bounding_box"]


def test_optional_uncertain():
    r = observed("4.50")
    assert "absent label exempt" in r["warnings"]
    assert next(o for o in r["observations"] if o["canonical_field_name"] == "penalty")[
        "review_required"
    ]


def test_conflict_retained():
    a, b = observed("12.50"), observed("12.80")
    result = merge(native(), a, b)
    assert interest(result)["extraction_status"] == "AMBIGUOUS"
    assert interest(result)["normalized_value"] is None
    assert [interest(x)["normalized_value"] for x in result["evidence_runs"][1:]] == [
        1250,
        1280,
    ]
    assert interest(a)["normalized_value"] == 1250


def test_mismatch_rejected():
    with pytest.raises(ValueError):
        merge(native(), dict(observed("1.00"), document_content_hash="a" * 64))


def test_gated_retry():
    r = observed("12.00")
    assert retry(r)
    clean = dict(r, warnings=[], observations=[interest(r)])
    assert not retry(clean)
    assert merge(native(), clean, r)["calls"] == 1


def test_mixed_pages():
    result = extract_document(
        sample(True), ProviderConfig(provider="layout-column")
    ).model_dump()
    assert route(result) == "MIXED_CONTENT"
    assert result["pages"][1]["images"] and result["pages"][0]["native"]


def test_unsupported_not_forced():
    row = mockrow()
    for w in row["pages"][0]["words"]:
        w["text"] = "unrelated invoice"
    result, warnings = associate(row, "onnx", 2)
    assert result.predicted_document_type == "Unsupported" and warnings
    assert not result.observations
    assert route(dict(processing_status="INVALID_PDF")) is None


def test_predicter_boundary():
    for f in [
        *list((HERE / "ocr").glob("*.py")),
        HERE / "ocr_run.py",
        HERE / "ocr_predict.py",
        HERE / "hybrid.py",
    ]:
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.ImportFrom):
                assert (n.module or "").split(".")[0] not in {
                    "render",
                    "generate",
                    "benchmark",
                    "stress",
                    "ocr_score",
                    "ocr_report",
                }
    if sys.platform == "darwin":
        args = worker_command({})[:-2]
        for stmt in [
            "import socket;socket.socket().connect(('127.0.0.1',9))",
            f"open({str(HERE / 'ocr_score.py')!r}).read()",
        ]:
            proc = subprocess.run(args + ["-c", stmt], capture_output=True)
            assert b"PermissionError" in proc.stderr


def test_raw_hash_and_append_only(tmp_path):
    row = dict(mockrow(), ms=1, rss=2, token="opaque")
    raw = tmp_path / "pixels.jsonl"
    raw.write_text(json.dumps(row) + "\n")
    (tmp_path / "run.json").write_text(
        json.dumps(
            dict(
                config=dict(engine="tess", profile="none"),
                count=1,
                digest=hashlib.sha256(raw.read_bytes()).hexdigest(),
            )
        )
    )
    assert interest(read(predict(tmp_path, 2))["opaque"])["normalized_value"] == 1200
    with pytest.raises(FileExistsError):
        predict(tmp_path, 2)
    raw.write_text("{}")
    with pytest.raises(ValueError):
        read_raw(tmp_path)


@pytest.mark.parametrize("dpi", [150, 200, 300])
def test_coordinates(dpi):
    pytest.importorskip("cv2")
    from document_intelligence.ocr.worker import recognize

    class Probe:
        version = "fixture"

        def recognize(self, image):
            return [("token", [0, 0, image.shape[1], image.shape[0]], 1.0)]

    p = recognize(sample(), dict(dpi=dpi, profile="resize", engine="onnx"), Probe())[0]
    assert p["words"][0]["box"] == [0, 0, 400, 380]
    assert np.allclose(np.array(p["matrix"]) @ p["inverse"], np.eye(3))


def test_deskew():
    cv = pytest.importorskip("cv2")
    from document_intelligence.ocr.vision import prepare, quality

    img = np.full((500, 500, 3), 255, np.uint8)
    for i in [40, 150, 280]:
        cv.line(img, (15, i), (450, i + 14), (0, 0, 0), 2)
    processed, m, q, ops = prepare(img, (500, 500), "adaptive")
    assert "deskew" in ops and abs(quality(processed)["skew"]) < 0.3
    assert np.allclose(np.linalg.inv(m) @ m, np.eye(3))


def test_model_missing(monkeypatch, tmp_path):
    pytest.importorskip("cv2")
    pytest.importorskip("tesserocr")
    from document_intelligence.ocr import providers

    monkeypatch.setattr(providers, "MODELS", tmp_path)
    with pytest.raises(FileNotFoundError):
        providers.Tesseract()


@pytest.mark.parametrize(
    "engine,model",
    [("tess", "eng.traineddata"), ("onnx", "en_PP-OCRv5_rec_mobile.onnx")],
)
def test_installed_engine(engine, model, tmp_path):
    if not (Path(sys.prefix) / "models" / model).exists():
        pytest.skip("optional local weights")
    f = tmp_path / "blind.pdf"
    f.write_bytes(sample())
    out = tmp_path / "run"
    run(f, out, engine)
    meta, rows = read_raw(out)
    words = rows["single"]["pages"][0]["words"]
    assert "150.25" in "".join(w["text"] for w in words)
    assert all(w["page"] == 1 and len(w["box"]) == 4 for w in words)
    assert meta["version"] and "blind.pdf" not in str(rows)


def test_metrics():
    pytest.importorskip("rapidfuzz")
    from document_intelligence.ocr_report import safeguards, transcription

    wrong = dict(
        error_flag=True,
        review=True,
        kind="money",
        attempt=True,
        correct=False,
        expected=True,
        display="12.00",
        observation={"raw_value": "12.30"},
    )
    cases = [
        wrong,
        dict(wrong, review=False),
        dict(wrong, correct=True, error_flag=False),
    ]
    assert safeguards(cases)["precision"] == safeguards(cases)["recall"] == 0.5
    assert safeguards(cases)["unflagged_money"] == 1
    assert transcription([wrong])["numeric_cer"]["rate"] == 0.2


def test_repeated_predictions():
    left = observed("45.32")
    right = observed("45.32")
    assert left["extraction_run_id"] != right["extraction_run_id"]
    assert [o["normalized_value"] for o in left["observations"]] == [
        o["normalized_value"] for o in right["observations"]
    ]


def test_form_disagreement_abstains():
    r = merge(
        native(),
        observed("15.12"),
        dict(observed("15.12"), predicted_document_type="W-2"),
    )
    assert r["predicted_document_type"] == "Ambiguous"
    assert (
        r["review_required"] and not r["observations"] and len(r["evidence_runs"]) == 3
    )


def test_image_coverage():
    from document_intelligence.ocr.image_info import inspect_images

    pages = inspect_images(sample(True))
    assert pages[0]["coverage"] == 0 and pages[1]["coverage"] == 1
    assert pages[1]["dpi"] == 7.2


def test_unsupported_native_avoids_ocr():
    assert (
        route(
            dict(
                processing_status="UNSUPPORTED_DOCUMENT",
                pages=[dict(images=False, native=True, density=0.5, quality=1)],
            )
        )
        is None
    )


def test_weak_layer_and_incomplete_form():
    for n in [
        dict(
            processing_status="READY_NATIVE",
            pages=[],
            predicted_document_type="W-2",
            observations=[],
        ),
        dict(
            processing_status="INSUFFICIENT_EVIDENCE",
            pages=[dict(images=False, native=True, density=0.5, quality=0.75)],
        ),
    ]:
        assert route(n)


def test_invalid_page_no_confidence():
    r, w = associate(dict(pages=[], failure="pixel limit", digest="0" * 64), "tess", 2)
    assert (
        r.processing_status == "PROCESSING_ERROR"
        and r.review_required
        and w == ["pixel limit"]
    )


@pytest.mark.parametrize(
    "config",
    [{"profile": "resize+resize"}, {"psm": 99}, {"engine": "api"}, {"limit": 0}],
)
def test_bad_configuration_early(tmp_path, config):
    with pytest.raises(ValueError):
        run(tmp_path, tmp_path / "out", **config)
    assert not (tmp_path / "out").exists()


def test_installed_mixed_hybrid(tmp_path):
    if not (Path(sys.prefix) / "models" / "eng.traineddata").exists():
        pytest.skip("optional local weights")
    from document_intelligence.hybrid import live

    source = tmp_path / "pages.pdf"
    source.write_bytes(sample(True))
    out = tmp_path / "live"
    live(source, out)
    row = next(iter(read(out / "hybrid.jsonl").values()))
    assert row["calls"] >= 1 and row["review_required"]
    assert row["history"][1] == "MIXED_CONTENT"
    assert len(read_raw(out / "tess")[1]["single"]["pages"]) == 2
    assert row["evidence_runs"][0]["provider"] == "layout-column"


def test_box_suffix_retains_missing_slot():
    from document_intelligence.ocr.associate import flag
    from document_intelligence.ocr.refine import index_boxes

    result, _ = associate(mockrow(), "tess", 2)
    amount = next(
        o for o in result.observations if o.canonical_field_name == "interest"
    )
    amount.canonical_field_name = "code_amount"
    amount.detected_box_number = "12b"
    index_boxes(result, flag)
    assert (
        amount.occurrence == 1
        and amount.normalized_value == 1200
        and amount.review_required
    )
    repeated = amount.model_copy(deep=True)
    result.observations.append(repeated)
    index_boxes(result, flag)
    assert repeated.normalized_value is None and amount.normalized_value is None
