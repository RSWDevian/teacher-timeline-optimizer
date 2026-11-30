# Teacher Timetable Optimizer

Automated academic timetabling: given teachers, rooms, class groups, courses and
preferences, a **constraint-programming solver (Google OR-Tools CP-SAT)** computes an
optimized weekly schedule that respects all hard constraints and minimizes a weighted
soft-objective. This repo is the **FastAPI** backend: it exposes the solver and a scenario
database over a REST API.

The web UI (React + Vite + Mantine: scenario CRUD, live optimization, interactive timetable
grid, run comparison) lives in a separate repo, [teacher-timeline-optimizer-frontend](https://github.com/RSWDevian/teacher-timeline-optimizer-frontend), and is
deployed separately. It talks to this API through its `VITE_API_BASE` setting.

## Features

- **Hard constraints** enforced by the solver:
  - teachers, rooms and class groups (students) cannot be double-booked
  - a teacher only teaches subjects they know, and only courses they are assigned to
  - lab courses only in lab rooms with capacity ≥ class-group size
  - teacher weekly-hour limits, availability days and blocked slots (`Mon-1`, `Wed-3`, …)
  - per-course cap on sessions per day
- **Soft objective** (weights configurable in the UI):
  - minimize idle gaps inside a class group's day
  - spread a course's sessions across the week (≤ 1 per day preferred)
  - balance weekly load across teachers
  - keep each course with a single teacher (continuity)
- **Independent checker** — `checker.py` re-validates every hard constraint on
  the returned schedule without using the solver model; `/api/optimize` returns the
  result as `violations` (always `[]` for a correct solver).
- **Infeasibility explanations** — when no schedule exists, the API reports which
  courses conflict (via CP-SAT assumption cores) plus arithmetic pre-checks
  (workload vs. available periods, lab capacity, unknown references).
- **Scenario persistence** — create/save/load/delete scheduling scenarios in SQLite;
  every optimization run is archived as a named schedule with score and solver stats.
- **Async optimization** — long solves run as background jobs with progress polling,
  so the UI stays responsive (default solver limit 30 s, returns best-feasible).
- **Interactive grid** — Mon–Fri × 4 periods, color-coded, viewable by class group,
  teacher, room or course; export to JSON/CSV.

## Architecture

```
┌────────────────────────────┐        ┌──────────────────────────────────┐
│  Frontend (separate repo)  │  HTTPS │  FastAPI (uvicorn)  — this repo  │
│  React + Vite + Mantine    │ ─────▶ │   ├─ /api/optimize  (stateless)  │
│  Vercel / Netlify          │  /api  │   ├─ /api/scenarios CRUD         │
│  VITE_API_BASE → this API  │        │   ├─ /api/scenarios/{id}/optimize│
└────────────────────────────┘        │   ├─ /api/jobs/{id}  (async)     │
                                      │   └─ solver.py  ── CP-SAT model  │
                                      │  SQLAlchemy ORM                  │
                                      │   └─ SQLite (timetable.db)       │
                                      └──────────────────────────────────┘
```

| Layer | Tech |
|---|---|
| Solver | Python, Google OR-Tools CP-SAT (parallel search) |
| API | FastAPI, pydantic v2, background tasks + in-memory job registry |
| Persistence | SQLAlchemy 2.x ORM, SQLite |
| Frontend | Separate repo: [teacher-timeline-optimizer-frontend](https://github.com/RSWDevian/teacher-timeline-optimizer-frontend) |
| Tests | pytest (solver + API + persistence), CI via GitHub Actions |
| Deployment | Docker + docker-compose (backend only; CORS allows the separately hosted UI) |

## Running locally

Backend (Python 3.12, venv recommended):

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app:app --reload   # API on http://127.0.0.1:8000 (run from the repo root)
```

Frontend: clone [teacher-timeline-optimizer-frontend](https://github.com/RSWDevian/teacher-timeline-optimizer-frontend) and follow its README
(`npm install && npm run dev`, then http://localhost:5174, which proxies `/api` to :8000).

## Running with Docker

```bash
docker compose up --build
# backend: http://localhost:8000/docs
```

## Deploying on Vercel

The repo is set up for Vercel's FastAPI support (GitHub integration or `vercel` CLI):

- **Entrypoint:** `app.py` at the repo root exposes `app`, which Vercel detects
  automatically. Tables are created on the first database request, because serverless
  hosts may skip startup hooks.
- **Python:** `.python-version` pins 3.12, which the pinned OR-Tools wheels support.
- **Database:** Vercel's filesystem is temporary, so use Postgres from Vercel Storage:
  1. In the backend project open **Storage → Create Database → Neon (Serverless Postgres)**,
     pick the free plan, and connect it to the project (Production, Preview, Development).
  2. Vercel adds `DATABASE_URL` to the project's environment variables. `database.py` reads
     it, converts it to the psycopg driver, and disables prepared statements so Neon's
     pooled (PgBouncer) URL works. Tables are created on the first request.
  3. Redeploy the backend so the variable takes effect.

  Without `DATABASE_URL` the app still starts, but uses a throwaway SQLite file in `/tmp`,
  and data disappears between instances.
- **Optimization:** use the synchronous `POST /api/scenarios/{id}/optimize`. The `?async=true`
  job mode keeps jobs in memory, which doesn't survive serverless instances; it is meant for
  Docker or local runs. The frontend uses the synchronous call.
- `.vercelignore` keeps tests, the benchmark and Docker files out of the function bundle.

Live backend: https://teacher-timeline-optimizer.vercel.app (API docs at `/docs`). The
frontend repo's `.env.production` already points `VITE_API_BASE` there.

Locally, without `DATABASE_URL`, the backend uses SQLite at `timetable.db` in the repo root
(or the path in `TIMETABLE_DB`).

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness probe |
| POST | `/api/optimize` | stateless one-shot optimization |
| GET/POST | `/api/scenarios` | list / create a scenario |
| GET/PUT/DELETE | `/api/scenarios/{id}` | read / replace / delete a scenario |
| POST | `/api/scenarios/{id}/optimize[?async=true]` | optimize from stored data (auto-saves the result) |
| GET | `/api/jobs/{job_id}` | poll async job status/result |
| GET/DELETE | `/api/scenarios/{id}/schedules[/{sid}]` | list / fetch / delete saved schedules |

Interactive docs: `http://localhost:8000/docs`.

## Testing

```bash
.venv/bin/python -m pytest tests -q     # solver, checker, API, persistence
```

## Benchmarks

`benchmark.py` generates synthetic scenarios at increasing scale
(deterministic, seeded) and times a full solve on one machine (28 cores, default
preference weights, 60 s limit):

| Scale | Teachers | Rooms | Class groups | Courses | Weekly hours | Result | Objective | Solve time |
|---|---|---|---|---|---|---|---|---|
| small | 5 | 4 | 2 | 8 | 19 | optimal | 4.0 | 0.08 s |
| medium | 10 | 8 | 5 | 25 | 64 | optimal | 7.0 | 1.5 s |
| large | 20 | 14 | 10 | 50 | 123 | optimal | 7.0 | 7.6 s |
| xlarge | 35 | 25 | 18 | 90 | 224 | optimal | 7.0 | 33 s |

Numbers vary by machine; run the script yourself for your hardware.

## Project structure

```
├── app.py            # FastAPI app (Vercel entrypoint), stateless /api/optimize
├── models.py         # pydantic request models + Preferences
├── solver.py         # CP-SAT model: hard constraints, soft objective, explanations
├── checker.py        # independent re-check of every hard constraint on a schedule
├── database.py       # SQLite (local) or Postgres via DATABASE_URL; session / init
├── db_models.py      # ORM: Scenario, TeacherRow, ..., SavedSchedule
├── api_scenarios.py  # scenarios CRUD + optimize + jobs + schedules router
├── benchmark.py      # synthetic benchmark harness
├── tests/            # pytest suite
├── requirements.txt · .python-version · .vercelignore
├── Dockerfile · docker-compose.yml
└── .github/workflows/ci.yml      # pytest on push/PR
```

## Roadmap ideas

- PDF/Excel export server-side, iCal feed per teacher
- Multi-section courses (lecture + lab components), lunch breaks, double periods
- User accounts (JWT) with per-user scenarios
- Scenario comparison view (diff two saved schedules)
- Manual drag-and-drop edits with instant constraint validation
