"""Import every mapped class so Alembic sees all tables in Base.metadata."""

from app.models.courses import Class, Course, CourseClass, CourseMaterial, Enrollment, User
from app.models.assignments import Assignment, Question, Submission, SubmissionAnswer

__all__ = [
    "Assignment",
    "Class",
    "Course",
    "CourseClass",
    "CourseMaterial",
    "Enrollment",
    "Question",
    "Submission",
    "SubmissionAnswer",
    "User",
]
