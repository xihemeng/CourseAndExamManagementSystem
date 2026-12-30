from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.assignments import TaskType

Rate = Annotated[float, Field(ge=0, le=1)]


class QuestionAnalysis(BaseModel):
    question_id: int
    position: int
    knowledge_point: str
    max_score: float
    answer_count: int = Field(description="已批改人数，含交卷后评为零分的空题")
    correct_count: int = Field(description="本题满分人数")
    avg_score: float | None = Field(description="本题平均得分，无已批改答案时为 null")
    correct_rate: Rate | None = Field(description="满分人数占比，0～1，无已批改答案时为 null")
    discrimination: float | None = Field(
        ge=-1, le=1,
        description="高分组减低分组的正确率差，-1～1。两端各取 27% 向下取整，组空或切分同分时为 null",
    )


class KnowledgePointStats(BaseModel):
    knowledge_point: str
    answer_count: int = Field(description="该知识点的已批改逐题记录数")
    correct_count: int = Field(description="其中得满分的记录数")
    correct_rate: Rate = Field(description="满分记录数除以已批改记录数，0～1，1 表示 100%")


class TrendEntry(BaseModel):
    assignment_id: int
    title: str
    type: TaskType
    starts_at: datetime
    total_score: float
    max_score: float
    score_rate: Rate = Field(description="总分除以任务满分，0～1，1 表示 100%")


class StudentAnalysis(BaseModel):
    course_id: int
    knowledge_points: list[KnowledgePointStats] = Field(description="仅含本人已公布的成绩，无样本时为空数组")
    trend: list[TrendEntry] = Field(description="按任务开始时间、任务 ID 升序，无样本时为空数组")


class ScoreBand(BaseModel):
    range: str = Field(description="未取整的得分百分比区间，单位为 %，最后一段包含 100%")
    count: int = Field(description="此区间的已批改人数")


class ClassAnalysis(BaseModel):
    course_id: int
    class_id: int
    assignment_id: int
    required_count: int = Field(description="实际截止时间前已选课的应交人数")
    missing_count: int = Field(description="未交人数")
    pending_count: int = Field(description="已交但待批改人数")
    graded_count: int = Field(description="已批改人数")
    avg_score: float | None = Field(description="已批改答卷的平均总分，无已批改答卷时为 null")
    score_distribution: list[ScoreBand] = Field(description="按 0、60、70、80、90、100% 分为五段")
    weak_knowledge_points: list[KnowledgePointStats] = Field(
        description="按正确率由低到高取前 5 项，同率按知识点名称排序，无样本时为空数组"
    )
