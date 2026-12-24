"""Pure token-to-observation adapter. No reference data or file access."""

import re
import uuid
from collections import defaultdict

from ..native.contracts import Page, Result, Token
from ..native.engine import layout_search, observe
from ..native.specs import OPTIONAL, RULES, classify


class Reading(Token):
    page: int
    confidence: float
    engine: str
    model: str
    raw: str
    raw_index: int
    warnings: list[str]


def page_tokens(p, engine):
    width, height = p["size"]
    groups = []
    for w in sorted(p["words"], key=lambda t: t["box"][1] + t["box"][3]):
        x, y, u, v = w["box"]
        mid = (y + v) / 2
        if v <= y or u <= x:
            continue
        if not groups or abs(mid - groups[-1][0]) > 0.55 * (v - y):
            groups.append((mid, []))
        groups[-1][1].append(w)
    words = []
    block = 0
    for line, (_, row) in enumerate(groups):
        right = None
        for w in sorted(row, key=lambda w: w["box"][0]):
            x, y, u, v = w["box"]
            size = max(5, (v - y) * (1.24 if engine == "tess" else 0.65))
            if right is None or x - right > size * 1.7:
                block += 1
            right = u
            # A Paddle recognition span is one region. Do not invent subword coordinates.
            for text in w["text"].split():
                words.append(
                    Reading(
                        text=text,
                        raw=w["text"],
                        raw_index=w["order"],
                        box=w["box"],
                        line=line,
                        block=block,
                        size=size,
                        order=len(words),
                        page=p["number"],
                        confidence=w["score"],
                        warnings=w["warnings"],
                        model=p["model"],
                        engine=engine,
                    )
                )
    text = " ".join(w.text for w in words)
    return Page(
        number=p["number"],
        width=width,
        height=height,
        rotation=p["rotation"],
        native=False,
        images=True,
        word_count=len(words),
        density=len(words) * 5184 / (width * height),
        quality=sum(c.isprintable() and c != "�" for c in text) / max(1, len(text)),
        positioned=bool(words),
        mixed=False,
        text=text,
        words=words,
    )


def flag(o, reason, abstain=False):
    if reason not in o.validation_flags:
        o.validation_flags.append(reason)
    o.review_reason = ", ".join(o.validation_flags)
    o.review_required = True
    if abstain:
        o.normalized_value = None
        o.extraction_status = "AMBIGUOUS"
    elif o.extraction_status == "EXTRACTED":
        o.extraction_status = "NEEDS_REVIEW"


def key(o):
    return (o.canonical_field_name, o.occurrence)


def audit(r):
    """Review visible omissions separately from business rules."""
    fields = {key(o): o for o in r.observations}
    linked = set()
    for o in r.observations:
        page = (
            next(p for p in r.pages if p.number == o.page_number)
            if o.page_number
            else None
        )
        for box in [o.label_box, o.bounding_box]:
            if not box or not page:
                continue
            for w in page.words:
                if (
                    box[0] <= w.box[0]
                    and box[1] <= w.box[1]
                    and box[2] >= w.box[2]
                    and box[3] >= w.box[3]
                ):
                    linked.add((page.number, w.order))
                    if box == o.bounding_box and getattr(w, "warnings", []):
                        flag(o, "weak word")
        if o.extraction_status == "EMPTY":
            flag(o, "optional region not confirmed")
        if o.data_type == "cents" and o.raw_value and o.normalized_value is not None:
            if not re.search(r"\.\d{2}\)?$", o.raw_value):
                flag(o, "decimal not confirmed", True)
            if (
                o.canonical_field_name == "code_amount"
                and ("code", o.occurrence) not in fields
            ):
                flag(o, "missing paired code")
        if (
            o.canonical_field_name == "code"
            and ("code_amount", o.occurrence) not in fields
        ):
            flag(o, "missing paired amount")
        if (
            o.canonical_field_name in ("issuer_id", "recipient_id", "account")
            and o.raw_value
            and " " in o.raw_value
        ):
            flag(o, "fragmented identifier")
    warnings = []
    for p in r.pages:
        for w in p.words:
            if (p.number, w.order) not in linked and re.search(
                r"\d[,.]\d|\d{4}", w.text
            ):
                warnings.append(f"unassigned numeric token p{p.number}:{w.order}")
                nearby = [
                    o
                    for o in r.observations
                    if o.page_number == p.number
                    and o.label_box
                    and abs(o.label_box[1] - w.box[1]) < w.size * 5
                ]
                for o in nearby:
                    if o.normalized_value is None:
                        flag(o, "nearby unmatched number")
    if r.predicted_document_type == "1099-INT":
        for field in OPTIONAL["1099-INT"]:
            if (field, 0) not in fields:
                warnings.append("absent label " + field)
    r.review_required = (
        bool(warnings or r.conflicting)
        or any(o.review_required for o in r.observations)
        or not r.observations
    )
    return warnings


def associate(row, engine, revision=1):
    r = Result(
        extraction_run_id=uuid.uuid4().hex,
        document_content_hash=row["digest"],
        provider_name=engine,
        provider_version=f"ocr-{revision}",
        processing_status="READY_NATIVE",
    )
    from .refine import index_boxes, level, restore, safeguards

    if revision not in (1, 2, 3):
        raise ValueError("unknown revision")
    r.pages = [
        page_tokens(level(p) if revision >= 2 else p, engine) for p in row["pages"]
    ]
    if row.get("failure"):
        r.processing_status = "PROCESSING_ERROR"
        r.reason = row["failure"]
        return r, [r.reason]
    classify(r)
    form = r.predicted_document_type
    if form not in RULES:
        r.processing_status = (
            "UNSUPPORTED_DOCUMENT" if form == "Unsupported" else "INSUFFICIENT_EVIDENCE"
        )
        return r, [r.reason or "no readable anchors"]
    found = defaultdict(list)
    for p in r.pages:
        if len(p.words) > 3000:
            raise ValueError("association budget")
        for a, cs in layout_search(p, form, True):
            found[a.name].append((a, cs))
    for field, kind, _ in RULES[form]:
        entries = found[field]
        if not entries and field not in OPTIONAL[form]:
            entries = [(None, [])]
        for i, (a, cs) in enumerate(entries):
            r.observations.append(observe(r, field, kind, i, a, cs))
    if revision >= 2:
        restore(r, row["pages"])
    if revision == 3:
        index_boxes(r, flag)
    warnings = audit(r)
    if revision >= 2:
        safeguards(r, flag)
        r.review_required |= any(o.review_required for o in r.observations)
    return r, warnings
