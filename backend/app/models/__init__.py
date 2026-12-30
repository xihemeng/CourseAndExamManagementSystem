"""Import every mapped class so Alembic sees all tables in Base.metadata."""

from app.models.courses import Class, Course, CourseClass, CourseMaterial, Enrollment, User
from app.models.assignments import Assignment, Question, Submission, SubmissionAnswer
from app.models.rag import Conversation, CourseState, Document, DocumentVersion, Turn, TurnSource

__all__ = [
    "Assignment",
    "Class",
    "Course",
    "CourseClass",
    "CourseMaterial",
    "CourseState",
    "Conversation",
    "Document",
    "DocumentVersion",
    "Turn",
    "TurnSource",
    "Enrollment",
    "Question",
    "Submission",
    "SubmissionAnswer",
    "User",
]
