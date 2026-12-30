from sqlalchemy.dialects.postgresql import MultiRange, Range
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Forbidden, InvalidInput, NotFound, UnknownClass
from app.models import Course, Enrollment, User
from app.repositories import courses as repo
from app.repositories import users
from app.schemas.courses import (
    ClassCreate,
    ClassInfo,
    ClassOverview,
    ClassRename,
    CourseCreate,
    CourseInfo,
    CourseUpdate,
    EnrolledStudent,
    RosterChange,
    RosterStudent,
)
from app.services import common


def classes(db: Session) -> list[ClassInfo]:
    return [ClassInfo.model_validate(row) for row in repo.list_classes(db)]


def class_overview(db: Session) -> list[ClassOverview]:
    return [
        ClassOverview(id=g.id, code=g.code, name=g.name, student_count=n, course_count=m)
        for g, n, m in repo.class_overview(db)
    ]


def create_class(db: Session, data: ClassCreate) -> ClassInfo:
    with common.transaction(db):
        group = repo.create_class(db, data.code, data.name)
        if group is None:
            raise Conflict("班级代码已存在")
        return ClassInfo.model_validate(group)


def rename_class(db: Session, class_id: int, data: ClassRename) -> ClassInfo:
    with common.transaction(db):
        group = repo.class_for_update(db, class_id)
        if group is None:
            raise NotFound("班级不存在")
        group.name = data.name
        return ClassInfo.model_validate(group)


def delete_class(db: Session, class_id: int) -> None:
    with common.transaction(db):
        group = repo.class_for_update(db, class_id)
        if group is None:
            raise NotFound("班级不存在")
        if repo.class_in_use(db, class_id):
            raise Conflict("班级已有学生或关联课程，无法删除")
        db.delete(group)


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
            if repo.enrollment(db, course_id, student.id) is None:
                raise Forbidden("已退课，请联系管理员恢复选课")
            raise Conflict("已经选过这门课程")
        return student_info(row, student)


def students(
    db: Session, teacher: User, course_id: int, class_id: int | None
) -> list[EnrolledStudent]:
    owned_course(db, teacher, course_id)
    check_class(db, course_id, class_id)
    return [
        student_info(row, student) for row, student in repo.students(db, course_id, class_id)
    ]


def roster(db: Session, course_id: int) -> list[RosterStudent]:
    if repo.get_course(db, course_id) is None:
        raise NotFound("课程不存在")
    return [
        RosterStudent(
            student_id=u.id,
            username=u.username,
            name=u.name,
            class_id=u.class_id,
            is_active=u.is_active,
            status="available"
            if row is None
            else "withdrawn"
            if row.withdrawn_at
            else "enrolled",
        )
        for u, row in repo.eligible_students(db, course_id)
    ]


def change_roster(db: Session, course_id: int, student_id: int, data: RosterChange) -> None:
    with common.transaction(db):
        if repo.get_course(db, course_id) is None:
            raise NotFound("课程不存在")
        user = users.lock_user(db, student_id)
        if user is None or user.role != "student":
            raise NotFound("学生不存在")
        check_class(db, course_id, user.class_id)
        if not user.is_active and data.action != "withdraw":
            raise InvalidInput("请先启用学生账号")
        row = repo.enrollment(db, course_id, user.id, lock=True, include_withdrawn=True)
        now = common.now()
        if data.action == "add" and row is None:
            if repo.enroll(db, course_id, user, now) is not None:
                return
        elif data.action == "withdraw" and row and row.withdrawn_at is None:
            row.withdrawn_at = now
            return
        elif data.action == "restore" and row and row.withdrawn_at is not None:
            if now > row.withdrawn_at:
                row.absences = MultiRange(
                    [*row.absences, Range(row.withdrawn_at, now, bounds="(]")]
                )
            row.withdrawn_at = None
            return
        raise Conflict("选课状态已变化，请核对名单后再操作")
