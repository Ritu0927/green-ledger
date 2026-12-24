"""Run local evaluations and demonstrations from already saved predictions."""

import argparse
import json
from pathlib import Path

from . import audit, charts, demo, evaluator, explorer
from .policy_report import compare


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "task", choices=["audit", "policies", "benchmark", "avery", "explore", "all"]
    )
    task = p.parse_args().task
    audit.OUT.mkdir(exist_ok=True, parents=True)
    if task in ("audit", "all"):
        for part in ("original", "dev"):
            print(part, audit.audit(part))
    if task in ("policies", "all"):
        report = {part: compare(part) for part in ("original", "dev")}
        raw = json.dumps(report, indent=1)
        (audit.OUT / "policy.json").write_text(raw)
        Path("docs/reconciliation/policy.json").write_text(raw)
        charts.charts()
    if task in ("benchmark", "all"):
        results = evaluator.run()
        Path("docs/reconciliation/benchmark.json").write_text(
            json.dumps(results, indent=2)
        )
    if task in ("avery", "all"):
        demo.build()
    if task in ("explore", "all"):
        explorer.build()


if __name__ == "__main__":
    main()
