"""PDFium character indices stay attached to their original glyphs."""

import re
import pypdfium2 as pdf
from .contracts import Token, Page


def union(items):
    boxes = [w.box for w in items]
    return (
        min(x[0] for x in boxes),
        min(x[1] for x in boxes),
        max(x[2] for x in boxes),
        max(x[3] for x in boxes),
    )


def read_page(page, number, budget):
    width, height = page.get_size()
    angle = page.get_rotation()
    images = any(True for _ in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE]))
    tp = page.get_textpage()
    try:
        n = tp.count_chars()
        if n > budget or min(width, height) <= 0 or max(width, height) > 20000:
            raise ValueError("resource limit")
        text = "".join(
            chr(pdf.raw.FPDFText_GetUnicode(tp, i) or 0xFFFD) for i in range(n)
        )
        good = sum(c.isprintable() and c != "�" for c in text if not c.isspace())
        quality = good / max(1, sum(not c.isspace() for c in text))
        words = []
        line = block = 0
        pos = 0
        valid = True
        left, bottom, right, top = page.get_bbox()
        for piece in text.splitlines(True):
            for m in re.finditer(r"\S+", piece):
                boxes = [tp.get_charbox(pos + i, loose=True) for i in range(*m.span())]
                x = min(b[0] for b in boxes) - left
                u = max(b[2] for b in boxes) - left
                y = top - max(b[3] for b in boxes)
                v = top - min(b[1] for b in boxes)
                w, h = right - left, top - bottom
                rect = {
                    0: (x, y, u, v),
                    90: (h - v, x, h - y, u),
                    180: (w - u, h - v, w - x, h - y),
                    270: (y, w - u, v, w - x),
                }[angle]
                size = pdf.raw.FPDFText_GetFontSize(tp, pos + m.start())
                if not (
                    0 <= rect[0] < rect[2] <= width and 0 <= rect[1] < rect[3] <= height
                ):
                    valid = False
                if words and (
                    words[-1].line != line or rect[0] - words[-1].box[2] > size * 1.8
                ):
                    block += 1
                words.append(
                    Token(
                        text=m.group(),
                        line=line,
                        block=block,
                        size=size,
                        order=len(words),
                        box=tuple(round(z, 3) for z in rect),
                    )
                )
            line += 1
            pos += len(piece)
        return Page(
            number=number,
            width=width,
            height=height,
            rotation=angle,
            native=bool(words),
            images=images,
            word_count=len(words),
            density=len(words) * 5184 / (width * height),
            quality=quality,
            positioned=bool(words) and valid,
            mixed=images and bool(words),
            text=text,
            words=words,
        )
    finally:
        tp.close()


def inspect(data, cfg):
    if not data.startswith(b"%PDF-") or len(data) > cfg.max_bytes:
        return [], "INVALID_PDF", "header or size"
    try:
        with pdf.PdfDocument(data) as doc:
            if not 0 < len(doc) <= cfg.max_pages:
                return [], "INVALID_PDF", "page count"
            pages = []
            budget = cfg.max_chars
            for i in range(len(doc)):
                page = doc[i]
                try:
                    p = read_page(page, i + 1, budget)
                    budget -= len(p.text)
                    pages.append(p)
                finally:
                    page.close()
    except pdf.PdfiumError as exc:
        return (
            [],
            "ENCRYPTED_PDF" if "password" in str(exc).lower() else "INVALID_PDF",
            "PDFium rejected input",
        )
    except ValueError:
        return [], "INVALID_PDF", "invalid geometry or resource limit"
    native = [p for p in pages if p.native]
    if not native:
        if any(p.images for p in pages):
            return pages, "OCR_REQUIRED", "image without native text"
        return pages, "INSUFFICIENT_EVIDENCE", "empty pages"
    if any(p.quality < 0.95 or not p.positioned for p in native):
        return (
            pages,
            "INSUFFICIENT_EVIDENCE",
            "unreliable native characters or geometry",
        )
    if any(p.images for p in pages):
        return pages, "MIXED_CONTENT", "image and native content"
    return pages, "READY_NATIVE", None
