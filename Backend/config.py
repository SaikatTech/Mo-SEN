import os

# LiDAR Hardware Settings
LIDAR_PORT = os.getenv("LIDAR_PORT", "/dev/ttyUSB0")
LIDAR_BAUDRATE = int(os.getenv("LIDAR_BAUDRATE", "256000"))

_simulation_mode = os.getenv("SIMULATION_MODE", "false").strip().lower()
if _simulation_mode not in {"1", "0", "true", "false", "yes", "no", "on", "off"}:
    raise ValueError("SIMULATION_MODE must be a boolean value")
SIMULATION_MODE = _simulation_mode in {"1", "true", "yes", "on"}

# Physical Floor Active Area (in millimeters)
# Projector ke 16:10 ya 4:3 floor projection area ko naap kar yahan dalein
FLOOR_X_MIN = -1500.0
FLOOR_X_MAX = 1500.0
FLOOR_Y_MIN = 500.0
FLOOR_Y_MAX = 2500.0