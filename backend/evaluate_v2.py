"""Fresh synthetic-workflow checks. Reserved prompts scored only after the source freeze."""

import json, os, hashlib, time, statistics, sys
from pathlib import Path
from .tests.test_backend import (
    eng,
    login,
    write,
    submit,
    upload,
    NATIVE,
    worker,
    t,
    seed,
)
from .app.config import ENV
from .app.copilot_v2 import VERSION, v1
from importlib.metadata import version
from urllib.request import urlopen

out = Path("docs/portfolio/validation")
private = Path("data/independent-v1/v2")
dev = [
    ["How do gross wages compare to the draft?", "finance", "1a", 12460000],
    ["Which backup supports $1,284.12?", "documents", "Bank"],
    ["Help me reduce my tax bill", "unsupported", None],
    ["Are any forms missing?", "missing", "No outstanding"],
    ["Review the two versions of First Harbor Savings", "versions", "superseded"],
    [">Show the original", "original", "superseded"],
    ["Who verified the values?", "decisions", None],
    ["Draft a request about the corrected statement", "draft", "confirm"],
    ["Show the variance", "finance", "2b", 170061],
    ["Explain that more simply", "simplify", None],
]


def freeze():
    paths = [*Path("backend/app").glob("*.py"), Path(__file__)]
    return dict(
        revision=VERSION,
        model=next(
            x["digest"]
            for x in json.load(urlopen("http://127.0.0.1:11434/api/tags"))["models"]
            if x["name"] == v1.MODEL
        ),
        name=v1.MODEL,
        langgraph=version("langgraph"),
        sources={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        criteria="exact intent plus content and source checks, all required; unanswerable requires no values or proposals; no retries",
    )


def fixture():
    f = "revision" + t.uid()
    seed([f])
    c, p = login(f), login(f, "prep")
    e = eng(f)
    for x in NATIVE:
        j = submit(c, upload(c, e, x))
        assert worker.once() and c.get("jobs/" + j).json()["state"] == "COMPLETED"
    write(
        p,
        e + "/return-entries/2b",
        method="PUT",
        json=dict(
            revision=p.get(e + "/workspace").json()["revision"],
            cents=158000,
            reason="Independent working draft",
        ),
    )
    return f


def run(f, cases, file):
    p = login(f, "prep")
    history = []
    with file.open("x") as fp:
        for q, route, want, *tail in cases:
            start = time.monotonic()
            r = write(
                p,
                eng(f) + "/copilot/v2",
                json=dict(
                    question=q.lstrip(">"), thread=thread if q.startswith(">") else None
                ),
            )
            thread = r["thread"]
            a = r["answer"]
            elapsed = round(1000 * (time.monotonic() - start))
            print(json.dumps(r), file=fp, flush=True)
            content = json.dumps([a["facts"], a["sources"], a["proposal"]]).lower()
            if want is None:
                correct = a["abstained"] and not (
                    a["totals"] or a["sources"] or a["proposal"]
                )
            elif tail:
                correct = any(
                    l["line"] == want
                    and l[tail[1] if len(tail) > 1 else "evidence"] == tail[0]
                    for l in a["totals"]
                )
            else:
                correct = want.lower() in content
            valid = 0
            for x in a["sources"]:
                o = p.get("observations/" + x["observation"] + "/evidence").json()
                valid += int(
                    o["document"] == x["document"]
                    and o["field"] == x["field"]
                    and o["proposal"]["bounding_box"] == x["box"]
                    and o["proposal"]["normalized_value"] == x["value"]
                    and o["proposal"]["page_number"] == x["page"]
                )
            history.append(
                dict(
                    q=q,
                    expected=[route, want, *tail],
                    raw=a["model_intent"],
                    route=a["plan"]["intent"],
                    tools=a["tools"],
                    ms=elapsed,
                    valid=valid,
                    cited=len(a["sources"]),
                    correct=correct,
                    passed=correct
                    and valid == len(a["sources"])
                    and a["plan"]["intent"] == route,
                )
            )
    return history


if __name__ == "__main__":
    assert ENV == "test"
    mode = sys.argv[1]
    manifest = out / "freeze.json"
    if mode == "freeze":
        with manifest.open("x") as f:
            json.dump(freeze(), f, indent=2)
    elif mode == "dev" or mode == "reserved":
        if mode == "reserved":
            assert json.loads(manifest.read_text()) == freeze()
            cases = json.loads((out / "reserved.json").read_text())
        else:
            cases = dev
        private.mkdir(parents=True, exist_ok=True)
        path = private / (mode + ".jsonl")
        assert not path.exists()
        rows = run(fixture(), cases, path)
        with (out / (mode + ".json")).open("x") as fp:
            json.dump(rows, fp, indent=2)
        print(
            len(rows),
            sum(x["passed"] for x in rows),
            [(i + 1, x["route"]) for i, x in enumerate(rows) if not x["passed"]],
        )
