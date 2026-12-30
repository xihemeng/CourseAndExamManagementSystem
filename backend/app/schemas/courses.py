from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ResourceId = Annotated[int, Field(gt=0, le=2_147_483_647)]
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$"
    ),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CourseCreate(Input):
    name: Name
    class_ids: list[ResourceId] = Field(min_length=1)


class CourseUpdate(Input):
    name: Name | None = None
    class_ids: list[ResourceId] = Field(
        default_factory=list, description="仅新增，保留原开课班级"
    )

    @model_validator(mode="after")
    def check_changes(self):
        null_name = "name" in self.model_fields_set and self.name is None
        if null_name or not (self.name or self.class_ids):
            raise ValueError("请提供新课名或要新增的班级")
        return self


class ClassInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class ClassRename(Input):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]+$"
        ),
    ]


class ClassCreate(ClassRename):
    code: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=32, pattern=r"^[^\s\x00]+$"
        ),
    ]


class ClassOverview(ClassInfo):
    student_count: int
    course_count: int


class RosterStudent(BaseModel):
    student_id: int
    username: str
    name: str
    class_id: int
    is_active: bool
    status: Literal["available", "enrolled", "withdrawn"]


class RosterChange(Input):
    action: Literal["add", "withdraw", "restore"]


class CourseInfo(BaseModel):
    id: int
    name: str
    teacher_id: int
    teacher_name: str
    classes: list[ClassInfo]
    enrolled: bool | None = Field(description="学生是否已选课，教师视图为空")


class EnrolledStudent(BaseModel):
    student_id: int
    username: str
    name: str
    class_id: int
    enrolled_at: datetime
