from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Assignment, Class, Course, CourseClass, Enrollment, User


def list_classes(db: Session) -> list[Class]:
    return list(db.scalars(select(Class).order_by(Class.code)))


def class_overview(db: Session):
    students = select(func.count()).select_from(User).where(User.class_id == Class.id)
    courses = (
        select(func.count()).select_from(CourseClass).where(CourseClass.class_id == Class.id)
    )
    return db.execute(
        select(Class, students.scalar_subquery(), courses.scalar_subquery()).order_by(
            Class.code
        )
    )


def create_class(db: Session, code: str, name: str) -> Class | None:
    return db.scalar(
        insert(Class)
        .values(code=code, name=name)
        .on_conflict_do_nothing(index_elements=[Class.code])
        .returning(Class)
    )


def class_for_update(db: Session, class_id: int) -> Class | None:
    return db.get(Class, class_id, with_for_update=True, populate_existing=True)


def class_in_use(db: Session, class_id: int) -> bool:
    return bool(
        db.scalar(
            select(
                or_(
                    select(User.id).where(User.class_id == class_id).exists(),
                    select(CourseClass.course_id)
                    .where(CourseClass.class_id == class_id)
                    .exists(),
                )
            )
        )
    )


def get_course(db: Session, course_id: int, *, lock: bool = False) -> Course | None:
    return db.get(Course, course_id, with_for_update=lock)


def matching_courses(db: Session, teacher_id: int, name: str, titles: set[str]):
    """Match by name or published title, including courses without a class or task."""
    return db.execute(
        select(Course.id, Assignment.title)
        .outerjoin(
            Assignment,
            and_(
                Assignment.course_id == Course.id,
                Assignment.published_at.is_not(None),
                Assignment.title.in_(titles),
            ),
        )
        .where(
            Course.teacher_id == teacher_id,
            or_(Course.name == name, Assignment.id.is_not(None)),
        )
    ).all()


def offers_class(db: Session, course_id: int, class_id: int) -> bool:
    return db.get(CourseClass, (course_id, class_id)) is not None


def create_course(db: Session, name: str, teacher_id: int) -> Course:
    course = Course(name=name, teacher_id=teacher_id)
    db.add(course)
    db.flush()
    return course


def add_classes(db: Session, course_id: int, class_ids: set[int]) -> None:
    db.execute(
        insert(CourseClass)
        .values([{"course_id": course_id, "class_id": cid} for cid in sorted(class_ids)])
        .on_conflict_do_nothing()
    )


def course_rows(db: Session, user: User, course_id: int | None):
    query = (
        select(Course, User.name, Class, Enrollment.id)
        .join(User, User.id == Course.teacher_id)
        .join(CourseClass, CourseClass.course_id == Course.id)
        .join(Class, Class.id == CourseClass.class_id)
        .outerjoin(
            Enrollment,
            and_(Enrollment.course_id == Course.id, Enrollment.student_id == user.id),
        )
        .order_by(Course.id, Class.code)
    )
    if user.role == "teacher":
        query = query.where(Course.teacher_id == user.id)
    elif user.role == "student":
        query = query.where(
            CourseClass.class_id == user.class_id, Enrollment.withdrawn_at.is_(None)
        )
    elif user.role != "admin":
        raise ValueError("Invalid course viewer")
    if course_id is not None:
        query = query.where(Course.id == course_id)
    return db.execute(query).all()


def enroll(db: Session, course_id: int, student: User, when: datetime) -> Enrollment | None:
    return db.scalar(
        insert(Enrollment)
        .values(
            course_id=course_id,
            student_id=student.id,
            class_id=student.class_id,
            enrolled_at=when,
        )
        .on_conflict_do_nothing(index_elements=[Enrollment.course_id, Enrollment.student_id])
        .returning(Enrollment)
    )


def enrollment(
    db: Session,
    course_id: int,
    student_id: int,
    *,
    lock: bool = False,
    include_withdrawn: bool = False,
) -> Enrollment | None:
    query = select(Enrollment).filter_by(course_id=course_id, student_id=student_id)
    if not include_withdrawn:
        query = query.where(Enrollment.withdrawn_at.is_(None))
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def students(db: Session, course_id: int, class_id: int | None):
    query = (
        select(Enrollment, User)
        .join(User, User.id == Enrollment.student_id)
        .where(Enrollment.course_id == course_id, Enrollment.withdrawn_at.is_(None))
        .order_by(Enrollment.class_id, User.username)
    )
    if class_id is not None:
        query = query.where(Enrollment.class_id == class_id)
    return db.execute(query).all()


def eligible_students(db: Session, course_id: int):
    return db.execute(
        select(User, Enrollment)
        .join(CourseClass, CourseClass.class_id == User.class_id)
        .outerjoin(
            Enrollment,
            and_(Enrollment.student_id == User.id, Enrollment.course_id == course_id),
        )
        .where(CourseClass.course_id == course_id, User.role == "student")
        .order_by(User.class_id, User.username)
    )
