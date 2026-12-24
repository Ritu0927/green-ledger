"""Original educational statements. All rectangles use top-left PDF points."""

import hashlib
import math
from io import BytesIO

import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageEnhance, ImageFilter
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from .models import GroundTruth, Transformation

MARK = "SYNTHETIC TEST DOCUMENT — NOT FOR FILING"
METHODS = [
    "scan",
    "low_resolution",
    "rotate",
    "blur",
    "brightness",
    "contrast",
    "compression",
    "grayscale",
    "noise",
]


def uid(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:24]


def money(n, style):
    if n is None:
        return ""
    dollars, cents = divmod(n, 100)
    return [
        f"${dollars:,}.{cents:02d}",
        f"{dollars}.{cents:02d}",
        f"USD {dollars:,}.{cents:02d}",
    ][style]


def canvas():
    out = BytesIO()
    c = Canvas(out, pagesize=(612, 792), invariant=1, pageCompression=1)
    c.setAuthor("")
    c.setTitle("Training material")
    return c, out


def statement(kind, layout, rows, version, corrected):
    c, out = canvas()
    font, bold, accent, margin = [
        ("Helvetica", "Helvetica-Bold", "#00685C", 36),
        ("Times-Roman", "Times-Bold", "#254475", 48),
        ("Courier", "Courier-Bold", "#863C21", 30),
    ][layout]

    def rect(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, 792 - y - h, w, h, fill=1, stroke=0)

    def text(x, y, s, size, face, color="#152941"):
        c.setFillColor(HexColor(color))
        c.setFont(face, size)
        c.drawString(x, 792 - y, s)

    width = 612 - 2 * margin
    rect(margin, 30, width, 27, "#172B41")
    text(margin + 14, 48, MARK, 11, "Helvetica-Bold", "#FFFFFF")
    title = "Employment earnings" if kind == "W-2" else "Interest statement"
    if layout == 0:
        rect(margin, 66, 6, 59, accent)
        text(margin + 18, 85, "GREEN LEDGER    /    PRACTICE SERIES", 10, bold, accent)
        text(margin + 18, 117, title, 26, bold)
    elif layout == 1:
        text(margin, 82, "THE  RECORD     /     FICTIONAL ACCOUNTS", 11, bold, accent)
        text(margin, 115, title, 28, font)
        rect(margin, 124, width, 2, accent)
    else:
        rect(margin, 67, width, 60, "#F8EEE5")
        text(margin + 12, 85, "PAPER LAB   +   TRAINING COPY", 11, bold, accent)
        text(margin + 12, 114, title.upper(), 19, bold)
    text(612 - margin - 119, 104, kind, 20, bold, accent)
    text(
        margin,
        148,
        "CORRECTED   /   replaces prior statement"
        if corrected
        else "ORIGINAL   /   annual summary",
        10,
        bold,
        accent,
    )
    text(612 - margin - 100, 148, "USD     /     1 of 1", 10, font)
    fields = []
    count = (len(rows) + 1) // 2
    for i, (name, label, box, value, typ, review) in enumerate(rows):
        caption = (box + "   " if box else "") + label
        if layout == 1:
            step = min(49, 564 / len(rows))
            y = 162 + i * step
            rect(margin, y, width, step - 1, "#EDF2F8" if i % 2 == 0 else "#F7F9FC")
            text(margin + 9, y + step * 0.62, caption, 11, bold, accent)
            left, right, base = 307, 612 - margin - 10, y + step * 0.62
        else:
            row, col = divmod(i, 2) if layout == 0 else (i % count, i // count)
            step = min(94, 564 / count)
            w = (width - 12) / 2
            x = margin + col * (w + 12)
            y = 162 + row * step
            rect(x, y, w, step - 6, "#EDF6F4" if layout == 0 else "#FAF5EF")
            if layout == 2:
                rect(x, y, 2, step - 6, accent)
            text(x + 10, y + 17, caption, 9.5, "Helvetica-Bold", accent)
            left, right, base = x + 10, x + w - 10, y + (step - 6) * 0.72
        raw = money(value, layout) if typ == "cents" else str(value)
        size = [13, 13.5, 12][layout]
        while c.stringWidth(raw, font, size) > right - left and size > 9:
            size -= 0.5
        length = c.stringWidth(raw, font, size)
        if length > right - left:
            raise ValueError("text overflow")
        x = right - length if layout == 1 and raw else left
        text(x, base, raw, size, font)
        coords = (
            x - 1,
            base - size,
            x + length + 1 if raw else right,
            base + size * 0.3,
        )
        fields.append(
            GroundTruth(
                field_id=uid(version, i),
                canonical_field_name=name,
                official_field_label=label,
                box_number=box,
                occurrence=sum(f.canonical_field_name == name for f in fields),
                raw_display_value=raw,
                normalized_value=value,
                data_type=typ,
                bounding_box=coords,
                source_document_version_id=version,
                expected_validation_status="blank"
                if value is None
                else "review"
                if review
                else "present",
            )
        )
    rect(margin, 741, width, 1, accent)
    text(
        margin,
        760,
        "Fictional records only    /    No tax submission or identity verification",
        10,
        "Helvetica",
        accent,
    )
    c.save()
    return out.getvalue(), fields


def raster(data, scale):
    with pdf.PdfDocument(data) as doc:
        page = doc[0]
        img = page.render(scale=scale).to_pil().convert("RGB")
        page.close()
        return img


def rotated(box, degrees):
    a = math.radians(degrees)
    c = math.cos(a)
    s = math.sin(a)
    points = [
        (306 + (x - 306) * c + (y - 396) * s, 396 - (x - 306) * s + (y - 396) * c)
        for x in box[::2]
        for y in box[1::2]
    ]
    xs, ys = zip(*points)
    return tuple(round(z, 4) for z in (min(xs), min(ys), max(xs), max(ys)))


def transform(source, data, method, seed):
    t = Transformation(
        source_asset_id=source,
        method=method,
        dpi=90 if method == "low_resolution" else 144,
        angle=1.3 if method == "rotate" else 0,
        quality=38 if method == "compression" else 88,
        factor={"brightness": 1.12, "contrast": 0.72, "blur": 1.05, "noise": 6.0}.get(
            method, 1.0
        ),
        noise_seed=seed,
    )
    img = raster(data, t.dpi / 72)
    if t.angle:
        img = img.rotate(t.angle, resample=Image.Resampling.BICUBIC, fillcolor="white")
    if method == "blur":
        img = img.filter(ImageFilter.GaussianBlur(t.factor))
    if method == "brightness":
        img = ImageEnhance.Brightness(img).enhance(t.factor)
    if method == "contrast":
        img = ImageEnhance.Contrast(img).enhance(t.factor)
    if method == "grayscale":
        img = img.convert("L")
    if method == "noise":
        a = np.asarray(img)
        noise = np.random.default_rng(seed).normal(0, t.factor, (*a.shape[:2], 1))
        img = Image.fromarray(np.clip(a + noise, 0, 255).astype("uint8"))
    jpeg = BytesIO()
    img.save(jpeg, format="JPEG", quality=t.quality)
    c, out = canvas()
    c.drawImage(ImageReader(jpeg), 0, 0, 612, 792)
    c.save()
    return out.getvalue(), t
