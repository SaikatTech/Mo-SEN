import os
import sqlite3
import json
import math
from contextlib import closing
from pathlib import Path
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from typing import Any, Dict, List, Optional
from calibration import FloorCalibrator
import config
from lidar_service import LIDAR_AVAILABLE, LidarTracker, RPLidarException

app = FastAPI(title="Interactive Floor LiDAR Bridge")
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "Frontend"
LEADERBOARD_DB_PATH = Path(
    os.getenv("LEADERBOARD_DB_PATH", Path(__file__).resolve().with_name("leaderboard.sqlite3"))
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

calibrator = FloorCalibrator()
tracker = LidarTracker(calibrator)


def initialize_leaderboard_db():
    LEADERBOARD_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        with connection:
            connection.row_factory = sqlite3.Row
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS leaderboard (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_title TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    player_name TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    level INTEGER NOT NULL,
                    aspect_ratio TEXT NOT NULL
                )
                """
            )
            leaderboard_columns = {
                row["name"]: row
                for row in connection.execute("PRAGMA table_info(leaderboard)")
            }
            leaderboard_migrations = {
                "coins": "INTEGER NOT NULL DEFAULT 0",
                "xp": "INTEGER NOT NULL DEFAULT 0",
                "highest_combo": "INTEGER NOT NULL DEFAULT 0",
                "time_played": "REAL NOT NULL DEFAULT 0",
                "accuracy": "REAL NOT NULL DEFAULT 0",
                "levels_cleared": "INTEGER NOT NULL DEFAULT 0",
            }
            for column, definition in leaderboard_migrations.items():
                if column not in leaderboard_columns:
                    connection.execute(
                        f"ALTER TABLE leaderboard ADD COLUMN {column} {definition}"
                    )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS lava_island_progression (
                    player_name TEXT PRIMARY KEY,
                    level INTEGER NOT NULL DEFAULT 1,
                    xp INTEGER NOT NULL DEFAULT 0,
                    coins INTEGER NOT NULL DEFAULT 0,
                    badges TEXT NOT NULL DEFAULT '[]',
                    cosmetics TEXT NOT NULL DEFAULT '[]',
                    endless_unlocked INTEGER NOT NULL DEFAULT 0,
                    total_runs INTEGER NOT NULL DEFAULT 0,
                    time_played REAL NOT NULL DEFAULT 0,
                    highest_combo INTEGER NOT NULL DEFAULT 0,
                    accuracy REAL NOT NULL DEFAULT 0,
                    levels_cleared INTEGER NOT NULL DEFAULT 0,
                    stats_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            progression_columns = {
                row["name"]: row
                for row in connection.execute(
                    "PRAGMA table_info(lava_island_progression)"
                )
            }
            progression_migrations = {
                "level": "INTEGER NOT NULL DEFAULT 1",
                "xp": "INTEGER NOT NULL DEFAULT 0",
                "coins": "INTEGER NOT NULL DEFAULT 0",
                "badges": "TEXT NOT NULL DEFAULT '[]'",
                "cosmetics": "TEXT NOT NULL DEFAULT '[]'",
                "endless_unlocked": "INTEGER NOT NULL DEFAULT 0",
                "total_runs": "INTEGER NOT NULL DEFAULT 0",
                "time_played": "REAL NOT NULL DEFAULT 0",
                "highest_combo": "INTEGER NOT NULL DEFAULT 0",
                "accuracy": "REAL NOT NULL DEFAULT 0",
                "levels_cleared": "INTEGER NOT NULL DEFAULT 0",
                "stats_json": "TEXT NOT NULL DEFAULT '{}'",
                "updated_at": "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
            }
            for column, definition in progression_migrations.items():
                if column not in progression_columns:
                    connection.execute(
                        f"ALTER TABLE lava_island_progression "
                        f"ADD COLUMN {column} {definition}"
                    )


def get_top_scores(game_title: Optional[str] = None):
    game_filter = "WHERE game_title = ?" if game_title else ""
    parameters = (game_title,) if game_title else ()
    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            f"""
            SELECT game_title, mode, player_name, score, level, aspect_ratio,
                   coins, xp, highest_combo, time_played, accuracy, levels_cleared
            FROM leaderboard
            {game_filter}
            ORDER BY score DESC, id ASC
            LIMIT 10
            """,
            parameters,
        ).fetchall()
    return [dict(row) for row in rows]


def get_leaderboards_by_game():
    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            WITH ranked_scores AS (
                SELECT
                    game_title,
                    mode,
                    player_name,
                    score,
                    level,
                    aspect_ratio,
                    coins,
                    xp,
                    highest_combo,
                    time_played,
                    accuracy,
                    levels_cleared,
                    ROW_NUMBER() OVER (
                        PARTITION BY game_title
                        ORDER BY score DESC, id ASC
                    ) AS rank
                FROM leaderboard
            )
            SELECT game_title, mode, player_name, score, level, aspect_ratio,
                   coins, xp, highest_combo, time_played, accuracy, levels_cleared
            FROM ranked_scores
            WHERE rank <= 10
            ORDER BY game_title, score DESC
            """
        ).fetchall()

    leaderboards = {}
    for row in rows:
        leaderboards.setdefault(row["game_title"], []).append(dict(row))
    return leaderboards


