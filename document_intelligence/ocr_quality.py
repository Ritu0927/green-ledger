"""Isolated geometry audit using only blind PDF bytes."""

import json
import struct
import subprocess
import sys
from pathlib import Path

from .ocr_run import HERE, worker_command


def inspect(source, out):
    cmd = worker_command({})
    cmd[-2:] = [str(HERE / "ocr/image_info.py")]
    with (
        subprocess.Popen(
            cmd, cwd="/", stdin=subprocess.PIPE, stdout=subprocess.PIPE
        ) as proc,
        out.open("x") as fp,
    ):
        for f in sorted(source.glob("*.pdf")):
            if f.is_symlink() or f.stat().st_size > 12 * 1024**2:
                raise ValueError("input")
            b = f.read_bytes()
            proc.stdin.write(struct.pack("!I", len(b)) + b)
            proc.stdin.flush()
            pages = json.loads(proc.stdout.readline())
            fp.write(json.dumps(dict(token=f.stem, pages=pages)) + "\n")
        proc.stdin.close()
        if proc.wait():
            raise ValueError("geometry worker")


if __name__ == "__main__":
    inspect(*map(Path, sys.argv[1:]))
