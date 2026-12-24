"""Two independent candidate searches over a common evidence vocabulary."""

import hashlib, itertools, uuid
from dataclasses import dataclass
from .contracts import Result, Observation, Candidate, ProviderConfig
from .ingest import inspect, union
from .specs import RULES, OPTIONAL, classify
from .normalize import normalize, clean


def string(words):
    return " ".join(w.text for w in words)


@dataclass
class Anchor:
    name: str
    kind: str
    number: str | None
    words: list
    page: object


def anchor(words, page, form):
    line = clean(string(words))
    for key, kind, rule in RULES[form]:
        match = rule.match(line)
        if match:
            n = len(match.group().split())
            return Anchor(key, kind, match[1] or None, words[:n], page), words[n:]
    return None, words


def candidates(group, kind, score, relation):
    if not group:
        return []

    def parse(ws):
        raw = string(ws)
        try:
            val = normalize(raw, kind)
        except ValueError:
            val = None
        return Candidate(
            raw=raw,
            value=val,
            box=union(ws),
            score=round(score if val is not None else score - 2, 3),
            relation=relation,
        )

    c = parse(group)
    if c.value is None and kind == "cents" and 1 < len(group) <= 5:
        parts = [parse([w]) for w in group]
        if all(p.value is not None for p in parts):
            return parts
    return [c]


def text_search(page, form):
    # PDF stream order only. Coordinates are attached after candidate selection.
    lines = [list(ws) for _, ws in itertools.groupby(page.words, key=lambda w: w.line)]
    parsed = [anchor(ws, page, form) for ws in lines]
    for i, (a, tail) in enumerate(parsed):
        if not a:
            continue
        relation = "inline"
        if not tail and i + 1 < len(parsed) and not parsed[i + 1][0]:
            tail = parsed[i + 1][1]
            relation = "next line"
        yield a, candidates(tail, a.kind, 4 if relation == "inline" else 3, relation)


def spatial(a, words, anchors, aligned=False):
    x, y, u, v = union(a.words)
    l, t, r, b = union(words)
    unit = max(w.size for w in a.words)
    dy = (t + b - y - v) / 2
    if (
        l >= u - 1
        and abs(dy) <= unit * 0.7
        and (l - u < a.page.width * 0.68 or aligned)
    ):
        if any(u <= p[0] < l and abs(p[1] - y) < unit for p in anchors):
            return
        return (4 - (l - u) / a.page.width - abs(dy) / unit, "right")
    if (
        t >= v - 1
        and 0 < dy <= min(6 * unit, 0.13 * a.page.height)
        and abs(l - x) < unit * 2.5
    ):
        if any(
            y + unit * 0.5 < p[1] < t and abs(p[0] - x) < unit * 2.5 for p in anchors
        ):
            return
        return (4 - dy / (6 * unit) - abs(l - x) / (3 * unit), "below")


def layout_search(page, form, columns=False):
    labels = []
    values = []
    for _, group in itertools.groupby(page.words, key=lambda w: w.block):
        a, rest = anchor(list(group), page, form)
        if a:
            labels.append(a)
        if rest:
            values.append(rest)
    boxes = [union(a.words) for a in labels]
    # Long horizontal gaps require support from a column of independent rows.
    rights = [union(ws)[2] for ws in values]
    aligned = {
        i
        for i, ws in enumerate(values)
        if columns
        and len(
            {
                other[0].line
                for j, other in enumerate(values)
                if abs(rights[j] - rights[i]) < ws[0].size * 0.5
            }
        )
        >= 4
    }
    options = []
    for a in labels:
        matches = []
        for i, ws in enumerate(values):
            link = spatial(a, ws, boxes, i in aligned)
            if link:
                matches.extend(candidates(ws, a.kind, *link))
        options.append((a, sorted(matches, key=lambda c: -c.score)))
    # A competing label cannot silently claim the same evidence.
    used = {}
    for a, cs in options:
        if cs and cs[0].value is not None:
            used.setdefault(cs[0].box, []).append(cs[0])
    for a, cs in options:
        if cs and len(used.get(cs[0].box, [])) > 1:
            cs[0].relation = "contested"
        yield a, cs