initialize_leaderboard_db()


@app.get("/api/games")
async def list_game_modules():
    """Discover game modules so adding a .js file to Frontend/games needs no registry edit."""
    game_dir = FRONTEND_DIR / "games"
    files = [path.name for path in game_dir.glob("*.js") if path.is_file()]
    files.sort(key=lambda name: (0 if name.endswith("_sound.js") else 1, name.casefold()))
    return {"files": files}


@app.get("/health")
async def health_check():
    if config.SIMULATION_MODE:
        lidar_mode = "simulation"
    elif tracker.lidar is None:
        lidar_mode = "offline"
    else:
        lidar_mode = "hardware"
    return {
        "status": "ok",
        "lidar_mode": lidar_mode,
    }


class CalibrationPayload(BaseModel):
    corners: List[List[float]]


class ScorePayload(BaseModel):
    game_title: str = Field(min_length=1, max_length=128)
    mode: str = Field(min_length=1, max_length=16)
    player_name: str = Field(min_length=1, max_length=64)
    score: int = Field(ge=0, le=2_147_483_647)
    level: int = Field(ge=0, le=10_000)
    aspect_ratio: str = Field(min_length=1, max_length=32)
    coins: int = Field(default=0, ge=0, le=2_147_483_647)
    xp: int = Field(default=0, ge=0, le=2_147_483_647)
    highest_combo: int = Field(
        default=0,
        ge=0,
        le=2_147_483_647,
    )
    time_played: float = Field(
        default=0,
        ge=0,
        le=31_536_000,
    )
    accuracy: float = Field(default=0, ge=0, le=100)
    levels_cleared: int = Field(
        default=0,
        ge=0,
        le=10_000,
    )


class ProgressionPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    player_name: str = Field(min_length=1, max_length=64)
    level: Optional[int] = Field(default=None, ge=1, le=10_000)
    xp: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)
    coins: Optional[int] = Field(default=None, ge=0, le=2_147_483_647)
    badges: Optional[List[str]] = Field(default=None, max_length=100)
    cosmetics: Optional[List[str]] = Field(default=None, max_length=100)
    endless_unlocked: Optional[bool] = Field(
        default=None,
    )
    highest_combo: Optional[int] = Field(
        default=None,
        ge=0,
        le=2_147_483_647,
    )
    levels_cleared: Optional[int] = Field(
        default=None,
        ge=0,
        le=10_000,
    )
    stats: Optional[Dict[str, Any]] = Field(default=None)
    cumulative_stats: Optional[Dict[str, Any]] = Field(default=None)


@app.get("/api/calibration")
async def get_calibration():
    return {"corners": calibrator.src_corners.tolist()}


@app.post("/api/calibration")
async def save_calibration(payload: CalibrationPayload):
    calibrator.set_corners(payload.corners)
    return {"status": "calibrated", "corners": calibrator.src_corners.tolist()}


@app.post("/api/calibration/background")
async def capture_calibration_background():
    if config.SIMULATION_MODE or not LIDAR_AVAILABLE or tracker.lidar is None:
        raise HTTPException(
            status_code=409,
            detail="Empty-floor capture requires a connected LiDAR sensor.",
        )
    try:
        tracker.start_background_capture()
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"status": "capturing", **tracker.background_status()}


@app.get("/api/leaderboard")
async def get_leaderboard(game_title: Optional[str] = None):
    return {"leaderboard": get_top_scores(game_title)}


@app.get("/api/leaderboard/categories")
async def get_leaderboard_categories():
    return {"leaderboards_by_game": get_leaderboards_by_game()}


