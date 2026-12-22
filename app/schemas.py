"""The persisted snapshot, REST responses and reviewer events share these types."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Topic(StrEnum):
    termination = "termination"
    payment = "payment"
    renewal = "renewal"
    confidentiality = "confidentiality"
    assignment = "assignment"
    liability = "liability"


Mode = Literal["local", "semantic", "gemini", "assisted"]
Status = Literal["absent", "removed", "added", "changed", "unchanged", "needs_review"]
Outcome = Literal["implemented", "not_implemented", "partial", "needs_review"]
Side = Literal["v1", "v2"]


def now():
    return datetime.now(UTC)


class Source(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    version: Side
    page: int = Field(ge=1)
    section: str | None
    heading: str
    quote: str


class Document(BaseModel):
    version: Side
    name: str
    sha256: str
    pages: int
    passages: int
    candidates: int = 0
    unmatched: list[Source] = []
    reliable: bool = True


class Fact(BaseModel):
    """Null fields carry no inferred value. Targets constrain only specified fields."""

    quantity: int | None = None
    unit: Literal["calendar day", "business day", "day", "month", "year", "week"] | None = None
    trigger: Literal["receipt", "issue", "expiry", "termination", "delivery"] | None = None
    currency: str | None = None
    rule: str | None = None
    party: str | None = None
    scope: str | None = None
    written: bool | None = None
    opt_out: bool | None = None
    exception: str | None = None

    def fields(self):
        return self.model_dump(exclude_none=True)


class Finding(BaseModel):
    topic: Topic
    status: Status
    reason: str
    changed_fields: list[str] = []
    v1: list[Source]
    v2: list[Source]
    before: Fact | None = None
    after: Fact | None = None
    source_matched: bool = False
    # Only weak or newly discovered evidence. Never an authority to accept a request.
    candidate_ids: list[str] = []


class RequestResult(BaseModel):
    id: int
    text: str
    topic: Topic | Literal["unknown"]
    operation: Literal["set", "add", "delete", "disable", "preserve", "unclear"] = "unclear"
    target: Fact | None = None
    observed: Fact | None = None
    outcome: Outcome = "needs_review"
    reason: str = "Clarify the topic and give one exact target per line."


class Unexpected(BaseModel):
    topic: Topic
    field: str
    reason: str
    sources: list[str]


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    target_kind: Literal["request", "finding"]
    target_id: str | int
    decision: Literal["confirmed", "disputed", "deferred"]
    note: str = Field(default="", max_length=1000)


class Review(Decision):
    actor: Literal["local reviewer"] = "local reviewer"
    created_at: datetime = Field(default_factory=now)


class Summary(BaseModel):
    total: int
    implemented: int
    not_implemented: int
    partial: int
    needs_review: int
    unexpected: int
    differences: int


class Recent(BaseModel):
    id: str
    created_at: datetime
    names: tuple[str, str]
    mode_used: Mode
    summary: Summary


class Check(BaseModel):
    source_id: str
    topic: Topic
    result: Literal["agrees", "uncertain", "disagrees"]


class Insight(BaseModel):
    topic: Topic
    text: str
    source_ids: list[str]


class Discovery(BaseModel):
    source_id: str
    topic: Topic
    method: Literal["phrase", "minilm", "gemini"]
    signal: str


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    text: str = Field(min_length=2, max_length=500)
    allow_external: bool = False
    use_semantic: bool = False


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    text: str = Field(min_length=2, max_length=3000)
    allow_external: bool = False


class Suggestions(BaseModel):
    edits: list[str]
    clarifications: list[str]
    model: str


class Answer(BaseModel):
    answer: str
    sources: list[Source]
    model: str | None = None
    warning: str | None = None
    semantic: bool = False


class Report(Recent):
    documents: tuple[Document, Document]
    mode_requested: Mode
    pipeline_version: str = "1.0.0"
    elapsed_ms: int
    model: str | None = None
    tokens: int | None = None
    model_checks: list[Check] = []
    discoveries: list[Discovery] = []
    insights: list[Insight] = []
    semantic: bool = False
    ai_passages: int = 0
    ai_readings: int = 0
    warnings: list[str]
    findings: list[Finding]
    requests: list[RequestResult]
    unexpected_topics: list[Topic]
    unexpected_changes: list[Unexpected]
    reviews: list[Review] = []


class Problem(Exception):
    def __init__(
        self, code, message, field="drafts", action="Upload a searchable PDF.", status=422
    ):
        self.status = status
        self.body = dict(code=code, message=message, field=field, action=action)
        super().__init__(message)
