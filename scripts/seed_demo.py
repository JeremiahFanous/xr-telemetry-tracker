"""Seed realistic XR combat telemetry sessions for Meta Quest 3 and PSVR2."""

import random

from app.database import DEFAULT_DB_PATH, get_connection, init_db


def seed(db_path: str = DEFAULT_DB_PATH) -> None:
    init_db(db_path)
    rng = random.Random(42)

    sessions = [
        {
            "build_version": "Quest3-v1.4.1",
            "platform": "Meta Quest 3",
            "target_fps": 72,
            "arena": "Medieval Courtyard",
            "base_ms": 11.8,
            "spike_frames": {42: 18.4, 87: 16.9, 114: 17.6, 155: 19.1, 188: 15.8},
        },
        {
            "build_version": "Quest3-v1.4.2-opt",
            "platform": "Meta Quest 3",
            "target_fps": 72,
            "arena": "Medieval Courtyard",
            "base_ms": 10.6,
            "spike_frames": {95: 14.3},
        },
        {
            "build_version": "PSVR2-v1.4.2",
            "platform": "PSVR2",
            "target_fps": 90,
            "arena": "Samurai Dojo",
            "base_ms": 9.1,
            "spike_frames": {64: 12.4, 132: 11.8},
        },
    ]

    weapons = ["Knight Longsword", "Viking Broadaxe", "Samurai Katana", "Buckler Shield"]
    factions = ["Knights", "Vikings", "Samurai", "Mongols"]

    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        if existing > 0:
            return

        for idx, cfg in enumerate(sessions, start=1):
            cur = conn.execute(
                """
                INSERT INTO sessions (build_version, platform, target_fps, arena, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cfg["build_version"],
                    cfg["platform"],
                    cfg["target_fps"],
                    cfg["arena"],
                    f"2026-11-2{idx}T18:00:00+00:00",
                ),
            )
            sid = cur.lastrowid

            samples = []
            for f in range(1, 201):
                if f in cfg["spike_frames"]:
                    ft = cfg["spike_frames"][f]
                    phys = round(ft * 0.48, 2)
                    ai_count = 5
                else:
                    ft = round(cfg["base_ms"] + rng.uniform(-0.9, 1.1), 2)
                    phys = round(ft * 0.28, 2)
                    ai_count = rng.randint(2, 4)
                samples.append((sid, f, ft, phys, ai_count))

            conn.executemany(
                """
                INSERT INTO frame_samples (session_id, frame_index, frame_time_ms, physics_ms, active_ai)
                VALUES (?, ?, ?, ?, ?)
                """,
                samples,
            )

            events = []
            for f in sorted(cfg["spike_frames"].keys()):
                events.append((sid, f, "Viking Broadaxe", "Vikings", "parry", 0.0))
            for f in range(5, 196, 8):
                ev_type = rng.choice(["hit", "parry", "hit", "block"])
                dmg = round(rng.uniform(18.0, 42.0), 1) if ev_type == "hit" else 0.0
                events.append(
                    (sid, f, rng.choice(weapons), rng.choice(factions), ev_type, dmg)
                )

            conn.executemany(
                """
                INSERT INTO combat_events (session_id, frame_index, weapon, faction, event_type, damage)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                events,
            )


if __name__ == "__main__":
    seed()
    print("Seeded sample XR combat telemetry sessions.")
