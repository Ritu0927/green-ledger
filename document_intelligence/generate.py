import csv
import hashlib
import json
import random
from pathlib import Path

from . import models as m
from .render import METHODS, rotated, statement, transform, uid

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "data/metadata/exception_catalog.csv"


def dump(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n",
        encoding="utf8",
    )


def splits(cfg):
    if cfg.mode != "full":
        return ["demo" if cfg.mode == "avery" else "sample"] * cfg.clients
    n = cfg.clients // 5
    parts = ["train"] * (cfg.clients - 2 * n) + ["dev"] * n + ["heldout"] * n
    random.Random(cfg.seed).shuffle(parts)
    return parts


def fields(kind, client, issuer, year, value, account, status, rng):
    rows = []
    wage = kind == "W-2"

    def add(key, label, box, val, typ="text", review=False):
        rows.append((key, label, box, val, typ, review))

    add(
        "issuer_name",
        "Employer's name" if wage else "Payer's name",
        "c" if wage else None,
        issuer.issuer_name,
    )
    add(
        "issuer_id",
        "Employer identification number" if wage else "Payer's TIN",
        "b" if wage else None,
        issuer.identifier,
    )
    add(
        "recipient",
        "Employee's name" if wage else "Recipient's name",
        "e" if wage else None,
        client.name + (" + Joint Test" if status == "joint" else ""),
        review=status == "joint",
    )
    add(
        "recipient_id",
        "Employee's social security number" if wage else "Recipient's TIN",
        "a" if wage else None,
        "TEST-P-" + uid(client.synthetic_client_id, "other")[:10].upper()
        if status == "identity"
        else client.identifier,
        review=status == "identity",
    )
    add("tax_year", "Calendar year", None, year, "year", year != 2025)

    def cash(key, label, box, val):
        add(key, label, box, val, "cents")

    if wage:
        cash("wages", "Wages, tips, other compensation", "1", value)
        cash("federal", "Federal income tax withheld", "2", rng.randint(0, value // 5))
        cash("ss_wages", "Social security wages", "3", value)
        cash("ss_tax", "Social security tax withheld", "4", (value * 62 + 500) // 1000)
        cash("medicare_wages", "Medicare wages and tips", "5", value)
        cash(
            "medicare_tax", "Medicare tax withheld", "6", (value * 145 + 5000) // 10000
        )
        for i, code in enumerate(["DD", "W"][: rng.randrange(3)]):
            box = ["12a", "12b"][i]
            add("code", "Code", box, code)
            cash("code_amount", "Amount", box, rng.randint(100, 900) * 100)
        if rng.choice([True, False]):
            add("state", "State", "15", rng.choice(["VA", "MD", "NY"]))
            cash("state_wages", "State wages, tips, etc.", "16", value)
            cash("state_tax", "State income tax", "17", rng.randint(0, value // 20))
    else:
        add("account", "Account number", None, account)
        cash("interest", "Interest income", "1", value)
        cash("penalty", "Early withdrawal penalty", "2", rng.choice([None, 0, 1250]))
        cash(
            "federal",
            "Federal income tax withheld",
            "4",
            rng.choice([None, 0, (value * 24 + 50) // 100]),
        )
        cash("exempt", "Tax-exempt interest", "8", rng.choice([None, 0, 8705]))
    return rows


def issue(e, rules, code, origin, assets, **evidence):
    r = rules[code]
    event = m.ExceptionCase(
        example_id=uid(e.engagement_id, "case", len(e.exceptions)),
        rule_id=code,
        category=r["category"],
        origin=origin,
        evidence=evidence,
        severity=r["severity"],
        behavior="Hold " + r["blocking_behavior"],
        resolution=r["resolution_options"],
        human_required=code != "X08",
        affected_versions=[a.document_version_id for a in assets],
    )
    e.exceptions.append(event)
    for a in assets:
        a.exception_ids.append(event.example_id)


def review(e, rules, a):
    fact = a.contribution
    for run in (1, 2):
        obs = m.Observation(
            observation_id=uid(fact.field_id, run),
            field_id=fact.field_id,
            run=run,
            cents=fact.cents + 60,
        )
        e.observations.append(obs)
        issue(
            e,
            rules,
            "X18" if run == 1 else "X20",
            "transcription" if run == 1 else "reanalysis",
            [a],
            observation=obs.observation_id,
            proposed=obs.cents,
            verified=fact.cents,
        )
        e.decisions.append(
            m.Review(
                observation_id=obs.observation_id,
                reason="Checked Box 1 against source"
                if run == 1
                else "Prior attestation still matches source",
                reviewer="Preparer" if run == 1 else "Reviewer",
                decision="correct" if run == 1 else "retain",
            )
        )
        if run == 1:
            e.accepted.append(
                m.Accepted(
                    field_id=fact.field_id,
                    decision_index=len(e.decisions) - 1,
                    cents=fact.cents,
                )
            )


def generate(cfg, out):
    out.mkdir(parents=True, exist_ok=False)
    folder = out / "documents"
    folder.mkdir()
    with RULES.open() as f:
        rules = {r["exception_id"]: r for r in csv.DictReader(f)}
    demo = cfg.mode == "avery"
    rng = random.Random(cfg.seed)
    assets = {}
    engagements = []
    originals = []
    for i, part in enumerate(splits(cfg)):
        key = uid(cfg.seed, cfg.mode, i)
        client = m.Client(
            synthetic_client_id=uid(key, "person"),
            name="Avery Stone"
            if demo
            else rng.choice(["Robin", "Ellis", "Jules", "Rowan", "Sky", "Rene"])
            + " Sample-"
            + key[:6].upper(),
            identifier="TEST-P-" + key[:10].upper(),
        )
        engagements.append(m.Engagement(engagement_id=key, client=client, split=part))

    def save(e, a, data):
        (folder / (a.asset_id + ".pdf")).write_bytes(data)
        e.asset_ids.append(a.asset_id)
        assets[a.asset_id] = a

    # Select challenge households independently of case injection and issuer assignment.
    held = [e.engagement_id for e in engagements if e.split == "heldout"]
    challenge = set(
        random.Random(uid(cfg.seed, "layouts")).sample(held, (len(held) + 1) // 2)
    )
    for kind, count, offset in [
        ("W-2", cfg.wages, 0),
        ("1099-INT", cfg.interest, cfg.wages),
    ]:
        wage = kind == "W-2"
        for j in range(count):
            i = (offset + j) % cfg.clients
            e = engagements[i]
            k = e.engagement_id
            seq = j // cfg.clients
            # Different employer slots, shared bank for paired accounts.
            index = (i % 12 + seq * 12) if wage else i % 8
            issuer_key = uid(cfg.mode, kind, index if not demo else seq)
            name = (
                (
                    ["Acme Technologies", "Northstar Consulting"]
                    if wage
                    else ["First Harbor Bank", "First Harbor Savings"]
                )[seq]
                if demo
                else (
                    "Cedar Works " if wage else ["Cove Bank ", "Cove Banks "][index % 2]
                )
                + f"Test {index:02}"
            )
            issuer = m.Issuer(
                issuer_id=issuer_key,
                issuer_name=name,
                role="employer" if wage else "institution",
                identifier="TEST-I-" + issuer_key[:10].upper(),
            )
            if issuer not in e.issuers:
                e.issuers.append(issuer)
            doc = uid(k, kind, seq)
            account = "DEMO-XX-" + doc[:7].upper()
            layout = (
                j % 3
                if cfg.mode == "sample"
                else (2 if e.engagement_id in challenge else rng.randrange(2))
            )
            scenario = j % 20 if cfg.mode == "full" else -1
            correct = (demo and not wage and seq == 1) or (not wage and scenario == 1)
            duplicate = (demo and wage and seq == 0) or scenario == 2
            conflict = not wage and scenario == 3
            status = {4: "wrong_year", 5: "identity"}.get(scenario, "active")
            if not wage and scenario == 6:
                status = "joint"
            if correct:
                status = "superseded"
            if conflict:
                status = "conflict"
            year = 2024 if status == "wrong_year" else 2025
            amount = (
                rng.randint(12000, 92000) * 100 if wage else rng.randint(100, 360000)
            )
            if not wage and j % 9 == 0:
                amount = amount // 100 * 100
            if not wage and j % 29 == 0:
                amount = 0
            if not wage and (correct or conflict):
                amount = max(amount, 1000)
            if demo:
                amount = ([8940000, 3520000] if wage else [128412, 21449])[seq]
            field_seed = rng.getrandbits(32)

            def make(number, state, value, previous=None):
                logical = uid(doc, "other") if previous and conflict else doc
                version = uid(logical, number)
                rows = fields(
                    kind,
                    e.client,
                    issuer,
                    year,
                    value,
                    account,
                    state,
                    random.Random(field_seed),
                )
                data, truth = statement(
                    kind, layout, rows, version, bool(previous and correct)
                )
                target = next(f for f in truth if f.box_number == "1")
                con = (
                    m.Contribution(
                        source_document_version_id=version,
                        field_id=target.field_id,
                        line="1a" if wage else "2b",
                        cents=value,
                    )
                    if state == "active"
                    else None
                )
                a = m.Asset(
                    document_id=logical,
                    document_version_id=version,
                    asset_id=uid(version, "native"),
                    document_type=kind,
                    engagement_id=k,
                    synthetic_client_id=e.client.synthetic_client_id,
                    tax_year=year,
                    issuer_id=issuer_key,
                    issuer_name=name,
                    template_id=kind + "-" + str(layout),
                    generation_seed=cfg.seed,
                    document_status=state,
                    file_hash=hashlib.sha256(data).hexdigest(),
                    fields=truth,
                    expected_inclusion=bool(con),
                    contribution=con,
                )
                if previous:
                    a.relationships.append(
                        m.Relationship(
                            relation="supersedes" if correct else "conflicts",
                            target_version_id=previous.document_version_id,
                        )
                    )
                    if correct:
                        a.supersedes_document_version_id = previous.document_version_id
                save(e, a, data)
                return a, data

            a, data = make(0, status, amount)
            originals.append(a)
            if duplicate:
                version = uid(doc, "copy")
                b = a.model_copy(
                    deep=True,
                    update=dict(
                        document_id=uid(version, "doc"),
                        document_version_id=version,
                        asset_id=uid(version, "native"),
                        document_status="duplicate",
                        duplicate_of_document_id=doc,
                        expected_inclusion=False,
                        contribution=None,
                        relationships=[
                            m.Relationship(
                                relation="duplicate",
                                target_version_id=a.document_version_id,
                            )
                        ],
                    ),
                )
                for n, f in enumerate(b.fields):
                    f.field_id = uid(version, n)
                    f.source_document_version_id = version
                save(e, b, data)
                issue(e, rules, "X08", "resubmission", [a, b], sha256=a.file_hash)
            if correct or conflict:
                b, _ = make(1, "active" if correct else "conflict", amount + 20200, a)
                issue(
                    e,
                    rules,
                    "X11" if correct else "X09",
                    "issuer correction" if correct else "unmarked revised amount",
                    [a, b],
                    account=account,
                    first=amount,
                    second=amount + 20200,
                )
            if status == "wrong_year":
                issue(
                    e, rules, "X10", "prior period", [a], reported=year, expected=2025
                )
            if status == "identity":
                issue(
                    e,
                    rules,
                    "X07",
                    "mismatched owner",
                    [a],
                    expected=e.client.identifier,
                    found=next(
                        f.raw_display_value
                        for f in a.fields
                        if f.canonical_field_name == "recipient_id"
                    ),
                )
            if status == "joint":
                issue(
                    e,
                    rules,
                    "X06",
                    "unconfirmed joint owner",
                    [a],
                    owner=e.client.name,
                    additional="Joint Test",
                    missing="ownership allocation",
                )
            if scenario == 7 or (demo and not wage and seq == 0):
                review(e, rules, a)
    for i, e in enumerate(engagements):
        if cfg.mode == "full" and i % 13 == 0:
            issue(
                e,
                rules,
                "X01",
                "missing evidence",
                [],
                expected="Unreceived statement from Test Reserve",
                year=2025,
            )
        for line in ["1a", "2b"]:
            cons = [
                assets[x].contribution
                for x in e.asset_ids
                if assets[x].contribution and assets[x].contribution.line == line
            ]
            total = sum(c.cents for c in cons)
            e.expected.append(
                m.Result(
                    line=line,
                    cents=total,
                    rounded_dollars=(total + 50) // 100,
                    contributions=cons,
                )
            )
        if cfg.mode == "full" and i % 11 in (1, 2):
            result = e.expected[i % 11 - 1]
            if result.contributions and (i % 11 == 1 or result.cents % 100):
                rounding = i % 11 == 2
                issue(
                    e,
                    rules,
                    "X22",
                    "truncation" if rounding else "return transcription",
                    [
                        assets[x]
                        for x in e.asset_ids
                        if assets[x].contribution in result.contributions
                    ],
                    line=result.line,
                    expected_cents=result.cents,
                    entered_cents=(result.cents // 100) * 100
                    if rounding
                    else result.cents + 10000,
                    policy="exact cents",
                )
    lookup = {e.engagement_id: e for e in engagements}
    for n, a in enumerate(rng.sample(originals, cfg.scans)):
        data, t = transform(
            a.asset_id,
            (folder / (a.asset_id + ".pdf")).read_bytes(),
            METHODS[n % len(METHODS)],
            rng.getrandbits(32),
        )
        scan = a.model_copy(
            deep=True,
            update=dict(
                asset_id=uid(a.asset_id, "scan"),
                transformation=t,
                file_hash=hashlib.sha256(data).hexdigest(),
                expected_inclusion=False,
                contribution=None,
            ),
        )
        for f in scan.fields:
            f.bounding_box = rotated(f.bounding_box, t.angle)
        save(lookup[a.engagement_id], scan, data)
    dump(out / "manifests/config.json", cfg.model_dump())
    dump(out / "scenarios/engagements.json", [e.model_dump() for e in engagements])
    if demo:
        avery(out, engagements[0], assets)
    for part in sorted(set(e.split for e in engagements)):
        dump(
            out / f"splits/{part}.json",
            sorted(x for e in engagements if e.split == part for x in e.asset_ids),
        )
    dump(
        out / "splits/unseen.json",
        sorted(
            x
            for e in engagements
            if e.split == "heldout"
            for x in e.asset_ids
            if assets[x].template_id.endswith("-2")
        ),
    )
    dump(
        out / "annotations/assets.json",
        [a.model_dump() for _, a in sorted(assets.items())],
    )
    with (
        (out / "annotations/assets.jsonl").open("w") as stream,
        (out / "annotations/fields.csv").open("w", newline="") as table,
    ):
        writer = csv.writer(table)
        writer.writerow(["asset_id", *m.GroundTruth.model_fields])
        for key, a in sorted(assets.items()):
            stream.write(a.model_dump_json() + "\n")
            for f in a.fields:
                writer.writerow([key, *f.model_dump().values()])
    dump(out / "manifests/files.json", {x: a.file_hash for x, a in assets.items()})


def avery(out, e, assets):
    w, copy, w2, bank, old, new = [assets[x] for x in e.asset_ids]
    dump(
        out / "scenarios/avery.json",
        dict(
            engagement=e.model_dump(),
            stages=[
                dict(
                    stage="wages",
                    versions=[w.document_version_id, w2.document_version_id],
                    ignored=copy.document_version_id,
                    cents=12460000,
                ),
                dict(
                    stage="proposal",
                    observation=e.observations[0].model_dump(),
                    accepted=None,
                ),
                dict(
                    stage="correction",
                    accepted=e.accepted[0].model_dump(),
                    request="final copy outstanding",
                    versions=[bank.document_version_id, old.document_version_id],
                    interest=149861,
                ),
                dict(
                    stage="issuer update",
                    retired=old.document_version_id,
                    versions=[bank.document_version_id, new.document_version_id],
                    interest=170061,
                    request="confirmed",
                    interest_over_1500=True,
                ),
                dict(
                    stage="rerun",
                    observation=e.observations[1].model_dump(),
                    hold="X20",
                    retained=128412,
                    interest=170061,
                ),
                dict(
                    stage="reviewer retains correction",
                    interest=170061,
                    wages=12460000,
                    rounded_interest_dollars=1701,
                ),
            ],
        ),
    )
