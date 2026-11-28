"""Independent schedule checker.

Re-checks every hard constraint directly on a returned schedule without using
the solver model. An empty result means the schedule is valid; anything else
points to a solver bug (or a hand-edited schedule).

Schedule entries use the solver's output format:
    {"course", "teacher", "room", "class_group", "day": "Mon", "period": "Period 1"}
"""
from collections import Counter

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
NUM_PERIODS = 4


def _period_number(value):
    if isinstance(value, int):
        return value
    try:
        return int(str(value).replace("Period", "").strip())
    except ValueError:
        return None


def validate_schedule(schedule, teachers, rooms, courses, class_groups=None,
                      days=DAYS, num_periods=NUM_PERIODS):
    violations = []
    teacher_by_id = {t.id: t for t in teachers}
    room_by_id = {r.id: r for r in rooms}
    course_by_id = {c.id: c for c in courses}
    group_by_id = {g.id: g for g in (class_groups or [])}

    teacher_slot, room_slot, group_slot = Counter(), Counter(), Counter()
    teacher_hours, course_hours, course_day = Counter(), Counter(), Counter()

    for i, s in enumerate(schedule):
        day = s.get("day")
        period = _period_number(s.get("period"))
        where = f"entry {i} ({s.get('course')} {day} P{period})"
        c = course_by_id.get(s.get("course"))
        t = teacher_by_id.get(s.get("teacher"))
        r = room_by_id.get(s.get("room"))

        if c is None:
            violations.append(f"{where}: unknown course '{s.get('course')}'")
        if t is None:
            violations.append(f"{where}: unknown teacher '{s.get('teacher')}'")
        if r is None:
            violations.append(f"{where}: unknown room '{s.get('room')}'")
        if day not in days:
            violations.append(f"{where}: unknown day '{day}'")
        if period is None or not 1 <= period <= num_periods:
            violations.append(f"{where}: period {s.get('period')!r} outside 1..{num_periods}")
        if c is None or t is None or r is None:
            continue

        if t.id not in c.allowed_teachers:
            violations.append(f"{where}: teacher '{t.id}' is not in allowed_teachers {c.allowed_teachers}")
        if c.subject not in t.subject:
            violations.append(f"{where}: teacher '{t.id}' does not teach '{c.subject}'")
        if t.available_days and day not in t.available_days:
            violations.append(f"{where}: teacher '{t.id}' is not available on {day}")
        if f"{day}-{period}" in t.unavailable_slots:
            violations.append(f"{where}: teacher '{t.id}' has blocked slot {day}-{period}")
        if c.requires_lab and not r.is_lab:
            violations.append(f"{where}: course needs a lab but room '{r.id}' is not a lab")
        group = group_by_id.get(c.class_group_id)
        if group is not None and r.capacity < group.size:
            violations.append(f"{where}: room '{r.id}' holds {r.capacity} < group size {group.size}")

        teacher_slot[(t.id, day, period)] += 1
        room_slot[(r.id, day, period)] += 1
        if c.class_group_id:
            group_slot[(c.class_group_id, day, period)] += 1
        teacher_hours[t.id] += 1
        course_hours[c.id] += 1
        course_day[(c.id, day)] += 1

    for label, counter in (("teacher", teacher_slot), ("room", room_slot), ("class group", group_slot)):
        for (key, day, period), n in counter.items():
            if n > 1:
                violations.append(f"{label} '{key}' is double-booked on {day} P{period} ({n} entries)")

    for t in teachers:
        if teacher_hours[t.id] > t.max_hours_per_week:
            violations.append(f"teacher '{t.id}' teaches {teacher_hours[t.id]}h > max {t.max_hours_per_week}h")
    for c in courses:
        if course_hours[c.id] != c.required_hours:
            violations.append(f"course '{c.id}' scheduled {course_hours[c.id]}h, requires {c.required_hours}h")
    for (cid, day), n in course_day.items():
        cap = course_by_id[cid].max_per_day
        if cap is not None and n > cap:
            violations.append(f"course '{cid}' has {n} sessions on {day} > max {cap}/day")

    return violations
