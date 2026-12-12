#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KICK & SCORE!  -  Interactive 1v1 floor-projection football  (single file)
Platform : Myra Academy LiDAR Interactive Floor        Players : exactly 2
Graphics : strictly 2D, fixed top-down camera (Pygame)

------------------------------------------------------------------------------
INSTALL / RUN
------------------------------------------------------------------------------
    pip install pygame numpy
    python kick_and_score.py                    # fullscreen, simulated input
    python kick_and_score.py --windowed         # development window
    python kick_and_score.py --res 1280x800     # 1280x800 or 1600x1000
    python kick_and_score.py --input lidar --udp-port 9000
    python kick_and_score.py --selftest         # automated tests (+screenshots)
    python kick_and_score.py --selftest --screenshots ./shots

------------------------------------------------------------------------------
INPUT MODES  (the two are kept strictly separate - see section 6)
------------------------------------------------------------------------------
SIMULATED  : development only.  NOT hardware detection.  A yellow
             "SIMULATED INPUT" badge is always shown on screen.
               Player 1 (blue)   : W A S D move, F or Left-Shift = kick swing
               Player 2 (orange) : arrow keys move, Right-Shift / Right-Ctrl = kick swing
               M  = Player 1 foot follows the mouse (mouse speed = kick speed)
               F9 = simulate sensor disconnection     P = pause   F11 = fullscreen
LIDAR      : real hardware through the UDP adapter (LidarUDPSource).  Your
             LiDAR floor software / SDK bridge must send JSON datagrams:
               {"points":[{"x":0.31,"y":0.52,"id":7,"player":1}, ...]}
             x,y = floor coordinates (default: normalised 0..1 across the
             projected area).  "id" (stable blob id) and "player" (1/2) are
             optional - if missing, players are identified by tracking.
             Use SETTINGS > CALIBRATE to map sensor coordinates onto the
             projection.  Packets must arrive continuously; if they stop for
             1.5 s the game pauses with "SENSOR DISCONNECTED".
             No vendor SDK is bundled: if your SDK is Python, subclass
             SensorSource and implement poll() (see LidarUDPSource).

On a real floor every UI button is pressed by standing on it for 1 second.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import socket
import sys
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pygame
from pygame import gfxdraw
from pygame.math import Vector2 as V2

# ============================================================================
# 1. CONFIGURATION
# ============================================================================
GAME_TITLE = "KICK & SCORE!"
DESIGN_W, DESIGN_H = 1600, 1000            # fixed 16:10 design canvas
TARGET_FPS = 60
SUPPORTED_RES = [(1280, 800), (1600, 1000)]
MATCH_OPTIONS = [60, 120, 180, 300]
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "kick_and_score_settings.json")

# Pitch (whole pitch is always visible; HUD sits above it, never overlapping)
PITCH_X0, PITCH_Y0, PITCH_W, PITCH_H = 100, 105, 1400, 860
PITCH_X1, PITCH_Y1 = PITCH_X0 + PITCH_W, PITCH_Y0 + PITCH_H
CENTER = V2(PITCH_X0 + PITCH_W / 2, PITCH_Y0 + PITCH_H / 2)
LINE_W = 5
GOAL_W, GOAL_D, POST_R = 190, 90, 8          # goal mouth, net depth, post radius
GOAL_Y0, GOAL_Y1 = CENTER.y - GOAL_W / 2, CENTER.y + GOAL_W / 2
NET_COLS, NET_ROWS = 6, 12
# real-pitch proportions (105 x 68 m) mapped on the pitch rectangle
SX, SY = PITCH_W / 105.0, PITCH_H / 68.0
PEN_D, PEN_W = 16.5 * SX, 40.32 * SY
GA_D, GA_W = 5.5 * SX, 18.32 * SY
SPOT_D = 11.0 * SX
CIRCLE_R = 9.15 * SY

# Entities
BALL_R = 36
FOOT_R = 30
INTERACT_PAD = 70                            # glow radius around ball interaction

# Ball physics
BALL_MAX_SPEED = 2300.0
DRAG = 0.55                                  # exponential rolling drag (1/s)
ROLL_DECEL = 90.0                            # constant rolling deceleration px/s^2
MIN_SPEED = 6.0
REST_WALL, REST_POST, REST_NET = 0.72, 0.60, 0.10
NET_DAMPING = 0.975                          # per physics sub-step while inside the net
PHYS_SUBSTEPS = 4

# Kick validation
KICK_MIN_SPEED = 420.0                       # px/s foot speed to count as a kick
KICK_APPROACH_RATIO = 0.45                   # foot must move toward the ball
KICK_COOLDOWN = 0.20                         # s, per foot (adjustable)
KICK_GAIN, KICK_BASE = 0.95, 120.0
FOOT_MAX_SPEED = 3600.0

# Tracking
FOOT_GRACE = 0.25                            # s a foot may vanish before it is dropped
PLAYER_GRACE = 0.6
MATCH_RADIUS = 260.0
SENSOR_TIMEOUT = 1.5
DWELL_TIME = 1.0                             # s standing on a button to press it

# Colours
P1_COLOR, P2_COLOR = (40, 150, 255), (255, 145, 30)
PLAYER_COLORS = {1: P1_COLOR, 2: P2_COLOR}
WHITE = (244, 250, 244)
GOLD = (255, 214, 64)
INK = (8, 36, 22)

DEFAULT_SETTINGS = {
    "volume": 75, "muted": False, "match_seconds": 180, "res_index": 1,
    "input": "sim", "udp_port": 9000, "calibration": None,
}


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as fh:
            s.update(json.load(fh))
    except (OSError, ValueError):
        pass
    return s


def save_settings(s: dict) -> None:
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump(s, fh, indent=2)
    except OSError:
        pass


