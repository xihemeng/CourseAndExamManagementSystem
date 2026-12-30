from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import Json

from app.api.deps import Database, Participant, Student, Teacher
from app.schemas.courses import ResourceId
from app.schemas.submissions import (
    AnswerInput,
    GradeEntry,
    RosterEntry,
    ScoreInput,
    StudentGrade,
    SubmissionInfo,
)
from app.services import submissions

router = APIRouter(tags=["提交、批改与成绩"])


def _answers_as_text(schema: dict) -> None:
    # Swagger UI treats multipart strings with contentMediaType as file inputs.
    # Keep the nested AnswerInput schema and let students paste JSON text.
    schema.pop("contentMediaType", None)


@router.post(
    "/assignments/{id}/submissions", summary="学生提交完整答案，作业重交时一并替换附件"
)
def submit(
    id: ResourceId,
    db: Database,
    student: Student,
    answers: Annotated[
        Json[list[AnswerInput]],
        Form(
            description='逐题 JSON 数组，例如 [{"question_id":1,"answer_text":"答案"}]，空题写 ""',
            json_schema_extra=_answers_as_text,
        ),
    ],
    confirmed: Annotated[bool, Form(description="测试交卷时必须确认，锁定后无法修改")] = False,
    file: Annotated[UploadFile | None, File(description="仅作业可选")] = None,
) -> SubmissionInfo:
    return submissions.submit(
        db,
        student,
        id,
        answers,
        confirmed,
        file.file if file else None,
        file.filename if file else None,
    )


@router.get(
    "/assignments/{id}/submissions/me", summary="学生查看自己的答卷，成绩公布前不返回评分"
)
def mine(id: ResourceId, db: Database, student: Student) -> SubmissionInfo:
    return submissions.mine(db, student, id)


@router.get("/assignments/{id}/submissions", summary="任课教师按班核对提交状态")
def roster(
    id: ResourceId, db: Database, teacher: Teacher, class_id: ResourceId | None = None
) -> list[RosterEntry]:
    return submissions.roster(db, teacher, id, class_id)


@router.get("/submissions/{id}", summary="任课教师查看答卷与逐题评分")
def detail(id: ResourceId, db: Database, teacher: Teacher) -> SubmissionInfo:
    return submissions.detail(db, teacher, id)


@router.get(
    "/submissions/{id}/attachment",
    summary="提交人或任课教师下载作业附件",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
def download(id: ResourceId, db: Database, user: Participant) -> FileResponse:
    path, name = submissions.attachment(db, user, id)
    return FileResponse(
        path,
        filename=name,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.post("/submissions/{id}/grade", summary="任课教师逐题评分，公布前可重新批改")
def grade(
    id: ResourceId, scores: list[ScoreInput], db: Database, teacher: Teacher
) -> SubmissionInfo:
    return submissions.grade(db, teacher, id, scores)


@router.post(
    "/assignments/{id}/publish-grades", status_code=204, summary="公布并锁定全任务成绩"
)
def publish_grades(id: ResourceId, db: Database, teacher: Teacher) -> None:
    submissions.publish_grades(db, teacher, id)


@router.get("/students/me/grades", summary="学生查询本人已公布的总分和逐题成绩")
def my_grades(db: Database, student: Student) -> list[StudentGrade]:
    return submissions.grades(db, student)


@router.get("/assignments/{id}/grades", summary="任课教师按班查看成绩与未交、待批改状态")
def grades(
    id: ResourceId, db: Database, teacher: Teacher, class_id: ResourceId | None = None
) -> list[GradeEntry]:
    return submissions.roster(db, teacher, id, class_id)
