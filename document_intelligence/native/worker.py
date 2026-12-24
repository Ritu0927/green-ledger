"""Framed bytes on stdin, one JSON result per line. No file identifiers."""

import sys, struct, resource, json, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from native import ProviderConfig, extract_document

config = ProviderConfig(provider=sys.argv[1])
while header := sys.stdin.buffer.read(4):
    length = struct.unpack("!I", header)[0]
    data = sys.stdin.buffer.read(length)
    if len(data) != length:
        raise EOFError
    start = time.perf_counter_ns()
    result = extract_document(data, config)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    print(
        json.dumps(
            dict(
                result=result.model_dump(),
                ms=elapsed,
                peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            ),
            allow_nan=False,
        ),
        flush=True,
    )
