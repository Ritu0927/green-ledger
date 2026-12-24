from itertools import combinations

from .models import Pair

MAIN = {"W-2": "wages", "1099-INT": "interest"}


def compare(a, b, x, y):
    if a.engagement != b.engagement:
        raise ValueError("cross engagement")
    names = [
        "tax_year",
        "issuer_id",
        "issuer_name",
        "recipient_id",
        "recipient",
        "account",
        MAIN[a.form],
        "federal",
        "exempt",
        "ss_wages",
        "medicare_wages",
        "penalty",
    ]
    matches = tuple(k for k in names if x.get(k) != None and x.get(k) == y.get(k))
    differs = tuple(
        k for k in names if x.get(k) != None and y.get(k) != None and x[k] != y[k]
    )

    def result(d, reason, action="separate"):
        return Pair(
            a=a.id,
            b=b.id,
            decision=d,
            reason=reason,
            matches=matches,
            differences=differs,
            review=action == "hold",
            disposition=action,
        )

    if a.form != b.form or "tax_year" in differs:
        return result("independent", "different form or year")
    if a.digest == b.digest:
        return result("exact", "identical bytes", "exclude repeat")
    if "tax_year" not in matches:
        return result("possible", "year unresolved", "hold")
    if "account" in differs and a.form == "1099-INT":
        return result("independent", "different accounts")
    if "issuer_id" not in matches and "issuer_name" not in matches:
        return result("independent", "different issuers")
    if "recipient_id" in differs or "issuer_id" in differs:
        return result("possible", "identity disagreement", "hold")
    if "recipient_id" not in matches or (
        a.form == "1099-INT" and "account" not in matches
    ):
        return result("possible", "missing business key", "hold")
    if a.corrected != b.corrected:
        if "issuer_id" in matches and a.form == "1099-INT":
            return result(
                "correction", "marked copy and aligned identity", "select marked"
            )
        return result("possible", "correction needs verification", "hold")
    if differs:
        return result("conflict", "different facts for same identity", "hold")
    if MAIN[a.form] in matches and ("issuer_id" in matches or "federal" in matches):
        return result(
            "probable", "matching identity and amounts across representations", "hold"
        )
    return result("possible", "insufficient corroboration", "hold")


def resolve(s):
    assets = s.assets
    pairs = [
        compare(assets[a], assets[b], s.values(a), s.values(b))
        for a, b in combinations(assets, 2)
    ]
    state = {a: "active" for a in assets}
    parents = {}
    for p in pairs:
        if p.decision == "exact" and state[p.b] == "active":
            state[p.b] = "duplicate"
            parents[p.b] = p.a
    for link in s.links:
        if link.kind != "independent":
            src, dst = link.source, link.target
            if link.kind == "supersedes":
                state[dst] = "superseded"
                parents[dst] = src
            else:
                state[src] = link.kind
                parents[src] = dst

    def live(p):
        return (
            state[p.a] == "active"
            and state[p.b] == "active"
            and not any({l.source, l.target} == {p.a, p.b} for l in s.links)
        )

    held = {}
    for p in pairs:
        if live(p) and p.review:
            for v in (p.a, p.b):
                held[v] = (
                    "version conflict" if assets[v].corrected else "duplicate conflict"
                )
    for p in pairs:
        if live(p) and p.decision == "correction":
            new, old = (p.a, p.b) if assets[p.a].corrected else (p.b, p.a)
            if new in held or old in held:
                held[old] = held[new] = "version conflict"
            else:
                state[old] = "superseded"
                parents[old] = new
    for v, a in assets.items():
        if (
            state[v] == "active"
            and a.corrected
            and not any(k == v and state[j] == "superseded" for j, k in parents.items())
        ):
            held[v] = "version conflict"
    for v, why in held.items():
        if state[v] == "active":
            state[v] = why
    return state, parents, pairs


def documents(s, result):
    """Project duplicate assets onto the canonical version and preserve chains."""
    from collections import defaultdict

    from .models import LogicalDocument, Version

    versions = defaultdict(list)
    parent = result["parent"]
    states = result["state"]
    for key in s.assets:
        v = key
        seen = set()
        while v in parent and states[v] in ("duplicate", "alternative"):
            if v in seen:
                raise ValueError("attachment cycle")
            seen.add(v)
            v = parent[v]
        versions[v].append(key)
    groups = defaultdict(list)
    for key, assets in versions.items():
        tip = key
        seen = set()
        while tip in parent:
            if tip in seen:
                raise ValueError("version cycle")
            seen.add(tip)
            tip = parent[tip]
        groups[tip].append(
            Version(
                id=key,
                issuer=s.value(key, "issuer_id"),
                state=states[key],
                assets=tuple(assets),
                replaces=tuple(
                    v
                    for v, k in parent.items()
                    if k == key and states[v] == "superseded"
                ),
            )
        )
    return [
        LogicalDocument(
            id=min(v.id for v in chain if not v.replaces),
            engagement=s.scope.id,
            versions=tuple(chain),
            active=tip if states[tip] == "active" else None,
        )
        for tip, chain in groups.items()
    ]
