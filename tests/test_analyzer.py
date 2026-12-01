"""Unit and API tests for XR Frame-Budget & Combat Telemetry Tracker."""

import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from app.analyzer import analyze_combat, analyze_performance, get_budget_ms
from app.database import init_db
from app.main import app


class TelemetryTrackerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp_db.close()
        os.environ["XR_TELEMETRY_DB"] = self.tmp_db.name
        # Ensure app.database uses the temp path
        import app.database as db_mod
        import app.main as main_mod

        db_mod.DEFAULT_DB_PATH = self.tmp_db.name
        main_mod.DEFAULT_DB_PATH = self.tmp_db.name
        init_db(self.tmp_db.name)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if os.path.exists(self.tmp_db.name):
            os.remove(self.tmp_db.name)

    def test_budget_lookup(self) -> None:
        self.assertEqual(get_budget_ms("Meta Quest 3", 72), 13.9)
        self.assertEqual(get_budget_ms("PSVR2", 90), 11.1)

    def test_performance_detects_spikes_despite_low_average(self) -> None:
        samples = [
            {"frame_index": i, "frame_time_ms": 11.0, "physics_ms": 3.0, "active_ai": 2}
            for i in range(1, 21)
        ]
        samples[5]["frame_time_ms"] = 18.5
        samples[5]["physics_ms"] = 8.2
        result = analyze_performance(samples, "Meta Quest 3", 72)
        self.assertEqual(result["spike_count"], 1)
        self.assertFalse(result["vrc_compliant"])
        self.assertGreater(result["p99_frame_ms"], 13.9)

    def test_combat_spike_correlation(self) -> None:
        samples_by_frame = {10: {"frame_index": 10, "frame_time_ms": 16.0, "physics_ms": 7.1}}
        events = [
            {"frame_index": 10, "weapon": "Broadaxe", "faction": "Vikings", "event_type": "parry", "damage": 0.0},
            {"frame_index": 12, "weapon": "Katana", "faction": "Samurai", "event_type": "hit", "damage": 28.0},
        ]
        combat = analyze_combat(events, samples_by_frame, 13.9)
        self.assertEqual(len(combat["spike_correlated_events"]), 1)
        self.assertEqual(combat["spike_correlated_events"][0]["weapon"], "Broadaxe")

    def test_api_ingest_and_query(self) -> None:
        payload = {
            "build_version": "Quest3-test",
            "platform": "Meta Quest 3",
            "target_fps": 72,
            "arena": "Test Arena",
            "frame_samples": [
                {"frame_index": 1, "frame_time_ms": 10.5, "physics_ms": 2.8, "active_ai": 2}
            ],
            "combat_events": [
                {"frame_index": 1, "weapon": "Longsword", "faction": "Knights", "event_type": "hit", "damage": 25.0}
            ],
        }
        post_res = self.client.post("/api/sessions", json=payload)
        self.assertEqual(post_res.status_code, 201)
        sid = post_res.json()["id"]

        perf_res = self.client.get(f"/api/sessions/{sid}/performance")
        self.assertEqual(perf_res.status_code, 200)
        self.assertTrue(perf_res.json()["vrc_compliant"])


if __name__ == "__main__":
    unittest.main()
