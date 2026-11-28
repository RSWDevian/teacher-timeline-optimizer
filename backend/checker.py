"""Independent schedule checker.

Re-checks every hard constraint directly on a returned schedule without using
the solver model. An empty result means the schedule is valid; anything else
points to a solver bug (or a hand-edited schedule).
"""
from collections import Counter, defaultdict


def validate_schedule(schedule, teachers, rooms, courses, days, periods):
    violations = []
    teacher_by_id = {t.id: t for t in teachers}
    room_by_id = {r.id: r for r in rooms}
    course_by_id = {c.id: c for c in courses}
    day_set = set(days)

    teacher_slot = Counter()
    room_slot = Counter()
    course_slot = Counter()
    teacher_hours = Counter()
    course_hours = Counter()
    course_day = Counter()

    for i, s in enumerate(schedule):
        where = f"entry {i} ({s.get('course')} / {s.get('day')} P{s.get('period')})"
        c = course_by_id.get(s.get("course"))
        t = teacher_by_id.get(s.get("teacher"))
        r = room_by_id.get(s.get("room"))
        day, period = s.get("day"), s.get("period")

        if c is None:
            violations.append(f"{where}: unknown course '{s.get('course')}'")
        if t is None:
            violations.append(f"{where}: unknown teacher '{s.get('teacher')}'")
        if r is None:
            violations.append(f"{where}: unknown room '{s.get('room')}'")
        if day not in day_set:
            violations.append(f"{where}: unknown day '{day}'")
        if not isinstance(period, int) or not 1 <= period <= periods:
            violations.append(f"{where}: period {period!r} outside 1..{periods}")
        if c is None or t is None or r is None:
            continue

        if c.allowed_teachers and t.id not in c.allowed_teachers:
            violations.append(f"{where}: teacher '{t.id}' is not in allowed_teachers {c.allowed_teachers}")
        if c.subject not in t.subject:
            violations.append(f"{where}: teacher '{t.id}' does not teach '{c.subject}'")
        if day not in t.available_days:
            violations.append(f"{where}: teacher '{t.id}' is not available on {day}")
        if c.requires_lab and not r.is_lab:
            violations.append(f"{where}: course needs a lab but room '{r.id}' is not a lab")
        if r.capacity < c.num_students:
            violations.append(f"{where}: room '{r.id}' holds {r.capacity} < {c.num_students} students")

        teacher_slot[(t.id, day, period)] += 1
        room_slot[(r.id, day, period)] += 1
        course_slot[(c.id, day, period)] += 1
        teacher_hours[t.id] += 1
        course_hours[c.id] += 1
        course_day[(c.id, day)] += 1

    for label, counter in (("teacher", teacher_slot), ("room", room_slot), ("course", course_slot)):
        for (key, day, period), n in counter.items():
            if n > 1:
                violations.append(f"{label} '{key}' is double-booked on {day} P{period} ({n} entries)")

    for t in teachers:
        if teacher_hours[t.id] > t.max_hours_per_week:
            violations.append(
                f"teacher '{t.id}' teaches {teacher_hours[t.id]}h > max {t.max_hours_per_week}h"
            )
    for c in courses:
        if course_hours[c.id] != c.required_hours:
            violations.append(
                f"course '{c.id}' scheduled {course_hours[c.id]}h, requires {c.required_hours}h"
            )
    for (cid, day), n in course_day.items():
        cap = course_by_id[cid].max_sessions_per_day
        if n > cap:
            violations.append(f"course '{cid}' has {n} sessions on {day} > max {cap}/day")

    return violations
