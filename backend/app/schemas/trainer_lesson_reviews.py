from datetime import date, time
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class TrainerLessonReviewBase(BaseModel):
    group_id: int
    student_id: int
    lesson_date: date
    start_time: time
    end_time: time
    topic: str = Field(..., min_length=1, max_length=255)
    summary: Optional[str] = Field(None, max_length=10000)
    grade: float = Field(..., ge=0, le=5)


class TrainerLessonReviewCreate(TrainerLessonReviewBase):
    pass


class TrainerLessonReviewResponse(TrainerLessonReviewBase):
    id: int
    trainer_id: int

    model_config = ConfigDict(from_attributes=True)