@app.post("/api/score")
async def save_score(payload: ScorePayload):
    score = payload.model_dump()
    if not score["player_name"].strip() or not score["game_title"].strip():
        raise HTTPException(status_code=422, detail="player_name and game_title cannot be blank")
    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        with connection:
            connection.execute(
                """
                INSERT INTO leaderboard (
                    game_title, mode, player_name, score, level, aspect_ratio,
                    coins, xp, highest_combo, time_played, accuracy, levels_cleared
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    score["game_title"],
                    score["mode"],
                    score["player_name"],
                    score["score"],
                    score["level"],
                    score["aspect_ratio"],
                    score["coins"],
                    score["xp"],
                    score["highest_combo"],
                    score["time_played"],
                    score["accuracy"],
                    score["levels_cleared"],
                ),
            )
    return {
        "status": "saved",
        "leaderboard": get_top_scores(),
        "game_leaderboard": get_top_scores(score["game_title"]),
        "leaderboards_by_game": get_leaderboards_by_game(),
    }


def _safe_json_list(value):
    try:
        parsed = json.loads(value or "[]")
        return parsed if isinstance(parsed, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _safe_json_object(value):
    try:
        parsed = json.loads(value or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def _progression_response(row):
    if row is None:
        return None

    return {
        "player_name": row["player_name"],
        "level": row["level"],
        "xp": row["xp"],
        "coins": row["coins"],
        "badges": _safe_json_list(row["badges"]),
        "cosmetics": _safe_json_list(row["cosmetics"]),
        "endless_unlocked": bool(row["endless_unlocked"]),
        "highest_combo": row["highest_combo"],
        "levels_cleared": row["levels_cleared"],
    }


@app.get("/api/lava-island/progression")
async def get_lava_island_progression(player_name: str):
    player_name = player_name.strip()
    if not player_name:
        raise HTTPException(status_code=422, detail="player_name cannot be blank")
    if len(player_name) > 64:
        raise HTTPException(status_code=422, detail="player_name is too long")
    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT player_name, level, xp, coins, badges, cosmetics,
                   endless_unlocked, total_runs, time_played, highest_combo,
                   accuracy, levels_cleared, stats_json
            FROM lava_island_progression
            WHERE player_name = ?
            """,
            (player_name,),
        ).fetchone()
    if row is None:
        return {"progression": None}
    return {"progression": _progression_response(row)}


