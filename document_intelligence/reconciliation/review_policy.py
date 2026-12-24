"""Inference only. Levels 1 informational, 2 recommended, 3 blocking."""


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


def classify(r, policy):
    def key(o):
        return o["canonical_field_name"], o["occurrence"]

    slots = {}
    readings = [{key(o): o for o in p["observations"]} for p in r["evidence_runs"]]
    for o in r["observations"]:
        k = key(o)
        flags = set(o["validation_flags"])
        v = o["normalized_value"]
        if not o["review_required"]:
            continue
        level = 2
        if policy != "A":
            if o["extraction_status"] == "EMPTY" and flags <= {
                "optional region not confirmed"
            }:
                level = 1
            elif v is None or not o["bounding_box"] or "conflicting values" in flags:
                level = 3
            elif policy == "B":
                if flags <= {"letter beside digit"}:
                    level = 1
                elif o["data_type"] == "cents":
                    level = 3
            else:
                supporting = [
                    d[k]
                    for d in readings
                    if k in d
                    and d[k]["normalized_value"] == v
                    and d[k]["bounding_box"]
                    and d[k]["page_number"] == o["page_number"]
                ]
                aligned = len(supporting) > 1 and all(
                    iou(o["bounding_box"], w["bounding_box"]) >= 0.35
                    for w in supporting
                )
                if aligned and not flags.intersection(
                    {
                        "competing values",
                        "missing paired amount",
                        "missing paired code",
                        "shared region",
                    }
                ):
                    level = 1
                elif o["data_type"] == "cents":
                    level = 3
        slots[k] = level
    for w in r["warnings"]:
        if w.startswith("absent label "):
            name = w.removeprefix("absent label ")
            if not any(key(o) == (name, 0) for o in r["observations"]):
                slots[name, 0] = 2 if policy == "A" else 3
    return slots
