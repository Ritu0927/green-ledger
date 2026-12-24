"""Training only. All settings process the same deterministic blind prefix."""

from pathlib import Path

from .ocr_predict import predict
from .ocr_run import run

ROOT = Path("data/ocr-v1")
SETTINGS = [
    "none:150",
    "none:200",
    "none:300",
    "basic:200",
    "adaptive:200",
    "threshold:200",
    "local:200",
    "gray:200",
    "denoise:200",
    "resize:200",
    "sharpen:200",
    "close:200",
]


def pilot():
    for setting in SETTINGS:
        mode, dpi = setting.split(":")
        out = ROOT / "pilot" / setting
        if not out.exists():
            run(ROOT / "train/inbox", out, profile=mode, dpi=int(dpi), limit=12)
        if not (out / "fields-1.jsonl").exists():
            predict(out, 1)


if __name__ == "__main__":
    pilot()
