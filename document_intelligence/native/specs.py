"""Semantic labels independent of page design."""

import re
from .normalize import clean

# name, value kind, box prefix, caption
COMMON = [("tax_year", "year", "", r"(?:calendar|tax) year")]
SPECS = {
    "W-2": COMMON
    + [
        ("issuer_name", "name", "c", r"employer(?:'s)? name"),
        (
            "issuer_id",
            "id",
            "b",
            r"employer identification number(?: \(ein\))?|employer ein",
        ),
        ("recipient", "name", "e", r"employee(?:'s)? name"),
        ("recipient_id", "id", "a", r"employee(?:'s)? (?:social security number|ssn)"),
        ("wages", "cents", "1", r"wages,? tips,? other compensation"),
        ("federal", "cents", "2", "federal income tax withheld"),
        ("ss_wages", "cents", "3", "social security wages"),
        ("ss_tax", "cents", "4", "social security tax withheld"),
        ("medicare_wages", "cents", "5", "medicare wages and tips"),
        ("medicare_tax", "cents", "6", "medicare tax withheld"),
        ("code", "code", "12[a-d]", "code"),
        ("code_amount", "cents", "12[a-d]", "amount"),
        ("state", "state", "15", "state"),
        ("state_wages", "cents", "16", r"state wages(?:,? tips,? etc\.?)?"),
        ("state_tax", "cents", "17", "state income tax"),
    ],
    "1099-INT": COMMON
    + [
        ("issuer_name", "name", "", r"payer(?:'s)? name"),
        ("issuer_id", "id", "", r"payer(?:'s)? tin"),
        ("recipient", "name", "", r"recipient(?:'s)? name"),
        ("recipient_id", "id", "", r"recipient(?:'s)? tin"),
        ("account", "id", "", r"account number"),
        ("interest", "cents", "1", "interest income"),
        ("penalty", "cents", "2", "early withdrawal penalty"),
        ("federal", "cents", "4", "federal income tax withheld"),
        ("exempt", "cents", "8", r"tax[- ]exempt interest"),
    ],
}
OPTIONAL = {
    "W-2": {"code", "code_amount", "state", "state_wages", "state_tax"},
    "1099-INT": {"penalty", "federal", "exempt"},
}
RULES = {
    k: [
        (
            name,
            t,
            re.compile(
                (
                    rf"(?:(?:box )?({box})[.:]? )"
                    + ("" if name in ("code", "code_amount", "state") else "?")
                    if box
                    else "()"
                )
                + rf"(?:{label})(?=[: ]|$)",
                re.I,
            ),
        )
        for name, t, box, label in specs
    ]
    for k, specs in SPECS.items()
}
INDICATORS = {
    "W-2": [
        r"\bw[- ]?2\b",
        r"employer(?: identification|.s name)",
        r"employee.s (?:name|social)",
        r"social security wages",
        r"medicare wages",
        r"wages,? tips",
    ],
    "1099-INT": [
        r"\b1099[- ]?int\b",
        r"payer.s (?:tin|name)",
        r"recipient.s (?:tin|name)",
        r"interest income",
        r"early withdrawal penalty",
        r"tax.exempt interest",
    ],
}


def classify(result):
    s = clean(" ".join(p.text for p in result.pages))
    hits = {
        key: [m.group() for pattern in patterns if (m := re.search(pattern, s, re.I))]
        for key, patterns in INDICATORS.items()
    }
    first, second = sorted(hits, key=lambda k: len(hits[k]), reverse=True)
    result.matched = hits[first]
    result.conflicting = hits[second]
    result.score = len(result.matched) - len(result.conflicting)
    if len(hits[second]) >= 3 or (hits[second] and result.score < 2):
        result.predicted_document_type = "Ambiguous"
        result.reason = "conflicting indicators"
    elif len(hits[first]) >= 3:
        result.predicted_document_type = first
    elif len(s.split()) >= 5 and len(hits[first]) <= 1:
        result.predicted_document_type = "Unsupported"
        result.reason = "no supported combination"
    else:
        result.reason = "too few indicators"
