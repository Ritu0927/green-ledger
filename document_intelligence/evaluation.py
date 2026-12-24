"""Scoring side only. Inputs are aligned by opaque asset and occurrence keys."""

import shutil
from collections import Counter
from secrets import token_hex

from .generate import dump


def export(root, part, destination):
    """Give a predictor only the inbox, in a separate sandbox."""
    import json

    if part not in ("train", "dev", "heldout", "unseen", "sample", "demo"):
        raise ValueError("Unknown split")
    ids = json.loads((root / "splits" / f"{part}.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    inbox = destination / "inbox"
    inbox.mkdir()
    key = {token_hex(12): x for x in ids}
    for token, x in sorted(key.items()):
        shutil.copyfile(root / "documents" / f"{x}.pdf", inbox / f"{token}.pdf")
    dump(destination / "private_key.json", key)


def detection(expected, predicted):
    """Multiset matching for duplicate pairs, issue tuples and populated fields."""
    truth, guess = Counter(expected), Counter(predicted)
    matches = (truth & guess).total()
    n, m = truth.total(), guess.total()
    return dict(
        precision=matches / m if m else None,
        recall=matches / n if n else None,
        f1=2 * matches / (n + m) if n + m else None,
    )


def exact(expected, predicted):
    """Recall of exact values on expected keys. Missing predictions are incorrect."""
    return (
        sum(
            k in predicted and type(predicted[k]) == type(v) and predicted[k] == v
            for k, v in expected.items()
        )
        / len(expected)
        if expected
        else None
    )


def classification(expected, predicted):
    labels = sorted(set(expected.values()))
    scores = [
        detection(
            [k for k, v in expected.items() if v == label],
            [k for k, v in predicted.items() if v == label],
        )["f1"]
        for label in labels
    ]
    return dict(
        accuracy=exact(expected, predicted),
        macro_f1=sum(scores) / len(scores) if labels else None,
    )


def iou(a, b):
    def area(box):
        x, y, u, v = box
        if u <= x or v <= y:
            raise ValueError("Invalid rectangle")
        return (u - x) * (v - y)

    overlap = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0, min(a[3], b[3]) - max(a[1], b[1])
    )
    return overlap / (area(a) + area(b) - overlap)


def extraction(expected, predicted, currency, boxes, guesses):
    """Keys are (asset, canonical field, occurrence). Nulls mean unfilled slots."""
    pairs = lambda rows: [(k, type(v), v) for k, v in rows.items() if v is not None]
    return dict(
        fields=detection(pairs(expected), pairs(predicted)),
        exact=exact(expected, predicted),
        numeric=exact(
            {k: expected[k] for k in currency if expected[k] is not None}, predicted
        ),
        mean_iou=sum(
            iou(v, guesses[k]) if k in guesses else 0 for k, v in boxes.items()
        )
        / len(boxes)
        if boxes
        else None,
    )


def workflow(*, duplicate_pairs, exceptions, totals, accepted, links):
    """Pass (expected, predicted) for each benchmark task."""
    return dict(
        duplicates=detection(*duplicate_pairs),
        exceptions=detection(*exceptions),
        reconciliation=exact(*totals),
        correction_preservation=exact(*accepted),
        evidence_coverage=detection(*links)["recall"],
    )
