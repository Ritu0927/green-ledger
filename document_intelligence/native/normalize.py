import re, unicodedata
from decimal import Decimal


def clean(s):
    return " ".join(
        unicodedata.normalize("NFKC", s).replace("’", "'").replace("−", "-").split()
    )


def normalize(raw, kind):
    s = clean(raw)
    if not s:
        return None
    if kind == "cents":
        neg = s.startswith("(") and s.endswith(")")
        if neg:
            s = s[1:-1].strip()
        match = re.fullmatch(
            r"([+-]?)\s*(?:USD\s*|\$\s*)?([+-]?)(\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(\.\d{1,2})?",
            s,
            re.I,
        )
        if not match or sum(map(bool, [neg, match[1], match[2]])) > 1:
            raise ValueError("money")
        return (-1 if neg or "-" in (match[1], match[2]) else 1) * int(
            Decimal(match[3].replace(",", "") + (match[4] or "")) * 100
        )
    if kind == "year" and re.fullmatch("(?:19|20)[0-9]{2}", s):
        return int(s)
    if (
        kind == "id"
        and re.fullmatch(r"[A-Za-z0-9*•X#][A-Za-z0-9*•# -]{3,40}", s)
        and (re.search(r"[0-9*•#-]", s) or "XX" in s)
    ):
        return s
    if (
        kind == "name"
        and len(s) <= 90
        and re.search("[A-Za-z]", s)
        and not re.search(r"[$%/]", s)
    ):
        return s
    if kind == "state" and re.fullmatch("[A-Z]{2}", s):
        return s
    if kind == "code" and re.fullmatch("[A-Z]{1,2}", s):
        return s
    raise ValueError(kind)
