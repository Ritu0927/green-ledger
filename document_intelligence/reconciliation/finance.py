"""Exact source subtotals. No tax liability or eligibility logic."""

from .models import Contribution, Issue, Total
from .versions import MAIN, resolve

LINES = {
    "1a": ("W-2", "wages"),
    "25a": ("W-2", "federal"),
    "2b": ("1099-INT", "interest"),
    "2a": ("1099-INT", "exempt"),
    "INT-withheld": ("1099-INT", "federal"),
}
RULES = {
    "X01": ("H", "client", "preparation", "Obtain expected statement"),
    "X06": ("C", "administrator", "access", "Confirm owner and allocation"),
    "X07": ("C", "preparer", "posting", "Check masked identifier"),
    "X08": ("M", "system", "duplicate import", "Keep excluded copy linked"),
    "X09": ("H", "preparer", "posting", "Compare copies or document independence"),
    "X10": ("H", "preparer", "posting", "Obtain correct year"),
    "X11": ("H", "reviewer", "signoff", "Confirm replacement and reverify changes"),
    "X18": ("H", "preparer", "field", "Read original region or request copy"),
    "X20": ("H", "reviewer", "replacement", "Retain or revise prior decision"),
    "X22": ("H", "preparer", "signoff", "Trace entries and check independent return"),
}


