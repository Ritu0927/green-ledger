"""Replay only sealed token streams. Output is append only."""

import hashlib
import json
import time
from pathlib import Path

from .ocr.associate import associate


def read_raw(directory):
    meta = json.loads((directory / "run.json").read_text())
    path = directory / "pixels.jsonl"
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["digest"]:
        raise ValueError("recognition digest")
    rows = {r["token"]: r for r in map(json.loads, path.open())}
    if len(rows) != meta["count"]:
        raise ValueError("count mismatch")
    return meta, rows


def predict(directory, rev=1):
    meta, rows = read_raw(directory)
    path = directory / f"fields-{rev}.jsonl"
    with path.open("x") as fp:
        for token, row in rows.items():
            start = time.perf_counter()
            result, warnings = associate(
                {k: row[k] for k in ("digest", "pages", "failure") if k in row},
                meta["config"]["engine"],
                rev,
            )
            data = result.model_dump(exclude={"pages"})
            if data["processing_status"] == "READY_NATIVE":
                data["processing_status"] = "OCR_READ"
            data.update(
                token=token,
                warnings=warnings,
                ms=row["ms"] + (time.perf_counter() - start) * 1000,
                rss=row["rss"],
                calls=1,
                history=[meta["config"]["engine"] + " " + meta["config"]["profile"]],
            )
            fp.write(json.dumps(data) + "\n")
    return path


if __name__ == "__main__":
    import sys

    for s in sys.argv[2:]:
        print(predict(Path(s), int(sys.argv[1])))
