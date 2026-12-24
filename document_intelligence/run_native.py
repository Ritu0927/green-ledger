"""Storage and process boundary. Never import the dataset into this module."""

import json, sys, subprocess, struct, time, hashlib, platform, uuid
from importlib.metadata import version
from pathlib import Path
from .native import ProviderConfig

HERE = Path(__file__).resolve().parent


def command(provider):
    worker = HERE / "native/worker.py"
    args = [sys.executable, "-I", "-B", str(worker), provider]
    if sys.platform == "darwin":
        # Only interpreter, dependencies, worker and OS support files are readable.
        paths = [
            "/System",
            "/usr/lib",
            "/usr/share",
            "/Library/Frameworks/Python.framework",
            "/private/var/db/dyld",
            sys.base_prefix,
            sys.prefix,
            str(worker.parent),
        ]
        rules = " ".join("(subpath " + json.dumps(p) + ")" for p in paths)
        policy = (
            "(version 1)(allow default)(deny network*)(deny file-write*)(deny file-read-data)(allow file-read-data "
            + rules
            + ' (literal "/dev/urandom") (literal "/dev/null"))'
        )
        policy += (
            '(allow file-read-data (literal "/") (literal '
            + json.dumps(str(HERE))
            + "))"
        )
        return ["/usr/bin/sandbox-exec", "-p", policy, *args]
    return args


def run(source, out, provider):
    cfg = ProviderConfig(provider=provider)
    paths = sorted(source.glob("*.pdf")) if source.is_dir() else [source]
    if not paths:
        raise ValueError("No PDFs")
    out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    with subprocess.Popen(
        command(provider),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        cwd="/",
        env={"LANG": "en_US.UTF-8"},
    ) as proc:
        try:
            with (out / "predictions.jsonl").open("x") as fp:
                for path in paths:
                    if path.is_symlink() or not path.is_file():
                        raise ValueError("Expected regular PDF")
                    with path.open("rb") as pdf:
                        data = pdf.read(cfg.max_bytes + 1)
                    proc.stdin.write(struct.pack("!I", len(data)) + data)
                    proc.stdin.flush()
                    line = proc.stdout.readline()
                    if not line:
                        raise RuntimeError("Worker exited before completion")
                    entry = json.loads(line)
                    if len(data) > cfg.max_bytes:
                        with path.open("rb") as full:
                            entry["result"]["document_content_hash"] = (
                                hashlib.file_digest(full, "sha256").hexdigest()
                            )
                    entry["token"] = (
                        path.stem if source.is_dir() else uuid.uuid4().hex[:24]
                    )
                    fp.write(json.dumps(entry) + "\n")
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Worker failed")
    meta = dict(
        run_id=uuid.uuid4().hex,
        provider=provider,
        version=entry["result"]["provider_version"],
        seconds=time.perf_counter() - start,
        config=cfg.model_dump(),
        files=len(paths),
        python=sys.version,
        system=platform.system(),
        isolation="sandbox-exec" if sys.platform == "darwin" else "process only",
        dependencies={k: version(k) for k in ["pypdfium2", "pydantic"]},
        code_sha256={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (HERE / "native").glob("*.py")
        },
        prediction_hash=hashlib.sha256(
            (out / "predictions.jsonl").read_bytes()
        ).hexdigest(),
    )
    (out / "run.json").write_text(json.dumps(meta, indent=2))
    print(out, len(paths), meta["isolation"])
