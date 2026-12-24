"""Discrete measured operating points. No interpolation between review levels."""

import json
from pathlib import Path

from .audit import OUT


def charts():
    scores = json.loads((OUT / "policy.json").read_text())["dev"]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 290" font-family="system-ui" fill="#134038"><rect width="960" height="290" fill="#f0f7f4"/>'
    ]

    def label(x, y, s, size=13):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{s}</text>')

    for i, (title, x, y) in enumerate(
        [
            ("Review · precision by recall", "recall", "precision"),
            ("Residual risk by coverage", "coverage", "risk"),
        ]
    ):
        left = i * 480 + 48
        xmin, xmax, ymax = (0.975, 1.002, 0.60) if i == 0 else (0.68, 0.95, 0.0012)
        label(left, 32, title, 19)
        svg.append(f'<path d="M{left} 54v173h385" fill="none" stroke="#75998f"/>')
        label(left - 38, 58, "60%" if i == 0 else "0.12%", 11)
        label(left - 25, 228, "0%")
        label(left, 249, "97.5%" if i == 0 else "68%")
        label(left + 347, 249, "100%" if i == 0 else "95%")
        for key in ("A2", "B2", "C2", "C3"):
            a = scores[key]
            xx = left + (a[x] - xmin) * 385 / (xmax - xmin)
            yy = 227 - 173 * a[y] / ymax
            svg.append(f'<circle cx="{xx}" cy="{yy}" r="5" fill="#08775e"/>')
            label(xx - 29, yy - 9, key)
    label(
        48,
        276,
        "300 stress scans   /   A2 conservative    B2 rules    C2 evidence-aware    C3 blocking only",
    )
    Path("docs/reconciliation/operating-points.svg").write_text("".join(svg) + "</svg>")


if __name__ == "__main__":
    charts()
