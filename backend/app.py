from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from checker import validate_schedule
from models import OptimizeRequest
from solver import solve_timetable

app = FastAPI(title="Teacher Timetable Optimizer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok", "message": "API is running"}


# Plain `def`: FastAPI runs it in a thread pool, so CP-SAT doesn't block the event loop.
# Invalid input (bad types, duplicate ids, unknown references) is rejected with 422 by Pydantic.
@app.post("/api/optimize")
def optimize_schedule(req: OptimizeRequest):
    result = solve_timetable(
        req.teachers, req.rooms, req.courses,
        days=req.days, periods_per_day=req.periods_per_day, time_limit_s=req.time_limit_s,
    )
    # The checker only applies to a solved schedule; an empty infeasible result would
    # just report every course as short of hours.
    result["violations"] = (
        validate_schedule(
            result["schedule"], req.teachers, req.rooms, req.courses, req.days, req.periods_per_day
        )
        if result["status"] == "success"
        else []
    )
    return result


# Serve the frontend at http://127.0.0.1:8000/ (mounted last so API routes win).
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
