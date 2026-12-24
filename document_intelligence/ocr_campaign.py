"""Run the offline comparison without importing any evaluation modules."""

import argparse
from pathlib import Path

from .hybrid import native_rows, native_run, read, replay
from .ocr_gate import gate
from .ocr_predict import predict, read_raw
from .ocr_quality import inspect
from .ocr_run import run


def campaign(part, root=Path("data/ocr-v1")):
    if part not in ("original", "dev", "sample", "avery"):
        raise ValueError("partition")
    directory = root / "raw" / part
    source = (
        Path("data/native-v1/dev/inbox")
        if part == "original"
        else root / part / "inbox"
    )
    native = (
        source.parent / "layout-column" if part == "original" else directory / "native"
    )
    if not native.exists():
        native_run(source, native, "layout-column")
    directory.mkdir(exist_ok=True, parents=True)
    if not (directory / "quality.jsonl").exists():
        inspect(source, directory / "quality.jsonl")
    for engine, mode in [
        ("tess", "none"),
        ("tess", "basic"),
        ("tess", "adaptive"),
        ("onnx", "none"),
        ("onnx", "deskew"),
    ]:
        path = directory / (engine + "-" + mode)
        if not path.exists():
            if mode == "deskew":
                gate(source, directory)
                if not path.exists():
                    continue
            else:
                run(source, path, engine, profile=mode)
        meta, raw = read_raw(path)
        for version in (1, 2, 3) if (engine, mode) == ("tess", "none") else (1, 2):
            fields = path / f"fields-{version}.jsonl"
            if not fields.exists():
                predict(path, version)
            values = read(fields)
            if values.keys() != raw.keys() or any(
                values[k]["document_content_hash"] != raw[k]["digest"] for k in values
            ):
                raise ValueError("partial or mismatched predictions")
    if not (directory / "hybrid.jsonl").exists():
        replay(directory, native)
    ns = native_rows(native)
    for name in ["hybrid", "layout", "gated"]:
        predictions = read(directory / (name + ".jsonl"))
        if ns.keys() != predictions.keys() or any(
            ns[k]["document_content_hash"] != predictions[k]["document_content_hash"]
            for k in ns
        ):
            raise ValueError("mismatched replay")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("parts", nargs="+", choices=["original", "dev", "sample", "avery"])
    for part in p.parse_args().parts:
        campaign(part)
