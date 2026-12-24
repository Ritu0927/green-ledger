from backend.app.intake import questions

from .test_backend import eng, firm, login, write


def test_intake(firm):
    c = login(firm)
    e = eng(firm)

    def save(a, rev, code=200, submitted=False):
        return write(
            c,
            e + "/survey",
            code,
            method="PUT",
            json=dict(answers=a, revision=rev, submitted=submitted, section=0),
        )

    save({"bogus": "yes"}, 0, 422)
    save({}, 0, 422, True)
    a = {k: q.get("options", ["no"])[0] for k, q in questions.items()}
    a.update(
        ownedHome="yes",
        mortgageInterest="yes",
        workedForEmployers="yes",
        employerCount="2",
    )
    save(a, 0, submitted=True)
    assert len(c.get(e + "/workspace").json()["items"]) == 5
    a["ownedHome"] = "no"
    assert "Form 1098" in save(a, 1, submitted=True)["removed"]
    assert len(c.get(e + "/workspace").json()["items"]) == 4


def test_stages_and_directory(firm):
    c = login(firm)
    e = eng(firm)
    p = login(firm, "prep")
    r = login(firm, "review")
    assert c.get("directory").status_code == 403
    directory = login(firm, "admin").get("directory").json()
    assert len(directory["users"]) == 6 and "password" not in str(directory)

    def move(user, stage, rev, code=200):
        write(
            user,
            e + "/stage",
            code,
            json=dict(
                stage=stage,
                stage_revision=rev,
                revision=0,
                reason="Review missing documentation",
            ),
        )

    move(c, "REVIEW", 0, 403)
    move(p, "REVIEW", 0)
    move(p, "APPROVED", 1, 403)
    move(r, "APPROVED", 1, 409)
    move(r, "CHANGES", 1)
    assert c.get(e + "/workspace").json()["stage"] == "CHANGES"


def test_manual_item(firm):
    c = login(firm)
    p = login(firm, "prep")
    e = eng(firm)
    a = {k: q.get("options", ["no"])[0] for k, q in questions.items()}
    a["charitableDonations"] = "yes"
    save = dict(answers=a, revision=0, submitted=True, section=4)
    write(c, e + "/survey", method="PUT", json=save)
    item = c.get(e + "/workspace").json()["items"][-1]
    command = dict(
        label=item["label"], revision=1, reason="Reviewed supporting summary"
    )
    write(c, e + "/checklist-confirmations", 403, json=command)
    write(p, e + "/checklist-confirmations", json=command)
    assert c.get(e + "/workspace").json()["items"][-1]["fulfilled"]
    write(c, e + "/survey", method="PUT", json={**save, "revision": 1})
    assert not c.get(e + "/workspace").json()["items"][-1]["fulfilled"]


def test_review_projection_and_acknowledgment(firm):
    from .test_backend import NATIVE, submit, upload, worker

    c = login(firm)
    e = eng(firm)
    p = login(firm, "prep")
    r = login(firm, "review")
    for _ in range(2):
        d = upload(c, e, NATIVE[0])
        submit(c, d)
        assert worker.once()
    path = "documents/" + d + "/review"
    assert c.get(path).status_code == 403
    assert p.get(path).json()["runs"][0]["fields"][0]["priority"] in range(4)
    task = p.get("review-queue?rule=X08").json()[0]
    end = "exceptions/" + task["id"] + "/resolve"
    write(p, end, 403, json=dict(reason="Duplicate exclusion checked"))
    write(r, end, json=dict(reason="Duplicate exclusion checked"))
    write(p, e + "/reconcile")
    assert not r.get("review-queue?rule=X08").json()
    assert (
        list(r.get(e + "/reconciliation").json()["state"].values()).count("duplicate")
        == 1
    )


def test_rotated_preview():
    import io

    import pypdfium2 as pdf
    from PIL import Image

    from backend.app.storage import inspect
    from document_intelligence.native.contracts import ProviderConfig
    from document_intelligence.native.ingest import inspect as read

    from .test_backend import NATIVE

    original = NATIVE[0].read_bytes()
    with pdf.PdfDocument(original) as doc:
        page = doc[0]
        page.set_rotation(90)
        out = io.BytesIO()
        doc.save(out)
    rotated = out.getvalue()
    image = Image.open(io.BytesIO(inspect(rotated, 1)))
    source = read(original, ProviderConfig())[0]
    turned = read(rotated, ProviderConfig())[0]
    assert image.size == (round(source[0].height * 1.5), round(source[0].width * 1.5))
    assert turned[0].rotation == 90
    # PDFium changes reading order on rotation. Match by text and geometry one-to-one.
    remaining = list(turned[0].words)
    for word in source[0].words:
        x, y, u, v = word.box
        target = (source[0].height - v, x, source[0].height - y, u)
        match = next(
            (
                o
                for o in remaining
                if o.text == word.text
                and all(abs(a - b) < 0.05 for a, b in zip(o.box, target))
            ),
            None,
        )
        assert match, word
        remaining.remove(match)
    assert not remaining