def observe(result, key, kind, occ, a, cs):
    optional = key in OPTIONAL[result.predicted_document_type]
    c = cs[0] if cs else None
    flags = []
    if not a:
        status = "MISSING"
    elif not c:
        status = "EMPTY" if optional else "MISSING"
    elif "�" in c.raw:
        status = "UNREADABLE"
    elif c.value is None:
        status = "INVALID"
    elif c.relation == "contested" or (
        len(cs) > 1 and cs[1].value is not None and c.score - cs[1].score <= 0.35
    ):
        status = "AMBIGUOUS"
    elif c.score < 2.8 or (
        occ and key not in ("code", "code_amount", "state", "state_tax", "state_wages")
    ):
        status = "NEEDS_REVIEW"
    else:
        status = "EXTRACTED"
    if status not in ("EXTRACTED", "EMPTY"):
        flags.append(status.lower())
    if a and a.page.quality < 1:
        flags.append("imperfect text")
    if c and c.relation == "contested":
        flags.append("shared region")
    if c and len(cs) > 1 and cs[1].value is not None:
        flags.append("competing values")
    selected = status in ("EXTRACTED", "NEEDS_REVIEW")
    return Observation(
        observation_id=uuid.uuid4().hex,
        extraction_run_id=result.extraction_run_id,
        document_content_hash=result.document_content_hash,
        provider_name=result.provider_name,
        provider_version=result.provider_version,
        predicted_document_type=result.predicted_document_type,
        canonical_field_name=key,
        occurrence=occ,
        detected_label=string(a.words) if a else None,
        detected_box_number=a.number if a else None,
        label_box=union(a.words) if a else None,
        raw_value=c.raw if c else None,
        normalized_value=c.value if selected else None,
        data_type="text" if kind in ("id", "code", "state", "name") else kind,
        page_number=a.page.number if a else None,
        bounding_box=c.box if c and status != "AMBIGUOUS" else None,
        source_text=c.raw if c else "",
        extraction_method=c.relation if c else "no candidate",
        candidate_score=c.score if c else 0,
        alternative_candidates=cs[1:] if selected else cs,
        extraction_status=status,
        validation_flags=flags,
        review_required=bool(flags),
        review_reason=", ".join(flags) or None,
    )


def extract_document(
    pdf_bytes: bytes, provider_config: ProviderConfig | None = None
) -> Result:
    cfg = provider_config or ProviderConfig()
    result = Result(
        extraction_run_id=uuid.uuid4().hex,
        document_content_hash=hashlib.sha256(pdf_bytes).hexdigest(),
        provider_name=cfg.provider,
        provider_version="1.1.0" if cfg.provider == "layout-column" else "1.0.0",
        processing_status="PROCESSING_ERROR",
    )
    try:
        result.pages, result.processing_status, result.reason = inspect(pdf_bytes, cfg)
        if result.processing_status not in ("READY_NATIVE", "MIXED_CONTENT"):
            return result
        classify(result)
        form = result.predicted_document_type
        if form not in RULES:
            if result.processing_status != "MIXED_CONTENT":
                result.processing_status = (
                    "UNSUPPORTED_DOCUMENT"
                    if form == "Unsupported"
                    else "INSUFFICIENT_EVIDENCE"
                )
            return result
        if any(p.rotation for p in result.pages):
            result.processing_status = "INSUFFICIENT_EVIDENCE"
            result.reason = "rotated reading axis requires review"
            return result
        search = (
            text_search
            if cfg.provider == "text"
            else lambda page, form: layout_search(
                page, form, cfg.provider == "layout-column"
            )
        )
        matched = {}
        for page in result.pages:
            if len(page.words) > 3000:
                raise ValueError("word budget")
            for a, cs in search(page, form):
                matched.setdefault(a.name, []).append((a, cs))
        for key, kind, _ in RULES[form]:
            entries = matched.get(key, [])
            if not entries and key not in OPTIONAL[form]:
                entries = [(None, [])]
            for occ, (a, cs) in enumerate(entries):
                result.observations.append(observe(result, key, kind, occ, a, cs))
        result.review_required = (
            result.processing_status != "READY_NATIVE"
            or bool(result.conflicting)
            or any(o.review_required for o in result.observations)
        )
    except Exception as exc:
        result.processing_status = "PROCESSING_ERROR"
        result.reason = type(exc).__name__
        result.observations = []
        result.review_required = True
    return result
