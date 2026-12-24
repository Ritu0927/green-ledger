"""Only re-run the expensive model where pixel-only skew detection triggers."""

import shutil
from pathlib import Path

from .ocr_predict import read_raw
from .ocr_run import run


def gate(source, directory):
    # Shared rendering pass. Ignore recognized tokens entirely.
    meta, rows = read_raw(directory / "tess-none")
    target = directory / "skewed"
    target.mkdir()
    for token, r in rows.items():
        if any(abs(p["quality"]["skew"]) > 0.25 for p in r["pages"]):
            shutil.copyfile(source / (token + ".pdf"), target / (token + ".pdf"))
    if any(target.iterdir()):
        run(target, directory / "onnx-deskew", "onnx", meta["config"]["dpi"], "deskew")


if __name__ == "__main__":
    import sys

    gate(*map(Path, sys.argv[1:]))
