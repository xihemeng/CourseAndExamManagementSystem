from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.assignments import SubmissionStatus, TaskType
from app.schemas.courses import EnrolledStudent, Input, ResourceId


class AnswerInput(Input):
    question_id: ResourceId
    answer_text: str = Field(pattern=r"^[^\x00]*$", description="空题传空字符串")


class ScoreInput(Input):
    question_id: ResourceId
    score: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class AnswerInfo(BaseModel):
    question_id: int
    position: int
    content: str
    knowledge_point: str
    max_score: float
    answer_text: str
    score: float | None
    is_correct: bool | None


class SubmissionInfo(BaseModel):
    id: int
    assignment_id: int
    student_id: int
    status: SubmissionStatus
    submitted_at: datetime
    has_attachment: bool
    file_name: str | None
    total_score: float | None
    graded_at: datetime | None
    answers: list[AnswerInfo]


class RosterEntry(EnrolledStudent):
    status: SubmissionStatus | Literal["missing"]
    submission_id: int | None
    submitted_at: datetime | None
    has_attachment: bool


class GradeEntry(RosterEntry):
    total_score: float | None
    graded_at: datetime | None


class StudentGrade(BaseModel):
    submission_id: int
    course_id: int
    assignment_id: int
    title: str
    type: TaskType
    grades_published_at: datetime
    total_score: float
    max_score: float
    answers: list[AnswerInfo]
