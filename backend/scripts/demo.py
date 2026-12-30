"""Populate historical coursework once, in the same transaction as the accounts."""

from datetime import datetime, timedelta
from random import Random

from sqlalchemy.orm import Session

from app.models import Assignment, Question, Submission, User
from app.repositories import assignments, courses, submissions
from app.services import common
from scripts import demo_data as data

SEED = 570
FULL_WEIGHTS = (70, 55, 60, 45, 35)


def _already_seeded(db: Session, teacher: User, name: str, tasks: tuple[data.Task, ...]) -> bool:
    # A teacher can rename a course, but cannot edit its published task titles.
    titles = {spec.title for spec in tasks}
    matches = courses.matching_courses(db, teacher.id, name, titles)
    if not matches:
        return False
    if (
        len(matches) == len(titles)
        and {title for _, title in matches} == titles
        and len({course_id for course_id, _ in matches}) == 1
    ):
        return True
    raise ValueError(f"Conflicting demo course or task titles for {teacher.username}.")


def _paper(
    db: Session, spec: data.Task, task: Assignment, items: list[Question], student: User
) -> None:
    # Use a separate stream per paper so database IDs and insertion order never affect scores.
    rng = Random(f"{SEED}:{spec.code}:{student.username}")
    texts, scores = {}, {}
    for item, (_, first, second), weight in zip(items, spec.questions, FULL_WEIGHTS, strict=True):
        parts = rng.choices((2, 1, 0), weights=(weight, 25, 75 - weight))[0]
        texts[item.id] = "；".join((first, second)[:parts])
        scores[item.id] = parts * 10

    paper = Submission(
        assignment_id=task.id,
        student_id=student.id,
        submitted_at=task.starts_at + timedelta(minutes=rng.randint(5, 50)),
    )
    submissions.save_answers(db, paper, texts)
    if spec.graded:
        for answer, question in submissions.answers(db, paper.id):
            answer.score = scores[question.id]
            answer.is_correct = answer.score == question.max_score
        paper.total_score = submissions.sum_scores(db, paper.id)
        paper.graded_at = task.ends_at + timedelta(hours=1)
        paper.status = "graded"


def _task(
    db: Session, spec: data.Task, course_id: int, people: dict[str, User], now: datetime
) -> None:
    start = now + timedelta(days=spec.start_day)
    end = now + timedelta(days=spec.end_day)
    task = Assignment(
        course_id=course_id,
        target_class_id=people["student1"].class_id if spec.first_class_only else None,
        type=spec.kind,
        title=spec.title,
        starts_at=start,
        ends_at=end,
        published_at=start,
        grades_published_at=end + timedelta(hours=2) if spec.graded else None,
    )
    items = [
        Question(position=i, content=prompt, knowledge_point=topic, max_score=20)
        for i, (topic, (prompt, _, _)) in enumerate(
            zip(data.TOPICS, spec.questions, strict=True), 1
        )
    ]
    assignments.save(db, task, items)
    for username in spec.students:
        _paper(db, spec, task, items, people[username])


def seed_courses(db: Session, people: dict[str, User]) -> dict[str, int]:
    now = common.now().replace(microsecond=0)
    added = dict(courses=0, enrollments=0, assignments=0, submissions=0)
    for teacher, name, roster, tasks in (
        (people["teacher1"], data.MAIN, data.FIRST + data.SECOND[:-1], data.MAIN_TASKS),
        (people["teacher2"], data.CONTROL, ("student1",), data.CONTROL_TASKS),
    ):
        if _already_seeded(db, teacher, name, tasks):
            continue
        course = courses.create_course(db, name, teacher.id)
        courses.add_classes(db, course.id, {people[key].class_id for key in roster})
        for key in roster:
            courses.enroll(db, course.id, people[key], now - timedelta(days=35))
        for spec in tasks:
            _task(db, spec, course.id, people, now)
        added["courses"] += 1
        added["enrollments"] += len(roster)
        added["assignments"] += len(tasks)
        added["submissions"] += sum(len(spec.students) for spec in tasks)
    return added
