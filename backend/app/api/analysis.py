from typing import Annotated

from fastapi import APIRouter, Path, Query

from app.api.deps import Database, Student, Teacher
from app.schemas.analysis import ClassAnalysis, QuestionAnalysis, StudentAnalysis
from app.schemas.courses import ResourceId
from app.services import analysis

router = APIRouter(tags=["教学分析"])
ClassId = Annotated[ResourceId, Query(description="任务面向的开课班级 ID")]


@router.get("/assignments/{id}/analysis/questions", summary="任课教师按班查看逐题表现与区分度")
def questions(
    id: Annotated[ResourceId, Path(description="作业或测试 ID")],
    class_id: ClassId,
    db: Database,
    teacher: Teacher,
) -> list[QuestionAnalysis]:
    return analysis.questions(db, teacher, id, class_id)


@router.get("/students/me/analysis", summary="学生查看本人已公布成绩的知识点正确率和得分趋势")
def personal(
    course_id: Annotated[ResourceId, Query(description="本人已选课程 ID")],
    db: Database,
    student: Student,
) -> StudentAnalysis:
    return analysis.personal(db, student, course_id)


@router.get("/courses/{id}/analysis", summary="任课教师按班和任务查看提交情况、成绩分布和薄弱知识点")
def class_results(
    id: Annotated[ResourceId, Path(description="任教课程 ID")],
    class_id: ClassId,
    assignment_id: Annotated[ResourceId, Query(description="本课程的作业或测试 ID")],
    db: Database,
    teacher: Teacher,
) -> ClassAnalysis:
    return analysis.class_results(db, teacher, id, class_id, assignment_id)
