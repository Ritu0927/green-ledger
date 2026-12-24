"""Observe embedded image extents only. No text or metadata queries."""

import json
import struct
import sys

import pypdfium2 as pdf


def inspect_images(raw):
    result = []
    with pdf.PdfDocument(raw) as doc:
        if len(doc) > 12:
            raise ValueError("page limit")
        for page in doc:
            w, h = page.get_size()
            images = []
            for obj in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]):
                x, y, u, v = obj.get_bounds()
                pw, ph = obj.get_px_size()
                if u <= x or v <= y:
                    continue
                images.append(
                    dict(
                        coverage=min(1, (u - x) * (v - y) / (w * h)),
                        dpi=round(72 * min(pw / (u - x), ph / (v - y)), 1),
                    )
                )
            result.append(
                max(
                    images,
                    key=lambda i: i["coverage"],
                    default=dict(coverage=0, dpi=None),
                )
            )
            page.close()
    return result


if __name__ == "__main__":
    while prefix := sys.stdin.buffer.read(4):
        data = sys.stdin.buffer.read(struct.unpack("!I", prefix)[0])
        try:
            print(json.dumps(inspect_images(data)), flush=True)
        except Exception:
            print("[]", flush=True)
