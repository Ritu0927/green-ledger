"""Isolate raster recognition from both native text and evaluation data."""

import hashlib
import json
import platform
import struct
import subprocess
import sys
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .run_native import HERE, command


def worker_command(cfg):
    args = command("bytes")
    args[-2:] = [str(HERE / "ocr/worker.py"), json.dumps(cfg)]
    if sys.platform == "darwin":
        args[2] = (
            args[2].replace(str(HERE / "native"), str(HERE / "ocr"))
            + '(allow file-write-data (literal "/dev/null"))'
        )
    return args


def dependencies():
    versions = {}
    for k in [
        "tesserocr",
        "onnxruntime",
        "pypdfium2",
        "numpy",
        "opencv-python-headless",
        "paddlepaddle",
    ]:
        try:
            versions[k] = version(k)
        except PackageNotFoundError:
            continue
    return versions


def run(source, out, engine="tess", dpi=200, profile="none", psm=11, limit=None):
    if (
        engine not in ("tess", "onnx", "paddle")
        or dpi not in (150, 200, 300)
        or not 0 <= psm <= 13
    ):
        raise ValueError("engine configuration")
    if limit is not None and limit < 1:
        raise ValueError("positive limit required")
    if profile not in ("none", "adaptive", "basic") and set(profile.split("+")) - {
        "gray",
        "contrast",
        "threshold",
        "local",
        "denoise",
        "deskew",
        "sharpen",
        "close",
        "resize",
    }:
        raise ValueError("unknown operation")
    if profile.split("+").count("resize") > 1:
        raise ValueError("resize budget")
    cfg = dict(engine=engine, dpi=dpi, profile=profile, psm=psm)
    files = sorted(source.glob("*.pdf"))[:limit] if source.is_dir() else [source]
    if not files:
        raise ValueError("empty input")
    out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    with subprocess.Popen(
        worker_command(cfg),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        cwd="/",
        env=dict(LANG="en_US.UTF-8", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"),
    ) as proc:
        try:
            ready = proc.stdout.readline()
            if not ready:
                raise RuntimeError(
                    f"{engine} failed to start. Check optional packages and run setup_ocr."
                )
            info = json.loads(ready)
            info["startup_ms"] = (time.perf_counter() - start) * 1000
            with (out / "pixels.jsonl").open("x") as fp:
                for path in files:
                    if path.is_symlink() or path.stat().st_size > 12 * 1024**2:
                        raise ValueError("unsafe path or size")
                    data = path.read_bytes()
                    proc.stdin.write(struct.pack("!I", len(data)) + data)
                    proc.stdin.flush()
                    entry = json.loads(proc.stdout.readline())
                    entry.update(
                        token=path.stem if source.is_dir() else "single",
                        digest=hashlib.sha256(data).hexdigest(),
                    )
                    if entry.get("failure"):
                        print(entry["failure"], flush=True)
                    fp.write(json.dumps(entry) + "\n")
                    fp.flush()
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("recognizer failed")
    info.update(
        config=cfg,
        seconds=time.perf_counter() - start,
        count=len(files),
        system=platform.system(),
        python=platform.python_version(),
        versions=dependencies(),
        digest=hashlib.sha256((out / "pixels.jsonl").read_bytes()).hexdigest(),
    )
    (out / "run.json").write_text(json.dumps(info, indent=2))
    print(out, len(files), info["seconds"], flush=True)


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--engine", choices=["tess", "onnx", "paddle"], default="tess")
    p.add_argument("--profile", default="none")
    p.add_argument("--dpi", type=int, choices=[150, 200, 300], default=200)
    p.add_argument("--psm", type=int, default=11)
    p.add_argument("--limit", type=int)
    p.add_argument("--fields", type=int, choices=[1, 2, 3])
    opts = vars(p.parse_args())
    revision = opts.pop("fields")
    run(**opts)
    if revision:
        from .ocr_predict import predict

        print(predict(opts["out"], revision))
