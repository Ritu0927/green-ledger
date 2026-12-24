"""Prepare scans from permitted blind exports. This process never reads reference labels."""

import hashlib
import json
import random
from io import BytesIO
from pathlib import Path

import numpy as np
import pypdfium2 as pdf
from PIL import Image
from reportlab.lib.utils import ImageReader

from .render import METHODS, canvas, raster, transform, uid

BASE = Path("data/native-v1")
ROOT = Path("data/ocr-v1")


def combined(raw):
    img = raster(raw, 1.5).convert("L")
    a = np.array(img, dtype=float)
    x = np.linspace(0.45, 1, a.shape[1])
    img = Image.fromarray((255 - (255 - a) * x).astype("uint8")).rotate(
        -2, resample=Image.Resampling.BICUBIC, fillcolor=255
    )
    buf = BytesIO()
    img.save(buf, "JPEG", quality=47)
    c, out = canvas()
    c.drawImage(ImageReader(buf), 0, 0, 612, 792)
    c.save()
    return out.getvalue(), dict(
        dpi=108, angle=-2, quality=47, gradient=[0.45, 1], gray=True, method="combined"
    )


def check(raw):
    with pdf.PdfDocument(raw) as d:
        p = d[0]
        t = p.get_textpage()
        if (
            len(d) != 1
            or t.count_chars()
            or p.get_size() != (612, 792)
            or len(list(p.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]))) != 1
        ):
            raise ValueError("invalid scan")
        p.render(scale=0.4).to_pil().load()
        t.close()
        p.close()


def make(part, seed=600, count=15, root=ROOT):
    if part not in ("train", "dev", "sample", "avery"):
        raise ValueError("partition")
    rng = random.Random(seed)
    src = BASE / part / "inbox"
    files = sorted(src.glob("*.pdf"))
    if part in ("train", "dev"):
        run = ROOT / "train-native" if part == "train" else BASE / "dev/layout-column"
        pred = {
            j["token"]: j["result"]
            for j in map(
                json.loads, (run / "predictions.jsonl").read_text().splitlines()
            )
        }
        seen = set()
        selected = []
        for kind in ["W-2", "1099-INT"]:
            eligible = sorted(
                [f for f in files if pred[f.stem]["predicted_document_type"] == kind],
                key=lambda f: pred[f.stem]["document_content_hash"],
            )
            rng.shuffle(eligible)
            n = 0
            for f in eligible:
                digest = pred[f.stem]["document_content_hash"]
                if digest in seen:
                    continue
                selected.append(f)
                seen.add(digest)
                n += 1
                if n == count:
                    break
            if n != count:
                raise ValueError("not enough distinct inputs")
        files = selected
    dest = root / part
    inbox = dest / "inbox"
    inbox.mkdir(parents=True)
    records = {}
    for f in files:
        raw = f.read_bytes()
        for method in (
            METHODS + ["combined"] if part in ("train", "dev") else ["scan", "combined"]
        ):
            token = uid(seed, rng.getrandbits(128))
            if method == "combined":
                data, t = combined(raw)
            else:
                data, profile = transform(f.stem, raw, method, rng.getrandbits(32))
                t = profile.model_dump()
            check(data)
            (inbox / (token + ".pdf")).write_bytes(data)
            records[token] = dict(
                source=f.stem,
                source_hash=hashlib.sha256(raw).hexdigest(),
                sha256=hashlib.sha256(data).hexdigest(),
                part=part,
                seed=seed,
                transform=t,
            )
    (dest / "private.json").write_text(json.dumps(records, indent=2))
    print(part, len(files), len(records), flush=True)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=600)
    p.add_argument("--count", type=int, default=15)
    p.add_argument("--out", type=Path, default=ROOT)
    a = p.parse_args()
    for part in ["sample", "avery", "train", "dev"]:
        make(part, a.seed, a.count, a.out)
