# Teacher Timetable Optimizer

Builds a weekly school timetable with Google OR-Tools CP-SAT, served by FastAPI, with a small web UI.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate   # Python 3.11+ (tested on 3.14)
pip install -r requirements.txt
cd backend && uvicorn app:app --reload
```

Open http://127.0.0.1:8000/, edit the sample JSON and click **Generate Schedule**.

## Tests

```bash
python -m pytest -q tests
```

## API

`POST /api/optimize`

```json
{
  "teachers": [{"id": "t1", "name": "Smith", "subject": ["Math"], "available_days": ["Mon", "Tue"], "max_hours_per_week": 15}],
  "rooms":    [{"id": "r1", "capacity": 30, "is_lab": false}],
  "courses":  [{"id": "c1", "subject": "Math", "required_hours": 2, "requires_lab": false,
                "allowed_teachers": ["t1"], "num_students": 25, "max_sessions_per_day": 1}],
  "days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
  "periods_per_day": 4,
  "time_limit_s": 10
}
```

`days`, `periods_per_day`, `time_limit_s`, `allowed_teachers` (empty = any teacher of the subject),
`num_students` and `max_sessions_per_day` are optional.

The response has `status` (`success` / `infeasible` / `error`), `schedule` (entries with `course`,
`teacher`, `room`, `day`, `period`), `reasons` when there's no schedule, `teacher_hours`, and
`violations` from the independent checker (always `[]` for a correct solver). Invalid input such as
duplicate ids, unknown teacher ids or unknown day names returns HTTP 422.

## Constraints

Hard:
- A teacher, a room and a course can each be in at most one place per slot.
- Each course gets exactly `required_hours` sessions, at most `max_sessions_per_day` per day.
- The teacher must teach the course's subject and be in `allowed_teachers` (if given).
- The teacher must be available that day and stay within `max_hours_per_week`.
- Lab courses go in lab rooms, and the room capacity must be at least `num_students`.

Soft (minimised): the number of teachers per course, then the gap between the busiest and least busy teacher.

## Layout

- `backend/models.py`: request models and input validation
- `backend/solver.py`: pre-flight infeasibility checks and the CP-SAT model
- `backend/checker.py`: `validate_schedule`, which re-checks every hard constraint on a returned schedule
- `backend/app.py`: the API, which also serves `frontend/`
- `tests/`: pytest suite
