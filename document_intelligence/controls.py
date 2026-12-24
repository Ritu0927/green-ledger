"""Independent fictional controls. No tax packet templates."""

from reportlab.pdfgen.canvas import Canvas
from pathlib import Path
import json, uuid

CONTROLS = {
    "invoice": "Invoice 81 | Example design studio | Three printed posters | Amount due $42.10",
    "receipt": "Practice bookstore receipt | Notebook and pencils | Paid $6.00",
    "summary": "Quarterly financial summary | Savings balance | Transfers and interest income",
    "letter": "Dear colleague, please join our workshop next week.",
    "empty": "",
    "misleading": "Staff memo on W-2 training | Employee handbook and wage statement discussion",
    "ambiguous": "W-2 | Social security wages | Medicare wages | 1099-INT | Interest income | Early withdrawal penalty",
}


def build(root: Path):
    inbox = root / "inbox"
    inbox.mkdir(parents=True, exist_ok=False)
    key = {}
    for category, content in CONTROLS.items():
        token = uuid.uuid4().hex[:24]
        key[token] = category
        c = Canvas(str(inbox / f"{token}.pdf"), invariant=1)
        if content:
            c.drawString(40, 750, "SYNTHETIC TEST DOCUMENT — NOT FOR FILING")
            for i, line in enumerate(content.split(" | ")):
                c.drawString(40, 690 - 34 * i, line)
        c.showPage()
        c.save()
    (root / "controls.json").write_text(json.dumps(key))
