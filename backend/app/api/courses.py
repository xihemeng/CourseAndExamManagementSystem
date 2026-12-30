from fastapi import APIRouter

from app.api.deps import Database, Participant, Student, Teacher
from app.schemas.courses import (
    ClassInfo,
    CourseCreate,
    CourseInfo,
    CourseUpdate,
    EnrolledStudent,
    ResourceId,
)
from app.services import courses

router = APIRouter(tags=["课程与选课"])


@router.get("/classes", summary="教师查看开课可选班级")
def classes(db: Database, teacher: Teacher) -> list[ClassInfo]:
    return courses.classes(db)


@router.post("/courses", status_code=201, summary="教师建课并绑定班级")
def create_course(data: CourseCreate, db: Database, teacher: Teacher) -> CourseInfo:
    return courses.create(db, teacher, data)


@router.patch("/courses/{id}", summary="任课教师改名或增加开课班级")
def update_course(id: ResourceId, data: CourseUpdate, db: Database, teacher: Teacher) -> CourseInfo:
    return courses.update(db, teacher, id, data)


@router.get("/courses", summary="查看本人任教或面向本班的课程")
def list_courses(db: Database, user: Participant) -> list[CourseInfo]:
    return courses.list_courses(db, user)


@router.post("/courses/{id}/enroll", status_code=201, summary="学生按本人班级选课")
def enroll(id: ResourceId, db: Database, student: Student) -> EnrolledStudent:
    return courses.enroll(db, student, id)


@router.get("/courses/{id}/students", summary="任课教师按班查询选课名单")
def students(
    id: ResourceId, db: Database, teacher: Teacher, class_id: ResourceId | None = None
) -> list[EnrolledStudent]:
    return courses.students(db, teacher, id, class_id)
