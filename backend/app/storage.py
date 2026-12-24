import hashlib
import io
import re
import threading
from typing import Protocol

import pypdfium2 as pdf
from fastapi import HTTPException

from .config import PRIVATE
from .tables import uid

LIMIT = 12 * 1024**2
lock = threading.Lock()


class Store(Protocol):
    def save(self, db, data: bytes) -> str: ...
    def get(self, doc) -> bytes: ...


def inspect(data, page=None):
    if len(data) > LIMIT:
        raise HTTPException(413, "PDF exceeds 12 MiB")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        raise HTTPException(415, "PDF required")
    try:
        with lock, pdf.PdfDocument(data) as doc:
            if not 1 <= len(doc) <= 12 or any(
                not 1 <= x <= 1800 for p in doc for x in p.get_size()
            ):
                raise HTTPException(422, "Page limits")
            if page is None:
                return len(doc)
            if not 1 <= page <= len(doc):
                raise HTTPException(404)
            buf = io.BytesIO()
            doc[page - 1].render(scale=1.5).to_pil().save(buf, format="PNG")
            return buf.getvalue()
    except pdf.PdfiumError:
        raise HTTPException(422, "Unreadable PDF") from None


class Local:
    def save(self, db, data):
        directory = PRIVATE / "originals"
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = directory / uid()
        with path.open("xb") as f:
            db.info.setdefault("pending", []).append(path)
            path.chmod(0o600)
            f.write(data)
        return path.name

    def get(self, doc):
        if not re.fullmatch("[0-9a-f]{32}", doc.object_key):
            raise ValueError("key")
        path = PRIVATE / "originals" / doc.object_key
        if path.is_symlink():
            raise OSError("unsafe storage")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != doc.digest:
            raise OSError("integrity error")
        return data


store = Local()
