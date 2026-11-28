from fastapi.testclient import TestClient

from app import app
from checker import validate_schedule
from models import ClassGroup, Course, Preferences, Room, Teacher
from solver import DAYS, solve_timetable


def scenario():
    teachers = [
        Teacher(id="t1", name="Smith", subject=["Math"], available_days=["Mon", "Tue", "Wed"],
                max_hours_per_week=15, unavailable_slots=["Mon-1"]),
        Teacher(id="t2", name="Rao", subject=["Physics", "Math"], available_days=DAYS,
                max_hours_per_week=12),
        Teacher(id="t3", name="Lee", subject=["English"], available_days=["Tue", "Thu", "Fri"],
                max_hours_per_week=10),
    ]
    rooms = [
        Room(id="r1", capacity=30, is_lab=False),
        Room(id="r2", capacity=20, is_lab=False),
        Room(id="lab1", capacity=25, is_lab=True),
    ]
    groups = [ClassGroup(id="g10", name="Grade 10", size=24), ClassGroup(id="g11", name="Grade 11", size=18)]
    courses = [
        Course(id="math10", subject="Math", required_hours=3, requires_lab=False,
               allowed_teachers=["t1"], class_group_id="g10", max_per_day=1),
        Course(id="math11", subject="Math", required_hours=4, requires_lab=False,
               allowed_teachers=["t1", "t2"], class_group_id="g11", max_per_day=1),
        Course(id="phys10", subject="Physics", required_hours=3, requires_lab=True,
               allowed_teachers=["t2"], class_group_id="g10"),
        Course(id="eng10", subject="English", required_hours=3, requires_lab=False,
               allowed_teachers=["t3"], class_group_id="g10"),
    ]
    return teachers, rooms, courses, groups


def test_solved_schedule_passes_checker():
    teachers, rooms, courses, groups = scenario()
    result = solve_timetable(teachers, rooms, courses, groups, Preferences(time_limit_seconds=10))
    assert result["status"] == "success", result
    assert validate_schedule(result["schedule"], teachers, rooms, courses, groups) == []


def test_continuity_keeps_course_with_one_teacher():
    teachers, rooms, courses, groups = scenario()
    prefs = Preferences(continuity_weight=20, balance_weight=0, time_limit_seconds=10)
    result = solve_timetable(teachers, rooms, courses, groups, prefs)
    assert result["status"] == "success", result
    math11_teachers = {s["teacher"] for s in result["schedule"] if s["course"] == "math11"}
    assert len(math11_teachers) == 1


def test_checker_detects_violations():
    teachers, rooms, courses, groups = scenario()
    bad = [
        # t3 doesn't teach Physics and isn't allowed, room isn't a lab, t3 is off on Mon.
        {"course": "phys10", "teacher": "t3", "room": "r1", "day": "Mon", "period": "Period 2"},
        # Same group (g10) and same room in the same slot; r2 is too small for g10.
        {"course": "math10", "teacher": "t1", "room": "r2", "day": "Mon", "period": "Period 2"},
        {"course": "eng10", "teacher": "t2", "room": "r2", "day": "Mon", "period": "Period 2"},
        # Blocked slot for t1.
        {"course": "math10", "teacher": "t1", "room": "r1", "day": "Mon", "period": "Period 1"},
    ]
    joined = "\n".join(validate_schedule(bad, teachers, rooms, courses, groups))
    for expected in [
        "does not teach 'Physics'",
        "not in allowed_teachers",
        "not a lab",
        "not available on Mon",
        "blocked slot Mon-1",
        "holds 20 < group size 24",
        "class group 'g10' is double-booked",
        "room 'r2' is double-booked",
        "sessions on Mon > max 1/day",
        "requires 4h",
    ]:
        assert expected in joined, expected


def test_api_reports_no_violations():
    teachers, rooms, courses, groups = scenario()
    resp = TestClient(app).post("/api/optimize", json={
        "teachers": [t.model_dump() for t in teachers],
        "rooms": [r.model_dump() for r in rooms],
        "courses": [c.model_dump() for c in courses],
        "class_groups": [g.model_dump() for g in groups],
        "preferences": {"time_limit_seconds": 10},
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["violations"] == []
