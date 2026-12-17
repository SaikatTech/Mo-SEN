import asyncio
import math
import statistics
import threading
import time
from typing import Dict, List, Tuple
import config
from calibration import FloorCalibrator

try:
    from rplidar import RPLidar, RPLidarException
    LIDAR_AVAILABLE = True
except ImportError:
    LIDAR_AVAILABLE = False
    RPLidarException = RuntimeError


def find_blobs(points: List[Tuple[float, float]], gap: float = 150, min_points: int = 2):
    clusters = []
    current = []
    for point in points:
        if current and math.dist(current[-1], point) > gap:
            clusters.append(current)
            current = []
        current.append(point)
    if current:
        clusters.append(current)

    detections = []
    for cluster in clusters:
        if len(cluster) < min_points:
            continue
        x = statistics.mean(point[0] for point in cluster)
        y = statistics.mean(point[1] for point in cluster)
        radius = max(math.dist((x, y), point) for point in cluster)
        detections.append((x, y, radius))

    merged = []
    for detection in detections:
        for index, previous in enumerate(merged):
            if math.hypot(detection[0] - previous[0], detection[1] - previous[1]) < 180:
                merged[index] = (
                    (detection[0] + previous[0]) / 2,
                    (detection[1] + previous[1]) / 2,
                    max(detection[2], previous[2]) + 40,
                )
                break
        else:
            merged.append(detection)
    return merged


def is_background_free(
    angle: float, distance: float, background: Dict[int, float], margin: float = 150
):
    baseline = background.get(int(round(angle)) % 360)
    return baseline is None or distance < baseline - margin


class BlobTracker:
    def __init__(self):
        self.tracks: Dict[int, Dict[str, float]] = {}
        self.next_id = 1

    def update(self, detections: List[Tuple[float, float, float]], now: float):
        used = set()
        for track in self.tracks.values():
            best_index = None
            best_distance = 400
            for index, detection in enumerate(detections):
                distance = math.hypot(detection[0] - track["x"], detection[1] - track["y"])
                if index not in used and distance < best_distance:
                    best_index = index
                    best_distance = distance
            if best_index is not None:
                used.add(best_index)
                detection = detections[best_index]
                smoothing = 0.55
                track["x"] += smoothing * (detection[0] - track["x"])
                track["y"] += smoothing * (detection[1] - track["y"])
                track["r"] += smoothing * (detection[2] - track["r"])
                track["seen"] = now
                track["count"] += 1

        for index, detection in enumerate(detections):
            if index not in used:
                self.tracks[self.next_id] = {
                    "id": self.next_id,
                    "x": detection[0],
                    "y": detection[1],
                    "r": detection[2],
                    "seen": now,
                    "count": 1,
                }
                self.next_id += 1

        self.tracks = {
            key: track for key, track in self.tracks.items() if now - track["seen"] < 0.4
        }

    def confirmed(self):
        return [track for track in self.tracks.values() if track["count"] >= 2]


