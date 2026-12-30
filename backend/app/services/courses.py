from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, NotFound, UnknownClass
from app.models import Course, Enrollment, User
from app.repositories import courses as repo
from app.schemas.courses import ClassInfo, CourseCreate, CourseInfo, CourseUpdate, EnrolledStudent
from app.services import common


def classes(db: Session) -> list[ClassInfo]:
    return [ClassInfo.model_validate(row) for row in repo.list_classes(db)]


def owned_course(db: Session, teacher: User, course_id: int, *, lock: bool = False) -> Course:
    course = repo.get_course(db, course_id, lock=lock)
    if course is None:
        raise NotFound("课程不存在")
    if course.teacher_id != teacher.id:
        raise Forbidden("仅任课教师可以访问该课程")
    return course


def check_class(db: Session, course_id: int, class_id: int | None) -> None:
    if class_id is not None and not repo.offers_class(db, course_id, class_id):
        raise Forbidden("该班级不在课程的开课范围内")


def list_courses(db: Session, user: User, course_id: int | None = None) -> list[CourseInfo]:
    result = {}
    for course, teacher, group, enrollment_id in repo.course_rows(db, user, course_id):
        if course.id not in result:
            result[course.id] = CourseInfo(
                id=course.id,
                name=course.name,
                teacher_id=course.teacher_id,
                teacher_name=teacher,
                classes=[],
                enrolled=enrollment_id is not None if user.role == "student" else None,
            )
        result[course.id].classes.append(ClassInfo.model_validate(group))
    return list(result.values())


def _add_classes(db: Session, course_id: int, class_ids: list[int]) -> None:
    if not class_ids:
        return
    ids = set(class_ids)
    if not ids.issubset(group.id for group in repo.list_classes(db)):
        raise UnknownClass("所选班级不存在")
    repo.add_classes(db, course_id, ids)


def create(db: Session, teacher: User, data: CourseCreate) -> CourseInfo:
    with common.transaction(db):
        course = repo.create_course(db, data.name, teacher.id)
        _add_classes(db, course.id, data.class_ids)
        return list_courses(db, teacher, course.id)[0]


def update(db: Session, teacher: User, course_id: int, data: CourseUpdate) -> CourseInfo:
    with common.transaction(db):
        course = owned_course(db, teacher, course_id, lock=True)
        if data.name is not None:
            course.name = data.name
        _add_classes(db, course.id, data.class_ids)
        return list_courses(db, teacher, course.id)[0]


def student_info(row: Enrollment, student: User) -> EnrolledStudent:
    return EnrolledStudent(
        student_id=student.id,
        username=student.username,
        name=student.name,
        class_id=row.class_id,
        enrolled_at=row.enrolled_at,
    )


def enroll(db: Session, student: User, course_id: int) -> EnrolledStudent:
    with common.transaction(db):
        if repo.get_course(db, course_id) is None:
            raise NotFound("课程不存在")
        check_class(db, course_id, student.class_id)
        row = repo.enroll(db, course_id, student, common.now())
        if row is None:
            raise Conflict("已经选过这门课程")
        return student_info(row, student)


def students(
    db: Session, teacher: User, course_id: int, class_id: int | None
) -> list[EnrolledStudent]:
    owned_course(db, teacher, course_id)
    check_class(db, course_id, class_id)
    return [student_info(row, student) for row, student in repo.students(db, course_id, class_id)]
