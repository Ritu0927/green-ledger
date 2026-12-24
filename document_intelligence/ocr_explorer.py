"""Post-evaluation extension of the native viewer. No remote dependencies."""

import base64
import json
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
import pypdfium2 as pdf

from .hybrid import read
from .ocr.vision import prepare
from .ocr_predict import read_raw
from .ocr_report import RUNS
from .ocr_score import measure, score
from .stress import BASE, ROOT


def image(path):
    with pdf.PdfDocument(path) as doc:
        return cv.cvtColor(
            np.asarray(doc[0].render(scale=200 / 72).to_pil()), cv.COLOR_RGB2BGR
        )


def preview(img):
    scaled = cv.resize(img, (918, 1188), interpolation=cv.INTER_AREA)
    return base64.b64encode(
        cv.imencode(".jpg", scaled, [cv.IMWRITE_JPEG_QUALITY, 84])[1]
    ).decode()


def build(part, out):
    if part not in ("sample", "dev"):
        raise ValueError("restricted")
    directory = ROOT / "raw" / part
    private = json.loads((ROOT / part / "private.json").read_text())
    names = ["Basic v2", "PP gated", "Hybrid"]
    results = {}
    metrics = []
    history = {}
    for name in names:
        path = directory / RUNS[name]
        rows = score(path, part)
        history[name] = read(path)
        metrics.append(dict(name=name, version="", part=part, scores=measure(rows)))
        results[name] = {r["token"]: r for r in rows}
    pixels = {
        k: read_raw(directory / k)[1]
        for k in ["tess-basic", "onnx-none", "onnx-deskew"]
    }
    sources = {}
    docs = []
    for token, item in private.items():
        source = item["source"]
        if source not in sources:
            sources[source] = preview(image(BASE / part / "inbox" / (source + ".pdf")))
        img = image(ROOT / part / "inbox" / (token + ".pdf"))
        processed, matrix, _, _ = prepare(img, (612, 792), "basic")
        pair = []
        for name in names:
            d = results[name][token]
            r = history[name][token]
            for f in d["rows"]:
                o = f["observation"]
                f["observation"] = {
                    k: o.get(k)
                    for k in (
                        "raw_value",
                        "normalized_value",
                        "review_reason",
                        "candidate_score",
                        "detected_label",
                        "bounding_box",
                        "label_box",
                        "provider_name",
                        "extraction_method",
                    )
                }
                f["observation"]["review_required"] = f["review"]
            pair.append(
                dict(
                    type=d["kind"],
                    issuer=d["method"],
                    rows=d["rows"],
                    status=f"{d['ms']:.0f} ms",
                    review=d["review"],
                    predicted=d["pred"],
                    history=" → ".join(r["history"]),
                )
            )
        layers = {}
        for engine, key in [
            ("tess", "tess-basic"),
            ("onnx", "onnx-deskew" if token in pixels["onnx-deskew"] else "onnx-none"),
        ]:
            p = pixels[key][token]["pages"][0]
            layers[engine] = [
                [w["box"], w["text"], round(w["score"], 3)] for w in p["words"]
            ]
        docs.append(
            dict(
                width=612,
                height=792,
                preview=preview(img),
                basic=preview(processed),
                source=source,
                pair=pair,
                layers=layers,
            )
        )
    docs.sort(
        key=lambda d: (
            not any(f["error_flag"] and f["review"] for f in d["pair"][0]["rows"])
        )
    )
    payload = dict(docs=docs, metrics=metrics, sources=sources)
    template = Path(__file__).with_name("viewer.html").read_text()
    out.write_text(
        template.replace(
            "/*PAYLOAD*/",
            json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c"),
        )
    )


if __name__ == "__main__":
    build(sys.argv[1], Path(sys.argv[2]))
