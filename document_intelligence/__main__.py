import argparse
from pathlib import Path

import sys


def main():
    if sys.argv[1:2] and sys.argv[1] in {
        "extract",
        "evaluate",
        "compare",
        "explore",
        "controls",
    }:
        from .native_cli import main as pipeline

        return pipeline()
    from . import models as m
    from .generate import ROOT, dump, generate
    from .report import report
    from .validate import read, validate

    p = argparse.ArgumentParser(description="Synthetic evidence benchmark")
    p.add_argument(
        "command",
        choices=[
            "generate",
            "sample",
            "avery",
            "validate",
            "stats",
            "splits",
            "schemas",
            "export",
        ],
    )
    p.add_argument("--part", default="dev")
    p.add_argument("--destination", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--seed", type=int, default=2025)
    for k, n in [("clients", 175), ("wages", 250), ("interest", 250), ("scans", 45)]:
        p.add_argument("--" + k, type=int, default=n)
    args = p.parse_args()
    cmd = args.command
    root = args.out or ROOT / "data/synthetic" / (
        cmd if cmd in ("avery", "sample") else "v1"
    )
    if cmd == "export":
        from .evaluation import export

        if not args.destination:
            p.error("Provide --destination")
        return export(root, args.part, args.destination)
    if cmd == "schemas":
        for model in [m.Config, m.Asset, m.Engagement, m.Prediction]:
            dump(
                Path(__file__).parent / "schemas" / (model.__name__ + ".json"),
                model.model_json_schema(),
            )
        return
    if cmd == "validate":
        return validate(root)
    if cmd == "stats":
        report(root)
        return
    if cmd == "splits":
        from .generate import splits

        cfg, es, assets = read(root)
        if [e.split for e in es] != splits(cfg):
            p.error("Regenerate the corpus for a changed split policy")
        for part in sorted(set(e.split for e in es)):
            dump(
                root / f"splits/{part}.json",
                sorted(x for e in es if e.split == part for x in e.asset_ids),
            )
        held = {e.engagement_id for e in es if e.split == "heldout"}
        dump(
            root / "splits/unseen.json",
            sorted(
                a.asset_id
                for a in assets
                if a.engagement_id in held and a.template_id.endswith("-2")
            ),
        )
        return
    if root.exists():
        p.error("Use a new output folder to preserve existing data")
    if cmd == "avery":
        cfg = m.Config(
            mode="avery", seed=args.seed, clients=1, wages=2, interest=2, scans=0
        )
    elif cmd == "sample":
        cfg = m.Config(
            mode="sample", seed=args.seed, clients=3, wages=3, interest=3, scans=0
        )
    else:
        cfg = m.Config(
            **{
                k: getattr(args, k)
                for k in ("seed", "clients", "wages", "interest", "scans")
            }
        )
    generate(cfg, root)
    validate(root)
    report(root)
    print(root)


if __name__ == "__main__":
    main()
