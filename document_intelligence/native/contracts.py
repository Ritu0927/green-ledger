from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Box = tuple[float, float, float, float]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProviderConfig(Model):
    provider: Literal["text", "layout", "layout-column"] = "layout"
    max_bytes: int = Field(12 * 1024 * 1024, gt=0)
    max_pages: int = Field(12, gt=0)
    max_chars: int = Field(50000, gt=0)


class Token(Model):
    text: str
    box: Box
    size: float
    line: int
    block: int
    order: int


class Page(Model):
    number: int
    width: float
    height: float
    rotation: int
    native: bool
    images: bool
    word_count: int
    density: float
    quality: float
    positioned: bool
    mixed: bool
    text: str
    words: list[Token]


class Candidate(Model):
    raw: str
    value: int | str | None
    box: Box
    score: float
    relation: str


class Observation(Model):
    observation_id: str
    extraction_run_id: str
    document_content_hash: str
    provider_name: str
    provider_version: str
    predicted_document_type: str
    canonical_field_name: str
    occurrence: int
    detected_label: str | None
    detected_box_number: str | None
    label_box: Box | None
    raw_value: str | None
    normalized_value: int | str | None
    data_type: str
    page_number: int | None
    bounding_box: Box | None
    coordinate_system: Literal["pdf_points_top_left_xyxy"] = "pdf_points_top_left_xyxy"
    source_text: str
    extraction_method: str
    candidate_score: float
    alternative_candidates: list[Candidate]
    extraction_status: Literal[
        "EXTRACTED",
        "NEEDS_REVIEW",
        "MISSING",
        "EMPTY",
        "INVALID",
        "AMBIGUOUS",
        "UNREADABLE",
        "UNSUPPORTED",
    ]
    validation_flags: list[str]
    review_required: bool
    review_reason: str | None


class Result(Model):
    extraction_run_id: str
    document_content_hash: str
    provider_name: str
    provider_version: str
    processing_status: Literal[
        "READY_NATIVE",
        "OCR_REQUIRED",
        "MIXED_CONTENT",
        "UNSUPPORTED_DOCUMENT",
        "INVALID_PDF",
        "ENCRYPTED_PDF",
        "INSUFFICIENT_EVIDENCE",
        "PROCESSING_ERROR",
    ]
    predicted_document_type: Literal[
        "W-2", "1099-INT", "Unsupported", "Ambiguous", "Insufficient"
    ] = "Insufficient"
    matched: list[str] = []
    conflicting: list[str] = []
    score: int = 0
    reason: str | None = None
    pages: list[Page] = []
    observations: list[Observation] = []
    review_required: bool = True