@app.put("/api/lava-island/progression")
async def put_lava_island_progression(payload: ProgressionPayload):
    player_name = payload.player_name.strip()
    if not player_name:
        raise HTTPException(status_code=422, detail="player_name cannot be blank")

    for field_name in ("badges", "cosmetics"):
        values = getattr(payload, field_name)
        if values is not None:
            if any(not isinstance(value, str) or not value or len(value) > 64 for value in values):
                raise HTTPException(
                    status_code=422,
                    detail=f"{field_name} must contain non-blank strings up to 64 characters",
                )

    extras = dict(payload.model_extra or {})
    aliases = {
        "endlessUnlocked": "endless_unlocked",
        "highestCombo": "highest_combo",
        "timePlayed": "time_played",
        "levelsCleared": "levels_cleared",
        "totalRuns": "total_runs",
        "gamesPlayed": "games_played",
    }
    normalized_extras = {
        aliases.get(key, key): value for key, value in extras.items()
    }
    endless_override = normalized_extras.get(
        "endless_unlocked",
        payload.endless_unlocked,
    )

    stats = {}
    if payload.stats is not None:
        if len(payload.stats) > 64:
            raise HTTPException(status_code=422, detail="too many cumulative stats")
        stats.update(payload.stats)
    if payload.cumulative_stats is not None:
        if len(payload.cumulative_stats) > 64:
            raise HTTPException(status_code=422, detail="too many cumulative stats")
        stats.update(payload.cumulative_stats)
    for key, value in normalized_extras.items():
        if key in ("stats", "cumulative_stats"):
            continue
        if key in {
            "total_runs", "games_played", "time_played", "highest_combo",
            "accuracy", "levels_cleared", "treasures_collected", "wins",
            "deaths", "total_coins", "total_xp",
        }:
            stats[key] = value

    if len(stats) > 64:
        raise HTTPException(status_code=422, detail="too many cumulative stats")
    for key, value in stats.items():
        if not isinstance(key, str) or len(key) > 64:
            raise HTTPException(status_code=422, detail="invalid cumulative stat name")
        if not isinstance(value, (int, float, str, bool)) or (
            isinstance(value, str) and len(value) > 256
        ):
            raise HTTPException(status_code=422, detail="invalid cumulative stat value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if isinstance(value, float) and not math.isfinite(value):
                raise HTTPException(status_code=422, detail="cumulative stat out of range")
            if value < 0 or value > 2_147_483_647:
                raise HTTPException(status_code=422, detail="cumulative stat out of range")

    with closing(sqlite3.connect(LEADERBOARD_DB_PATH, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        with connection:
            existing = connection.execute(
                "SELECT * FROM lava_island_progression WHERE player_name = ?",
                (player_name,),
            ).fetchone()

            if existing is None:
                level = payload.level if payload.level is not None else 1
                xp = payload.xp if payload.xp is not None else 0
                coins = payload.coins if payload.coins is not None else 0
                badges = payload.badges if payload.badges is not None else []
                cosmetics = payload.cosmetics if payload.cosmetics is not None else []
                endless = 1 if endless_override else 0
            else:
                level = payload.level if payload.level is not None else existing["level"]
                xp = payload.xp if payload.xp is not None else existing["xp"]
                coins = payload.coins if payload.coins is not None else existing["coins"]
                badges = payload.badges if payload.badges is not None else _safe_json_list(existing["badges"])
                cosmetics = payload.cosmetics if payload.cosmetics is not None else _safe_json_list(existing["cosmetics"])
                endless = (
                    1 if endless_override
                    else existing["endless_unlocked"]
                )
                if endless_override is not None:
                    endless = 1 if endless_override else 0

            direct_fixed = {
                "total_runs": stats.get("total_runs", stats.get("games_played")),
                "time_played": stats.get("time_played"),
                "highest_combo": (
                    payload.highest_combo
                    if payload.highest_combo is not None
                    else stats.get("highest_combo")
                ),
                "accuracy": stats.get("accuracy"),
                "levels_cleared": (
                    payload.levels_cleared
                    if payload.levels_cleared is not None
                    else stats.get("levels_cleared")
                ),
            }
            fixed_values = {
                "total_runs": existing["total_runs"] if existing else 0,
                "time_played": existing["time_played"] if existing else 0.0,
                "highest_combo": existing["highest_combo"] if existing else 0,
                "accuracy": existing["accuracy"] if existing else 0.0,
                "levels_cleared": existing["levels_cleared"] if existing else 0,
            }
            for key, value in direct_fixed.items():
                if value is not None:
                    fixed_values[key] = value
            fixed_values["time_played"] = float(fixed_values["time_played"])
            fixed_values["accuracy"] = float(fixed_values["accuracy"])

            merged_stats = _safe_json_object(existing["stats_json"]) if existing else {}
            merged_stats.update(stats)

            connection.execute(
                """
                INSERT INTO lava_island_progression (
                    player_name, level, xp, coins, badges, cosmetics,
                    endless_unlocked, total_runs, time_played, highest_combo,
                    accuracy, levels_cleared, stats_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(player_name) DO UPDATE SET
                    level = excluded.level,
                    xp = excluded.xp,
                    coins = excluded.coins,
                    badges = excluded.badges,
                    cosmetics = excluded.cosmetics,
                    endless_unlocked = excluded.endless_unlocked,
                    total_runs = excluded.total_runs,
                    time_played = excluded.time_played,
                    highest_combo = excluded.highest_combo,
                    accuracy = excluded.accuracy,
                    levels_cleared = excluded.levels_cleared,
                    stats_json = excluded.stats_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    player_name, level, xp, coins, json.dumps(badges),
                    json.dumps(cosmetics), endless, fixed_values["total_runs"],
                    fixed_values["time_played"], fixed_values["highest_combo"],
                    fixed_values["accuracy"], fixed_values["levels_cleared"],
                    json.dumps(merged_stats),
                ),
            )
            row = connection.execute(
                """
                SELECT player_name, level, xp, coins, badges, cosmetics,
                       endless_unlocked, total_runs, time_played, highest_combo,
                       accuracy, levels_cleared, stats_json
                FROM lava_island_progression WHERE player_name = ?
                """,
                (player_name,),
            ).fetchone()
    return {"progression": _progression_response(row)}


@app.websocket("/ws/lidar")
async def lidar_websocket(websocket: WebSocket):
    await websocket.accept()
    try:
        async for frame in tracker.get_points_stream():
            await websocket.send_json({
                "type": "lidar_frame",
                "points": frame["points"],
                "blobs": frame["blobs"],
                "raw_blobs": frame.get("raw_blobs", []),
                "raw_sample": frame["raw_sample"],
                "background": frame.get("background"),
                "simulated": config.SIMULATION_MODE,
            })
    except WebSocketDisconnect:
        print("Frontend disconnected.")
    except (OSError, RuntimeError, RPLidarException) as error:
        print(f"LiDAR unavailable: {error}")
        await websocket.close(code=1011, reason="LiDAR offline")


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")