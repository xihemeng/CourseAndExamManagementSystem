from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class VersionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_id: int
    version_no: int
    title: str
    file_name: str
    target_class_id: int | None
    allow_external: bool
    stage: str
    visibility: str
    review_status: str
    chunk_count: int
    indexed_count: int
    warning: str | None
    error_code: str | None
    created_at: datetime


class Uploaded(BaseModel):
    version_id: int


class ChunkInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    chunk_index: int
    content: str
    locator: str
    token_count: int
    start_char: int
    end_char: int


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: bool
    target_class_id: int | None = None
    allow_external: bool = False


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=400, pattern=r"^[^\x00]+$")
    class_id: int | None = None
    version_id: int | None = None


class Hit(BaseModel):
    chunk_id: int
    version_id: int
    version: int
    title: str
    locator: str
    content: str
    semantic_rank: int | None
    similarity: float | None
    keyword_rank: int | None
    keyword_score: float | None
    rrf: float
    logit: float | None = None
    reason: str = "未达重排门槛"
    selected: bool = False
    start_char: int = Field(exclude=True)
    end_char: int = Field(exclude=True)
    chunk_count: int = Field(exclude=True)


class SearchResult(BaseModel):
    terms: list[str]
    hits: list[Hit]
    warning: str | None = None
