import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app import app  # noqa: E402
from checker import validate_schedule  # noqa: E402
from models import DEFAULT_DAYS, Course, OptimizeRequest, Room, Teacher  # noqa: E402
from solver import solve_timetable  # noqa: E402

PERIODS = 4


def sample():
    teachers = [
        Teacher(id="t1", name="Smith", subject=["Math"], available_days=["Mon", "Tue", "Wed"], max_hours_per_week=15),
        Teacher(id="t2", name="Rao", subject=["Physics", "Math"], available_days=DEFAULT_DAYS, max_hours_per_week=12),
        Teacher(id="t3", name="Lee", subject=["English"], available_days=["Tue", "Thu", "Fri"], max_hours_per_week=10),
    ]
    rooms = [
        Room(id="r1", capacity=30, is_lab=False),
        Room(id="r2", capacity=20, is_lab=False),
        Room(id="lab1", capacity=25, is_lab=True),
    ]
    courses = [
        Course(id="math10", subject="Math", required_hours=3, requires_lab=False, allowed_teachers=["t1"], num_students=28),
        Course(id="math11", subject="Math", required_hours=4, requires_lab=False, num_students=18),
        Course(id="phys10", subject="Physics", required_hours=3, requires_lab=True, allowed_teachers=["t2"], num_students=24),
        Course(id="eng10", subject="English", required_hours=3, requires_lab=False, allowed_teachers=["t3"], num_students=30),
    ]
    return teachers, rooms, courses


def solve(teachers, rooms, courses):
    return solve_timetable(teachers, rooms, courses, days=DEFAULT_DAYS, periods_per_day=PERIODS, time_limit_s=10)


def assert_valid(result, teachers, rooms, courses):
    assert result["status"] == "success", result
    assert validate_schedule(result["schedule"], teachers, rooms, courses, DEFAULT_DAYS, PERIODS) == []


def test_feasible_sample_passes_checker():
    teachers, rooms, courses = sample()
    result = solve(teachers, rooms, courses)
    assert_valid(result, teachers, rooms, courses)
    assert len(result["schedule"]) == sum(c.required_hours for c in courses)
    # Lab course is always in the lab; big classes never land in the 20-seat room.
    for s in result["schedule"]:
        if s["course"] == "phys10":
            assert s["room"] == "lab1"
        if s["course"] in ("math10", "eng10"):
            assert s["room"] != "r2"


def test_availability_is_honoured():
    teachers, rooms, courses = sample()
    result = solve(teachers, rooms, courses)
    assert_valid(result, teachers, rooms, courses)
    avail = {t.id: set(t.available_days) for t in teachers}
    for s in result["schedule"]:
        assert s["day"] in avail[s["teacher"]]


def test_one_session_per_day_spreads_hours():
    teachers, rooms, courses = sample()
    result = solve(teachers, rooms, courses)
    days_per_course = {}
    for s in result["schedule"]:
        days_per_course.setdefault(s["course"], []).append(s["day"])
    for c, ds in days_per_course.items():
        assert len(ds) == len(set(ds)), f"{c} has two sessions on one day"


def test_lab_course_without_lab_room_is_infeasible():
    teachers, rooms, courses = sample()
    rooms = [r for r in rooms if not r.is_lab]
    result = solve(teachers, rooms, courses)
    assert result["status"] == "infeasible"
    assert any("phys10" in r and "lab" in r for r in result["reasons"])


def test_teacher_cap_below_required_hours_is_infeasible():
    teachers, rooms, courses = sample()
    teachers[2] = teachers[2].model_copy(update={"max_hours_per_week": 2})
    result = solve(teachers, rooms, courses)
    assert result["status"] == "infeasible"
    assert any("eng10" in r for r in result["reasons"])


def test_competing_courses_infeasible_from_solver():
    # Each course alone fits t1's 4h cap, but together they need 6h. Preflight
    # checks caps per course only, so this is caught by the CP-SAT model itself.
    teachers = [Teacher(id="t1", name="A", subject=["Math"], available_days=DEFAULT_DAYS, max_hours_per_week=4)]
    rooms = [Room(id="r1", capacity=30, is_lab=False)]
    courses = [
        Course(id="a", subject="Math", required_hours=3, requires_lab=False),
        Course(id="b", subject="Math", required_hours=3, requires_lab=False),
    ]
    result = solve(teachers, rooms, courses)
    assert result["status"] == "infeasible"
    assert result["solver_status"] == "INFEASIBLE"


def test_checker_detects_violations():
    teachers, rooms, courses = sample()
    bad = [
        # t3 doesn't teach Physics, phys10 isn't in a lab, t3 isn't free on Mon.
        {"course": "phys10", "teacher": "t3", "room": "r1", "day": "Mon", "period": 1},
        # r1 double-booked in the same slot.
        {"course": "math10", "teacher": "t1", "room": "r1", "day": "Mon", "period": 1},
    ]
    v = validate_schedule(bad, teachers, rooms, courses, DEFAULT_DAYS, PERIODS)
    joined = "\n".join(v)
    assert "does not teach 'Physics'" in joined
    assert "not a lab" in joined
    assert "not available on Mon" in joined
    assert "room 'r1' is double-booked" in joined
    assert "requires 4h" in joined  # math11 never scheduled


@pytest.mark.parametrize(
    "mutate, msg",
    [
        (lambda d: d["teachers"].append(dict(d["teachers"][0])), "duplicate teacher id"),
        (lambda d: d["courses"][0].update(allowed_teachers=["ghost"]), "unknown teacher 'ghost'"),
        (lambda d: d["teachers"][0].update(available_days=["Sun"]), "unknown day 'Sun'"),
    ],
)
def test_request_validation(mutate, msg):
    teachers, rooms, courses = sample()
    data = {
        "teachers": [t.model_dump() for t in teachers],
        "rooms": [r.model_dump() for r in rooms],
        "courses": [c.model_dump() for c in courses],
    }
    mutate(data)
    with pytest.raises(ValueError, match=msg):
        OptimizeRequest(**data)


def test_api_end_to_end():
    teachers, rooms, courses = sample()
    client = TestClient(app)
    resp = client.post("/api/optimize", json={
        "teachers": [t.model_dump() for t in teachers],
        "rooms": [r.model_dump() for r in rooms],
        "courses": [c.model_dump() for c in courses],
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["violations"] == []
    assert body["days"] == DEFAULT_DAYS

    bad = client.post("/api/optimize", json={"teachers": [], "rooms": [], "courses": [{"id": "x"}]})
    assert bad.status_code == 422
