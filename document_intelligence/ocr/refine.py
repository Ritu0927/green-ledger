"""Version two associates on a level reading axis, then restores source geometry."""

import math
import re


def level(p):
    slope = math.tan(math.radians(p["quality"]["skew"]))
    if abs(slope) < 0.004:
        return p
    words = []
    for w in p["words"]:
        l, t, r, b = w["box"]
        offset = slope * (l + r - p["size"][0]) / 2
        words.append(dict(w, box=[l, t - offset, r, b - offset]))
    return dict(p, words=words)


def restore(result, pages):
    # Project unions back via the exact original token extents, avoiding double AABB expansion.
    for page, source in zip(result.pages, pages):
        raw = {w["order"]: w["box"] for w in source["words"]}

        def original(box):
            if not box:
                return None
            parts = [
                raw[w.raw_index]
                for w in page.words
                if box[0] <= w.box[0]
                and box[1] <= w.box[1]
                and box[2] >= w.box[2]
                and box[3] >= w.box[3]
            ]
            if not parts:
                return box
            return tuple((min if i < 2 else max)(z[i] for z in parts) for i in range(4))

        for o in result.observations:
            if o.page_number != page.number:
                continue
            o.bounding_box = original(o.bounding_box)
            o.label_box = original(o.label_box)
            for c in o.alternative_candidates:
                c.box = original(c.box)
        for w in page.words:
            w.box = tuple(raw[w.raw_index])


def safeguards(result, flag):
    for o in result.observations:
        if o.normalized_value is None:
            if o.extraction_status != "EMPTY":
                flag(o, "no reliable reading")
            continue
        if o.canonical_field_name in (
            "issuer_id",
            "recipient_id",
            "account",
            "recipient",
        ):
            if re.search(r"(?i)(?:[0-9][OISB]|[OISB][0-9])", o.raw_value):
                flag(o, "letter beside digit")
        if o.data_type == "cents" and (
            o.alternative_candidates or "weak word" in o.validation_flags
        ):
            flag(o, "uncertain amount")


def index_boxes(result, flag):
    """Do not promote a later Box 12 row into an earlier missing slot."""
    for name in ("code", "code_amount"):
        entries = [o for o in result.observations if o.canonical_field_name == name]
        suffixes = [(o.detected_box_number or "").lower() for o in entries]
        if not all(re.fullmatch("12[a-d]", s) for s in suffixes) or len(
            set(suffixes)
        ) != len(entries):
            for o in entries:
                flag(o, "uncertain box sequence", True)
            continue
        for o, s in zip(entries, suffixes):
            idx = ord(s[-1]) - ord("a")
            if idx != o.occurrence:
                flag(o, "nonconsecutive box sequence")
                o.occurrence = idx
