import os
from pathlib import Path

from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]
ENV = os.environ["GL_ENV"]
if ENV not in {"development", "test"}:
    raise RuntimeError("local environments only")
DB = "green_" + ENV
URL_LOCAL = URL.create(
    "postgresql+psycopg",
    username="green",
    password=os.environ["GL_DB_PASSWORD"],
    host="127.0.0.1",
    port=int(os.environ["GL_PORT"]),
    database=DB,
)
PRIVATE = ROOT / "backend/.local" / ENV
ORIGIN = os.getenv("GL_ORIGIN", "http://127.0.0.1:5173")
SECURE = os.getenv("GL_SECURE", "1") == "1"
OCR = Path(os.getenv("GL_OCR_PYTHON", ROOT / "document_intelligence/.ocr/bin/python"))
