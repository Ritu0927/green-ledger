"""No path arguments for documents. Only images reach the engines."""

import json
import resource
import struct
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2 as cv
import numpy as np
import pypdfium2 as pdf

if __package__:
    from . import providers
    from .vision import bounds, prepare
else:
    from ocr import providers
    from ocr.vision import bounds, prepare


def recognize(raw, config, model):
    pages = []
    with pdf.PdfDocument(raw) as doc:
        if not 0 < len(doc) <= 12:
            raise ValueError("page limit")
        for n in range(len(doc)):
            page = doc[n]
            size = page.get_size()
            if max(size) * config["dpi"] / 72 > 5000:
                raise ValueError("pixel limit")
            image = cv.cvtColor(
                np.asarray(page.render(scale=config["dpi"] / 72).to_pil()),
                cv.COLOR_RGB2BGR,
            )
            img, matrix, quality, ops = prepare(image, size, config["profile"])
            inverse = np.linalg.inv(matrix)
            start = time.perf_counter()
            rows = model.recognize(img)
            elapsed = (time.perf_counter() - start) * 1000
            words = []
            for i, (text, rect, score) in enumerate(rows):
                if not text.strip():
                    continue
                box = bounds(rect, inverse)
                box = [min(size[j % 2], max(0, z)) for j, z in enumerate(box)]
                words.append(
                    dict(
                        text=text,
                        box=box,
                        pixel_box=rect,
                        score=score,
                        order=i,
                        page=n + 1,
                        warnings=["low recognition score"]
                        if score < (80 if config["engine"] == "tess" else 0.88)
                        else [],
                    )
                )
            pages.append(
                dict(
                    number=n + 1,
                    size=size,
                    rotation=page.get_rotation(),
                    matrix=matrix.tolist(),
                    inverse=inverse.tolist(),
                    quality=quality,
                    operations=ops,
                    words=words,
                    recognition_ms=elapsed,
                    model=model.version,
                    coordinate_system="pdf_points_top_left_xyxy",
                )
            )
            page.close()
    return pages


if __name__ == "__main__":
    config = json.loads(sys.argv[1])
    start = time.perf_counter()
    model = {
        "tess": providers.Tesseract,
        "paddle": providers.Paddle,
        "onnx": providers.Onnx,
    }[config["engine"]](config["psm"])
    print(
        json.dumps(
            dict(load_ms=(time.perf_counter() - start) * 1000, version=model.version)
        ),
        flush=True,
    )
    while head := sys.stdin.buffer.read(4):
        raw = sys.stdin.buffer.read(struct.unpack("!I", head)[0])
        start = time.perf_counter()
        try:
            row = dict(pages=recognize(raw, config, model))
        except Exception as e:
            row = dict(pages=[], failure=str(e)[:200])
        row.update(
            ms=(time.perf_counter() - start) * 1000,
            rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )
        print(json.dumps(row, allow_nan=False), flush=True)
