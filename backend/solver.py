from collections import defaultdict

from ortools.sat.python import cp_model

from models import DEFAULT_DAYS

# Objective weights: using an extra teacher for a course is worse than a
# one-hour imbalance in teacher load.
EXTRA_TEACHER_WEIGHT = 10
LOAD_BALANCE_WEIGHT = 1


def eligible_pairs(teachers, rooms, courses):
    """Return {course_id: (eligible teacher ids, eligible room ids)}."""
    result = {}
    for c in courses:
        ts = [
            t.id for t in teachers
            if c.subject in t.subject and (not c.allowed_teachers or t.id in c.allowed_teachers)
        ]
        rs = [
            r.id for r in rooms
            if (r.is_lab or not c.requires_lab) and r.capacity >= c.num_students
        ]
        result[c.id] = (ts, rs)
    return result


def preflight(teachers, rooms, courses, days, periods):
    """Cheap checks that explain the most common reasons a problem is infeasible."""
    reasons = []
    teacher_by_id = {t.id: t for t in teachers}
    elig = eligible_pairs(teachers, rooms, courses)

    for c in courses:
        if c.required_hours == 0:
            continue
        ts, rs = elig[c.id]
        if not ts:
            reasons.append(
                f"Course '{c.id}' ({c.subject}) has no eligible teacher "
                f"(needs subject '{c.subject}'"
                + (f" and one of {c.allowed_teachers}" if c.allowed_teachers else "") + ")."
            )
        if not rs:
            need = []
            if c.requires_lab:
                need.append("a lab")
            if c.num_students:
                need.append(f"capacity >= {c.num_students}")
            reasons.append(f"Course '{c.id}' has no eligible room (needs {' and '.join(need) or 'a room'}).")
        if not ts or not rs:
            continue

        teach_days = {d for t in ts for d in teacher_by_id[t].available_days}
        max_slots = len(teach_days) * min(periods, c.max_sessions_per_day)
        if c.required_hours > max_slots:
            reasons.append(
                f"Course '{c.id}' needs {c.required_hours} hours but at most {max_slots} fit "
                f"({len(teach_days)} teaching day(s) x {min(periods, c.max_sessions_per_day)} session(s)/day)."
            )
        cap = sum(teacher_by_id[t].max_hours_per_week for t in ts)
        if c.required_hours > cap:
            reasons.append(
                f"Course '{c.id}' needs {c.required_hours} hours but its eligible teachers "
                f"{ts} have only {cap} weekly hours combined."
            )

    total = sum(c.required_hours for c in courses)
    room_slots = len(rooms) * len(days) * periods
    if total > room_slots:
        reasons.append(f"Courses need {total} hours in total but rooms offer only {room_slots} slots.")
    return reasons


def solve_timetable(teachers, rooms, courses, days=None, periods_per_day=4, time_limit_s=10.0):
    days = list(days or DEFAULT_DAYS)
    periods = periods_per_day
    base = {"days": days, "periods": periods}

    reasons = preflight(teachers, rooms, courses, days, periods)
    if reasons:
        return {**base, "status": "infeasible", "reasons": reasons, "schedule": []}

    model = cp_model.CpModel()
    teacher_by_id = {t.id: t for t in teachers}
    elig = eligible_pairs(teachers, rooms, courses)

    # Variables exist only for valid (course, teacher, room) triples on days the
    # teacher is available, so eligibility, labs, capacity and availability are
    # enforced by construction.
    x = {}
    for c in courses:
        if c.required_hours == 0:
            continue
        ts, rs = elig[c.id]
        for t in ts:
            avail = set(teacher_by_id[t].available_days)
            for r in rs:
                for di, d in enumerate(days):
                    if d not in avail:
                        continue
                    for p in range(periods):
                        x[(c.id, t, r, di, p)] = model.NewBoolVar(f"x_{c.id}_{t}_{r}_{di}_{p}")

    by_teacher_slot = defaultdict(list)
    by_room_slot = defaultdict(list)
    by_course_slot = defaultdict(list)
    by_course = defaultdict(list)
    by_course_day = defaultdict(list)
    by_teacher = defaultdict(list)
    by_course_teacher = defaultdict(list)
    for (c, t, r, di, p), v in x.items():
        by_teacher_slot[(t, di, p)].append(v)
        by_room_slot[(r, di, p)].append(v)
        by_course_slot[(c, di, p)].append(v)
        by_course[c].append(v)
        by_course_day[(c, di)].append(v)
        by_teacher[t].append(v)
        by_course_teacher[(c, t)].append(v)

    # Hard constraints.
    for vs in by_teacher_slot.values():
        model.AddAtMostOne(vs)
    for vs in by_room_slot.values():
        model.AddAtMostOne(vs)
    for vs in by_course_slot.values():
        model.AddAtMostOne(vs)
    for c in courses:
        if c.required_hours == 0:
            continue
        model.Add(sum(by_course[c.id]) == c.required_hours)
        for di in range(len(days)):
            vs = by_course_day.get((c.id, di))
            if vs:
                model.Add(sum(vs) <= c.max_sessions_per_day)
    loads = {}
    for t in teachers:
        load = model.NewIntVar(0, t.max_hours_per_week, f"load_{t.id}")
        model.Add(load == sum(by_teacher.get(t.id, [])))
        loads[t.id] = load

    # Soft objective: few teachers per course, balanced teacher load.
    objective = []
    for (c, t), vs in by_course_teacher.items():
        used = model.NewBoolVar(f"uses_{c}_{t}")
        model.AddMaxEquality(used, vs)
        objective.append(EXTRA_TEACHER_WEIGHT * used)
    busy = [loads[t] for t in loads if by_teacher.get(t)]
    if len(busy) > 1:
        hi = model.NewIntVar(0, max(t.max_hours_per_week for t in teachers), "load_max")
        lo = model.NewIntVar(0, max(t.max_hours_per_week for t in teachers), "load_min")
        model.AddMaxEquality(hi, busy)
        model.AddMinEquality(lo, busy)
        objective.append(LOAD_BALANCE_WEIGHT * (hi - lo))
    if objective:
        model.Minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_workers = 8
    status = solver.Solve(model)
    status_name = solver.StatusName(status)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule = [
            {"course": c, "teacher": t, "room": r, "day": days[di], "period": p + 1}
            for (c, t, r, di, p), v in x.items()
            if solver.Value(v)
        ]
        schedule.sort(key=lambda s: (days.index(s["day"]), s["period"], s["room"]))
        return {
            **base,
            "status": "success",
            "solver_status": status_name,
            "schedule": schedule,
            "objective_value": solver.ObjectiveValue() if objective else None,
            "teacher_hours": {t: solver.Value(v) for t, v in loads.items()},
        }
    if status == cp_model.INFEASIBLE:
        return {
            **base,
            "status": "infeasible",
            "solver_status": status_name,
            "reasons": [
                "No schedule satisfies all constraints together (e.g. teachers, rooms or "
                "time slots are over-subscribed when courses compete for them)."
            ],
            "schedule": [],
        }
    return {
        **base,
        "status": "error",
        "solver_status": status_name,
        "reasons": [f"Solver stopped without a solution ({status_name}); try a longer time limit."],
        "schedule": [],
    }
