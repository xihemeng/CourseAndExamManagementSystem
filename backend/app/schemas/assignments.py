from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.courses import Input, Name, ResourceId

TaskType = Literal["homework", "test"]
TaskStatus = Literal["draft", "scheduled", "active", "closed"]
SubmissionStatus = Literal["submitted", "graded"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]+$")]


class QuestionInput(Input):
    position: ResourceId
    content: Text
    knowledge_point: Text = Field(max_length=100)
    max_score: Decimal = Field(gt=0, max_digits=10, decimal_places=2)


class AssignmentCreate(Input):
    course_id: ResourceId
    target_class_id: ResourceId | None = Field(default=None, description="为空时面向全课")
    type: TaskType
    title: Name
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    questions: list[QuestionInput] = Field(default_factory=list)


class AssignmentUpdate(Input):
    course_id: ResourceId | None = None
    target_class_id: ResourceId | None = Field(default=None, description="显式传 null 改为全课")
    type: TaskType | None = None
    title: Name | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    questions: list[QuestionInput] | None = Field(default=None, description="提供时完整替换草稿题目")

    @model_validator(mode="after")
    def check_changes(self):
        if not self.model_fields_set or any(
            getattr(self, key) is None for key in self.model_fields_set - {"target_class_id"}
        ):
            raise ValueError("请提供要修改的字段，仅目标班级可设为空")
        return self


class QuestionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    content: str
    knowledge_point: str
    max_score: float


class AssignmentInfo(BaseModel):
    id: int
    course_id: int
    target_class_id: int | None
    type: TaskType
    title: str
    starts_at: datetime
    ends_at: datetime
    published_at: datetime | None
    closed_at: datetime | None
    grades_published_at: datetime | None
    effective_ends_at: datetime
    status: TaskStatus
    max_score: float
    submission_status: SubmissionStatus | Literal["missing", "not_required"] | None


class AssignmentDetail(AssignmentInfo):
    questions: list[QuestionInfo] = Field(description="学生在开始前只能查看安排，此处为空数组")
