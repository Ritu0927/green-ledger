"""Ingress for saved Phase 5/6 proposals, independent of evaluation labels."""

import re

from .models import Asset, Run
from .service import Ledger


def ingest(book: Ledger, t, r, text=""):
    a = Asset(
        id=t,
        engagement=book.scope.id,
        form=r["predicted_document_type"],
        digest=r["document_content_hash"],
        corrected=bool(re.search(r"\bcorrected\b", text, re.I)),
    )
    run = Run(
        id=r["extraction_run_id"],
        asset=t,
        provider=r["provider_name"],
        version=r["provider_version"],
        fields=r["observations"],
    )
    n = book.at().revision
    book.post("asset-" + t, a, n)
    book.post("read-" + run.id, run, book.at().revision)
