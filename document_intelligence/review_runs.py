"""Audit paired offline runs and prepare a compact, label-free aggregate report."""

from pathlib import Path
import json
from .benchmark import saved
from .generate import dump


def semantic(directory):
    _, rows = saved(directory)
    results = {}
    for token, row in rows.items():
        item = row["result"]
        item.pop("extraction_run_id")
        for o in item["observations"]:
            o.pop("extraction_run_id")
            o.pop("observation_id")
        results[token] = item
    return results


def audit(root, out):
    dev = root / "dev"
    controls = root / "controls"
    types = json.loads((controls / "controls.json").read_text())
    report = {}
    for name in ("text", "layout", "layout-column"):
        first = semantic(dev / name)
        if first != semantic(dev / ("check-" + name)):
            raise ValueError("Changed results")
        metrics = json.loads((dev / (name + "-score") / "metrics.json").read_text())
        if metrics["run"]["prediction_hash"] != saved(dev / name)[0]["prediction_hash"]:
            raise ValueError("Wrong run")
        results = semantic(controls / name)
        if results.keys() != types.keys():
            raise ValueError("Incomplete controls")
        report[name] = dict(
            metrics=metrics,
            equivalent=len(first),
            controls={
                types[t]: [r["processing_status"], r["predicted_document_type"]]
                for t, r in results.items()
            },
        )
    for comparison in ["comparison", "revised"]:
        pair = json.loads((dev / (comparison + ".json")).read_text())
        report[comparison] = {k: v for k, v in pair.items() if k != "providers"}
    dump(out, report)


if __name__ == "__main__":
    import sys

    audit(Path(sys.argv[1]), Path(sys.argv[2]))
