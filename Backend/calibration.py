import json
import os
import numpy as np
from typing import Dict, List, Optional, Tuple

CALIB_FILE = os.path.join(os.path.dirname(__file__), "calibration.json")


class FloorCalibrator:
    def __init__(self):
        # Default fallback rectangle (in mm) agar abhi tak calibration nahi hui hai
        self.src_corners = np.array([
            [-1500.0, 500.0],   # Top-Left
            [1500.0, 500.0],    # Top-Right
            [1500.0, 2500.0],   # Bottom-Right
            [-1500.0, 2500.0],  # Bottom-Left
        ], dtype=np.float64)

        # Normalized destination corners (0.0 to 1.0)
        self.dst_corners = np.array([
            [0.0, 0.0],  # Top-Left
            [1.0, 0.0],  # Top-Right
            [1.0, 1.0],  # Bottom-Right
            [0.0, 1.0],  # Bottom-Left
        ], dtype=np.float64)

        self.H = None
        self.background: Dict[str, float] = {}
        self.load()

    def compute_homography(self):
        """4 physical points -> 4 normalized screen corners ka 3x3 Homography matrix"""
        A = []
        for (x, y), (u, v) in zip(self.src_corners, self.dst_corners):
            A.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
            A.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
        A = np.array(A, dtype=np.float64)
        _, _, Vt = np.linalg.svd(A)
        H = Vt[-1].reshape(3, 3)
        self.H = H / H[2, 2]

    def map_point(self, x_mm: float, y_mm: float) -> Optional[Tuple[float, float]]:
        """Physical (x_mm, y_mm) ko calibrated (0.0..1.0, 0.0..1.0) mein badalta hai"""
        if self.H is None:
            self.compute_homography()

        vec = np.array([x_mm, y_mm, 1.0], dtype=np.float64)
        mapped = self.H @ vec
        if abs(mapped[2]) < 1e-8:
            return None

        nx = float(mapped[0] / mapped[2])
        ny = float(mapped[1] / mapped[2])

        if 0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0:
            return round(nx, 4), round(ny, 4)
        return None

    def set_corners(self, corners: List[List[float]]):
        """4 corners [[x1,y1], [x2,y2], [x3,y3], [x4,y4]] save karta hai"""
        if len(corners) != 4:
            raise ValueError("Exactly 4 corners required")
        self.src_corners = np.array(corners, dtype=np.float64)
        self.compute_homography()
        self.save()

    def save(self):
        with open(CALIB_FILE, "w") as f:
            json.dump(
                {
                    "corners": self.src_corners.tolist(),
                    "background": self.background,
                },
                f,
                indent=2,
            )

    def load(self):
        if os.path.exists(CALIB_FILE):
            try:
                with open(CALIB_FILE, "r") as f:
                    data = json.load(f)
                    if "corners" in data and len(data["corners"]) == 4:
                        self.src_corners = np.array(data["corners"], dtype=np.float64)
                    self.background = {
                        str(int(angle) % 360): float(distance)
                        for angle, distance in data.get("background", {}).items()
                        if float(distance) > 0
                    }
            except Exception as e:
                print(f"Failed to load calibration.json: {e}")
        self.compute_homography()

    def set_background(self, background: Dict[str, float]):
        self.background = background
        self.save()