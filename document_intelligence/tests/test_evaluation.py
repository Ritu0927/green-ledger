import pytest

from document_intelligence.evaluation import (
    classification,
    detection,
    exact,
    extraction,
    iou,
    workflow,
)


def test_classes():
    # W: 2 TP, 1 FP. I: 0 TP, 1 FN.
    assert classification({1: "W", 2: "I", 3: "W"}, {1: "W", 2: "W", 3: "W"}) == dict(
        accuracy=2 / 3, macro_f1=0.4
    )


def test_fields():
    result = extraction(
        {"a": 0, "b": 123, "c": None},
        {"a": 0, "b": 124, "d": 11},
        ["a", "b"],
        {"a": (0, 0, 2, 2), "b": (0, 0, 3, 3)},
        {"a": (1, 0, 3, 2)},
    )
    assert result["fields"] == dict(precision=1 / 3, recall=0.5, f1=0.4)
    assert (
        result["exact"] == 1 / 3
        and result["numeric"] == 0.5
        and result["mean_iou"] == 1 / 6
    )
    assert exact({"a": 0}, {"a": False}) == 0


def test_business_metrics():
    r = workflow(
        duplicate_pairs=([1, 2], [2, 2]),
        exceptions=([1, 2, 3], [1, 2]),
        totals=({1: 111, 2: 222}, {1: 111}),
        accepted=({1: 22}, {1: 22}),
        links=([1, 2], [1]),
    )
    assert r["duplicates"]["precision"] == r["duplicates"]["recall"] == 0.5
    assert r["exceptions"]["precision"] == 1 and r["exceptions"]["recall"] == 2 / 3
    assert r["reconciliation"] == r["evidence_coverage"] == 0.5
    assert r["correction_preservation"] == 1


def test_abstention():
    assert detection([], []) == dict(precision=None, recall=None, f1=None)
    assert exact({}, {}) is None
    assert iou((0, 0, 1, 1), (1, 1, 2, 2)) == 0
    with pytest.raises(ValueError):
        iou((0, 0, 0, 0), (0, 0, 1, 1))