class LidarTracker:
    def __init__(self, calibrator: FloorCalibrator):
        self.calibrator = calibrator
        self.lidar = None
        self.blob_tracker = BlobTracker()
        self.simulation_time = 0.0
        self.latest_raw_point = {"x_mm": 0.0, "y_mm": 1500.0}
        self.background = {
            int(angle) % 360: float(distance)
            for angle, distance in calibrator.background.items()
        }
        self.background_capture = None
        self.background_lock = threading.Lock()
        self.background_capture_frames = 25

    def start_background_capture(self):
        if config.SIMULATION_MODE or not LIDAR_AVAILABLE or self.lidar is None:
            raise RuntimeError("Empty-floor capture requires a connected LiDAR sensor.")
        with self.background_lock:
            self.background_capture = []

    def background_status(self):
        with self.background_lock:
            frames_captured = (
                len(self.background_capture)
                if self.background_capture is not None
                else self.background_capture_frames
            )
            return {
                "capturing": self.background_capture is not None,
                "frames_remaining": max(0, self.background_capture_frames - frames_captured),
                "has_background": bool(self.background),
            }

    def capture_background_frame(self, scan: List[Tuple[float, float]]):
        with self.background_lock:
            if self.background_capture is None:
                return
            self.background_capture.append(scan)
            if len(self.background_capture) < self.background_capture_frames:
                return

            samples = self.background_capture
            bins: Dict[int, List[float]] = {}
            for frame in samples:
                for angle, distance in frame:
                    bins.setdefault(int(round(angle)) % 360, []).append(distance)
            background = {
                str(angle): statistics.median(distances)
                for angle, distances in bins.items()
                if len(distances) >= len(samples) * 0.3
            }
            self.calibrator.set_background(background)
            self.background = {int(angle): distance for angle, distance in background.items()}
            self.background_capture = None

    async def get_points_stream(self):
        # Fallback Simulation Mode
        if config.SIMULATION_MODE:
            while True:
                self.simulation_time += 0.04
                t = self.simulation_time
                x_mm = 1200.0 * math.cos(t)
                y_mm = 1500.0 + 800.0 * math.sin(t)
                self.latest_raw_point = {"x_mm": round(x_mm, 1), "y_mm": round(y_mm, 1)}

                norm = self.calibrator.map_point(x_mm, y_mm)
                pts = [{"x": norm[0], "y": norm[1]}] if norm else []
                mock_positions = [
                    (600 * math.sin(t * 0.7), 1500 + 500 * math.cos(t * 0.9)),
                    (-500 + 400 * math.cos(t * 0.5), 2000 + 300 * math.sin(t * 0.6)),
                ]
                blobs = []
                for index, (x, y) in enumerate(mock_positions, start=1):
                    position = self.calibrator.map_point(x, y)
                    if position:
                        blobs.append({
                            "id": index,
                            "x": position[0],
                            "y": position[1],
                            "r": 0.03,
                        })
                raw_blobs = []
                for index, (x, y) in enumerate(mock_positions, start=1):
                    raw_blob = {
                        "id": index,
                        "x_mm": round(x, 1),
                        "y_mm": round(y, 1),
                    }
                    position = self.calibrator.map_point(x, y)
                    if position:
                        raw_blob.update({"x": position[0], "y": position[1]})
                    raw_blobs.append(raw_blob)
                self.latest_raw_point = {
                    "x_mm": raw_blobs[0]["x_mm"],
                    "y_mm": raw_blobs[0]["y_mm"],
                }
                yield {
                    "points": pts,
                    "blobs": blobs,
                    "raw_blobs": raw_blobs,
                    "raw_sample": self.latest_raw_point,
                    "background": self.background_status(),
                }
                await asyncio.sleep(0.033)

        if not LIDAR_AVAILABLE:
            raise RuntimeError("LiDAR sensor driver is unavailable.")

        # Real LiDAR using pure-Python rplidar-roboticia
        self.lidar = RPLidar(port=config.LIDAR_PORT, baudrate=config.LIDAR_BAUDRATE, timeout=3)

        try:
            # iter_scans() har full 360-degree rotation ka list deta hai: [(quality, angle, distance), ...]
            for scan in self.lidar.iter_scans(max_buf_meas=1000):
                points_buffer: List[Dict] = []
                floor_samples: List[Tuple[float, float]] = []
                background_samples: List[Tuple[float, float]] = []
                for _, angle, distance in scan:
                    if distance > 0:
                        angle_rad = math.radians(angle)
                        x_mm = distance * math.sin(angle_rad)
                        y_mm = distance * math.cos(angle_rad)

                        if 200 <= distance <= 5000:
                            background_samples.append((angle, distance))
                            if is_background_free(angle, distance, self.background):
                                floor_samples.append((x_mm, y_mm))

                        norm = self.calibrator.map_point(x_mm, y_mm)
                        if norm:
                            points_buffer.append({"x": norm[0], "y": norm[1]})

                self.capture_background_frame(background_samples)
                self.blob_tracker.update(find_blobs(floor_samples), time.monotonic())
                blobs = []
                raw_blobs = []
                for track in self.blob_tracker.confirmed():
                    position = self.calibrator.map_point(track["x"], track["y"])
                    raw_blob = {
                        "id": int(track["id"]),
                        "x_mm": round(track["x"], 1),
                        "y_mm": round(track["y"], 1),
                    }
                    if position:
                        raw_blob.update({"x": position[0], "y": position[1]})
                    raw_blobs.append(raw_blob)
                    if position:
                        blobs.append({
                            "id": int(track["id"]),
                            "x": position[0],
                            "y": position[1],
                            "r": round(max(track["r"], 100) / 3000, 4),
                        })

                if raw_blobs:
                    self.latest_raw_point = {
                        "x_mm": raw_blobs[0]["x_mm"],
                        "y_mm": raw_blobs[0]["y_mm"],
                    }

                yield {
                    "points": points_buffer,
                    "blobs": blobs,
                    "raw_blobs": raw_blobs,
                    "raw_sample": self.latest_raw_point,
                    "background": self.background_status(),
                }
                # Event loop ko yield dein taaki FastAPI WebSocket smooth chale
                await asyncio.sleep(0.01)
        finally:
            lidar = self.lidar
            self.lidar = None
            lidar.stop()
            lidar.stop_motor()
            lidar.disconnect()