# ============================================================================
# 2. SMALL HELPERS
# ============================================================================
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out_back(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def fmt_time(seconds: float) -> str:
    s = max(0, int(math.ceil(seconds)))
    return "%d:%02d" % (s // 60, s % 60)


# ============================================================================
# 3. LIDAR / SENSOR INTEGRATION LAYER  (simulated vs real are separate classes)
# ============================================================================
@dataclass
class Blob:
    """One detected foot/leg blob in *canvas pixel* coordinates."""
    x: float
    y: float
    pid: Optional[int] = None      # player id if the sensor already knows it
    bid: Optional[int] = None      # stable blob id if the sensor provides one


@dataclass
class SensorFrame:
    blobs: List[Blob]
    connected: bool
    simulated: bool


class Calibration:
    """Homography mapping raw sensor coordinates -> canvas pixels."""

    def __init__(self, matrix=None):
        if matrix is None:
            self.H = np.diag([float(DESIGN_W), float(DESIGN_H), 1.0])   # raw is 0..1
        else:
            self.H = np.array(matrix, dtype=float).reshape(3, 3)

    def apply(self, x: float, y: float):
        v = self.H @ np.array([x, y, 1.0])
        if abs(v[2]) < 1e-12:
            return float(x), float(y)
        return float(v[0] / v[2]), float(v[1] / v[2])

    def to_list(self):
        return self.H.tolist()

    @staticmethod
    def fit(src, dst) -> "Calibration":
        """Direct linear transform from >=4 point pairs (src raw -> dst canvas)."""
        rows = []
        for (x, y), (u, v) in zip(src, dst):
            rows.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
            rows.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
        _, _, vt = np.linalg.svd(np.array(rows, dtype=float))
        h = vt[-1].reshape(3, 3)
        h = h / h[2, 2]
        return Calibration(h)


class SensorSource:
    """Interface every input backend implements."""
    name = "base"
    simulated = True
    smoothing = 0.0          # 0 = none, 0.5 = heavy (applied by the foot tracker)
    last_error = ""

    def start(self): pass
    def stop(self): pass
    def handle_event(self, event): pass
    def poll(self, dt: float) -> SensorFrame:
        raise NotImplementedError


# ---------------------------------------------------------------- SIMULATED
class SimPlayer:
    SPACING = 22.0
    SWING_LEN = 120.0
    T_FWD, T_BACK = 0.14, 0.20
    SPEED = 430.0

    def __init__(self, pid: int, start: V2):
        self.pid = pid
        self.body = V2(start)
        self.facing = V2(1, 0) if pid == 1 else V2(-1, 0)
        self.swing_t = -1.0
        self.swing_foot = 0
        self.swing_dir = V2(self.facing)
        self.walk_phase = 0.0
        self.moving = False

    def start_swing(self, direction: V2):
        if self.swing_t < 0:
            self.swing_t = 0.0
            self.swing_dir = V2(direction)
            self.swing_foot ^= 1

    def ext(self) -> float:
        t = self.swing_t
        if t < 0:
            return 0.0
        if t < self.T_FWD:
            return self.SWING_LEN * (t / self.T_FWD) ** 2
        return self.SWING_LEN * max(0.0, 1.0 - (t - self.T_FWD) / self.T_BACK)

    def advance(self, dt: float):
        if self.swing_t >= 0:
            self.swing_t += dt
            if self.swing_t > self.T_FWD + self.T_BACK:
                self.swing_t = -1.0
        if self.moving:
            self.walk_phase += dt * 5.0 * math.tau

    def feet(self):
        f = self.facing
        left_n = V2(f.y, -f.x)
        wob = 8.0 * math.sin(self.walk_phase) if self.moving else 0.0
        lpos = self.body + left_n * self.SPACING + f * wob
        rpos = self.body - left_n * self.SPACING - f * wob
        e = self.ext()
        if e > 0:
            if self.swing_foot == 0:
                lpos = lpos + self.swing_dir * e
            else:
                rpos = rpos + self.swing_dir * e
        return lpos, rpos


class SimulatedSource(SensorSource):
    """Keyboard / mouse driven stand-in for the LiDAR floor.  DEV ONLY."""
    name = "SIMULATED"
    simulated = True
    smoothing = 0.0

    def __init__(self, use_keyboard: bool = True):
        self.use_keyboard = use_keyboard
        self.virtual = set()               # test hook: names like "p1_left", "p2_kick"
        self.forced_disconnect = False
        self.mouse_mode = False
        self.mouse_pos = V2(CENTER)
        self.players = {
            1: SimPlayer(1, V2(PITCH_X0 + PITCH_W * 0.22, CENTER.y)),
            2: SimPlayer(2, V2(PITCH_X0 + PITCH_W * 0.78, CENTER.y)),
        }
        k = pygame
        self.keymap = {
            1: {"up": [k.K_w], "down": [k.K_s], "left": [k.K_a], "right": [k.K_d],
                "kick": [k.K_f, k.K_LSHIFT]},
            2: {"up": [k.K_UP], "down": [k.K_DOWN], "left": [k.K_LEFT], "right": [k.K_RIGHT],
                "kick": [k.K_RSHIFT, k.K_RCTRL, k.K_KP0]},
        }

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F9:
                self.forced_disconnect = not self.forced_disconnect
            elif event.key == pygame.K_m:
                self.mouse_mode = not self.mouse_mode

    def _down(self, pid: int, action: str, keys) -> bool:
        if "p%d_%s" % (pid, action) in self.virtual:
            return True
        if not self.use_keyboard or keys is None:
            return False
        return any(keys[c] for c in self.keymap[pid][action])

    def poll(self, dt: float) -> SensorFrame:
        if self.forced_disconnect:
            return SensorFrame([], False, True)
        keys = pygame.key.get_pressed() if self.use_keyboard else None
        blobs: List[Blob] = []
        for pid, sp in self.players.items():
            if pid == 1 and self.mouse_mode:
                right = V2(self.mouse_pos)
                left = right + V2(-34, 58)
                blobs.append(Blob(left.x, left.y, pid, pid * 10))
                blobs.append(Blob(right.x, right.y, pid, pid * 10 + 1))
                continue
            move = V2(0, 0)
            if self._down(pid, "up", keys): move.y -= 1
            if self._down(pid, "down", keys): move.y += 1
            if self._down(pid, "left", keys): move.x -= 1
            if self._down(pid, "right", keys): move.x += 1
            sp.moving = move.length_squared() > 0
            if sp.moving:
                move = move.normalize()
                sp.facing = V2(move)
                sp.body = sp.body + move * (SimPlayer.SPEED * dt)
                sp.body.x = clamp(sp.body.x, PITCH_X0 - 40, PITCH_X1 + 40)
                sp.body.y = clamp(sp.body.y, PITCH_Y0 - 30, PITCH_Y1 + 30)
            if self._down(pid, "kick", keys):
                sp.start_swing(sp.facing)
            sp.advance(dt)
            lp, rp = sp.feet()
            blobs.append(Blob(lp.x, lp.y, pid, pid * 10))
            blobs.append(Blob(rp.x, rp.y, pid, pid * 10 + 1))
        return SensorFrame(blobs, True, True)


# --------------------------------------------------------------- REAL LIDAR
class LidarUDPSource(SensorSource):
    """Real LiDAR floor input over UDP/JSON.  This is hardware data - never
    simulated.  See module docstring for the packet format."""
    name = "LIDAR"
    simulated = False
    smoothing = 0.45

    def __init__(self, port: int = 9000, host: str = "0.0.0.0", calibration: Calibration = None):
        self.port, self.host = port, host
        self.calibration = calibration or Calibration()
        self.sock: Optional[socket.socket] = None
        self.last_packet = -1e9
        self.raw: List[tuple] = []          # last raw (x, y) before calibration
        self.blobs: List[Blob] = []
        self.packets = 0
        self.last_error = ""

    def start(self):
        self.stop()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.host, self.port))
            s.setblocking(False)
            self.sock = s
            self.last_error = ""
        except OSError as exc:
            self.sock = None
            self.last_error = "cannot open UDP %s:%s (%s)" % (self.host, self.port, exc)

    def stop(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def _parse(self, data: bytes):
        msg = json.loads(data.decode("utf-8"))
        pts = msg.get("points", [])
        raw, blobs = [], []
        for p in pts:
            x, y = float(p["x"]), float(p["y"])
            raw.append((x, y))
            cx, cy = self.calibration.apply(x, y)
            pid = p.get("player")
            bid = p.get("id")
            blobs.append(Blob(cx, cy, int(pid) if pid in (1, 2) else None,
                              int(bid) if bid is not None else None))
        self.raw, self.blobs = raw, blobs
        self.packets += 1
        self.last_packet = time.monotonic()

    def poll(self, dt: float) -> SensorFrame:
        if self.sock is not None:
            for _ in range(64):                      # drain; keep the newest frame
                try:
                    data, _addr = self.sock.recvfrom(65535)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError as exc:
                    self.last_error = str(exc)
                    break
                try:
                    self._parse(data)
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass                              # ignore malformed packets
        connected = (self.sock is not None and
                     time.monotonic() - self.last_packet < SENSOR_TIMEOUT)
        return SensorFrame(list(self.blobs) if connected else [], connected, False)


# ============================================================================
# 4. PLAYER + FOOT TRACKING
# ============================================================================
class FootTrack:
    def __init__(self, pid: int, side: str):
        self.pid, self.side = pid, side
        self.pos: Optional[V2] = None
        self.vel = V2(0, 0)
        self.speed = 0.0
        self.visible = False
        self.last_seen = -1e9
        self.bid: Optional[int] = None
        self.cooldown = 0.0
        self.near = False
        self.ball_dist = 9999.0

    def update(self, raw: V2, dt: float, smoothing: float, now: float, bid=None):
        dt = max(dt, 1.0 / 240.0)
        if self.pos is None or not self.visible:
            self.pos = V2(raw)
            self.vel = V2(0, 0)
        else:
            new = self.pos + (raw - self.pos) * (1.0 - smoothing)
            inst = (new - self.pos) / dt
            self.vel = self.vel + (inst - self.vel) * 0.7
            self.pos = new
        sp = self.vel.length()
        if sp > FOOT_MAX_SPEED:
            self.vel = self.vel * (FOOT_MAX_SPEED / sp)
            sp = FOOT_MAX_SPEED
        self.speed = sp
        self.visible = True
        self.last_seen = now
        self.bid = bid


class PlayerTrack:
    def __init__(self, pid: int):
        self.pid = pid
        self.feet: Dict[str, FootTrack] = {"L": FootTrack(pid, "L"), "R": FootTrack(pid, "R")}
        self.facing = V2(1, 0) if pid == 1 else V2(-1, 0)
        self.centroid: Optional[V2] = None
        self.last_seen = -1e9
        self.detected = False

    def visible_feet(self) -> List[FootTrack]:
        return [f for f in self.feet.values() if f.visible and f.pos is not None]


class TrackingSystem:
    """Turns raw blobs into two identified players with left/right feet,
    smoothed positions, velocity and speed."""

    def __init__(self, smoothing: float = 0.0):
        self.players = {1: PlayerTrack(1), 2: PlayerTrack(2)}
        self.smoothing = smoothing
        self.now = 0.0

    def reset(self):
        self.players = {1: PlayerTrack(1), 2: PlayerTrack(2)}

    def visible_feet(self) -> List[FootTrack]:
        out = []
        for p in self.players.values():
            out.extend(p.visible_feet())
        return out

    # -- player identification for un-grouped blobs
    def _assign(self, b: Blob) -> int:
        known = {pid: p.centroid for pid, p in self.players.items()
                 if p.centroid is not None and self.now - p.last_seen < 3.0}
        pt = V2(b.x, b.y)
        if len(known) == 2:
            return min(known, key=lambda k: pt.distance_to(known[k]))
        if len(known) == 1:
            pid, c = next(iter(known.items()))
            return pid if pt.distance_to(c) < 450 else (2 if pid == 1 else 1)
        return 1 if b.x < CENTER.x else 2

    def update(self, frame: SensorFrame, dt: float, now: float):
        self.now = now
        groups: Dict[int, List[Blob]] = {1: [], 2: []}
        for b in frame.blobs:
            pid = b.pid if b.pid in (1, 2) else self._assign(b)
            groups[pid].append(b)
        for pid, blobs in groups.items():
            self._update_player(self.players[pid], blobs, dt, now)

    def _update_player(self, p: PlayerTrack, blobs: List[Blob], dt: float, now: float):
        if len(blobs) > 2:
            ref = p.centroid or V2(blobs[0].x, blobs[0].y)
            blobs = sorted(blobs, key=lambda b: (V2(b.x, b.y) - ref).length_squared())[:2]
        pts = [V2(b.x, b.y) for b in blobs]
        slots = {"L": None, "R": None}
        used = set()
        # 1) stable ids from the sensor
        for i, b in enumerate(blobs):
            if b.bid is None:
                continue
            for side, f in p.feet.items():
                if f.bid == b.bid and f.pos is not None and slots[side] is None:
                    slots[side] = i
                    used.add(i)
                    break
        # 2) nearest-neighbour match to existing feet
        pairs = []
        for i, pt in enumerate(pts):
            if i in used:
                continue
            for side, f in p.feet.items():
                if slots[side] is None and f.pos is not None and now - f.last_seen < 1.0:
                    d = pt.distance_to(f.pos)
                    if d < MATCH_RADIUS:
                        pairs.append((d, i, side))
        for d, i, side in sorted(pairs):
            if i in used or slots[side] is not None:
                continue
            slots[side] = i
            used.add(i)
        # 3) remaining blobs fill free slots using the player's facing
        rest = [i for i in range(len(pts)) if i not in used]
        if rest:
            f = p.facing
            left_n = V2(f.y, -f.x)
            free = [s for s in ("L", "R") if slots[s] is None]
            if len(rest) >= 2 and len(free) == 2:
                rest.sort(key=lambda i: -pts[i].dot(left_n))
                slots["L"], slots["R"] = rest[0], rest[1]
            else:
                for i in rest:
                    if not free:
                        break
                    if len(free) == 2:
                        c = p.centroid if p.centroid is not None else CENTER
                        side = "L" if (pts[i] - c).dot(left_n) >= 0 else "R"
                        if side not in free:
                            side = free[0]
                    else:
                        side = free[0]
                    slots[side] = i
                    free.remove(side)
        for side, f in p.feet.items():
            i = slots[side]
            if i is not None:
                f.update(pts[i], dt, self.smoothing, now, blobs[i].bid)
            elif f.visible and now - f.last_seen > FOOT_GRACE:
                f.visible = False
                f.vel = V2(0, 0)
                f.speed = 0.0
                f.near = False
        vis = p.visible_feet()
        if vis:
            c = V2(0, 0)
            for f in vis:
                c = c + f.pos
            c = c / len(vis)
            if p.centroid is not None and (c - p.centroid).length() > 6:
                mv = c - p.centroid
                p.facing = p.facing + (mv.normalize() - p.facing) * 0.05
                if p.facing.length_squared() > 1e-6:
                    p.facing = p.facing.normalize()
            p.centroid = c
            p.last_seen = now
        p.detected = bool(vis) or (now - p.last_seen) < PLAYER_GRACE


# ============================================================================
# 5. FOOTBALL, PHYSICS, KICKS, GOALS, SCOREBOARD
# ============================================================================
class Ball:
    def __init__(self):
        self.pos = V2(CENTER)
        self.vel = V2(0, 0)
        self.angle = 0.0
        self.last_touch: Optional[int] = None
        self.spawn = 1.0              # 0..1 pop-in animation after reset

    def reset(self):
        self.pos = V2(CENTER)
        self.vel = V2(0, 0)
        self.last_touch = None
        self.spawn = 0.0


POSTS = [V2(PITCH_X0, GOAL_Y0), V2(PITCH_X0, GOAL_Y1),
         V2(PITCH_X1, GOAL_Y0), V2(PITCH_X1, GOAL_Y1)]


class BallPhysics:
    """Velocity, friction, rolling, wall / post / net collision."""

    def step(self, ball: Ball, dt: float, drag_mult: float = 1.0):
        events = []
        h = dt / PHYS_SUBSTEPS
        for _ in range(PHYS_SUBSTEPS):
            ball.pos = ball.pos + ball.vel * h
            self._posts(ball, events)
            self._bounds(ball, events)
        sp = ball.vel.length()
        if sp > 0.0:
            sp2 = max(0.0, sp - ROLL_DECEL * drag_mult * dt) * math.exp(-DRAG * drag_mult * dt)
            if sp2 < MIN_SPEED:
                ball.vel = V2(0, 0)
                sp2 = 0.0
            else:
                ball.vel = ball.vel * (sp2 / sp)
            if sp2 > BALL_MAX_SPEED:
                ball.vel = ball.vel * (BALL_MAX_SPEED / sp2)
        # 2D rolling spin (visual only)
        spin = (ball.vel.x * 0.9 + ball.vel.y * 0.35) / BALL_R * 0.45
        ball.angle = (ball.angle + math.degrees(spin) * dt) % 360.0
        if ball.spawn < 1.0:
            ball.spawn = min(1.0, ball.spawn + dt / 0.45)
        return events

    @staticmethod
    def _posts(b: Ball, ev):
        mind = BALL_R + POST_R
        for post in POSTS:
            d = b.pos - post
            dist = d.length()
            if dist < mind:
                n = d / dist if dist > 1e-6 else V2(1, 0)
                b.pos = post + n * mind
                vn = b.vel.dot(n)
                if vn < 0:
                    b.vel = b.vel - n * ((1 + REST_POST) * vn)
                    ev.append(("post", V2(b.pos), -vn))

    def _bounds(self, b: Ball, ev):
        r, p, v = BALL_R, b.pos, b.vel
        if p.y < PITCH_Y0 + r:
            p.y = PITCH_Y0 + r
            if v.y < 0:
                ev.append(("wall", V2(p.x, PITCH_Y0), -v.y))
                v.y = -v.y * REST_WALL
        elif p.y > PITCH_Y1 - r:
            p.y = PITCH_Y1 - r
            if v.y > 0:
                ev.append(("wall", V2(p.x, PITCH_Y1), v.y))
                v.y = -v.y * REST_WALL
        self._end(b, ev, left=True)
        self._end(b, ev, left=False)

    @staticmethod
    def _end(b: Ball, ev, left: bool):
        r, p, v = BALL_R, b.pos, b.vel
        line = PITCH_X0 if left else PITCH_X1
        sgn = -1 if left else 1                       # direction leaving the pitch
        out = (p.x - line) * sgn                      # centre depth beyond goal line
        if out > 0:                                   # inside the goal / net
            b.vel = b.vel * NET_DAMPING                # the net soaks up energy
            v = b.vel
            if p.y < GOAL_Y0 + r:
                p.y = GOAL_Y0 + r
                if v.y < 0:
                    v.y = -v.y * REST_NET
            elif p.y > GOAL_Y1 - r:
                p.y = GOAL_Y1 - r
                if v.y > 0:
                    v.y = -v.y * REST_NET
            lim = GOAL_D - r
            if out > lim:
                p.x = line + sgn * lim
                if v.x * sgn > 0:
                    ev.append(("net", V2(p.x, p.y), abs(v.x)))
                    v.x = -v.x * REST_NET
        elif p.y < GOAL_Y0 or p.y > GOAL_Y1:          # end wall outside the goal mouth
            if (p.x - line) * (-sgn) < r:
                p.x = line - sgn * r
                if v.x * sgn > 0:
                    ev.append(("wall", V2(line, p.y), abs(v.x)))
                    v.x = -v.x * REST_WALL


@dataclass
class KickEvent:
    pid: int
    pos: V2
    direction: V2
    power: float


class KickDetector:
    """Foot-to-ball distance, kick gesture recognition and validation."""

    def process(self, feet: List[FootTrack], ball: Ball, dt: float) -> List[KickEvent]:
        events: List[KickEvent] = []
        reach = FOOT_R + BALL_R
        for f in feet:
            f.cooldown = max(0.0, f.cooldown - dt)
            d = ball.pos - f.pos
            dist = d.length()
            f.ball_dist = dist
            f.near = dist < reach + INTERACT_PAD
            if dist >= reach:
                continue
            speed = f.vel.length()
            if dist > 1e-3:
                n = d / dist
            else:
                n = f.vel / speed if speed > 1.0 else V2(1 if f.pid == 1 else -1, 0)
            approach = f.vel.dot(n)
            if speed >= KICK_MIN_SPEED and approach >= KICK_APPROACH_RATIO * speed \
                    and f.cooldown <= 0.0:
                fdir = f.vel / speed
                dirn = fdir * 0.75 + n * 0.25
                dirn = dirn.normalize() if dirn.length_squared() > 1e-9 else n
                power = clamp(KICK_GAIN * speed + KICK_BASE, 300.0, BALL_MAX_SPEED)
                ball.vel = dirn * power
                ball.pos = f.pos + n * (reach + 1.0)
                f.cooldown = KICK_COOLDOWN
                ball.last_touch = f.pid
                events.append(KickEvent(f.pid, f.pos + n * FOOT_R, dirn, power))
            else:                                       # soft contact: dribble / trap
                ball.pos = f.pos + n * reach
                rel = ball.vel.dot(n) - f.vel.dot(n)
                if rel < 0:
                    ball.vel = ball.vel - n * (rel * 1.45)
                    ball.last_touch = f.pid
        return events


class GoalDetector:
    """A goal needs the whole ball over the goal line *inside the goal mouth*;
    crossing the outer boundary elsewhere is never a goal."""

    @staticmethod
    def check(ball: Ball) -> Optional[str]:
        y = ball.pos.y
        if not (GOAL_Y0 <= y <= GOAL_Y1):
            return None
        if ball.pos.x + BALL_R < PITCH_X0:
            return "left"
        if ball.pos.x - BALL_R > PITCH_X1:
            return "right"
        return None


class Scoreboard:
    def __init__(self):
        self.scores = {1: 0, 2: 0}
        self.time_left = 180.0
        self.total = 180.0
        self.pop = {1: 0.0, 2: 0.0}
        self.flash = 0.0
        self.floats: list = []                 # floating "+1" markers [pid, age]

    def reset(self, seconds: float):
        self.scores = {1: 0, 2: 0}
        self.time_left = float(seconds)
        self.total = max(1.0, float(seconds))
        self.pop = {1: 0.0, 2: 0.0}
        self.flash = 0.0
        self.floats = []

    def add_goal(self, pid: int):
        self.scores[pid] += 1
        self.pop[pid] = 1.0
        self.flash = 1.0
        self.floats.append([pid, 0.0])

    def tick_anim(self, dt: float):
        for k in self.pop:
            self.pop[k] = max(0.0, self.pop[k] - dt * 1.1)
        self.flash = max(0.0, self.flash - dt * 2.0)
        for f in self.floats:
            f[1] += dt
        self.floats = [f for f in self.floats if f[1] < 1.7]

    def winner(self) -> int:
        if self.scores[1] == self.scores[2]:
            return 0
        return 1 if self.scores[1] > self.scores[2] else 2


# ============================================================================
# 6. GRAPHICS GENERATION  (all procedural 2D: no external files needed)
# ============================================================================
def thick_polyline(surf, color, pts, w, closed=False):
    n = len(pts)
    for i in range(n if closed else n - 1):
        pygame.draw.line(surf, color, pts[i], pts[(i + 1) % n], w)
    r = max(1, w // 2)
    for p in pts:
        pygame.draw.circle(surf, color, (int(round(p[0])), int(round(p[1]))), r)


def arc_pts(cx, cy, r, a0, a1, n=64):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def regular_poly(cx, cy, r, rot_deg, n=5):
    return [(cx + r * math.cos(math.radians(rot_deg + 360.0 * k / n)),
             cy + r * math.sin(math.radians(rot_deg + 360.0 * k / n))) for k in range(n)]


def radial_sprite(color, radius, peak, power, yscale=1.0):
    w = radius * 2
    h = max(2, int(radius * 2 * yscale))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot((xx - w / 2 + 0.5) / (w / 2), (yy - h / 2 + 0.5) / (h / 2))
    a = (np.clip(1 - d, 0, 1) ** power) * peak
    arr = np.zeros((h, w, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = a.astype(np.uint8)
    raw = arr.tobytes()
    return pygame.image.frombuffer(raw, (w, h), "RGBA").convert_alpha()


def build_grass() -> "pygame.Surface":
    W, H = DESIGN_W, DESIGN_H
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    stripe = np.floor((xx - PITCH_X0) / (PITCH_W / 14.0)).astype(np.int32)
    light = (stripe % 2 == 0)[..., None]
    base = np.where(light, np.array([60, 176, 78], np.float32), np.array([49, 158, 66], np.float32))
    d = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
    shade = (1.08 - 0.36 * d)[..., None]
    noise = np.random.default_rng(11).normal(0, 2.3, (H, W, 1)).astype(np.float32)
    img = np.clip(base * shade + noise, 0, 255).astype(np.uint8)
    surf = pygame.surfarray.make_surface(np.ascontiguousarray(np.transpose(img, (1, 0, 2))))
    rng = random.Random(5)
    for _ in range(44):                                  # subtle grass tufts
        x = rng.randint(PITCH_X0 + 60, PITCH_X1 - 60)
        y = rng.randint(PITCH_Y0 + 40, PITCH_Y1 - 40)
        if abs(x - CENTER.x) < 150 and abs(y - CENTER.y) < 150:
            continue
        col = (36, 122, 50)
        for k in range(-2, 3):
            pygame.draw.aaline(surf, col, (x + k * 5, y), (x + k * 7, y - rng.randint(12, 20)))
    return surf


def build_pitch_layers():
    """Returns (bg_with_nets, bg_without_nets, goal_patches{side: (rect, surf)})."""
    W, H, S = DESIGN_W, DESIGN_H, 2
    grass = build_grass()
    L = pygame.Surface((W * S, H * S), pygame.SRCALPHA)
    white = (244, 250, 244, 255)
    lw = LINE_W * S

    def P(x, y):
        return (x * S, y * S)

    x0, x1, y0, y1 = PITCH_X0, PITCH_X1, PITCH_Y0, PITCH_Y1
    cx, cy = CENTER.x, CENTER.y
    thick_polyline(L, white, [P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)], lw, closed=True)
    thick_polyline(L, white, [P(cx, y0), P(cx, y1)], lw)
    thick_polyline(L, white, arc_pts(cx * S, cy * S, CIRCLE_R * S, 0, 360, 160), lw)
    pygame.draw.circle(L, white, P(cx, cy), int(7 * S))
    for left in (True, False):
        sg = 1 if left else -1
        xb = x0 if left else x1
        ya, yb = cy - PEN_W / 2, cy + PEN_W / 2
        thick_polyline(L, white, [P(xb, ya), P(xb + sg * PEN_D, ya),
                                  P(xb + sg * PEN_D, yb), P(xb, yb)], lw)
        ya, yb = cy - GA_W / 2, cy + GA_W / 2
        thick_polyline(L, white, [P(xb, ya), P(xb + sg * GA_D, ya),
                                  P(xb + sg * GA_D, yb), P(xb, yb)], lw)
        spx = xb + sg * SPOT_D
        pygame.draw.circle(L, white, P(spx, cy), int(5 * S))
        a = math.degrees(math.acos((PEN_D - SPOT_D) / CIRCLE_R))
        if left:
            pts = arc_pts(spx * S, cy * S, CIRCLE_R * S, -a, a, 48)
        else:
            pts = arc_pts(spx * S, cy * S, CIRCLE_R * S, 180 - a, 180 + a, 48)
        thick_polyline(L, white, pts, lw)
    for (kx, ky, a0) in ((x0, y0, 0), (x1, y0, 90), (x1, y1, 180), (x0, y1, 270)):
        thick_polyline(L, white, arc_pts(kx * S, ky * S, 16 * S, a0, a0 + 90, 16), lw)
    # goal frames (three sides) + posts
    for left in (True, False):
        xl = x0 if left else x1
        xb = xl - GOAL_D if left else xl + GOAL_D
        thick_polyline(L, white, [P(xl, GOAL_Y0), P(xb, GOAL_Y0), P(xb, GOAL_Y1), P(xl, GOAL_Y1)],
                       7 * S)
        for gy in (GOAL_Y0, GOAL_Y1):
            pygame.draw.circle(L, (235, 238, 235, 255), P(xl, gy), POST_R * S)
            pygame.draw.circle(L, (120, 130, 120, 255), P(xl, gy), POST_R * S, 2 * S)
    # soft projector glow of the markings
    glow = pygame.transform.smoothscale(L, (W // 4, H // 4))
    glow = pygame.transform.smoothscale(glow, (W, H))
    glow.fill((255, 255, 255, 70), special_flags=pygame.BLEND_RGBA_MULT)
    frame1x = pygame.transform.smoothscale(L, (W, H))
    # darker floor inside the goals
    for left in (True, False):
        xl = x0 - GOAL_D if left else x1
        tint = pygame.Surface((GOAL_D, int(GOAL_W)), pygame.SRCALPHA)
        tint.fill((10, 40, 24, 120))
        grass.blit(tint, (int(xl), int(GOAL_Y0)))
    nonet = grass.copy()
    nonet.blit(glow, (0, 0))
    nonet.blit(frame1x, (0, 0))
    # static nets
    NL = pygame.Surface((W * S, H * S), pygame.SRCALPHA)
    netc = (238, 246, 238, 235)
    for left in (True, False):
        for pts in net_polylines(left, None, 0.0, None):
            thick_polyline(NL, netc, [(p[0] * S, p[1] * S) for p in pts], 3)
    full = nonet.copy()
    full.blit(pygame.transform.smoothscale(NL, (W, H)), (0, 0))
    # posts drawn once more on top of the net
    for left in (True, False):
        xl = x0 if left else x1
        for gy in (GOAL_Y0, GOAL_Y1):
            gfxdraw.filled_circle(full, int(xl), int(gy), POST_R, (235, 238, 235, 255))
            gfxdraw.aacircle(full, int(xl), int(gy), POST_R, (120, 130, 120, 255))
    patches = {}
    for left in (True, False):
        rect = pygame.Rect(0, 0, GOAL_D + 14, int(GOAL_W) + 16)
        rect.topleft = (x0 - GOAL_D - 7, int(GOAL_Y0) - 8) if left else (x1 - 7, int(GOAL_Y0) - 8)
        patches["left" if left else "right"] = (rect, nonet.subsurface(rect).copy())
    return full, nonet, patches


def net_polylines(left: bool, ripple, t: float, ball_pos):
    """Net mesh lines for one goal; nodes are displaced by ripple / ball bulge."""
    xl = PITCH_X0 if left else PITCH_X1
    sg = -1 if left else 1
    dx, dy = GOAL_D / NET_COLS, GOAL_W / NET_ROWS
    nodes = []
    for i in range(NET_COLS + 1):
        row = []
        for j in range(NET_ROWS + 1):
            p = V2(xl + sg * i * dx, GOAL_Y0 + j * dy)
            if 0 < i < NET_COLS and 0 < j < NET_ROWS:
                off = V2(0, 0)
                if ripple is not None:
                    age, imp, amp = ripple
                    dv = p - imp
                    dist = dv.length()
                    if dist > 1e-3:
                        wave = math.sin(age * 20.0 - dist * 0.07) * amp * math.exp(-dist / 110.0)
                        off = off + dv / dist * wave
                if ball_pos is not None:
                    dv = p - ball_pos
                    dist = dv.length()
                    lim = BALL_R + 22
                    if 1e-3 < dist < lim:
                        off = off + dv / dist * ((lim - dist) * 0.6)
                p = p + off
            row.append((p.x, p.y))
        nodes.append(row)
    lines = []
    for j in range(NET_ROWS + 1):
        lines.append([nodes[i][j] for i in range(NET_COLS + 1)])
    for i in range(NET_COLS + 1):
        lines.append(nodes[i])
    return lines


def build_ball_frames(steps: int = 90):
    T = 2 * BALL_R + 4
    SS = 4
    HS = T * SS
    R = BALL_R * SS
    c = HS / 2
    hi = pygame.Surface((HS, HS), pygame.SRCALPHA)
    pygame.draw.circle(hi, (252, 252, 250, 255), (int(c), int(c)), int(R))
    dark = (22, 22, 26, 255)
    seam = (46, 46, 52, 255)
    rc = 0.31 * R
    cen = regular_poly(c, c, rc, -90)
    outer = []
    for k in range(5):
        a = -90 + 72 * k
        oc = (c + 0.93 * R * math.cos(math.radians(a)), c + 0.93 * R * math.sin(math.radians(a)))
        outer.append((oc, regular_poly(oc[0], oc[1], 0.30 * R, a + 180)))
    # seams
    for k in range(5):
        oc, verts = outer[k]
        pygame.draw.line(hi, seam, cen[k], verts[0], 6)
        oc2, verts2 = outer[(k + 1) % 5]

        def nearest(vs, pt):
            return min(vs, key=lambda v: (v[0] - pt[0]) ** 2 + (v[1] - pt[1]) ** 2)
        pygame.draw.line(hi, seam, nearest(verts, oc2), nearest(verts2, oc), 6)
    pygame.draw.polygon(hi, dark, cen)
    for _, verts in outer:
        pygame.draw.polygon(hi, dark, verts)
    # soft shading overlay (flat 2D illustration shading)
    yy, xx = np.mgrid[0:HS, 0:HS].astype(np.float32)
    d = np.hypot(xx - c + 0.5, yy - c + 0.5) / R
    sh = np.zeros((HS, HS, 4), np.uint8)
    sh[..., 3] = (np.clip(d, 0, 1) ** 2.4 * 70).astype(np.uint8)
    hl = np.exp(-(((xx - c + 0.30 * R) / (0.55 * R)) ** 2 + ((yy - c + 0.34 * R) / (0.55 * R)) ** 2))
    shade_bytes = sh.tobytes()                      # keep alive while the surface uses it
    shade = pygame.image.frombuffer(shade_bytes, (HS, HS), "RGBA")
    hi.blit(shade, (0, 0))
    hlarr = np.full((HS, HS, 4), 255, np.uint8)
    hlarr[..., 3] = (hl * 38).astype(np.uint8)
    hl_bytes = hlarr.tobytes()
    hi.blit(pygame.image.frombuffer(hl_bytes, (HS, HS), "RGBA"), (0, 0))
    pygame.draw.circle(hi, (28, 28, 32, 255), (int(c), int(c)), int(R), 5)
    mask = pygame.Surface((HS, HS), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (int(c), int(c)), int(R) + 1)
    hi.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    frames = []
    for i in range(steps):
        rot = pygame.transform.rotozoom(hi, i * 360.0 / steps, 1.0)
        rw, rh = rot.get_size()
        crop = rot.subsurface(((rw - HS) // 2, (rh - HS) // 2, HS, HS)).copy()
        frames.append(pygame.transform.smoothscale(crop, (T, T)).convert_alpha())
    return frames


class Assets:
    def __init__(self):
        self.bg_full, self.bg_nonet, self.goal_patch = build_pitch_layers()
        self.ball_frames = build_ball_frames()
        self.ball_shadow = radial_sprite((0, 0, 0), BALL_R + 10, 120, 1.15, 0.92)
        self.glow = {pid: radial_sprite(col, int(FOOT_R * 2.7), 175, 2.0)
                     for pid, col in PLAYER_COLORS.items()}
        self.hud_panel = self._make_panel()

    @staticmethod
    def _make_panel():
        w, h = 700, 70
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(s, (6, 28, 18, 215), (0, 0, w, h), border_radius=22)
        pygame.draw.rect(s, (*P1_COLOR, 235), (0, 0, 170, h), border_top_left_radius=22,
                         border_bottom_left_radius=22)
        pygame.draw.rect(s, (*P2_COLOR, 235), (w - 170, 0, 170, h), border_top_right_radius=22,
                         border_bottom_right_radius=22)
        pygame.draw.rect(s, (255, 255, 255, 110), (0, 0, w, h), width=2, border_radius=22)
        return s

    def ball_sprite(self, angle: float):
        return self.ball_frames[int(angle / 360.0 * len(self.ball_frames)) % len(self.ball_frames)]


# ------------------------------------------------------------------ fonts/text
_font_cache: dict = {}
_text_cache: dict = {}


FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
# (file name in ./fonts, system font name).  Order = priority.
DISPLAY_FONTS = [("LuckiestGuy-Regular.ttf", "luckiestguy"),     # main title
                 ("Bangers-Regular.ttf", "bangers"),             # title fallback
                 (None, "impact"),                               # bold heading fallback
                 (None, "arialblack")]                           # bold text fallback
BODY_FONTS = [(None, "trebuchetms"),                             # general text
              (None, "arialblack")]
DISPLAY_MIN_SIZE = 56          # text this big (titles / headings) uses the display chain


def _find_font_path(chain):
    for fname, sysname in chain:
        if fname:
            p = os.path.join(FONT_DIR, fname)
            if os.path.isfile(p):
                return p, False
        p = pygame.font.match_font(sysname)
        if p:
            return p, sysname in ("arialblack",)
    return None, True


def get_font(size: int):
    if size not in _font_cache:
        chain = DISPLAY_FONTS if size >= DISPLAY_MIN_SIZE else BODY_FONTS
        f = None
        try:
            path, bold = _find_font_path(chain)
            if path:
                f = pygame.font.Font(path, size)
                if chain is BODY_FONTS:
                    f.set_bold(True)       # Trebuchet MS Bold look for small text
        except Exception:
            f = None
        if f is None:
            f = pygame.font.Font(None, size)
        _font_cache[size] = f
    return _font_cache[size]


def render_text(text, size, color, outline=0, outline_color=(6, 30, 18)):
    key = (text, size, tuple(color), outline, tuple(outline_color))
    s = _text_cache.get(key)
    if s is None:
        f = get_font(size)
        base = f.render(text, True, color)
        if outline:
            w, h = base.get_size()
            s = pygame.Surface((w + 2 * outline, h + 2 * outline), pygame.SRCALPHA)
            o = f.render(text, True, outline_color)
            for dx in range(-outline, outline + 1):
                for dy in range(-outline, outline + 1):
                    if dx * dx + dy * dy <= outline * outline + 1:
                        s.blit(o, (outline + dx, outline + dy))
            s.blit(base, (outline, outline))
        else:
            s = base
        if len(_text_cache) > 700:
            _text_cache.clear()
        _text_cache[key] = s
    return s


RAINBOW = [(255, 214, 64), (255, 110, 100), (120, 255, 140),
           (80, 200, 255), (255, 145, 30), (255, 120, 220)]


def draw_star(surf, cx, cy, r, color, rot=-90.0):
    pts = []
    for k in range(10):
        rr = r if k % 2 == 0 else r * 0.45
        a = math.radians(rot + k * 36)
        pts.append((int(cx + rr * math.cos(a)), int(cy + rr * math.sin(a))))
    gfxdraw.filled_polygon(surf, pts, color)
    gfxdraw.aapolygon(surf, pts, color)


def draw_text(surf, text, size, color, pos, anchor="center", outline=0, shadow=0,
              alpha=255, scale=1.0, angle=0.0):
    s = render_text(text, size, color, outline)
    if scale != 1.0:
        s = pygame.transform.smoothscale(
            s, (max(1, int(s.get_width() * scale)), max(1, int(s.get_height() * scale))))
    if angle:
        s = pygame.transform.rotozoom(s, angle, 1.0)
    if alpha < 255:
        s = s.copy()
        s.set_alpha(int(alpha))
    r = s.get_rect()
    setattr(r, anchor, (int(pos[0]), int(pos[1])))
    if shadow:
        sh = render_text(text, size, (0, 0, 0), outline, (0, 0, 0))
        if scale != 1.0:
            sh = pygame.transform.smoothscale(
                sh, (max(1, int(sh.get_width() * scale)), max(1, int(sh.get_height() * scale))))
        if angle:
            sh = pygame.transform.rotozoom(sh, angle, 1.0)
        sh = sh.copy()
        sh.set_alpha(int(110 * alpha / 255))
        surf.blit(sh, (r.x + shadow, r.y + shadow))
    surf.blit(s, r)
    return r


def draw_round_rect(surf, rect, fill, radius=18, border=0, border_color=(255, 255, 255, 120)):
    rect = pygame.Rect(rect)
    tmp = pygame.Surface(rect.size, pygame.SRCALPHA)
    pygame.draw.rect(tmp, fill, tmp.get_rect(), border_radius=radius)
    if border:
        pygame.draw.rect(tmp, border_color, tmp.get_rect(), width=border, border_radius=radius)
    surf.blit(tmp, rect.topleft)


# ============================================================================
# 7. SOUND  (synthesised procedurally - no audio files required)
# ============================================================================
class SoundManager:
    SR = 44100

    def __init__(self, volume=75, muted=False):
        self.ok = False
        self.volume = volume / 100.0
        self.muted = muted
        self.sounds: dict = {}
        self.roll_ch = None
        self.rolling = False
        self.music_ch = None
        self.duck_until = 0.0
        try:
            pygame.mixer.pre_init(44100, -16, 2, 512)
            pygame.mixer.init()
            self.ok = True
            self.SR = pygame.mixer.get_init()[0]
            self._build()
            self.roll_ch = pygame.mixer.Channel(7)
            self._start_music()
        except Exception:
            self.ok = False

    # -- synthesis helpers
    def _t(self, dur):
        return np.arange(int(self.SR * dur)) / self.SR

    def _tone(self, freq, dur, decay=6.0, harm=(1,), vol=1.0):
        t = self._t(dur)
        sig = sum(np.sin(2 * np.pi * freq * h * t) / h for h in harm)
        return sig * np.exp(-t * decay) * vol / max(1, len(harm) * 0.6)

    def _noise(self, dur, lo=None, hi=None, seed=1):
        n = np.random.default_rng(seed).uniform(-1, 1, int(self.SR * dur))
        sp = np.fft.rfft(n)
        fr = np.fft.rfftfreq(len(n), 1.0 / self.SR)
        if lo is not None:
            sp[fr < lo] = 0
        if hi is not None:
            sp[fr > hi] = 0
        n = np.fft.irfft(sp, len(n))
        return n / (np.max(np.abs(n)) + 1e-9)

    @staticmethod
    def _place(dst, src, start_s, sr):
        i = int(start_s * sr)
        n = min(len(src), len(dst) - i)
        if n > 0:
            dst[i:i + n] += src[:n]

    def _mk(self, sig, gain=0.9):
        sig = np.clip(sig * gain, -1, 1)
        a = (sig * 32767).astype(np.int16)
        return pygame.sndarray.make_sound(np.ascontiguousarray(np.column_stack([a, a])))

    def _build(self):
        sr = self.SR
        t = self._t(0.22)
        freq = 180 * np.exp(-t * 9) + 50
        kick = np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 22) \
            + self._noise(0.22, None, 2500, 2) * np.exp(-t * 70) * 0.7
        self.sounds["kick"] = self._mk(kick)
        t = self._t(0.15)
        freq = 110 * np.exp(-t * 6) + 60
        self.sounds["bounce"] = self._mk(np.sin(2 * np.pi * np.cumsum(freq) / sr) * np.exp(-t * 30) * 0.8)
        self.sounds["roll"] = self._mk(self._noise(1.0, 60, 700, 3) * 0.35)
        goal = np.zeros(int(sr * 2.6))
        env = np.minimum(1, self._t(2.6) / 0.3) * np.exp(-np.maximum(0, self._t(2.6) - 1.2) * 1.8)
        self._place(goal, self._noise(2.6, 300, 3200, 4) * env * 0.55, 0, sr)
        t = self._t(0.9)
        whistle = np.sin(2 * np.pi * 2600 * t + 3 * np.sin(2 * np.pi * 28 * t)) \
            * np.minimum(1, t / 0.03) * np.exp(-np.maximum(0, t - 0.5) * 6) * 0.35
        self._place(goal, whistle, 0.0, sr)
        for i, f in enumerate((523, 659, 784, 1047)):
            self._place(goal, self._tone(f, 0.5, 5, (1, 2), 0.35), 0.15 + i * 0.12, sr)
        self.sounds["goal"] = self._mk(goal)
        self.sounds["tick"] = self._mk(self._tone(660, 0.2, 12, (1, 2), 0.9))
        self.sounds["go"] = self._mk(self._tone(990, 0.55, 5, (1, 2, 3), 0.9))
        self.sounds["click"] = self._mk(self._tone(880, 0.07, 40) + self._tone(1320, 0.07, 40, vol=0.6))
        det = self._tone(988, 0.2, 10, vol=0.7)          # the two tones differ in length
        self._place(det, self._tone(740, 0.12, 14), 0.0, sr)
        self.sounds["detect"] = self._mk(det)
        vic = np.zeros(int(sr * 2.4))
        for i, f in enumerate((523, 659, 784, 1047)):
            self._place(vic, self._tone(f, 0.9, 3, (1, 2, 3), 0.5), i * 0.18, sr)
        for f in (523, 659, 784):
            self._place(vic, self._tone(f, 1.4, 2.5, (1, 2), 0.35), 0.8, sr)
        self.sounds["victory"] = self._mk(vic)
        t = self._t(0.5)
        self.sounds["whistle"] = self._mk(np.sin(2 * np.pi * 2500 * t + 3 * np.sin(2 * np.pi * 26 * t))
                                          * np.minimum(1, t / 0.03) * np.exp(-np.maximum(0, t - 0.3) * 12) * 0.5)

    # -- background music
    def _theme(self):
        """Original looping stadium tune: 8 driving bars in A minor."""
        sr, beat = self.SR, 60.0 / 126
        n = int(32 * beat * sr)
        mix = np.zeros(n)

        def add(at, sig, vol):
            idx = (int(at * beat * sr) + np.arange(len(sig))) % n      # tails wrap: seamless loop
            np.add.at(mix, idx, sig * vol)

        def note(midi, dur, decay, harm):
            t = self._t(dur)
            f = 440.0 * 2 ** ((midi - 69) / 12)
            sig = sum(np.sin(2 * np.pi * f * h * t) / h for h in harm)
            return sig * np.minimum(1, t / 0.006) * np.exp(-t * decay) * (1 - t / dur)

        t = self._t(0.18)
        drum = np.sin(2 * np.pi * np.cumsum(130 * np.exp(-t * 25) + 45) / sr) * np.exp(-t * 18)
        clap = self._noise(0.14, 900, 5000, 7) * np.exp(-self._t(0.14) * 30)
        hat = self._noise(0.05, 7000, None, 8) * np.exp(-self._t(0.05) * 80)
        roots = (45, 41, 48, 43, 45, 41, 43, 43)
        tune = (((0, 69), (0.5, 72), (1, 76), (2.5, 74), (3, 72)),
                ((0, 69), (0.5, 72), (1, 77), (2.5, 76), (3, 72)),
                ((0, 67), (0.5, 72), (1, 76), (2, 79), (3, 76)),
                ((0, 74), (1, 71), (1.5, 74), (2, 79), (3, 74)),
                ((0, 81), (1, 76), (1.5, 72), (2.5, 76), (3, 81)),
                ((0, 77), (1, 81), (2, 84), (3, 81)),
                ((0, 79), (0.5, 79), (1.5, 74), (2, 79), (3, 83)),
                ((0, 86), (1, 83), (2, 79), (3, 74), (3.5, 71)))
        for bar, (root, melody) in enumerate(zip(roots, tune)):
            b0 = bar * 4
            for b in range(4):
                add(b0 + b, drum, 0.55)
                add(b0 + b + 0.5, hat, 0.12)
            add(b0 + 1, clap, 0.22)
            add(b0 + 3, clap, 0.22)
            for k in range(8):
                add(b0 + k * 0.5, note(root + (12 if k % 2 else 0), 0.22, 6.0, (1, 2, 3)), 0.17)
            for off, midi in melody:
                add(b0 + off, note(midi, 0.34, 5.0, (1, 3, 5)), 0.16)
        return self._mk(mix / np.max(np.abs(mix)), 0.7)

    def _start_music(self):
        here = os.path.dirname(os.path.abspath(__file__))
        song = None
        for ext in ("ogg", "wav", "mp3"):              # optional own track: music.ogg next to the game
            path = os.path.join(here, "music." + ext)
            if os.path.isfile(path):
                try:
                    song = pygame.mixer.Sound(path)
                    break
                except pygame.error:
                    pass
        pygame.mixer.set_reserved(1)                   # channel 0 is kept for the music
        self.music_ch = pygame.mixer.Channel(0)
        self.music_ch.play(song or self._theme(), loops=-1)
        self.update_music()

    def update_music(self):
        """Follows the existing volume / mute settings; dips under goal and victory sounds."""
        if not self.ok or self.music_ch is None:
            return
        duck = 0.25 if time.time() < self.duck_until else 1.0
        self.music_ch.set_volume(0.0 if self.muted else self.volume * 0.35 * duck)

    # -- playback
    def play(self, name, vol=1.0):
        if not self.ok or self.muted or name not in self.sounds:
            return
        s = self.sounds[name]
        s.set_volume(clamp(vol, 0.0, 1.0) * self.volume)
        s.play()
        if name in ("goal", "victory"):
            self.duck_until = time.time() + s.get_length()
            self.update_music()

    def update_roll(self, speed: float):
        if not self.ok:
            return
        want = (not self.muted) and speed > 25
        if want:
            if not self.rolling:
                self.roll_ch.play(self.sounds["roll"], loops=-1)
                self.rolling = True
            self.roll_ch.set_volume(clamp(speed / 1500.0, 0.0, 1.0) * 0.7 * self.volume)
        elif self.rolling:
            self.roll_ch.stop()
            self.rolling = False

    def set_volume(self, pct):
        self.volume = clamp(pct / 100.0, 0.0, 1.0)

    def set_muted(self, m):
        self.muted = m
        if m and self.rolling and self.roll_ch:
            self.roll_ch.stop()
            self.rolling = False


# ============================================================================
# 8. PARTICLES / 2D EFFECTS
# ============================================================================
class Particle:
    __slots__ = ("kind", "pos", "vel", "life", "max", "color", "size", "rot", "rotv", "drag")

    def __init__(self, kind, pos, vel, life, color, size, rot=0.0, rotv=0.0, drag=2.0):
        self.kind, self.pos, self.vel = kind, V2(pos), V2(vel)
        self.life = self.max = life
        self.color, self.size, self.rot, self.rotv, self.drag = color, size, rot, rotv, drag


class Particles:
    def __init__(self):
        self.items: List[Particle] = []

    def clear(self):
        self.items.clear()

    def ring(self, pos, color, size=60, life=0.45):
        self.items.append(Particle("ring", pos, (0, 0), life, color, size))

    def burst(self, pos, direction, n, color=(230, 255, 220)):
        for _ in range(n):
            a = math.atan2(direction.y, direction.x) + random.uniform(-0.9, 0.9)
            sp = random.uniform(120, 520)
            self.items.append(Particle("dot", pos, (math.cos(a) * sp, math.sin(a) * sp),
                                       random.uniform(0.25, 0.55), color, random.uniform(2.5, 5.5)))

    def confetti(self, pos, n, spread_dir=None, palette=None):
        palette = palette or [(255, 214, 64), (255, 90, 90), (80, 200, 255), (255, 255, 255),
                              (120, 255, 140), (255, 145, 30)]
        for _ in range(n):
            a = random.uniform(0, math.tau) if spread_dir is None else \
                math.atan2(spread_dir.y, spread_dir.x) + random.uniform(-1.2, 1.2)
            sp = random.uniform(150, 760)
            self.items.append(Particle("conf", pos, (math.cos(a) * sp, math.sin(a) * sp),
                                       random.uniform(1.1, 2.2), random.choice(palette),
                                       random.uniform(7, 13), random.uniform(0, 360),
                                       random.uniform(-540, 540), 1.6))

    def update(self, dt):
        for p in self.items:
            p.life -= dt
            p.pos = p.pos + p.vel * dt
            p.vel = p.vel * math.exp(-p.drag * dt)
            p.rot += p.rotv * dt
        self.items = [p for p in self.items if p.life > 0]

    def draw(self, surf):
        for p in self.items:
            k = clamp(p.life / p.max, 0.0, 1.0)
            x, y = int(p.pos.x), int(p.pos.y)
            if p.kind == "ring":
                r = int(lerp(10, p.size, 1 - k))
                gfxdraw.aacircle(surf, x, y, r, (*p.color, int(220 * k)))
                gfxdraw.aacircle(surf, x, y, max(1, r - 1), (*p.color, int(220 * k)))
            elif p.kind == "dot":
                gfxdraw.filled_circle(surf, x, y, max(1, int(p.size * (0.4 + 0.6 * k))),
                                      (*p.color, int(230 * k)))
            else:
                w = p.size
                h = p.size * 0.55 * abs(math.cos(math.radians(p.rot * 1.3))) + 1
                a = math.radians(p.rot)
                ca, sa = math.cos(a), math.sin(a)
                pts = [(x + ca * dx - sa * dy, y + sa * dx + ca * dy)
                       for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
                pts = [(int(a_), int(b_)) for a_, b_ in pts]
                col = (*p.color, int(255 * min(1.0, k * 2)))
                gfxdraw.filled_polygon(surf, pts, col)


# ============================================================================
# 9. UI WIDGETS (buttons work by mouse, keyboard AND standing on them with a foot)
# ============================================================================
class Button:
    def __init__(self, rect, label, action, accent=(80, 230, 120)):
        self.rect = pygame.Rect(rect)
        self.label = label                  # str or callable -> str
        self.action = action
        self.accent = accent
        self.dwell = 0.0
        self.hover = False

    def text(self):
        return self.label() if callable(self.label) else self.label


class ButtonGroup:
    def __init__(self, buttons: List[Button]):
        self.buttons = buttons
        self.sel = 0
        self.lockout = 0.8

    def reset(self):
        self.lockout = 0.8
        for b in self.buttons:
            b.dwell = 0.0

    def press(self, game, b: Button):
        game.sound.play("click")
        b.dwell = 0.0
        self.lockout = 0.6
        b.action()

    def update(self, game, dt, feet_pts, mouse_pos):
        self.lockout = max(0.0, self.lockout - dt)
        for i, b in enumerate(self.buttons):
            on_foot = any(b.rect.collidepoint(p.x, p.y) for p in feet_pts)
            b.hover = on_foot or (mouse_pos is not None and b.rect.collidepoint(mouse_pos))
            if on_foot and self.lockout <= 0:
                b.dwell += dt
                if b.dwell >= DWELL_TIME:
                    self.press(game, b)
                    return
            else:
                b.dwell = max(0.0, b.dwell - dt * 2.5)

    def click(self, game, pos):
        if self.lockout > 0.15:
            return
        for b in self.buttons:
            if b.rect.collidepoint(pos):
                self.press(game, b)
                return

    def key(self, game, e):
        if e.key in (pygame.K_UP,):
            self.sel = (self.sel - 1) % len(self.buttons)
            game.sound.play("tick", 0.4)
        elif e.key in (pygame.K_DOWN,):
            self.sel = (self.sel + 1) % len(self.buttons)
            game.sound.play("tick", 0.4)
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.lockout <= 0.15:
            self.press(game, self.buttons[self.sel])

    def draw(self, surf, t):
        for i, b in enumerate(self.buttons):
            hot = b.hover or i == self.sel
            fill = (24, 96, 54, 240) if hot else (10, 44, 28, 225)
            draw_round_rect(surf, b.rect, fill, 20, 3, (255, 255, 255, 210 if hot else 120))
            if b.dwell > 0:
                prog = clamp(b.dwell / DWELL_TIME, 0, 1)
                bar = pygame.Rect(b.rect.x + 6, b.rect.bottom - 14, int((b.rect.w - 12) * prog), 8)
                draw_round_rect(surf, bar, (*b.accent, 235), 4)
            draw_text(surf, b.text(), 42, WHITE, b.rect.center, outline=3, shadow=2)


# ============================================================================
# 10. GAME STATES
# ============================================================================
class State:
    name = "state"
    def enter(self, g, **kw): pass
    def update(self, g, dt): pass
    def draw(self, g, s): pass
    def event(self, g, e): pass


class UIState(State):
    ui: ButtonGroup

    def enter(self, g, **kw):
        self.ui.reset()

    def update(self, g, dt):
        g.particles.update(dt)
        self.ui.update(g, dt, [f.pos for f in g.tracking.visible_feet()], g.mouse_pos_if_used())

    def event(self, g, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self.ui.click(g, g.to_design(e.pos))
        elif e.type == pygame.KEYDOWN:
            self.ui.key(g, e)


class MenuState(UIState):
    name = "menu"

    def __init__(self, g):
        cx = DESIGN_W // 2
        bx = lambda y: (cx - 260, y, 520, 92)
        self.ui = ButtonGroup([
            Button(bx(430), "START GAME", lambda: g.change_state("prep")),
            Button(bx(540), "HOW TO PLAY", lambda: g.change_state("howto")),
            Button(bx(650), "SETTINGS", lambda: g.change_state("settings")),
            Button(bx(760), "QUIT", lambda: setattr(g, "running", False), (255, 110, 90)),
        ])
        self.t = 0.0

    def update(self, g, dt):
        self.t += dt
        super().update(g, dt)

    def draw(self, g, s):
        g.draw_backdrop(s, 150)
        draw_text(s, GAME_TITLE, 150, WHITE, (DESIGN_W // 2, 190), outline=9, shadow=7)
        draw_text(s, "MYRA ACADEMY  -  LIDAR INTERACTIVE FLOOR  -  1 vs 1 FOOTBALL", 28,
                  (200, 240, 205), (DESIGN_W // 2, 300))
        # animated rolling football along the bottom
        x = DESIGN_W / 2 + math.sin(self.t * 0.9) * 560
        y = 905 + math.sin(self.t * 4.0) * 5
        g.draw_ball_at(s, V2(x, y), self.t * 260.0 * math.cos(self.t * 0.9) * 0.9 + x * 0.8, 1.0)
        self.ui.draw(s, self.t)
        g.draw_feet(s)


class HowToState(UIState):
    name = "howto"

    def __init__(self, g):
        self.ui = ButtonGroup([Button((DESIGN_W // 2 - 200, 860, 400, 84), "BACK",
                                      lambda: g.change_state("menu"))])

    def draw(self, g, s):
        g.draw_backdrop(s, 170)
        draw_text(s, "HOW TO PLAY", 96, WHITE, (DESIGN_W // 2, 110), outline=6, shadow=5)
        lines = [
            ("1", "Two players stand on the floor: Player 1 (BLUE) and Player 2 (ORANGE)."),
            ("2", "Glowing circles follow your feet. A ring lights up when you are near the ball."),
            ("3", "Swing a foot into the ball to kick it - a faster swing is a harder kick."),
            ("4", "Score in the opponent's goal. The ball returns to the centre after each goal."),
            ("5", "Most goals when the clock reaches 0:00 wins the match."),
            ("6", "Menus: stand on a button for 1 second to press it."),
        ]
        y = 220
        for n, txt in lines:
            gfxdraw.filled_circle(s, 250, y + 22, 30, (*GOLD, 255))
            gfxdraw.aacircle(s, 250, y + 22, 30, (*GOLD, 255))
            draw_text(s, n, 38, INK, (250, y + 22))
            draw_text(s, txt, 36, WHITE, (310, y + 22), anchor="midleft", shadow=2)
            y += 100
        self.ui.draw(s, 0)
        g.draw_feet(s)


class SettingsState(UIState):
    name = "settings"

    def __init__(self, g):
        self.g = g
        cx = DESIGN_W // 2
        r = lambda y: (cx - 330, y, 660, 80)
        S = g.settings
        self.msg, self.msg_t = "", 0.0
        self.ui = ButtonGroup([
            Button(r(190), lambda: "DISPLAY: %dx%d" % SUPPORTED_RES[S["res_index"]], self.cycle_res),
            Button(r(280), lambda: "MATCH TIME: %s" % fmt_time(S["match_seconds"]), self.cycle_time),
            Button(r(370), lambda: "VOLUME: %d%%" % S["volume"], self.cycle_volume),
            Button(r(460), lambda: "SOUND: %s" % ("MUTED" if S["muted"] else "ON"), self.toggle_mute),
            Button(r(550), lambda: "INPUT: %s" % ("SIMULATED (DEV)" if S["input"] == "sim" else "LIDAR (UDP)"),
                   self.toggle_input),
            Button(r(640), "CALIBRATE LIDAR", self.calibrate),
            Button((cx - 200, 760, 400, 84), "BACK", lambda: g.change_state("menu")),
        ])

    def cycle_res(self):
        S = self.g.settings
        S["res_index"] = (S["res_index"] + 1) % len(SUPPORTED_RES)
        self.g.apply_display()
        save_settings(S)

    def cycle_time(self):
        S = self.g.settings
        i = MATCH_OPTIONS.index(S["match_seconds"]) if S["match_seconds"] in MATCH_OPTIONS else 0
        S["match_seconds"] = MATCH_OPTIONS[(i + 1) % len(MATCH_OPTIONS)]
        save_settings(S)

    def cycle_volume(self):
        S = self.g.settings
        S["volume"] = (int(S["volume"]) // 25 * 25 + 25) % 125
        self.g.sound.set_volume(S["volume"])
        save_settings(S)

    def toggle_mute(self):
        S = self.g.settings
        S["muted"] = not S["muted"]
        self.g.sound.set_muted(S["muted"])
        save_settings(S)

    def toggle_input(self):
        S = self.g.settings
        S["input"] = "lidar" if S["input"] == "sim" else "sim"
        self.g.switch_input(S["input"])
        save_settings(S)

    def calibrate(self):
        if self.g.settings["input"] != "lidar":
            self.msg, self.msg_t = "Calibration only applies to real LiDAR input.", 3.0
        else:
            self.g.change_state("calib")

    def update(self, g, dt):
        self.msg_t = max(0.0, self.msg_t - dt)
        super().update(g, dt)

    def draw(self, g, s):
        g.draw_backdrop(s, 170)
        draw_text(s, "SETTINGS", 96, WHITE, (DESIGN_W // 2, 100), outline=6, shadow=5)
        self.ui.draw(s, 0)
        if self.msg_t > 0:
            draw_text(s, self.msg, 32, (255, 220, 120), (DESIGN_W // 2, 900), outline=2)
        draw_text(s, "Fullscreen: F11     Pause: P     Menu: ESC", 26, (200, 240, 205),
                  (DESIGN_W // 2, 955))
        g.draw_feet(s)


class CalibrationState(State):
    """Four-corner calibration for real LiDAR input."""
    name = "calib"
    TARGETS = [(200, 170), (1400, 170), (1400, 830), (200, 830)]

    def enter(self, g, **kw):
        self.idx, self.hold, self.raw_pts, self.samples = 0, 0.0, [], []

    def update(self, g, dt):
        src = g.source
        raw = getattr(src, "raw", [])
        if raw and src.simulated is False:
            self.hold += dt
            self.samples.append(np.mean(np.array(raw, dtype=float), axis=0))
            self.samples = self.samples[-90:]
            if self.hold >= 2.0:
                self.capture(g)
        else:
            self.hold = 0.0
            self.samples = []

    def capture(self, g):
        if not self.samples:
            return
        m = np.mean(np.array(self.samples[-45:]), axis=0)
        self.raw_pts.append((float(m[0]), float(m[1])))
        g.sound.play("detect")
        self.idx += 1
        self.hold, self.samples = 0.0, []
        if self.idx >= 4:
            cal = Calibration.fit(self.raw_pts, [(float(a), float(b)) for a, b in self.TARGETS])
            g.source.calibration = cal
            g.settings["calibration"] = cal.to_list()
            save_settings(g.settings)
            g.change_state("settings")

    def event(self, g, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE:
            self.capture(g)

    def draw(self, g, s):
        g.draw_backdrop(s, 120)
        draw_text(s, "LIDAR CALIBRATION", 80, WHITE, (DESIGN_W // 2, 90), outline=5, shadow=4)
        draw_text(s, "Stand on target %d of 4 and stay still (or press SPACE)" % min(4, self.idx + 1),
                  38, WHITE, (DESIGN_W // 2, 500), outline=3)
        for i, (x, y) in enumerate(self.TARGETS):
            col = (80, 230, 120) if i < self.idx else (GOLD if i == self.idx else (200, 200, 200))
            gfxdraw.aacircle(s, x, y, 46, (*col, 255))
            gfxdraw.aacircle(s, x, y, 45, (*col, 255))
            gfxdraw.filled_circle(s, x, y, 12, (*col, 255))
        if self.idx < 4:
            x, y = self.TARGETS[self.idx]
            pygame.draw.arc(s, GOLD, (x - 60, y - 60, 120, 120), math.pi / 2,
                            math.pi / 2 + math.tau * clamp(self.hold / 2.0, 0, 1) + 0.001, 6)
        if not g.sensor_ok:
            draw_text(s, "NO LIDAR DATA RECEIVED", 40, (255, 120, 100), (DESIGN_W // 2, 600), outline=3)


class PrepState(State):
    name = "prep"

    def enter(self, g, **kw):
        g.new_match()
        self.ready_t = 0.0
        self.seen = {1: False, 2: False}

    def update(self, g, dt):
        g.particles.update(dt)
        both = True
        for pid, p in g.tracking.players.items():
            if p.detected and not self.seen[pid]:
                g.sound.play("detect")
            self.seen[pid] = p.detected
            both = both and p.detected
        self.ready_t = self.ready_t + dt if both else 0.0
        if self.ready_t >= 1.3:
            g.change_state("countdown")

    def event(self, g, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_SPACE and g.source.simulated:
            g.change_state("countdown")

    def draw(self, g, s):
        g.draw_world(s, hud=False)
        for pid, rect in ((1, (PITCH_X0, PITCH_Y0, PITCH_W // 2, PITCH_H)),
                          (2, (CENTER.x, PITCH_Y0, PITCH_W // 2, PITCH_H))):
            col = PLAYER_COLORS[pid]
            draw_round_rect(s, rect, (*col, 38), 6, 4, (*col, 160))
            cx = rect[0] + rect[2] / 2
            det = g.tracking.players[pid].detected
            draw_text(s, "PLAYER %d" % pid, 74, col, (cx, 250), outline=5, shadow=4)
            if det:
                draw_text(s, "READY", 50, WHITE, (cx + 30, 330), outline=4)
                pts = [(cx - 78, 330), (cx - 62, 346), (cx - 34, 314)]
                pygame.draw.lines(s, (90, 240, 130), False, pts, 8)
            else:
                draw_text(s, "STEP ONTO YOUR SIDE", 40, WHITE, (cx, 330), outline=3)
        draw_text(s, "WAITING FOR BOTH PLAYERS" if self.ready_t == 0 else "GET READY...", 46,
                  WHITE, (DESIGN_W // 2, 860), outline=4, shadow=3)
        if g.source.simulated:
            draw_text(s, "Simulated input - SPACE to skip", 26, (255, 230, 120), (DESIGN_W // 2, 905))
        g.draw_feet(s)
        g.scoreboard_draw(s)


class CountdownState(State):
    name = "countdown"
    STEP = 0.9

    def enter(self, g, **kw):
        g.ball.reset()
        g.ball.spawn = 0.0
        self.t = 0.0
        self.step = -1

    def update(self, g, dt):
        self.t += dt
        g.ball.spawn = min(1.0, g.ball.spawn + dt / 0.45)
        g.particles.update(dt)
        step = int(self.t / self.STEP)
        if step != self.step:
            self.step = step
            if step < 3:
                g.sound.play("tick")
            elif step == 3:
                g.sound.play("go")
        if self.t >= 4 * self.STEP:
            g.sound.play("whistle")
            g.change_state("play")

    def draw(self, g, s):
        g.draw_world(s)
        step = min(3, int(self.t / self.STEP))
        local = (self.t - step * self.STEP) / self.STEP
        label = ["3", "2", "1", "PLAY!"][step]
        sc = lerp(1.7, 1.0, ease_out_back(local * 2.2)) if local < 0.45 else 1.0
        alpha = 255 if local < 0.8 else int(255 * (1 - (local - 0.8) / 0.2))
        draw_text(s, label, 300 if label != "PLAY!" else 210, GOLD, (DESIGN_W // 2, 470),
                  outline=12, shadow=9, alpha=alpha, scale=sc)


class PlayState(State):
    name = "play"

    def enter(self, g, **kw):
        pass

    def update(self, g, dt):
        sb = g.scoreboard
        sb.time_left -= dt
        feet = g.tracking.visible_feet()
        for ev in g.kicker.process(feet, g.ball, dt):
            g.on_kick(ev)
        for ev in g.physics.step(g.ball, dt):
            g.on_physics_event(ev)
        g.sound.update_roll(g.ball.vel.length())
        g.update_effects(dt)
        side = g.goal_detector.check(g.ball)
        if side:
            g.register_goal(side)
            g.change_state("goal")
            return
        if sb.time_left <= 0:
            sb.time_left = 0
            g.sound.play("whistle")
            g.change_state("gameover")

    def event(self, g, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_p:
            g.change_state("paused")

    def draw(self, g, s):
        g.draw_world(s)


class GoalState(State):
    name = "goal"
    DURATION = 3.0
    WORD = "GOAL!"
    LETTER_SIZE, LETTER_OUTLINE = 250, 10
    _dim = None

    @classmethod
    def prewarm(cls):
        """Pre-render the big letters so the first goal does not stutter."""
        for ch in cls.WORD:
            render_text(ch, cls.LETTER_SIZE, (0, 0, 0), cls.LETTER_OUTLINE, (0, 0, 0))
            for col in RAINBOW:
                render_text(ch, cls.LETTER_SIZE, col, cls.LETTER_OUTLINE)

    def enter(self, g, **kw):
        self.t = 0.0
        self.next_wave = 0.35
        self.rebounced = False

    def update(self, g, dt):
        self.t += dt
        scorer = g.last_goal["scorer"]
        if self.t >= self.next_wave and self.next_wave < 2.3:
            self.next_wave += 0.45
            pal = [PLAYER_COLORS[scorer], WHITE, GOLD, (120, 255, 140), (255, 90, 90)]
            g.particles.confetti(V2(random.randint(150, 700), -20), 26, V2(0.3, 1), pal)
            g.particles.confetti(V2(random.randint(900, 1450), -20), 26, V2(-0.3, 1), pal)
        for ev in g.physics.step(g.ball, dt, drag_mult=3.0):
            g.on_physics_event(ev)
        g.sound.update_roll(g.ball.vel.length())
        g.update_effects(dt)
        if not self.rebounced and self.t >= self.DURATION - 0.1:
            self.rebounced = True              # score bounces again as the game resumes
            g.scoreboard.pop[scorer] = 1.0
        if self.t >= self.DURATION:
            g.ball.reset()
            g.particles.ring(CENTER, (255, 255, 255), 90, 0.6)
            g.change_state("gameover" if g.scoreboard.time_left <= 0 else "play")

    def draw(self, g, s):
        g.draw_world(s, hud=False)
        info = g.last_goal
        scorer = info["scorer"]
        col = PLAYER_COLORS[scorer]
        t = self.t
        cx, cy = DESIGN_W // 2, 450
        fade = clamp(t / 0.25, 0.0, 1.0)
        if GoalState._dim is None:
            GoalState._dim = pygame.Surface((DESIGN_W, DESIGN_H)).convert()
            GoalState._dim.fill((0, 12, 6))
        GoalState._dim.set_alpha(int(85 * fade))
        s.blit(GoalState._dim, (0, 0))
        # spinning sun rays
        n = 20
        for i in range(0, n, 2):
            a0 = t * 0.5 + i * math.tau / n
            a1 = a0 + math.tau / n
            pts = [(cx, cy),
                   (int(cx + 1800 * math.cos(a0)), int(cy + 1800 * math.sin(a0))),
                   (int(cx + 1800 * math.cos(a1)), int(cy + 1800 * math.sin(a1)))]
            gfxdraw.filled_polygon(s, pts, (*GOLD, int(42 * fade)))
        g.scoreboard_draw(s)                   # scoreboard stays bright above the dimming
        flash = clamp(1.0 - t / 0.35, 0, 1)
        if flash > 0:
            ov = pygame.Surface((DESIGN_W, DESIGN_H), pygame.SRCALPHA)
            ov.fill((255, 255, 255, int(110 * flash)))
            s.blit(ov, (0, 0))
        # pulsing frame around the goal that was hit
        gx = PITCH_X0 - GOAL_D if info["side"] == "left" else PITCH_X1
        pulse = 0.5 + 0.5 * math.sin(t * 12)
        draw_round_rect(s, (gx - 10, GOAL_Y0 - 10, GOAL_D + 10, GOAL_W + 20),
                        (*col, int(40 + 50 * pulse)), 10, 4, (*col, 230))
        # orbiting stars
        for i in range(10):
            a = t * 1.2 + i * math.tau / 10
            sx = cx + 600 * math.cos(a)
            sy = cy - 30 + 250 * math.sin(a)
            draw_star(s, int(sx), int(sy), 16 + 8 * math.sin(t * 6 + i),
                      RAINBOW[i % len(RAINBOW)], t * 120 + i * 20)
        # bouncing rainbow letters  G O A L !
        size = self.LETTER_SIZE
        widths = [render_text(ch, size, GOLD, self.LETTER_OUTLINE).get_width() - 16
                  for ch in self.WORD]
        x = cx - sum(widths) / 2
        for i, ch in enumerate(self.WORD):
            w = widths[i]
            k = ease_out_back(clamp((t - i * 0.07) / 0.4, 0.0, 1.0))
            if k > 0.02:
                bounce = -abs(math.sin(t * 6 + i * 0.8)) * 28 if t > 0.7 else 0.0
                ang = 7 * math.sin(t * 5 + i)
                draw_text(s, ch, size, RAINBOW[(int(t * 7) + i) % len(RAINBOW)],
                          (x + w / 2, 400 + bounce), outline=self.LETTER_OUTLINE, shadow=9,
                          scale=k, angle=ang)
            x += w
        # banner sliding in from the scorer's side
        p = ease_out_back(clamp((t - 0.45) / 0.5, 0.0, 1.0))
        if p > 0:
            txt = "OWN GOAL - PLAYER %d SCORES!" % scorer if info["own"] \
                else "PLAYER %d SCORES!" % scorer
            tw = render_text(txt, 56, WHITE, 4).get_width()
            bx = cx + (1.0 - p) * (-1500 if scorer == 1 else 1500)
            rect = pygame.Rect(0, 0, tw + 160, 104)
            rect.center = (int(bx), 640)
            draw_round_rect(s, rect.move(0, 8), (0, 0, 0, 110), 30)
            draw_round_rect(s, rect, (*col, 240), 30, 5, (255, 255, 255, 255))
            draw_star(s, rect.x + 58, rect.centery, 30 + 4 * math.sin(t * 8), GOLD, t * 140)
            draw_text(s, txt, 56, WHITE, (rect.x + 104, rect.centery), anchor="midleft",
                      outline=4, shadow=3)
        # big score line  1 : 0
        if t > 0.9:
            k = max(0.05, ease_out_back(clamp((t - 0.9) / 0.4, 0.0, 1.0)))
            sc = g.scoreboard.scores
            for pid, xx in ((1, cx - 170), (2, cx + 170)):
                is_s = pid == scorer
                draw_text(s, str(sc[pid]), 150, GOLD if is_s else PLAYER_COLORS[pid],
                          (xx, 810), outline=8, shadow=6,
                          scale=k * (1.0 + (0.12 * math.sin(t * 10) if is_s else 0.0)))
            draw_text(s, ":", 130, WHITE, (cx, 800), outline=7, shadow=5, scale=k)


class PausedState(UIState):
    name = "paused"

    def __init__(self, g):
        cx = DESIGN_W // 2
        self.ui = ButtonGroup([
            Button((cx - 240, 440, 480, 90), "RESUME", lambda: g.change_state("play")),
            Button((cx - 240, 550, 480, 90), "MAIN MENU", lambda: g.change_state("menu"), (255, 110, 90)),
        ])

    def enter(self, g, **kw):
        super().enter(g)
        g.sound.update_roll(0)

    def event(self, g, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_p:
            g.change_state("play")
        else:
            super().event(g, e)

    def draw(self, g, s):
        g.draw_world(s)
        ov = pygame.Surface((DESIGN_W, DESIGN_H), pygame.SRCALPHA)
        ov.fill((0, 20, 10, 150))
        s.blit(ov, (0, 0))
        draw_text(s, "PAUSED", 140, WHITE, (DESIGN_W // 2, 300), outline=8, shadow=6)
        self.ui.draw(s, 0)
        g.draw_feet(s)


class GameOverState(UIState):
    name = "gameover"

    def __init__(self, g):
        cx = DESIGN_W // 2
        self.ui = ButtonGroup([
            Button((cx - 560, 820, 520, 96), "PLAY AGAIN", lambda: g.change_state("prep")),
            Button((cx + 40, 820, 520, 96), "MAIN MENU", lambda: g.change_state("menu"), (255, 110, 90)),
        ])
        self.t = 0.0

    def enter(self, g, **kw):
        super().enter(g)
        self.t = 0.0
        g.sound.update_roll(0)
        g.sound.play("victory")
        w = g.scoreboard.winner()
        pal = [PLAYER_COLORS[w], WHITE, GOLD] if w else None
        for x in (300, 800, 1300):
            g.particles.confetti(V2(x, 420), 40, None, pal)

    def update(self, g, dt):
        self.t += dt
        if int(self.t * 2) != int((self.t - dt) * 2) and self.t < 3 and g.scoreboard.winner():
            g.particles.confetti(V2(random.randint(200, 1400), 300), 14, None,
                                 [PLAYER_COLORS[g.scoreboard.winner()], WHITE, GOLD])
        super().update(g, dt)

    def draw(self, g, s):
        g.draw_backdrop(s, 170)
        sb = g.scoreboard
        draw_text(s, "FULL TIME", 110, WHITE, (DESIGN_W // 2, 130), outline=7, shadow=5)
        for pid, x in ((1, 480), (2, 1120)):
            col = PLAYER_COLORS[pid]
            draw_text(s, "PLAYER %d" % pid, 56, col, (x, 290), outline=4, shadow=3)
            draw_text(s, str(sb.scores[pid]), 260, WHITE, (x, 470), outline=10, shadow=8)
        draw_text(s, "-", 200, WHITE, (DESIGN_W // 2, 470), outline=8)
        w = sb.winner()
        if w:
            draw_text(s, "PLAYER %d WINS!" % w, 100, PLAYER_COLORS[w], (DESIGN_W // 2, 680),
                      outline=7, shadow=5, scale=1.0 + 0.03 * math.sin(self.t * 6))
        else:
            draw_text(s, "IT'S A DRAW!", 100, GOLD, (DESIGN_W // 2, 680), outline=7, shadow=5)
        self.ui.draw(s, self.t)
        g.draw_feet(s)
        g.particles.draw(s)


STATE_CLASSES = {
    "menu": MenuState, "howto": HowToState, "settings": SettingsState,
    "calib": CalibrationState, "prep": PrepState, "countdown": CountdownState,
    "play": PlayState, "goal": GoalState, "paused": PausedState, "gameover": GameOverState,
}
SENSOR_STATES = {"prep", "countdown", "play", "goal", "paused"}


# ============================================================================
# 11. GAME  (ties everything together)
# ============================================================================
class Game:
    def __init__(self, args=None, headless=False):
        self.args = args
        self.headless = headless
        pygame.init()
        pygame.display.set_caption(GAME_TITLE)
        self.settings = load_settings()
        if args is not None:
            if getattr(args, "res", None):
                try:
                    w, h = [int(v) for v in args.res.lower().split("x")]
                    if (w, h) in SUPPORTED_RES:
                        self.settings["res_index"] = SUPPORTED_RES.index((w, h))
                except ValueError:
                    pass
            if getattr(args, "input", None):
                self.settings["input"] = args.input
            if getattr(args, "udp_port", None):
                self.settings["udp_port"] = args.udp_port
        self.fullscreen = not (headless or (args is not None and getattr(args, "windowed", False)))
        self.screen = None
        self._scaled_buf = None
        self.apply_display()
        self.canvas = pygame.Surface((DESIGN_W, DESIGN_H)).convert()
        self.assets = Assets()
        self.sound = SoundManager(self.settings["volume"], self.settings["muted"])
        self.clock = pygame.time.Clock()
        self.running = True
        self.time = 0.0
        self.mouse_active_t = 0.0
        self.source: SensorSource = None
        self.tracking = TrackingSystem()
        self.switch_input(self.settings["input"])
        self.ball = Ball()
        self.physics = BallPhysics()
        self.kicker = KickDetector()
        self.goal_detector = GoalDetector()
        self.scoreboard = Scoreboard()
        self.scoreboard.reset(self.settings["match_seconds"])
        self.particles = Particles()
        self.ripples = {"left": None, "right": None}   # [age, impact, amp]
        self.last_goal = {"side": "left", "scorer": 1, "own": False}
        self.sensor_ok = True
        self.states = {n: (c(self) if "__init__" in c.__dict__ else c())
                       for n, c in STATE_CLASSES.items()}
        self.state: State = self.states["menu"]
        self.state_name = "menu"
        self.state.enter(self)
        GoalState.prewarm()

    # ------------------------------------------------------------ display
    def apply_display(self):
        w, h = SUPPORTED_RES[self.settings["res_index"]]
        self._scaled_buf = None
        if self.headless:
            self.screen = pygame.display.set_mode((w, h))
            return
        try:
            if self.fullscreen:
                try:
                    self.screen = pygame.display.set_mode((w, h), pygame.FULLSCREEN | pygame.SCALED)
                except pygame.error:
                    self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                try:
                    dw_, dh_ = pygame.display.get_desktop_sizes()[0]
                except Exception:
                    dw_, dh_ = w, h
                fit = min(1.0, dw_ * 0.96 / w, dh_ * 0.84 / h)   # leave room for title bar + taskbar
                self.screen = pygame.display.set_mode((int(w * fit), int(h * fit)),
                                                      pygame.RESIZABLE)
        except pygame.error:
            try:
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if self.fullscreen \
                    else pygame.display.set_mode((w, h))
            except pygame.error:
                self.screen = pygame.display.set_mode((w, h))
        pygame.mouse.set_visible(not (self.fullscreen and self.settings.get("input") == "lidar"))

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.apply_display()

    def _layout(self):
        sw, sh = self.screen.get_size()
        scale = min(sw / DESIGN_W, sh / DESIGN_H)
        dw, dh = int(DESIGN_W * scale), int(DESIGN_H * scale)
        return scale, (sw - dw) // 2, (sh - dh) // 2, dw, dh

    def to_design(self, pos):
        scale, ox, oy, _, _ = self._layout()
        return V2((pos[0] - ox) / scale, (pos[1] - oy) / scale)

    def present(self):
        scale, ox, oy, dw, dh = self._layout()
        if (dw, dh) == (DESIGN_W, DESIGN_H):
            if (ox, oy) != (0, 0):
                self.screen.fill((0, 0, 0))
            self.screen.blit(self.canvas, (ox, oy))
        else:
            if self._scaled_buf is None or self._scaled_buf.get_size() != (dw, dh):
                self._scaled_buf = pygame.Surface((dw, dh)).convert()
                self.screen.fill((0, 0, 0))
            pygame.transform.smoothscale(self.canvas, (dw, dh), self._scaled_buf)
            self.screen.blit(self._scaled_buf, (ox, oy))
        pygame.display.flip()

    # ------------------------------------------------------------ input
    def switch_input(self, mode):
        if self.source is not None:
            self.source.stop()
        if mode == "lidar":
            cal = Calibration(self.settings.get("calibration")) if self.settings.get("calibration") \
                else Calibration()
            self.source = LidarUDPSource(int(self.settings.get("udp_port", 9000)), calibration=cal)
        else:
            self.source = SimulatedSource(use_keyboard=not self.headless)
        self.source.start()
        self.tracking = TrackingSystem(self.source.smoothing)

    def mouse_pos_if_used(self):
        return self.to_design(pygame.mouse.get_pos()) if (not self.headless and not self.fullscreen
                                                         or self.mouse_active_t > 0) else None

    # ------------------------------------------------------------ states
    def change_state(self, name):
        self.state_name = name
        self.state = self.states[name]
        if name in ("menu", "howto", "settings"):
            self.sound.update_roll(0)
        self.state.enter(self)

    def new_match(self):
        self.scoreboard.reset(self.settings["match_seconds"])
        self.ball.reset()
        self.ball.spawn = 1.0
        self.particles.clear()
        self.ripples = {"left": None, "right": None}

    # ------------------------------------------------------------ gameplay events
    def on_kick(self, ev: KickEvent):
        self.sound.play("kick", clamp(ev.power / 1500.0, 0.35, 1.0))
        col = PLAYER_COLORS[ev.pid]
        self.particles.ring(ev.pos, col, 70, 0.4)
        self.particles.burst(ev.pos, ev.direction, int(6 + ev.power / 160), (235, 255, 225))

    def on_physics_event(self, ev):
        kind, pos, speed = ev
        if speed > 180:
            self.sound.play("bounce", clamp(speed / 1200.0, 0.2, 0.9))
            self.particles.burst(pos, V2(0, 0) if kind == "net" else (CENTER - pos), 4 + int(speed / 250))
        if kind == "net":
            side = "left" if pos.x < CENTER.x else "right"
            self.ripples[side] = [0.0, V2(pos), min(14.0, speed / 70.0)]

    def register_goal(self, side):
        scorer = 2 if side == "left" else 1
        defender = 1 if side == "left" else 2
        own = self.ball.last_touch == defender
        self.last_goal = {"side": side, "scorer": scorer, "own": own}
        self.scoreboard.add_goal(scorer)
        self.sound.play("goal")
        self.sound.update_roll(0)
        r = self.ripples[side]
        self.ripples[side] = [0.0, V2(self.ball.pos), 16.0]
        gx = PITCH_X0 - GOAL_D / 2 if side == "left" else PITCH_X1 + GOAL_D / 2
        self.particles.confetti(V2(gx, CENTER.y), 110, V2(1 if side == "left" else -1, 0),
                                [PLAYER_COLORS[scorer], WHITE, GOLD, (120, 255, 140)])
        self.particles.confetti(V2(CENTER.x, CENTER.y), 40)
        bx = self._sb_geometry(scorer)[2]
        self.particles.confetti(V2(bx, 60), 50, V2(0, 1),
                                [PLAYER_COLORS[scorer], GOLD, WHITE, (255, 255, 120)])

    def update_effects(self, dt):
        self.particles.update(dt)
        self.scoreboard.tick_anim(dt)
        for side, r in self.ripples.items():
            if r is not None:
                r[0] += dt
                r[2] *= math.exp(-1.6 * dt)
                if r[0] > 2.4:
                    self.ripples[side] = None

    # ------------------------------------------------------------ main update / draw
    def update(self, dt):
        self.time += dt
        self.mouse_active_t = max(0.0, self.mouse_active_t - dt)
        self.sound.update_music()
        if isinstance(self.source, SimulatedSource):
            self.source.mouse_pos = self.to_design(pygame.mouse.get_pos()) if not self.headless \
                else self.source.mouse_pos
        frame = self.source.poll(dt)
        self.sensor_ok = frame.connected
        self.tracking.update(frame, dt, self.time)
        if not frame.connected and self.state_name in SENSOR_STATES:
            if self.state_name == "play":
                self.change_state("paused")
            self.sound.update_roll(0)
            return
        self.state.update(self, dt)

    def draw(self):
        s = self.canvas
        self.state.draw(self, s)
        self.draw_status(s)
        if not self.sensor_ok and self.state_name in SENSOR_STATES:
            self.draw_sensor_lost(s)

    def handle_event(self, e):
        if e.type == pygame.QUIT:
            self.running = False
            return
        if e.type == pygame.MOUSEMOTION:
            self.mouse_active_t = 3.0
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_F11:
                self.toggle_fullscreen()
                return
            if e.key == pygame.K_ESCAPE:
                if self.state_name == "menu":
                    self.running = False
                elif self.state_name == "calib":
                    self.change_state("settings")
                else:
                    self.change_state("menu")
                return
        self.source.handle_event(e)
        self.state.event(self, e)

    def run(self):
        while self.running:
            dt = min(self.clock.tick(TARGET_FPS) / 1000.0, 1.0 / 30.0)
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()
            self.present()
        self.source.stop()
        pygame.quit()

    # ------------------------------------------------------------ drawing helpers
    def draw_backdrop(self, s, dim=150):
        s.blit(self.assets.bg_full, (0, 0))
        ov = pygame.Surface((DESIGN_W, DESIGN_H), pygame.SRCALPHA)
        ov.fill((0, 18, 10, dim))
        s.blit(ov, (0, 0))

    def draw_ball_at(self, s, pos, angle, scale=1.0):
        a = self.assets
        sh = a.ball_shadow
        if scale != 1.0:
            sh = pygame.transform.smoothscale(sh, (max(1, int(sh.get_width() * scale)),
                                                   max(1, int(sh.get_height() * scale))))
        s.blit(sh, sh.get_rect(center=(int(pos.x + 7), int(pos.y + 10))))
        spr = a.ball_sprite(angle)
        if scale != 1.0:
            spr = pygame.transform.smoothscale(spr, (max(1, int(spr.get_width() * scale)),
                                                     max(1, int(spr.get_height() * scale))))
        s.blit(spr, spr.get_rect(center=(int(pos.x), int(pos.y))))

    def draw_foot(self, s, f: FootTrack):
        col = PLAYER_COLORS[f.pid]
        x, y = int(f.pos.x), int(f.pos.y)
        g = self.assets.glow[f.pid]
        s.blit(g, g.get_rect(center=(x, y)))
        gfxdraw.filled_circle(s, x, y, FOOT_R, (*col, 80))
        for dr in (0, 1):
            gfxdraw.aacircle(s, x, y, FOOT_R - dr, (*col, 255))
        gfxdraw.filled_circle(s, x, y, 6, (255, 255, 255, 210))
        if f.near:
            pulse = 0.5 + 0.5 * math.sin(self.time * 10)
            gfxdraw.filled_circle(s, x, y, FOOT_R + 14, (*col, int(35 + 35 * pulse)))
            r = FOOT_R + 14 + int(5 * pulse)
            gfxdraw.aacircle(s, x, y, r, (255, 255, 255, 200))
            gfxdraw.aacircle(s, x, y, r - 1, (*col, 255))

    def draw_feet(self, s):
        for p in self.tracking.players.values():
            vis = p.visible_feet()
            if not vis:
                continue
            for f in vis:
                self.draw_foot(s, f)
            c = p.centroid
            if c is not None:
                col = PLAYER_COLORS[p.pid]
                r = pygame.Rect(0, 0, 54, 30)
                r.center = (int(c.x), int(c.y - FOOT_R - 40))
                draw_round_rect(s, r, (*col, 215), 12)
                draw_text(s, "P%d" % p.pid, 22, WHITE, r.center)

    def draw_nets(self, s, dynamic_sides, top: bool):
        for side in dynamic_sides:
            left = side == "left"
            rp = self.ripples[side]
            ripple = (rp[0], rp[1], rp[2]) if rp else None
            bp = self.ball.pos if self.goal_zone(side).collidepoint(self.ball.pos.x, self.ball.pos.y) else None
            for pts in net_polylines(left, ripple, self.time, bp):
                pygame.draw.aalines(s, (238, 246, 238), False, pts)
                pygame.draw.aalines(s, (238, 246, 238), False, [(p[0] + 0.7, p[1] + 0.7) for p in pts])

    @staticmethod
    def goal_zone(side):
        x = PITCH_X0 - GOAL_D if side == "left" else PITCH_X1
        return pygame.Rect(int(x - BALL_R - 14), int(GOAL_Y0 - BALL_R - 14),
                           int(GOAL_D + 2 * (BALL_R + 14)), int(GOAL_W + 2 * (BALL_R + 14)))

    def draw_world(self, s, hud=True):
        a = self.assets
        s.blit(a.bg_full, (0, 0))
        dynamic = []
        for side in ("left", "right"):
            if self.ripples[side] is not None or \
                    self.goal_zone(side).collidepoint(self.ball.pos.x, self.ball.pos.y):
                dynamic.append(side)
                rect, patch = a.goal_patch[side]
                s.blit(patch, rect.topleft)
        self.draw_feet(s)
        sc = ease_out_back(self.ball.spawn) if self.ball.spawn < 1.0 else 1.0
        self.draw_ball_at(s, self.ball.pos, self.ball.angle, max(0.05, sc))
        self.draw_nets(s, dynamic, True)
        if hud:
            self.scoreboard_draw(s)
        self.particles.draw(s)

    SB_W, SB_H = 1060, 92

    def _sb_geometry(self, pid):
        r = pygame.Rect(0, 0, self.SB_W, self.SB_H)
        r.midtop = (DESIGN_W // 2, 6)
        if pid == 1:
            sec = pygame.Rect(r.x + 6, r.y + 6, 404, r.h - 12)
            bcx = sec.right - 72
        else:
            sec = pygame.Rect(r.right - 410, r.y + 6, 404, r.h - 12)
            bcx = sec.x + 72
        return r, sec, bcx

    def scoreboard_draw(self, s):
        sb = self.scoreboard
        t = self.time
        r, _, _ = self._sb_geometry(1)
        if not hasattr(self, "_sb_mask"):
            self._sb_mask = pygame.Surface((404, self.SB_H - 12), pygame.SRCALPHA)
            pygame.draw.rect(self._sb_mask, (255, 255, 255, 255), self._sb_mask.get_rect(),
                             border_radius=26)
        # panel
        draw_round_rect(s, r.move(0, 7), (0, 0, 0, 100), 32)
        border = (*GOLD, 255) if sb.flash > 0 else (255, 255, 255, 150)
        draw_round_rect(s, r, (6, 28, 18, 238), 32, 4, border)
        for pid in (1, 2):
            left = pid == 1
            _, sec, bcx = self._sb_geometry(pid)
            col = PLAYER_COLORS[pid]
            pop = sb.pop[pid]
            u = 1.0 - pop
            leading = sb.scores[pid] > sb.scores[3 - pid]
            body = tuple(min(255, int(c + (255 - c) * 0.4 * pop)) for c in col)
            draw_round_rect(s, sec, (*body, 245), 26)
            # moving shine
            shine = pygame.Surface(sec.size, pygame.SRCALPHA)
            x = int(((t * 0.45 + pid * 0.37) % 1.5 - 0.25) * sec.w)
            pygame.draw.polygon(shine, (255, 255, 255, 55),
                                [(x, 0), (x + 70, 0), (x + 20, sec.h), (x - 50, sec.h)])
            shine.blit(self._sb_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            s.blit(shine, sec.topleft)
            # avatar badge
            ax = sec.x + 50 if left else sec.right - 50
            ay = sec.centery + int(2 * math.sin(t * 3 + pid))
            ring = GOLD if leading else (255, 255, 255)
            gfxdraw.filled_circle(s, ax, ay, 32, (*ring, 255))
            gfxdraw.filled_circle(s, ax, ay, 27, (*INK, 255))
            gfxdraw.aacircle(s, ax, ay, 27, (*INK, 255))
            draw_text(s, "P%d" % pid, 30, WHITE, (ax, ay))
            if leading:
                draw_star(s, ax + (26 if left else -26), sec.y + 6 + int(3 * math.sin(t * 5)),
                          14, GOLD, t * 90)
            draw_text(s, "PLAYER %d" % pid, 28, WHITE,
                      (sec.x + 96, sec.centery) if left else (sec.right - 96, sec.centery),
                      anchor="midleft" if left else "midright", outline=2, shadow=2)
            # score box (bounces, wobbles and glows when a goal is scored)
            k = 1.0 + 0.5 * (1.0 - ease_out_back(u)) if pop > 0 else 1.0
            box = pygame.Rect(0, 0, int(104 * k), int(72 * k))
            box.center = (bcx, sec.centery)
            if pop > 0:
                infl = int(u * 100)
                draw_round_rect(s, box.inflate(infl, infl), (*GOLD, 0), 24, 5, (*GOLD, int(235 * pop)))
            draw_round_rect(s, box, (10, 40, 26, 255) if pop <= 0 else (60, 50, 8, 255), 22, 4,
                            (255, 255, 255, 230) if pop <= 0 else (*GOLD, 255))
            wob = 14 * math.sin(u * 20) * pop
            draw_text(s, str(sb.scores[pid]), 64, WHITE if pop <= 0 else GOLD,
                      box.center, outline=3, scale=k, angle=wob)
        # timer capsule
        c = pygame.Rect(0, 0, 214, 76)
        c.center = r.center
        frac = clamp(sb.time_left / sb.total, 0.0, 1.0)
        low = 0 < sb.time_left <= 10
        if low:
            g = int(4 + 8 * abs(math.sin(t * 6)))
            draw_round_rect(s, c.inflate(g * 2, g * 2), (255, 70, 60, 0), 30, 4, (255, 90, 80, 210))
        draw_round_rect(s, c, (4, 20, 12, 255), 26, 3, (255, 255, 255, 180))
        bar = pygame.Rect(c.x + 18, c.bottom - 15, c.w - 36, 8)
        draw_round_rect(s, bar, (255, 255, 255, 50), 4)
        if frac > 0:
            bc = (90, 230, 120) if frac > 0.5 else (255, 214, 64) if frac > 0.2 else (255, 100, 90)
            fill = bar.copy()
            fill.w = max(8, int(bar.w * frac))
            draw_round_rect(s, fill, (*bc, 255), 4)
        pulse = 1.0 + (0.14 * abs(math.sin(t * 6)) if low else 0.0)
        tc = (255, 110, 100) if low and int(t * 3) % 2 == 0 else WHITE
        draw_text(s, fmt_time(sb.time_left), 58, tc, (c.centerx, c.centery - 6),
                  outline=3, scale=pulse)
        if sb.flash > 0:
            draw_round_rect(s, r, (255, 255, 255, int(90 * sb.flash)), 32)
        # floating "+1" that pops out of the scorer's box and drifts down
        for pid, age in sb.floats:
            _, _, bcx = self._sb_geometry(pid)
            kk = max(0.05, ease_out_back(age / 0.35))
            a = 255 if age < 1.1 else int(255 * max(0.0, 1.0 - (age - 1.1) / 0.6))
            draw_text(s, "+1", 96, GOLD, (bcx, r.bottom + 40 + age * 70), outline=6,
                      shadow=5, alpha=a, scale=kk)

    def draw_status(self, s):
        if self.state_name in ("menu", "howto", "settings", "calib"):
            y = 984
        else:
            y = 984
        if self.source.simulated:
            right = None
            if self.state_name in ("prep", "countdown", "play", "goal", "paused"):
                right = "P1: WASD+F    P2: ARROWS+R-SHIFT    M: mouse    F9: drop sensor    P: pause"
            # long text when there is room, short text otherwise (never overlap)
            left = "SIMULATED INPUT (dev mode - not LiDAR)" if right else \
                "SIMULATED INPUT (development mode - not LiDAR hardware)"
            lw = render_text(left, 22, (255, 225, 90), 2).get_width()
            draw_text(s, left, 22, (255, 225, 90), (16, y), anchor="midleft", outline=2)
            if right:
                avail = DESIGN_W - 16 - (16 + lw + 30)
                size = 20
                while size > 12 and render_text(right, size, (215, 240, 215), 2).get_width() > avail:
                    size -= 1
                draw_text(s, right, size, (215, 240, 215), (DESIGN_W - 16, y),
                          anchor="midright", outline=2)
        else:
            col = (110, 240, 140) if self.sensor_ok else (255, 110, 100)
            draw_text(s, "LIDAR  %s  (UDP :%d)" % ("LIVE" if self.sensor_ok else "NO SIGNAL",
                                                  self.source.port), 22, col, (16, y),
                      anchor="midleft", outline=2)
        # per-player missing warning during active play
        if self.state_name == "play" and self.sensor_ok:
            for pid, p in self.tracking.players.items():
                if not p.detected:
                    draw_text(s, "PLAYER %d NOT DETECTED" % pid, 30, PLAYER_COLORS[pid],
                              (DESIGN_W // 2 + (-300 if pid == 1 else 300), 92), outline=3)

    def draw_sensor_lost(self, s):
        ov = pygame.Surface((DESIGN_W, DESIGN_H), pygame.SRCALPHA)
        ov.fill((20, 0, 0, 175))
        s.blit(ov, (0, 0))
        draw_text(s, "SENSOR DISCONNECTED", 100, (255, 110, 100), (DESIGN_W // 2, 430),
                  outline=7, shadow=5)
        msg = "Game paused - waiting for floor tracking data..."
        if self.source.simulated:
            msg += "   (press F9 to reconnect the simulation)"
        elif self.source.last_error:
            msg = self.source.last_error
        draw_text(s, msg, 34, WHITE, (DESIGN_W // 2, 540), outline=3)
        a = self.time * 5
        for i in range(8):
            k = ((i - a) % 8) / 8.0
            ang = i / 8 * math.tau
            gfxdraw.filled_circle(s, int(DESIGN_W / 2 + math.cos(ang) * 46), int(650 + math.sin(ang) * 46),
                                  9, (255, 255, 255, int(40 + 215 * (1 - k))))


# ============================================================================
# 12. TESTS  (python kick_and_score.py --selftest)
# ============================================================================
class _T:
    ok = fail = 0

    @classmethod
    def check(cls, name, cond, info=""):
        if cond:
            cls.ok += 1
            print("  PASS  %s %s" % (name, info))
        else:
            cls.fail += 1
            print("  FAIL  %s %s" % (name, info))


def run_logic_tests() -> bool:
    """Display-free tests: physics, kicks, goals, tracking, calibration, sensor I/O."""
    print("== logic tests ==")
    dt = 1 / 60.0
    ph, kd, gd = BallPhysics(), KickDetector(), GoalDetector()

    # --- ball physics: friction, stop
    b = Ball(); b.vel = V2(900, 0)
    for _ in range(600):
        ph.step(b, dt)
    _T.check("friction stops the ball", b.vel.length() == 0 and b.pos.x > CENTER.x,
             "(travelled %.0fpx)" % (b.pos.x - CENTER.x))

    # --- wall bounce keeps ball on the pitch
    b = Ball(); b.pos = V2(CENTER.x, PITCH_Y0 + 60); b.vel = V2(0, -1500)
    evs = []
    for _ in range(30):
        evs += ph.step(b, dt)
    _T.check("boundary bounce", b.pos.y >= PITCH_Y0 + BALL_R - 0.01 and b.vel.y > 0,
             "(y=%.0f)" % b.pos.y)
    _T.check("wall event emitted", any(e[0] == "wall" for e in evs))

    # --- goals both sides, with scoring detection
    for side, vx in (("left", -1800), ("right", 1800)):
        b = Ball(); b.vel = V2(vx, 0); got = None
        for _ in range(240):
            ph.step(b, dt); got = gd.check(b)
            if got:
                break
        _T.check("goal detected %s" % side, got == side)
    # ball stays inside the net (back-net bounce)
    for _ in range(180):
        ph.step(b, dt, 3.0)
    _T.check("ball held by back net", b.pos.x <= PITCH_X1 + GOAL_D and b.pos.x > PITCH_X1)

    # --- outer boundary outside goal mouth is NOT a goal
    b = Ball(); b.pos = V2(CENTER.x, PITCH_Y0 + 80); b.vel = V2(-1800, 0); got = None
    for _ in range(240):
        ph.step(b, dt); got = got or gd.check(b)
    _T.check("end line outside goal mouth is not a goal", got is None and b.pos.x >= PITCH_X0 + BALL_R - 1,
             "(x=%.0f)" % b.pos.x)
    # post hit
    b = Ball(); b.pos = V2(PITCH_X0 + 200, GOAL_Y0); b.vel = V2(-1500, 0); evs = []
    for _ in range(60):
        evs += ph.step(b, dt)
    _T.check("goal post collision", any(e[0] == "post" for e in evs) and gd.check(b) is None)

    # --- kick detection: direction + strength
    def make_foot(pid, pos, vel):
        f = FootTrack(pid, "R"); f.pos = V2(pos); f.vel = V2(vel); f.visible = True
        return f
    b = Ball(); b.pos = V2(500, 500)
    f = make_foot(1, (440, 500), (1500, 0))
    ev = kd.process([f], b, dt)
    _T.check("fast foot kicks ball", len(ev) == 1 and b.vel.x > 1000 and abs(b.vel.y) < 1e-6,
             "(ball speed %.0f)" % b.vel.length())
    b2 = Ball(); b2.pos = V2(500, 500)
    f2 = make_foot(1, (440, 500), (700, 0))
    kd.process([f2], b2, dt)
    _T.check("kick strength scales with foot speed", 0 < b2.vel.x < b.vel.x,
             "(%.0f < %.0f)" % (b2.vel.x, b.vel.x))
    b3 = Ball(); b3.pos = V2(500, 500)
    f3 = make_foot(1, (500, 440), (0, 1500))
    kd.process([f3], b3, dt)
    _T.check("kick direction follows foot movement", b3.vel.y > 1000 and abs(b3.vel.x) < 1e-6)
    f.vel = V2(1500, 0); f.pos = V2(440, 500); b.vel = V2(0, 0); b.pos = V2(500, 500)
    ev = kd.process([f], b, dt)
    _T.check("kick cooldown blocks repeated kicks", len(ev) == 0)
    b4 = Ball(); b4.pos = V2(500, 500)
    f4 = make_foot(2, (440, 500), (150, 0))
    ev = kd.process([f4], b4, dt)
    _T.check("slow foot only pushes (no kick)", len(ev) == 0 and b4.vel.x < 400)
    f5 = make_foot(1, (440, 500), (-1500, 0)); b5 = Ball(); b5.pos = V2(500, 500)
    _T.check("foot moving away does not kick", len(kd.process([f5], b5, dt)) == 0)
    f6 = make_foot(1, (380, 500), (1500, 0)); b6 = Ball(); b6.pos = V2(500, 500)
    kd.process([f6], b6, dt)
    _T.check("foot-to-ball distance + near flag", abs(f6.ball_dist - 120) < 1e-6 and f6.near)

    # --- calibration homography
    true_H = np.array([[1200., 80., 150.], [-40., 900., 120.], [0.0001, 0.00005, 1.]])
    src = [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9), (0.5, 0.5)]
    dst = []
    for x, y in src:
        v = true_H @ np.array([x, y, 1.0]); dst.append((v[0] / v[2], v[1] / v[2]))
    cal = Calibration.fit(src[:4], dst[:4]); px, py = cal.apply(*src[4])
    _T.check("coordinate calibration (homography)", abs(px - dst[4][0]) < 1e-3 and abs(py - dst[4][1]) < 1e-3)

    # --- two-player tracking from ungrouped blobs (real-LiDAR style)
    tr = TrackingSystem(0.4); t = 0.0
    for _ in range(30):
        t += dt
        blobs = [Blob(400, 500), Blob(420, 560), Blob(1200, 480), Blob(1190, 540)]
        tr.update(SensorFrame(blobs, True, False), dt, t)
    _T.check("two players identified by side", tr.players[1].detected and tr.players[2].detected
             and tr.players[1].centroid.x < CENTER.x < tr.players[2].centroid.x)
    _T.check("left/right feet assigned", all(p.feet[s].visible for p in tr.players.values() for s in "LR"))
    old = V2(tr.players[2].feet["L"].pos)
    for i in range(12):            # player 1 walks across the pitch, identities persist
        t += dt
        blobs = [Blob(400 + 40 * i, 500), Blob(420 + 40 * i, 560), Blob(1200, 480), Blob(1190, 540)]
        tr.update(SensorFrame(blobs, True, False), dt, t)
    _T.check("player identity persists while moving", tr.players[1].centroid.x > 700
             and tr.players[2].centroid.x > 1100)
    # foot velocity / speed
    tr = TrackingSystem(0.0); t = 0.0
    for i in range(20):
        t += dt
        tr.update(SensorFrame([Blob(300 + 25 * i, 500, 1, 10)], True, False), dt, t)
    ft = [f for f in tr.players[1].feet.values() if f.visible][0]
    _T.check("foot movement speed + direction", abs(ft.speed - 1500) < 80 and ft.vel.x > 0 and abs(ft.vel.y) < 5,
             "(%.0f px/s)" % ft.speed)
    for i in range(30):
        t += dt
        tr.update(SensorFrame([], True, False), dt, t)
    _T.check("lost foot is dropped after grace", not tr.players[1].visible_feet())

    # --- simulated input source -> kick the ball end to end
    sim = SimulatedSource(use_keyboard=False)
    trk = TrackingSystem(sim.smoothing); ball = Ball(); t = 0.0
    sim.players[1].body = V2(CENTER.x - 160, CENTER.y); ball.pos = V2(CENTER.x - 20, CENTER.y)
    sim.virtual.add("p1_right")
    for _ in range(4):
        t += dt; trk.update(sim.poll(dt), dt, t)
    sim.virtual.discard("p1_right"); sim.virtual.add("p1_kick")
    hit = []
    for _ in range(40):
        t += dt; trk.update(sim.poll(dt), dt, t)
        hit += kd.process(trk.visible_feet(), ball, dt); ph.step(ball, dt)
    _T.check("simulated kick moves the ball toward the opponent", len(hit) >= 1 and ball.pos.x > CENTER.x,
             "(ball x=%.0f)" % ball.pos.x)
    _T.check("simulated source is flagged as simulated", sim.simulated and not LidarUDPSource().simulated)
    sim.forced_disconnect = True
    _T.check("simulated sensor disconnection", not sim.poll(dt).connected)

    # --- real LiDAR UDP adapter with loopback test traffic (NOT hardware)
    port = 39517
    lid = LidarUDPSource(port=port, host="127.0.0.1"); lid.start()
    if lid.sock is None:
        print("  SKIP  UDP adapter test (cannot bind loopback: %s)" % lid.last_error)
    else:
        _T.check("lidar reports disconnected before data", not lid.poll(dt).connected)
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        pkt = {"points": [{"x": 0.25, "y": 0.5, "id": 3}, {"x": 0.75, "y": 0.5, "player": 2}]}
        tx.sendto(json.dumps(pkt).encode(), ("127.0.0.1", port)); time.sleep(0.05)
        fr = lid.poll(dt)
        _T.check("lidar UDP packet decoded + calibrated",
                 fr.connected and not fr.simulated and len(fr.blobs) == 2 and
                 abs(fr.blobs[0].x - 0.25 * DESIGN_W) < 1e-6 and fr.blobs[1].pid == 2)
        tx.sendto(b"garbage{", ("127.0.0.1", port)); time.sleep(0.05)
        _T.check("malformed packet ignored", lid.poll(dt).connected)
        lid.last_packet = time.monotonic() - SENSOR_TIMEOUT - 0.1
        _T.check("lidar timeout -> sensor disconnected", not lid.poll(dt).connected)
        tx.close(); lid.stop()

    # --- scoreboard
    sb = Scoreboard(); sb.reset(120); sb.add_goal(1); sb.add_goal(1); sb.add_goal(2)
    _T.check("scoreboard + winner", sb.scores == {1: 2, 2: 1} and sb.winner() == 1 and fmt_time(75) == "1:15")
    print("logic tests: %d passed, %d failed" % (_T.ok, _T.fail))
    return _T.fail == 0


def run_selftest(shots_dir=None) -> bool:
    ok = run_logic_tests()
    print("== game-flow + rendering tests (headless) ==")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    g = Game(None, headless=True)
    g.settings["match_seconds"] = 20
    dt = 1 / 60.0
    if shots_dir:
        os.makedirs(shots_dir, exist_ok=True)

    def shot(name):
        if shots_dir:
            pygame.image.save(g.canvas, os.path.join(shots_dir, name + ".png"))

    def step(n=1):
        for _ in range(n):
            g.update(dt); g.draw()

    def check(name, cond, info=""):
        _T.check(name, cond, info)

    step(5); shot("01_menu")
    # press START GAME by standing on it (foot dwell)
    btn = g.state.ui.buttons[0]
    sp = g.source.players[1]; sp.body = V2(btn.rect.centerx, btn.rect.centery)
    step(int(2.5 / dt))
    check("menu button pressed by foot dwell", g.state_name == "prep")
    sp.body = V2(PITCH_X0 + PITCH_W * 0.22, CENTER.y)
    step(10); shot("02_prep")
    step(int(2.0 / dt))
    check("both players detected -> countdown", g.state_name == "countdown")
    step(int(1.2 / dt)); shot("03_countdown")
    step(int(3.0 / dt))
    check("countdown -> play", g.state_name == "play")
    # timer runs
    t0 = g.scoreboard.time_left; step(30)
    check("game timer counts down", g.scoreboard.time_left < t0)
    step(2); shot("04_play")
    # score goals: P1 shoots right (move both players out of the ball's path)
    g.source.players[1].body = V2(408, 850); g.source.players[2].body = V2(1192, 250)
    step(5)
    g.ball.pos = V2(PITCH_X1 - 300, CENTER.y); g.ball.vel = V2(1800, 0); g.ball.last_touch = 1
    for _ in range(120):
        step()
        if g.state_name == "goal":
            break
    check("goal -> GOAL state", g.state_name == "goal")
    check("P1 score updated immediately", g.scoreboard.scores[1] == 1 and g.last_goal["scorer"] == 1)
    step(25); shot("05_goal")
    step(int(3.2 / dt))
    check("ball reset to centre after goal", g.state_name == "play" and (g.ball.pos - CENTER).length() < 1)
    # own goal attribution: P1 touches ball into own (left) goal -> P2 scores
    g.ball.pos = V2(PITCH_X0 + 300, CENTER.y); g.ball.vel = V2(-1800, 0); g.ball.last_touch = 1
    for _ in range(120):
        step()
        if g.state_name == "goal":
            break
    check("own goal credited to opponent", g.scoreboard.scores[2] == 1 and g.last_goal["own"])
    step(int(3.2 / dt))
    # sensor disconnection during play
    g.source.forced_disconnect = True; step(3); shot("06_sensor_lost")
    check("sensor loss pauses the game", g.state_name == "paused" and not g.sensor_ok)
    g.source.forced_disconnect = False; step(3)
    g.change_state("play"); step(5)
    # time up -> game over
    g.scoreboard.time_left = 0.05; step(10)
    check("time up -> game over", g.state_name == "gameover")
    step(30); shot("07_gameover")
    for name in ("howto", "settings", "calib", "paused"):
        g.change_state(name); step(3); shot("08_" + name)
    # 1280x800 output scaling
    g.settings["res_index"] = 0; g.apply_display(); g.present()
    check("1280x800 presents with 16:10 letterbox", g.screen.get_size() == (1280, 800))
    g.settings["res_index"] = 1; g.apply_display(); g.present()
    check("1600x1000 presents", g.screen.get_size() == (1600, 1000))
    # performance (update + draw, headless)
    g.change_state("prep"); g.change_state("countdown"); g.change_state("play")
    g.ball.vel = V2(900, 300)
    t0 = time.perf_counter(); n = 300
    for _ in range(n):
        g.update(dt); g.draw()
    ms = (time.perf_counter() - t0) / n * 1000
    check("frame cost under 16.6 ms (60 FPS budget)", ms < 16.6, "(%.1f ms/frame)" % ms)
    print("self-test: %d passed, %d failed" % (_T.ok, _T.fail))
    pygame.quit()
    return ok and _T.fail == 0


# ============================================================================
# 13. ENTRY POINT
# ============================================================================
def _prepare_display_env():
    """Crisp graphics on Windows with display scaling (125%/150%): without this
    Windows renders the game at low resolution and stretches it."""
    os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")   # smooth fullscreen scaling
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    _prepare_display_env()
    ap = argparse.ArgumentParser(description="KICK & SCORE! - LiDAR interactive floor football")
    ap.add_argument("--windowed", action="store_true", help="run in a window instead of fullscreen")
    ap.add_argument("--res", help="1280x800 or 1600x1000")
    ap.add_argument("--input", choices=["sim", "lidar"], help="simulated (dev) or real LiDAR input")
    ap.add_argument("--udp-port", type=int, help="LiDAR UDP port (default 9000)")
    ap.add_argument("--selftest", action="store_true", help="run automated tests and exit")
    ap.add_argument("--logic-only", action="store_true", help="with --selftest: skip rendering tests")
    ap.add_argument("--screenshots", help="with --selftest: directory for screenshots")
    args = ap.parse_args()
    if args.selftest:
        if args.logic_only:
            sys.exit(0 if run_logic_tests() else 1)
        sys.exit(0 if run_selftest(args.screenshots) else 1)
    Game(args).run()


if __name__ == "__main__":
    main()