def rounded(cents, whole):
    if cents is None or not whole:
        return cents
    return (1 if cents >= 0 else -1) * ((abs(cents) + 50) // 100) * 100


def reconcile(s, *, expected_accounts=()):
    state, parent, pairs = resolve(s)
    issues = {}
    lines = {}
    changes = {}

    def issue(code, key, detail, *refs):
        severity, role, block, resolution = RULES[code]
        uid = f"{s.scope.id}:{code}:{key}"
        issues[uid] = Issue(
            rule=code,
            key=uid,
            detail=detail,
            evidence=refs,
            severity=severity,
            role=role,
            block=block,
            resolution=resolution,
        )

    disputed = (
        not s.scope.owner_id
        and len(
            {s.value(v, "recipient_id") for v in s.assets if s.value(v, "recipient_id")}
        )
        > 1
    )
    for v, a in s.assets.items():
        f = s.values(v)
        if state[v] in ("duplicate", "alternative"):
            issue("X08", v, state[v], v, parent[v])
            continue
        if state[v] == "superseded":
            current = parent[v]
            changes[v] = {
                k: (f.get(k), s.value(current, k))
                for k in f.keys() | s.values(current).keys()
                if f.get(k) != s.value(current, k)
            }
            continue
        if a.corrected and (v, MAIN[a.form]) not in s.accepted:
            issue("X11", v, state[v], v, *[x for x, y in parent.items() if y == v])
        if "conflict" in state[v]:
            refs = sorted(
                {v}
                | {
                    p.a if p.b == v else p.b
                    for p in pairs
                    if p.review
                    and v in (p.a, p.b)
                    and "conflict" in state[p.a]
                    and "conflict" in state[p.b]
                }
            )
            issue("X09", "/".join(refs), state[v], *refs)
        if f.get("tax_year") != s.scope.year:
            state[v] = "wrong year" if f.get("tax_year") else "incomplete"
            issue("X10" if f.get("tax_year") else "X18", v, state[v], v)
        elif not f.get("recipient_id") or "+" in str(f.get("recipient", "")):
            state[v] = "ownership"
            issue("X06", v, "Unconfirmed owner", v)
        elif disputed or s.scope.owner_id and s.scope.owner_id != f["recipient_id"]:
            state[v] = "ownership"
            issue("X07", v, "Identifier mismatch", v)
    for (v, k), obs in s.conflicts.items():
        issue("X20", v + "/" + k, "Accepted value preserved", obs, s.accepted[v, k].id)
    for key, event in s.actions.items():
        if event.payload.action in ("request", "reject", "escalate", "reopen"):
            issue("X18", "/".join(key), event.payload.action, event.payload.observation)
    missing = set()
    for form, issuer in s.scope.expected:
        if not any(
            a.form == form
            and s.value(v, "issuer_id") == issuer
            and state[v] == "active"
            for v, a in s.assets.items()
        ):
            issue("X01", form + "/" + issuer, "Expected issuer absent", form, issuer)
            missing.add(form)
    for form, issuer, account in expected_accounts:
        if not any(
            a.form == form
            and s.value(v, "issuer_id") == issuer
            and s.value(v, "account") == account
            and state[v] == "active"
            for v, a in s.assets.items()
        ):
            issue("X01", "/".join((form, issuer, account)), "Expected account absent", form, issuer, account)
            missing.add(form)
    for line, (form, k) in LINES.items():
        entries = []
        problems = set()
        if form in missing:
            problems.add("INCOMPLETE_EVIDENCE")
        for v, a in s.assets.items():
            if a.form != form:
                continue
            key = v, k
            o = s.latest.get(key)
            value = s.value(*key)
            accepted = s.accepted.get(key)
            action = s.actions.get(key)
            reason = state[v]
            status = "pending"
            anchor = s.observations[accepted.payload.observation][2] if accepted else o
            if reason in ("superseded", "duplicate", "alternative", "wrong year"):
                status = "excluded"
            elif reason != "active":
                problems.add(
                    {
                        "ownership": "OWNERSHIP_CONFLICT",
                        "version conflict": "VERSION_CONFLICT",
                        "duplicate conflict": "DUPLICATE_CONFLICT",
                    }.get(reason, "INCOMPLETE_EVIDENCE")
                )
            elif (
                not o
                or type(value) != int
                or not anchor.bounding_box
                or not anchor.page_number
            ):
                reason = "missing evidence"
                problems.add("INCOMPLETE_EVIDENCE")
                issue("X18", v + "/" + k, reason, v)
            elif action and action.payload.action in (
                "request",
                "reject",
                "reopen",
                "escalate",
            ):
                reason = action.payload.action
                problems.add("PENDING_REVIEW")
            elif not accepted and any(
                (old, k) in s.accepted
                and k in changes.get(old, {})
                and parent[old] == v
                for old in changes
            ):
                reason = "reverify replacement"
                problems.add("PENDING_REVIEW")
                issue("X11", v, reason, v, o.observation_id)
            else:
                status = "included"
                reason = "accepted" if accepted else "machine proposal"
                if key in s.conflicts or (o.review_required and not accepted):
                    problems.add("PENDING_REVIEW")
                    if not accepted:
                        issue(
                            "X18", v + "/" + k, "Unconfirmed reading", o.observation_id
                        )
            source = (
                accepted.payload.observation
                if accepted
                else o.observation_id
                if o
                else None
            )
            entries.append(
                Contribution(
                    version=v,
                    field=k,
                    observation=source,
                    accepted_by=accepted.id if accepted else None,
                    extracted=o.normalized_value
                    if o and type(o.normalized_value) == int
                    else None,
                    accepted=accepted.payload.accepted if accepted else None,
                    amount=value if type(value) == int else None,
                    status=status,
                    reason=reason,
                )
            )
        amounts = [x.amount for x in entries if x.status == "included"]
        total = sum(amounts) if amounts else None
        display = rounded(total, s.scope.whole_dollars)
        entered = s.returns.get(line)
        diff = display - entered if display != None and entered != None else None
        status = next(
            (
                x
                for x in [
                    "OWNERSHIP_CONFLICT",
                    "VERSION_CONFLICT",
                    "DUPLICATE_CONFLICT",
                    "INCOMPLETE_EVIDENCE",
                    "PENDING_REVIEW",
                ]
                if x in problems
            ),
            "UNAVAILABLE" if diff is None else "MISMATCH" if diff else "MATCHED",
        )
        if status == "MISMATCH":
            issue(
                "X22",
                line,
                f"{diff} cents difference",
                line,
                *[e.version for e in entries if e.status == "included"],
            )
        lines[line] = Total(
            line=line,
            entries=entries,
            cents=total,
            display_cents=display,
            entered=entered,
            difference=diff,
            status=status,
        )
    return dict(
        state=state,
        parent=parent,
        pairs=pairs,
        issues=issues,
        lines=lines,
        changes=changes,
    )


def history(ledger):
    active = {}
    events = []
    for n in range(1, ledger.at().revision + 1):
        now = reconcile(ledger.at(n))["issues"]
        for key in sorted(now.keys() ^ active.keys()):
            events.append(
                (
                    n,
                    key,
                    "resolved"
                    if key in active
                    else "reopened"
                    if any(e[1] == key for e in events)
                    else "opened",
                )
            )
        active = now
    return events
