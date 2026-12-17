import importlib
import os
import tempfile
import unittest
import gc
from unittest.mock import patch

from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "scores.sqlite3")
        self.environment = patch.dict(os.environ, {"LEADERBOARD_DB_PATH": self.database_path})
        self.environment.start()
        self.main = importlib.import_module("main")
        self.main = importlib.reload(self.main)

    def tearDown(self):
        self.environment.stop()
        importlib.reload(self.main)
        gc.collect()
        self.temp_dir.cleanup()

    def test_scores_persist_and_leaderboard_returns_top_ten(self):
        with TestClient(self.main.app) as client:
            for score in range(12):
                response = client.post(
                    "/api/score",
                    json={
                        "game_title": "Animal Creature",
                        "mode": "single",
                        "player_name": f"Player {score}",
                        "score": score,
                        "level": 1,
                        "aspect_ratio": "16:10",
                    },
                )
                self.assertEqual(response.status_code, 200)

        self.main = importlib.reload(self.main)
        with TestClient(self.main.app) as client:
            leaderboard = client.get("/api/leaderboard").json()["leaderboard"]

        self.assertEqual([entry["score"] for entry in leaderboard], list(range(11, 1, -1)))
        self.assertTrue(all(entry["game_title"] == "Animal Creature" for entry in leaderboard))

    def test_road_racing_score_is_returned_even_when_outside_global_top_ten(self):
        with TestClient(self.main.app) as client:
            for score in range(100, 1100, 100):
                client.post(
                    "/api/score",
                    json={
                        "game_title": "Dragon Dash",
                        "mode": "single",
                        "player_name": "Other Player",
                        "score": score,
                        "level": 1,
                        "aspect_ratio": "16:10",
                    },
                )

            response = client.post(
                "/api/score",
                json={
                    "game_title": "Road Racing",
                    "mode": "single",
                    "player_name": "Road Player",
                    "score": 50,
                    "level": 1,
                    "aspect_ratio": "16:10",
                },
            )
            game_leaderboard = response.json()["game_leaderboard"]
            leaderboards_by_game = response.json()["leaderboards_by_game"]
            categories_response = client.get("/api/leaderboard/categories")
            filtered_response = client.get(
                "/api/leaderboard",
                params={"game_title": "Road Racing"},
            )
            global_leaderboard = client.get("/api/leaderboard").json()["leaderboard"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(game_leaderboard), 1)
        self.assertEqual(game_leaderboard[0]["game_title"], "Road Racing")
        self.assertEqual(game_leaderboard[0]["score"], 50)
        self.assertIn("Dragon Dash", leaderboards_by_game)
        self.assertEqual(
            leaderboards_by_game["Road Racing"][0]["score"],
            50,
        )
        self.assertEqual(
            categories_response.json()["leaderboards_by_game"],
            leaderboards_by_game,
        )
        self.assertEqual(
            filtered_response.json()["leaderboard"],
            game_leaderboard,
        )
        self.assertFalse(any(entry["game_title"] == "Road Racing" for entry in global_leaderboard))

    def test_health_endpoint_reports_simulation_mode(self):
        with patch.object(self.main.config, "SIMULATION_MODE", True):
            with TestClient(self.main.app) as client:
                response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "lidar_mode": "simulation"},
        )

    def test_health_endpoint_reports_offline_until_sensor_is_active(self):
        with patch.object(self.main.config, "SIMULATION_MODE", False):
            with patch.object(self.main.tracker, "lidar", None):
                with TestClient(self.main.app) as client:
                    response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "lidar_mode": "offline"},
        )

    def test_health_endpoint_reports_hardware_when_sensor_is_active(self):
        with patch.object(self.main.config, "SIMULATION_MODE", False):
            with patch.object(self.main.tracker, "lidar", object()):
                with TestClient(self.main.app) as client:
                    response = client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "lidar_mode": "hardware"})

    def test_lidar_websocket_closes_without_simulating_when_driver_is_missing(self):
        with patch.object(self.main.config, "SIMULATION_MODE", False):
            with patch.object(self.main, "LIDAR_AVAILABLE", False):
                with patch("lidar_service.LIDAR_AVAILABLE", False):
                    with TestClient(self.main.app) as client:
                        with client.websocket_connect("/ws/lidar") as websocket:
                            with self.assertRaises(WebSocketDisconnect) as disconnected:
                                websocket.receive_json()

        self.assertEqual(disconnected.exception.code, 1011)

    def test_lidar_websocket_closes_when_configured_sensor_is_unavailable(self):
        with patch.object(self.main.config, "SIMULATION_MODE", False):
            with patch.object(self.main.config, "LIDAR_PORT", "COM_NO_SENSOR"):
                with TestClient(self.main.app) as client:
                    with client.websocket_connect("/ws/lidar") as websocket:
                        with self.assertRaises(WebSocketDisconnect) as disconnected:
                            websocket.receive_json()

        self.assertEqual(disconnected.exception.code, 1011)
        self.assertIsNone(self.main.tracker.lidar)

    def test_lidar_websocket_streams_simulated_frames(self):
        with patch.object(self.main.config, "SIMULATION_MODE", True):
            with TestClient(self.main.app) as client:
                with client.websocket_connect("/ws/lidar") as websocket:
                    frame = websocket.receive_json()

        self.assertEqual(frame["type"], "lidar_frame")
        self.assertIsInstance(frame["points"], list)
        self.assertEqual(len(frame["blobs"]), 2)
        self.assertEqual(len(frame["raw_blobs"]), 2)
        self.assertIn("raw_sample", frame)
        self.assertIn("background", frame)
        self.assertTrue(frame["simulated"])

    def test_empty_floor_capture_requires_hardware(self):
        with patch.object(self.main.config, "SIMULATION_MODE", True):
            with TestClient(self.main.app) as client:
                response = client.post("/api/calibration/background")

        self.assertEqual(response.status_code, 409)

    def test_api_allows_github_pages_origin(self):
        with TestClient(self.main.app) as client:
            response = client.options(
                "/api/leaderboard",
                headers={
                    "Origin": "https://myraglobaltech.github.io",
                    "Access-Control-Request-Method": "GET",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "*")

    def test_old_database_schema_migrates_and_old_scores_remain_readable(self):
        if os.path.exists(self.database_path):
            os.remove(self.database_path)
        with __import__("sqlite3").connect(self.database_path) as connection:
            connection.executescript(
                """
                CREATE TABLE leaderboard (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_title TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    player_name TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    level INTEGER NOT NULL,
                    aspect_ratio TEXT NOT NULL
                );
                INSERT INTO leaderboard
                    (game_title, mode, player_name, score, level, aspect_ratio)
                VALUES ('Legacy Game', 'single', 'Legacy Player', 42, 1, '16:10');
                """
            )

        self.main = importlib.reload(self.main)
        with TestClient(self.main.app) as client:
            response = client.get("/api/leaderboard")
            row = response.json()["leaderboard"][0]

        self.assertEqual(row["player_name"], "Legacy Player")
        self.assertEqual(row["coins"], 0)
        self.assertEqual(row["xp"], 0)
        self.assertEqual(row["highest_combo"], 0)
        self.assertEqual(row["time_played"], 0)
        self.assertEqual(row["accuracy"], 0)
        self.assertEqual(row["levels_cleared"], 0)

    def test_lava_island_progression_round_trip_contract(self):
        payload = {
            "player_name": "Treasure Alex",
            "level": 5,
            "xp": 1250,
            "coins": 340,
            "badges": ["first-treasure", "lava-runner"],
            "cosmetics": ["ember-cape"],
            "endless_unlocked": True,
            "highest_combo": 18,
            "levels_cleared": 12,
        }
        with TestClient(self.main.app) as client:
            missing = client.get(
                "/api/lava-island/progression",
                params={"player_name": "Nobody"},
            )
            put_response = client.put(
                "/api/lava-island/progression",
                json=payload,
            )
            get_response = client.get(
                "/api/lava-island/progression",
                params={"player_name": "Treasure Alex"},
            )

        self.assertEqual(missing.status_code, 200)
        self.assertEqual(missing.json(), {"progression": None})
        self.assertEqual(put_response.status_code, 200)
        self.assertEqual(put_response.json(), {"progression": payload})
        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.json(), {"progression": payload})

    def test_rich_score_stats_are_validated_stored_and_returned(self):
        rich_score = {
            "game_title": "Lava Island Treasure Hunt",
            "mode": "single",
            "player_name": "Combo Pro",
            "score": 900,
            "level": 7,
            "aspect_ratio": "16:9",
            "coins": 75,
            "xp": 320,
            "highest_combo": 14,
            "time_played": 123.5,
            "accuracy": 87.25,
            "levels_cleared": 6,
        }
        with TestClient(self.main.app) as client:
            response = client.post("/api/score", json=rich_score)
            leaderboard = client.get(
                "/api/leaderboard",
                params={"game_title": "Lava Island Treasure Hunt"},
            ).json()["leaderboard"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(leaderboard[0]["coins"], 75)
        self.assertEqual(leaderboard[0]["xp"], 320)
        self.assertEqual(leaderboard[0]["highest_combo"], 14)
        self.assertEqual(leaderboard[0]["time_played"], 123.5)
        self.assertEqual(leaderboard[0]["accuracy"], 87.25)
        self.assertEqual(leaderboard[0]["levels_cleared"], 6)
        self.assertEqual(
            response.json()["game_leaderboard"][0]["highest_combo"],
            14,
        )

        invalid = dict(rich_score)
        invalid["accuracy"] = 101
        with TestClient(self.main.app) as client:
            invalid_response = client.post("/api/score", json=invalid)
        self.assertEqual(invalid_response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
