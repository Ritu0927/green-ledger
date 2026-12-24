"""No database or inference required."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.app.config import ROOT
from backend.app.storage import Local, inspect


def test_scan_preview_and_limits():
    data = (ROOT / "backend/tests/fixtures/scan.pdf").read_bytes()
    assert inspect(data) == 1
    assert inspect(data, 1).startswith(b"\x89PNG")
    with pytest.raises(HTTPException):
        inspect(data, -1)


def test_storage_key_restrictions():
    with pytest.raises(ValueError):
        Local().get(SimpleNamespace(object_key="../app"))
