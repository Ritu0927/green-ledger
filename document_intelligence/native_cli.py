import argparse
from pathlib import Path
from .run_native import run


def main():
    parser = argparse.ArgumentParser(description="Native evidence pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("extract")
    p.add_argument("source", type=Path)
    p.add_argument("provider", choices=["text", "layout", "layout-column"])
    p = sub.add_parser("evaluate")
    p.add_argument("part", choices=["train", "dev", "sample", "avery"])
    p.add_argument("blind", type=Path)
    p.add_argument("run", type=Path)
    for name in ["compare", "explore"]:
        p = sub.add_parser(name)
        for role in ("text", "layout"):
            p.add_argument(role, type=Path)
        if name == "explore":
            p.add_argument("blind", type=Path)
    sub.add_parser("controls")
    for p in sub.choices.values():
        p.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    if a.cmd == "extract":
        run(a.source, a.out, a.provider)
    if a.cmd == "controls":
        from .controls import build

        build(a.out)
    if a.cmd == "evaluate":
        from .benchmark import evaluate

        evaluate(a.blind, a.part, a.run, a.out)
    if a.cmd == "compare":
        from .benchmark import compare

        compare(a.text, a.layout, a.out)
    if a.cmd == "explore":
        from .explorer import build

        build(a.text, a.layout, a.blind, a.out)
