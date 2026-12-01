"""FastAPI application for XR Frame-Budget & Combat Telemetry Tracker."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.analyzer import analyze_combat, analyze_performance, get_budget_ms
from app.database import DEFAULT_DB_PATH, get_connection, init_db

STATIC_DIR = Path(__file__).resolve().parent / "static"


class FrameSampleIn(BaseModel):
    frame_index: int = Field(..., ge=0)
    frame_time_ms: float = Field(..., gt=0)
    physics_ms: float = Field(..., ge=0)
    active_ai: int = Field(..., ge=0)


class CombatEventIn(BaseModel):
    frame_index: int = Field(..., ge=0)
    weapon: str = Field(..., min_length=1)
    faction: str = Field(..., min_length=1)
    event_type: str = Field(..., min_length=1)
    damage: float = Field(..., ge=0)


class SessionCreate(BaseModel):
    build_version: str = Field(..., min_length=1)
    platform: str = Field(..., min_length=1)
    target_fps: int = Field(..., ge=30, le=144)
    arena: str = Field(..., min_length=1)
    frame_samples: List[FrameSampleIn] = Field(default_factory=list)
    combat_events: List[CombatEventIn] = Field(default_factory=list)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(DEFAULT_DB_PATH)
    yield


app = FastAPI(
    title="XR Frame-Budget & Combat Telemetry Tracker",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/sessions")
def list_sessions() -> List[Dict[str, Any]]:
    """Return all recorded sessions with summary performance compliance metrics."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM sessions ORDER BY id ASC").fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            samples = [
                dict(s)
                for s in conn.execute(
                    "SELECT frame_index, frame_time_ms, physics_ms, active_ai "
                    "FROM frame_samples WHERE session_id = ? ORDER BY frame_index ASC",
                    (row["id"],),
                ).fetchall()
            ]
            perf = analyze_performance(samples, row["platform"], row["target_fps"])
            results.append(
                {
                    "id": row["id"],
                    "build_version": row["build_version"],
                    "platform": row["platform"],
                    "target_fps": row["target_fps"],
                    "arena": row["arena"],
                    "created_at": row["created_at"],
                    "budget_ms": perf["budget_ms"],
                    "avg_frame_ms": perf["avg_frame_ms"],
                    "p99_frame_ms": perf["p99_frame_ms"],
                    "spike_count": perf["spike_count"],
                    "vrc_compliant": perf["vrc_compliant"],
                }
            )
        return results


@app.post("/api/sessions", status_code=201)
def create_session(payload: SessionCreate) -> Dict[str, Any]:
    """Ingest a new VR combat telemetry session with frame samples and combat events."""
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO sessions (build_version, platform, target_fps, arena, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payload.build_version,
                payload.platform,
                payload.target_fps,
                payload.arena,
                created_at,
            ),
        )
        session_id = cursor.lastrowid
        conn.executemany(
            """
            INSERT INTO frame_samples (session_id, frame_index, frame_time_ms, physics_ms, active_ai)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (session_id, s.frame_index, s.frame_time_ms, s.physics_ms, s.active_ai)
                for s in payload.frame_samples
            ],
        )
        conn.executemany(
            """
            INSERT INTO combat_events (session_id, frame_index, weapon, faction, event_type, damage)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (session_id, e.frame_index, e.weapon, e.faction, e.event_type, e.damage)
                for e in payload.combat_events
            ],
        )
    return {"id": session_id, "status": "created"}


@app.get("/api/sessions/{session_id}/performance")
def get_session_performance(session_id: int) -> Dict[str, Any]:
    """Return detailed frame-budget compliance and spike breakdown for one session."""
    with get_connection() as conn:
        session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        samples = [
            dict(s)
            for s in conn.execute(
                "SELECT frame_index, frame_time_ms, physics_ms, active_ai "
                "FROM frame_samples WHERE session_id = ? ORDER BY frame_index ASC",
                (session_id,),
            ).fetchall()
        ]
    perf = analyze_performance(samples, session["platform"], session["target_fps"])
    perf["session_id"] = session_id
    perf["build_version"] = session["build_version"]
    perf["arena"] = session["arena"]
    return perf


@app.get("/api/sessions/{session_id}/combat")
def get_session_combat(session_id: int) -> Dict[str, Any]:
    """Return weapon/faction combat analytics and spike-correlated physics events."""
    with get_connection() as conn:
        session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        samples = [
            dict(s)
            for s in conn.execute(
                "SELECT frame_index, frame_time_ms, physics_ms, active_ai "
                "FROM frame_samples WHERE session_id = ?",
                (session_id,),
            ).fetchall()
        ]
        events = [
            dict(e)
            for e in conn.execute(
                "SELECT frame_index, weapon, faction, event_type, damage "
                "FROM combat_events WHERE session_id = ? ORDER BY frame_index ASC",
                (session_id,),
            ).fetchall()
        ]
    budget_ms = get_budget_ms(session["platform"], session["target_fps"])
    samples_by_frame = {int(s["frame_index"]): s for s in samples}
    combat = analyze_combat(events, samples_by_frame, budget_ms)
    combat["session_id"] = session_id
    combat["build_version"] = session["build_version"]
    return combat
