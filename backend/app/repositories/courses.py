from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Assignment, Class, Course, CourseClass, Enrollment, User


def list_classes(db: Session) -> list[Class]:
    return list(db.scalars(select(Class).order_by(Class.code)))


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
            Course.teacher_id == teacher_id, or_(Course.name == name, Assignment.id.is_not(None))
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
    else:
        query = query.where(CourseClass.class_id == user.class_id)
    if course_id is not None:
        query = query.where(Course.id == course_id)
    return db.execute(query).all()


def enroll(db: Session, course_id: int, student: User, when: datetime) -> Enrollment | None:
    return db.scalar(
        insert(Enrollment)
        .values(
            course_id=course_id, student_id=student.id, class_id=student.class_id, enrolled_at=when
        )
        .on_conflict_do_nothing(index_elements=[Enrollment.course_id, Enrollment.student_id])
        .returning(Enrollment)
    )


def enrollment(db: Session, course_id: int, student_id: int, *, lock: bool = False):
    query = select(Enrollment).filter_by(course_id=course_id, student_id=student_id)
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def students(db: Session, course_id: int, class_id: int | None):
    query = (
        select(Enrollment, User)
        .join(User, User.id == Enrollment.student_id)
        .where(Enrollment.course_id == course_id)
        .order_by(Enrollment.class_id, User.username)
    )
    if class_id is not None:
        query = query.where(Enrollment.class_id == class_id)
    return db.execute(query).all()
