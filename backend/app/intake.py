"""The questionnaire is shared with React. Only this module decides live checklist rules."""

import json

from fastapi import HTTPException

from .config import ROOT

sections = json.loads((ROOT / "src/data/intake.json").read_text())
questions = {q["id"]: q for s in sections for q in s["questions"]}
rules = [
    (["hasDependents"], ["Confirm dependent information"]),
    (
        ["paidDependentCare"],
        [
            "Provide dependent-care provider details",
            "Confirm total dependent-care amount paid",
            "Dependent-care statement if available",
        ],
    ),
    (["mortgageInterest"], ["Form 1098"]),
    (["charitableDonations"], ["Donation receipts or contribution summary"]),
    (["received1099Nec", "contractorIncome"], ["1099-NEC statements"]),
    (["businessExpenses", "operatedBusiness"], ["Business expense summary"]),
]


def prepare(data, previous):
    a = dict(data.answers)
    # The original draft endpoint accepted the boolean shorthand.
    if type(a.get("employed")) is bool:
        a.setdefault("workedForEmployers", "yes" if a.pop("employed") else "no")
    for k, v in a.items():
        if k not in questions or v not in questions[k].get("options", ["yes", "no"]):
            raise HTTPException(422, "Invalid intake answer")
    visible = {
        k
        for k, q in questions.items()
        if not q.get("when") or any(a.get(p) == "yes" for p in q["when"])
    }
    if data.section >= len(sections) or (data.submitted and not visible <= a.keys()):
        raise HTTPException(422, "Complete all visible questions")
    items = []
    for triggers, labels in rules:
        reason = next((k for k in triggers if k in visible and a.get(k) == "yes"), None)
        if reason:
            items.extend(
                dict(label=label, reason=questions[reason]["label"], form=None)
                for label in labels
            )
    for trigger, count, form in [
        ("workedForEmployers", "employerCount", "W-2"),
        ("bankInterest", "interestAccountCount", "1099-INT"),
    ]:
        if a.get(trigger) == "yes":
            for n in range(int(a.get(count, "1")[0])):
                items.append(
                    dict(
                        label=f"{form} statement {n + 1}",
                        form=form,
                        reason=questions[trigger]["label"],
                    )
                )
            if a.get(count) == "3+":
                items.append(
                    dict(
                        label=f"Confirm additional {form} sources",
                        form=None,
                        reason=questions[count]["label"],
                    )
                )
    return dict(
        answers=a,
        section=data.section,
        submitted=data.submitted,
        revision=data.revision + 1,
        schema_version=1,
        items=items,
        removed=sorted(
            (
                {x["label"] for x in previous.get("items", [])}
                | set(previous.get("removed", []))
            )
            - {x["label"] for x in items}
        ),
    )


def checklist(survey, roster, state, result):
    items = []
    for req in roster:
        docs = [
            v
            for v, a in state.assets.items()
            if result["state"][v] == "active"
            and a.form == req.form
            and state.value(v, "issuer_id") == req.issuer
            and (not req.account or state.value(v, "account") == req.account)
        ]
        items.append(
            dict(
                label=req.label,
                form=req.form,
                documents=docs,
                reason="Expected at intake",
                fulfilled=bool(docs),
            )
        )
    used = {v for item in items for v in item["documents"]}
    extra = [
        v for v in state.assets if v not in used and result["state"][v] == "active"
    ]
    counts = {}
    for item in survey.get("items", []):
        form = item["form"]
        counts[form] = counts.get(form, 0) + 1
        if form and counts[form] <= sum(x.form == form for x in roster):
            continue
        doc = next((v for v in extra if state.assets[v].form == form), None)
        if doc:
            extra.remove(doc)
        items.append(dict(item, documents=[doc] if doc else [], fulfilled=bool(doc)))
    return items
