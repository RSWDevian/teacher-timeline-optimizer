from typing import List

from pydantic import BaseModel, Field, model_validator

DEFAULT_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]


class Teacher(BaseModel):
    id: str
    name: str
    subject: List[str]
    available_days: List[str]
    max_hours_per_week: int = Field(ge=0)


class Room(BaseModel):
    id: str
    capacity: int = Field(ge=0)
    is_lab: bool


class Course(BaseModel):
    id: str
    subject: str
    required_hours: int = Field(ge=0)
    requires_lab: bool
    # Empty list means "any teacher who teaches the subject".
    allowed_teachers: List[str] = []
    num_students: int = Field(default=0, ge=0)
    max_sessions_per_day: int = Field(default=1, ge=1)


class OptimizeRequest(BaseModel):
    teachers: List[Teacher]
    rooms: List[Room]
    courses: List[Course]
    days: List[str] = Field(default_factory=lambda: list(DEFAULT_DAYS), min_length=1)
    periods_per_day: int = Field(default=4, ge=1, le=24)
    time_limit_s: float = Field(default=10.0, gt=0, le=120)

    @model_validator(mode="after")
    def _check_references(self):
        errors = []
        for label, items in (("teacher", self.teachers), ("room", self.rooms), ("course", self.courses)):
            seen = set()
            for item in items:
                if item.id in seen:
                    errors.append(f"duplicate {label} id '{item.id}'")
                seen.add(item.id)
        if len(set(self.days)) != len(self.days):
            errors.append("duplicate entries in 'days'")

        teacher_ids = {t.id for t in self.teachers}
        day_set = set(self.days)
        for c in self.courses:
            for t in c.allowed_teachers:
                if t not in teacher_ids:
                    errors.append(f"course '{c.id}' lists unknown teacher '{t}'")
        for t in self.teachers:
            for d in t.available_days:
                if d not in day_set:
                    errors.append(f"teacher '{t.id}' has unknown day '{d}' (valid: {', '.join(self.days)})")
        if errors:
            raise ValueError("; ".join(errors))
        return self
