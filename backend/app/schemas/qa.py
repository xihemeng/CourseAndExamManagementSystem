from datetime import datetime
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field


class Capabilities(BaseModel):
    enabled: bool
    demo: bool
    mode: str
    external: bool
    retriever: str


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    course_id: int = Field(gt=0)
    conversation_id: int | None = Field(default=None, gt=0)
    client_request_id: str = Field(
        default_factory=lambda: uuid4().hex, pattern="^[a-zA-Z0-9_-]{1,64}$"
    )
    question: str = Field(min_length=1, max_length=400, pattern=r"^[^\x00]+$")
    stream: bool = False


class ConversationInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class Citation(BaseModel):
    slot: str
    title: str
    version: int
    locator: str
    excerpt: str


class Answer(BaseModel):
    request_id: str
    turn_id: int
    conversation_id: int
    question: str
    status: str
    answer: str
    citations: list[Citation]
    input_tokens: int | None = None
    output_tokens: int | None = None
