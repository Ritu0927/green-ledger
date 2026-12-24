"""Private benchmark contracts. Only PDF bytes cross the prediction boundary."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Id = Annotated[str, Field(pattern=r"^[a-f0-9]{24}$")]
Kind = Literal["W-2", "1099-INT"]
Split = Literal["train", "dev", "heldout", "demo", "sample"]
Box = tuple[float, float, float, float]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_default=True)


class Config(Model):
    seed: int = 2025
    clients: int = Field(175, ge=1, le=10000)
    wages: int = Field(250, ge=0)
    interest: int = Field(250, ge=0)
    scans: int = Field(45, ge=0)
    mode: Literal["full", "avery", "sample"] = "full"

    @model_validator(mode="after")
    def limits(self):
        if (
            self.wages + self.interest < self.clients
            or self.scans > self.wages + self.interest
        ):
            raise ValueError(
                "Need at least one statement per client and at most one scan per original"
            )
        if self.mode == "avery" and (
            self.clients,
            self.wages,
            self.interest,
            self.scans,
        ) != (1, 2, 2, 0):
            raise ValueError("Invalid demo size")
        return self


class Client(Model):
    synthetic_client_id: Id
    name: str
    identifier: str = Field(pattern=r"^TEST-P-[A-F0-9]{10}$")


class Issuer(Model):
    issuer_id: Id
    issuer_name: str
    role: Literal["employer", "institution"]
    identifier: str = Field(pattern=r"^TEST-I-[A-F0-9]{10}$")


class Page(Model):
    page_number: Literal[1] = 1
    width: Literal[612] = 612
    height: Literal[792] = 792


class GroundTruth(Model):
    field_id: Id
    canonical_field_name: str
    official_field_label: str
    box_number: str | None
    occurrence: int = Field(ge=0)
    raw_display_value: str
    normalized_value: int | str | None
    data_type: Literal["text", "cents", "year"]
    page_number: Literal[1] = 1
    bounding_box: Box
    coordinate_system: Literal["pdf_points_top_left_xyxy"] = "pdf_points_top_left_xyxy"
    source_document_version_id: Id
    expected_validation_status: Literal["present", "blank", "review"]

    @model_validator(mode="after")
    def check(self):
        x, y, u, v = self.bounding_box
        if not (0 <= x < u <= 612 and 0 <= y < v <= 792):
            raise ValueError("outside page")
        val = self.normalized_value
        if val is None:
            if self.raw_display_value or self.expected_validation_status != "blank":
                raise ValueError("invalid blank")
        elif self.data_type == "cents":
            if type(val) != int or val < 0:
                raise ValueError("expected nonnegative integer cents")
        elif self.data_type == "year":
            if type(val) != int or self.raw_display_value != str(val):
                raise ValueError("year")
        elif not isinstance(val, str) or val != self.raw_display_value:
            raise ValueError("text")
        return self


class Relationship(Model):
    relation: Literal["duplicate", "supersedes", "conflicts", "scan"]
    target_version_id: Id


class Contribution(Model):
    field_id: Id
    source_document_version_id: Id
    line: Literal["1a", "2b"]
    cents: int


class Transformation(Model):
    source_asset_id: Id
    method: Literal[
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
    dpi: int
    angle: float
    quality: int
    factor: float
    noise_seed: int


class Document(Model):
    document_id: Id
    document_type: Kind
    engagement_id: Id
    synthetic_client_id: Id
    tax_year: int
    issuer_id: Id
    issuer_name: str


class Version(Document):
    document_version_id: Id
    document_status: Literal[
        "active",
        "duplicate",
        "superseded",
        "wrong_year",
        "identity",
        "joint",
        "conflict",
    ]
    supersedes_document_version_id: Id | None = None
    duplicate_of_document_id: Id | None = None
    relationships: list[Relationship] = []


class Asset(Version):
    asset_id: Id
    template_id: str
    generation_seed: int
    dataset_version: Literal["v1"] = "v1"
    file_hash: str = Field(pattern="^[0-9a-f]{64}$")
    page_count: Literal[1] = 1
    page: Page = Page()
    transformation: Transformation | None = None
    fields: list[GroundTruth]
    expected_inclusion: bool
    contribution: Contribution | None
    exception_ids: list[Id] = []


class Observation(Model):
    observation_id: Id
    field_id: Id
    run: int
    cents: int
    origin: Literal["simulated"] = "simulated"


class Review(Model):
    observation_id: Id
    reason: str
    reviewer: str
    decision: Literal["correct", "retain"]


class Accepted(Model):
    field_id: Id
    decision_index: int
    cents: int


class ExceptionCase(Model):
    example_id: Id
    rule_id: str = Field(pattern="^X[0-9]{2}$")
    category: str
    origin: str
    evidence: dict[str, str | int]
    severity: Literal["C", "H", "M"]
    behavior: str
    resolution: str
    human_required: bool
    affected_versions: list[Id]


class Result(Model):
    line: Literal["1a", "2b"]
    cents: int
    rounded_dollars: int
    contributions: list[Contribution]


class Engagement(Model):
    engagement_id: Id
    client: Client
    split: Split
    tax_year: Literal[2025] = 2025
    issuers: list[Issuer] = []
    asset_ids: list[Id] = []
    exceptions: list[ExceptionCase] = []
    observations: list[Observation] = []
    decisions: list[Review] = []
    accepted: list[Accepted] = []
    expected: list[Result] = []


class Prediction(Model):
    asset_id: Id
    predicted_type: str | None
    values: dict[str, int | str | None]
    boxes: dict[str, Box]
