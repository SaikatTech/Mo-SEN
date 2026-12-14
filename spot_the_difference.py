#!/usr/bin/env python3
"""
SPOT THE DIFFERENCE - LOOK. FIND. WIN!
Myra Academy LiDAR Interactive Floor | Premium Illustrated Realism, High-FPS Edition
Single-file complete playable release:
- Strictly 2D, Single Player ONLY, 1 calibrated foot
- Exactly 5 levels, 50 unique source scenes across 10 categories
- Session randomizer with persistent cycle history (5 unique images per session)
- Masked-edit pair generator + pixel-exact NumPy pair verifier
- One-Euro adaptive filter, modular LiDAR adapter + built-in Simulator mode
- Pre-rendered rainbow/glossy typography cache, 400-slot particle pool, layered caching
- Procedural music & 19 SFX synthesizer with ducking & cooldowns
- Full UI flow: Main Menu, Level Select, Instructions, Calibration, Loading,
  Countdown, Gameplay (with synchronized zoom/pan & hints), Pause, Settings,
  Result, Final Achievement, and F3 Performance/Tracking Debug Overlay.

Requirements:  pip install pygame numpy
Run:           python spot_the_difference.py                (simulator: mouse = foot)
               python spot_the_difference.py --input udp    (LiDAR bridge over UDP)
               python spot_the_difference.py --verify-all   (check all 50 scenes)
               python spot_the_difference.py --selftest     (scripted play-through)
Keys:          Esc back/pause | F3 debug | F11 fullscreen | P pause | H hint
               +/- zoom | arrows pan | C calibrate | B relearn LiDAR background

UDP bridge protocol (one JSON object per datagram, millimetres):
    {"x": 812.0, "y": 1430.5}                    one already-tracked foot point
    {"scan": [[angle_deg, dist_mm], ...]}        one full 2D scan (tracked here)
In scan mode the floor must be empty for the first ~30 scans (background learning).
"""
from __future__ import annotations

import argparse
import colorsys
import hashlib
import json
import math
import os
import random
import socket
import sys
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, asdict, replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pygame

# ==============================================================================
# 1. CONSTANTS, CONFIGURATION & PATHS
# ==============================================================================
APP_TITLE = "SPOT THE DIFFERENCE - LOOK. FIND. WIN!"
LOGICAL_W = 1600
LOGICAL_H = 1000
IMAGE_W = 1600
IMAGE_H = 1200
# Gameplay card layout inside 1600x1000 logical canvas
CARD_IMG_W = 720
CARD_IMG_H = 540
CARD_Y = 160
CARD_X = (60, 820)
FPS_TARGET = 60
ZOOMS = (1.0, 1.5, 2.2)
COUNTDOWN_S = 3.0
HINTS_PER_LEVEL = 3
MAX_PARTICLES = 400
DEFAULT_DATA_DIR = Path.home() / ".myra_spot_difference"

# level: (differences, seconds, allowed edit kinds)
LEVELS: Dict[int, Tuple[int, int, Tuple[str, ...]]] = {
    1: (3, 120, ("missing", "color", "added")),
    2: (4, 130, ("missing", "color", "added", "size")),
    3: (5, 145, ("missing", "color", "size", "swap", "added")),
    4: (6, 160, ("color", "size", "swap", "flip", "missing", "added")),
    5: (7, 180, ("flip", "size", "color", "swap", "missing")),
}

WHITE = (255, 255, 255)
INK = (24, 28, 52)
GOLD = (255, 204, 60)
GREEN = (70, 214, 120)
RED = (240, 80, 90)
BLUE = (70, 140, 250)
PURPLE = (150, 100, 240)
ORANGE = (255, 146, 50)
TEAL = (40, 190, 190)

Color = Tuple[int, int, int]
Box = Tuple[int, int, int, int]  # x, y, w, h


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def shade(c: Color, f: float) -> Color:
    """f < 1 darkens, f > 1 blends toward white."""
    if f <= 1.0:
        return tuple(int(clamp(v * f, 0, 255)) for v in c)  # type: ignore
    t = min(1.0, f - 1.0)
    return tuple(int(v + (255 - v) * t) for v in c)  # type: ignore


def hue_shift(c: Color, turn: float) -> Color:
    h, s, v = colorsys.rgb_to_hsv(*(x / 255.0 for x in c))
    if s < 0.3:  # near-neutral colors need saturation or the change is invisible
        s, v = 0.7, max(v, 0.85)
    r, g, b = colorsys.hsv_to_rgb((h + turn) % 1.0, s, v)
    return int(r * 255), int(g * 255), int(b * 255)


def boxes_overlap(a: Box, b: Box, margin: int = 0) -> bool:
    return not (a[0] + a[2] + margin <= b[0] or b[0] + b[2] + margin <= a[0]
                or a[1] + a[3] + margin <= b[1] or b[1] + b[3] + margin <= a[1])


def union_box(a: Box, b: Box) -> Box:
    x0, y0 = min(a[0], b[0]), min(a[1], b[1])
    x1, y1 = max(a[0] + a[2], b[0] + b[2]), max(a[1] + a[3], b[1] + b[3])
    return x0, y0, x1 - x0, y1 - y0


# ==============================================================================
# 2. PERSISTENCE: SETTINGS, PROGRESS, CYCLE HISTORY, CALIBRATION
# ==============================================================================
@dataclass
class Settings:
    music: float = 0.5
    sfx: float = 0.8
    dwell: float = 1.0
    fullscreen: bool = False


class SaveStore:
    """One JSON file, written atomically. A damaged file is replaced with defaults."""

    def __init__(self, data_dir: Path):
        self.path = data_dir / "save.json"
        self.settings = Settings()
        self.unlocked = 1
        self.best: Dict[str, int] = {}
        self.stars: Dict[str, int] = {}
        self.seen: List[int] = []
        self.cycles = 0
        self.calibration: Dict[str, List[List[float]]] = {}
        self.load()

    def load(self) -> None:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            s = d.get("settings", {})
            self.settings = Settings(
                music=clamp(float(s.get("music", 0.5)), 0, 1),
                sfx=clamp(float(s.get("sfx", 0.8)), 0, 1),
                dwell=clamp(float(s.get("dwell", 1.0)), 0.5, 2.0),
                fullscreen=bool(s.get("fullscreen", False)))
            self.unlocked = int(clamp(int(d.get("unlocked", 1)), 1, 5))
            self.best = {str(k): int(v) for k, v in d.get("best", {}).items()}
            self.stars = {str(k): int(v) for k, v in d.get("stars", {}).items()}
            self.seen = [int(i) for i in d.get("seen", []) if 0 <= int(i) < 50]
            self.cycles = int(d.get("cycles", 0))
            self.calibration = dict(d.get("calibration", {}))
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({
                "settings": asdict(self.settings), "unlocked": self.unlocked,
                "best": self.best, "stars": self.stars, "seen": self.seen,
                "cycles": self.cycles, "calibration": self.calibration,
            }, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as exc:
            print(f"[save] could not write {self.path}: {exc}", file=sys.stderr)

    # -- session randomizer ----------------------------------------------------
    def new_session(self, rng: random.Random) -> List[int]:
        """Five unique scene ids, unseen first, preferring distinct categories."""
        unseen = [i for i in range(50) if i not in self.seen]
        rng.shuffle(unseen)
        if len(unseen) < 5:  # finish the old cycle, then start a new one
            rest = [i for i in range(50) if i not in unseen]
            rng.shuffle(rest)
            picks = unseen + rest[:5 - len(unseen)]
            self.seen, self.cycles = [], self.cycles + 1
            return picks
        picks: List[int] = []
        cats = set()
        for i in unseen:
            if i // 5 not in cats and len(picks) < 5:
                picks.append(i)
                cats.add(i // 5)
        picks += [i for i in unseen if i not in picks][:5 - len(picks)]
        return picks

    def mark_seen(self, scene_id: int) -> None:
        if scene_id not in self.seen:
            self.seen.append(scene_id)


# ==============================================================================
# 3. DRAWING PRIMITIVES (all props are drawn in a unit square)
# ==============================================================================
def vgrad(w: int, h: int, top: Color, bottom: Color) -> pygame.Surface:
    t = np.linspace(0.0, 1.0, max(1, h))[:, None]
    col = (np.array(top, float) * (1 - t) + np.array(bottom, float) * t).astype(np.uint8)
    arr = np.repeat(col[None, :, :], max(1, w), axis=0)  # (w, h, 3)
    return pygame.surfarray.make_surface(arr)


class Pen:
    """Unit-coordinate brush with simple 2D shading for the illustrated look."""

    def __init__(self, surf: pygame.Surface):
        self.s = surf
        self.w, self.h = surf.get_size()
        self.u = min(self.w, self.h)

    def pt(self, x: float, y: float) -> Tuple[int, int]:
        return int(x * self.w), int(y * self.h)

    def rect(self, x, y, w, h, c: Color, r: float = 0.0, edge: bool = True) -> None:
        rc = pygame.Rect(int(x * self.w), int(y * self.h),
                         max(1, int(w * self.w)), max(1, int(h * self.h)))
        rad = int(r * self.u)
        if edge:
            pygame.draw.rect(self.s, shade(c, 0.55), rc, border_radius=rad)
            rc = rc.inflate(-6, -6)
        pygame.draw.rect(self.s, c, rc, border_radius=rad)
        if edge and rc.w > 16 and rc.h > 16:
            hi = pygame.Rect(rc.x + rc.w // 10, rc.y + 3, rc.w * 8 // 10, max(3, rc.h // 8))
            pygame.draw.rect(self.s, shade(c, 1.3), hi, border_radius=rad)

    def oval(self, cx, cy, rx, ry, c: Color, gloss: bool = True) -> None:
        x, y = cx * self.w, cy * self.h
        a, b = max(2.0, rx * self.w), max(2.0, ry * self.h)
        pygame.draw.ellipse(self.s, shade(c, 0.55), (int(x - a), int(y - b), int(2 * a), int(2 * b)))
        a, b = max(1.0, a - 3), max(1.0, b - 3)
        if not gloss:
            pygame.draw.ellipse(self.s, c, (int(x - a), int(y - b), int(2 * a), int(2 * b)))
            return
        steps = 7
        for i in range(steps):  # concentric shading toward the top-left light
            t = i / (steps - 1)
            k = 1.0 - 0.72 * t
            ox, oy = -a * 0.25 * t, -b * 0.3 * t
            col = shade(c, 0.82 + 0.6 * t)
            pygame.draw.ellipse(self.s, col, (int(x + ox - a * k), int(y + oy - b * k),
                                              max(1, int(2 * a * k)), max(1, int(2 * b * k))))

    def ball(self, cx, cy, r, c: Color, gloss: bool = True) -> None:
        self.oval(cx, cy, r * self.u / self.w, r * self.u / self.h, c, gloss)

    def poly(self, pts, c: Color, edge: bool = True) -> None:
        p = [self.pt(x, y) for x, y in pts]
        pygame.draw.polygon(self.s, c, p)
        if edge:
            pygame.draw.polygon(self.s, shade(c, 0.55), p, 4)

    def line(self, x1, y1, x2, y2, c: Color, width: float = 0.02) -> None:
        wd = max(2, int(width * self.u))
        a, b = self.pt(x1, y1), self.pt(x2, y2)
        pygame.draw.line(self.s, c, a, b, wd)
        pygame.draw.circle(self.s, c, a, wd // 2)
        pygame.draw.circle(self.s, c, b, wd // 2)

    def eyes(self, x1, x2, y, r: float = 0.045) -> None:
        for x in (x1, x2):
            self.ball(x, y, r, WHITE, False)
            self.ball(x + 0.008, y + 0.008, r * 0.6, INK, False)
            self.ball(x - 0.002, y - 0.006, r * 0.2, WHITE, False)

    def smile(self, cx, cy, w, c: Color = INK) -> None:
        pts = [(cx - w + i * w / 3, cy + 0.04 * math.sin(math.pi * i / 6)) for i in range(7)]
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], c, 0.022)

    def star(self, cx, cy, r, c: Color, points: int = 5) -> None:
        pts = []
        for i in range(points * 2):
            a = -math.pi / 2 + i * math.pi / points
            rr = r if i % 2 == 0 else r * 0.46
            pts.append((cx + math.cos(a) * rr * self.u / self.w, cy + math.sin(a) * rr * self.u / self.h))
        self.poly(pts, c)


# ==============================================================================
# 4. PROP LIBRARY:  fn(pen, c1, c2)  -- c1 is the main (re-colorable) color
# ==============================================================================
BROWN = (140, 92, 52)
SNOW = (240, 248, 255)
PROPS: Dict[str, Tuple[Callable, float, List[Color], bool]] = {}  # fn, aspect w/h, palette, flippable

P_GREEN = [(60, 160, 80), (90, 180, 60), (40, 140, 110)]
P_WARM = [(230, 70, 70), (255, 150, 40), (240, 190, 40), (230, 90, 160)]
P_COOL = [(60, 130, 230), (140, 90, 220), (30, 180, 190), (90, 190, 90)]
P_ANY = P_WARM + P_COOL


def prop(name: str, aspect: float, palette: List[Color], flip: bool = False):
    def deco(fn: Callable) -> Callable:
        PROPS[name] = (fn, aspect, palette, flip)
        return fn
    return deco


@prop("tree", 0.9, P_GREEN)
def _tree(p: Pen, c, d):
    p.rect(0.43, 0.55, 0.14, 0.44, BROWN, 0.03)
    for x, y, r in ((0.3, 0.45, 0.24), (0.7, 0.45, 0.24), (0.5, 0.28, 0.27), (0.5, 0.48, 0.23)):
        p.ball(x, y, r, c)
    for x, y in ((0.32, 0.4), (0.62, 0.24), (0.68, 0.5)):
        p.ball(x, y, 0.045, d)


@prop("pine", 0.72, P_GREEN)
def _pine(p: Pen, c, d):
    p.rect(0.43, 0.8, 0.14, 0.19, BROWN)
    for top, bot, half in ((0.34, 0.84, 0.46), (0.18, 0.6, 0.37), (0.03, 0.38, 0.27)):
        p.poly([(0.5, top), (0.5 + half, bot), (0.5 - half, bot)], c)
    p.star(0.5, 0.1, 0.11, d)


@prop("palm", 0.95, P_GREEN, True)
def _palm(p: Pen, c, d):
    for i in range(8):
        t = i / 7
        p.rect(0.38 + 0.16 * t * t, 0.9 - 0.62 * t, 0.12, 0.1, BROWN, 0.03)
    for ex, ey in ((0.08, 0.34), (0.2, 0.08), (0.62, 0.03), (0.96, 0.2), (0.9, 0.46)):
        p.poly([(0.57, 0.28), ((0.57 + ex) / 2, ey - 0.02), (ex, ey), ((0.57 + ex) / 2, ey + 0.17)], c)
    p.ball(0.52, 0.33, 0.07, d)
    p.ball(0.64, 0.34, 0.07, d)


@prop("bush", 1.4, P_GREEN)
def _bush(p: Pen, c, d):
    for x, y, r in ((0.24, 0.68, 0.3), (0.76, 0.68, 0.3), (0.5, 0.52, 0.4)):
        p.ball(x, y, r, c)
    for x, y in ((0.3, 0.55), (0.52, 0.38), (0.68, 0.66), (0.45, 0.72)):
        p.ball(x, y, 0.065, d)


@prop("flower", 0.7, P_ANY)
def _flower(p: Pen, c, d):
    p.line(0.5, 0.45, 0.5, 0.97, (60, 150, 70), 0.07)
    p.oval(0.3, 0.76, 0.18, 0.07, (80, 170, 80))
    p.oval(0.7, 0.68, 0.18, 0.07, (80, 170, 80))
    for i in range(6):
        a = i * math.pi / 3
        p.ball(0.5 + 0.25 * math.cos(a), 0.3 + 0.18 * math.sin(a), 0.2, c)
    p.ball(0.5, 0.3, 0.18, d)


@prop("mushroom", 1.0, P_WARM)
def _mushroom(p: Pen, c, d):
    p.rect(0.34, 0.5, 0.32, 0.48, (245, 232, 205), 0.1)
    p.oval(0.5, 0.4, 0.47, 0.32, c)
    for x, y, r in ((0.3, 0.33, 0.08), (0.56, 0.2, 0.07), (0.72, 0.42, 0.09), (0.47, 0.48, 0.05)):
        p.ball(x, y, r, WHITE)


@prop("rock", 1.5, [(140, 140, 155), (170, 140, 110), (110, 130, 150)])
def _rock(p: Pen, c, d):
    p.poly([(0.03, 0.96), (0.14, 0.5), (0.4, 0.22), (0.68, 0.34), (0.95, 0.66), (0.98, 0.96)], c)
    p.poly([(0.4, 0.25), (0.62, 0.34), (0.5, 0.62), (0.26, 0.55)], shade(c, 1.25), False)
    p.oval(0.72, 0.8, 0.12, 0.08, shade(d, 0.9))


@prop("cloud", 1.8, [(245, 248, 255), (255, 228, 238), (222, 236, 255)])
def _cloud(p: Pen, c, d):
    for x, y, r in ((0.24, 0.62, 0.25), (0.76, 0.62, 0.25), (0.45, 0.42, 0.36), (0.63, 0.5, 0.28)):
        p.ball(x, y, r, c)
    p.oval(0.5, 0.7, 0.36, 0.18, c)


@prop("sun", 1.0, [(255, 200, 40), (255, 150, 40), (255, 225, 80)])
def _sun(p: Pen, c, d):
    for i in range(10):
        a = i * math.pi / 5
        p.line(0.5 + 0.33 * math.cos(a), 0.5 + 0.33 * math.sin(a),
               0.5 + 0.46 * math.cos(a), 0.5 + 0.46 * math.sin(a), c, 0.055)
    p.ball(0.5, 0.5, 0.28, c)
    p.eyes(0.41, 0.59, 0.45)
    p.smile(0.5, 0.57, 0.11)


@prop("moon", 1.0, [(240, 232, 180), (200, 210, 240), (255, 200, 150)])
def _moon(p: Pen, c, d):
    p.ball(0.5, 0.5, 0.42, c)
    for x, y, r in ((0.36, 0.38, 0.1), (0.64, 0.56, 0.13), (0.44, 0.7, 0.07), (0.64, 0.3, 0.05)):
        p.ball(x, y, r, shade(c, 0.8), False)


@prop("star", 1.0, [(255, 215, 60), (255, 130, 180), (120, 220, 255)])
def _star(p: Pen, c, d):
    p.star(0.5, 0.52, 0.47, c)
    p.eyes(0.42, 0.58, 0.5, 0.035)
    p.smile(0.5, 0.6, 0.08)


@prop("bird", 1.3, P_ANY, True)
def _bird(p: Pen, c, d):
    p.poly([(0.22, 0.56), (0.02, 0.32), (0.06, 0.7)], shade(c, 0.85))
    p.oval(0.46, 0.58, 0.3, 0.27, c)
    p.ball(0.7, 0.38, 0.22, c)
    p.poly([(0.82, 0.34), (0.99, 0.43), (0.82, 0.5)], ORANGE)
    p.ball(0.74, 0.33, 0.055, INK, False)
    p.poly([(0.3, 0.5), (0.56, 0.54), (0.34, 0.82)], d)


@prop("butterfly", 1.2, P_ANY)
def _butterfly(p: Pen, c, d):
    for x, y, rx, ry in ((0.27, 0.34, 0.24, 0.28), (0.73, 0.34, 0.24, 0.28),
                         (0.31, 0.72, 0.18, 0.2), (0.69, 0.72, 0.18, 0.2)):
        p.oval(x, y, rx, ry, c)
        p.oval(x, y, rx * 0.4, ry * 0.4, d)
    p.oval(0.5, 0.54, 0.055, 0.34, INK)
    p.line(0.5, 0.24, 0.38, 0.05, INK, 0.025)
    p.line(0.5, 0.24, 0.62, 0.05, INK, 0.025)


@prop("fish", 1.45, P_ANY, True)
def _fish(p: Pen, c, d):
    p.poly([(0.27, 0.5), (0.02, 0.18), (0.08, 0.5), (0.02, 0.82)], d)
    p.poly([(0.42, 0.22), (0.62, 0.02), (0.68, 0.26)], d)
    p.oval(0.57, 0.52, 0.38, 0.34, c)
    p.line(0.5, 0.28, 0.46, 0.76, d, 0.06)
    p.line(0.35, 0.36, 0.33, 0.68, d, 0.05)
    p.ball(0.77, 0.42, 0.09, WHITE, False)
    p.ball(0.79, 0.43, 0.05, INK, False)
    p.line(0.92, 0.6, 0.82, 0.64, INK, 0.025)


@prop("jellyfish", 0.8, P_ANY)
def _jelly(p: Pen, c, d):
    for i, x in enumerate((0.24, 0.41, 0.59, 0.76)):
        pts = [(x + 0.05 * math.sin(j * 1.7 + i), 0.45 + j * 0.105) for j in range(6)]
        for a, b in zip(pts, pts[1:]):
            p.line(a[0], a[1], b[0], b[1], d, 0.045)
    p.oval(0.5, 0.32, 0.42, 0.29, c)
    p.eyes(0.38, 0.62, 0.34)
    p.smile(0.5, 0.45, 0.09)


@prop("seaweed", 0.55, P_GREEN, True)
def _seaweed(p: Pen, c, d):
    for k, (x, top) in enumerate(((0.28, 0.25), (0.55, 0.04), (0.76, 0.4))):
        pts = [(x + 0.13 * math.sin(j * 1.15 + k), 0.97 - j * (0.97 - top) / 6) for j in range(7)]
        for a, b in zip(pts, pts[1:]):
            p.line(a[0], a[1], b[0], b[1], c, 0.2)


@prop("coral", 1.0, P_WARM + [(160, 90, 220)], True)
def _coral(p: Pen, c, d):
    for a, b in (((0.5, 0.95), (0.5, 0.35)), ((0.5, 0.7), (0.2, 0.42)), ((0.2, 0.42), (0.18, 0.18)),
                 ((0.5, 0.55), (0.78, 0.35)), ((0.78, 0.35), (0.82, 0.1)), ((0.5, 0.35), (0.38, 0.1))):
        p.line(a[0], a[1], b[0], b[1], c, 0.12)
        p.ball(b[0], b[1], 0.08, c)
    p.oval(0.5, 0.94, 0.3, 0.06, (150, 130, 120))


@prop("starfish", 1.0, P_WARM)
def _starfish(p: Pen, c, d):
    p.star(0.5, 0.53, 0.48, c)
    for x, y in ((0.5, 0.2), (0.24, 0.45), (0.76, 0.45), (0.33, 0.77), (0.67, 0.77)):
        p.ball(x, y, 0.035, shade(c, 1.4), False)
    p.eyes(0.43, 0.57, 0.5, 0.04)
    p.smile(0.5, 0.6, 0.07)


@prop("crab", 1.35, P_WARM)
def _crab(p: Pen, c, d):
    for s in (-1, 1):
        for y in (0.66, 0.78, 0.9):
            p.line(0.5 + s * 0.2, 0.62, 0.5 + s * 0.44, y, shade(c, 0.8), 0.05)
        p.line(0.5 + s * 0.22, 0.55, 0.5 + s * 0.36, 0.28, c, 0.08)
        p.ball(0.5 + s * 0.37, 0.22, 0.14, c)
        p.line(0.5 + s * 0.08, 0.42, 0.5 + s * 0.1, 0.24, c, 0.04)
    p.oval(0.5, 0.62, 0.3, 0.25, c)
    p.eyes(0.4, 0.6, 0.24, 0.07)
    p.smile(0.5, 0.64, 0.1)


@prop("shell", 1.1, [(255, 170, 190), (255, 200, 120), (170, 190, 255)])
def _shell(p: Pen, c, d):
    pts = [(0.5, 0.95)] + [(0.5 - 0.47 * math.cos(math.pi * i / 10),
                            0.6 - 0.5 * math.sin(math.pi * i / 10)) for i in range(11)]
    p.poly(pts, c)
    for x, y in pts[2:-1]:
        p.line(0.5, 0.92, x, y, shade(c, 0.7), 0.025)
    p.ball(0.5, 0.9, 0.1, d)


@prop("bubbles", 0.8, [(170, 225, 255), (210, 190, 255), (180, 255, 220)])
def _bubbles(p: Pen, c, d):
    for x, y, r in ((0.35, 0.72, 0.3), (0.68, 0.42, 0.22), (0.3, 0.22, 0.17), (0.72, 0.12, 0.1)):
        p.ball(x, y, r, c)
        p.ball(x - r * 0.3, y - r * 0.3, r * 0.2, WHITE, False)


@prop("boat", 1.25, P_ANY, True)
def _boat(p: Pen, c, d):
    p.line(0.47, 0.08, 0.47, 0.68, BROWN, 0.035)
    p.poly([(0.5, 0.1), (0.9, 0.6), (0.5, 0.6)], WHITE)
    p.poly([(0.43, 0.2), (0.43, 0.6), (0.14, 0.6)], d)
    p.poly([(0.47, 0.03), (0.66, 0.09), (0.47, 0.15)], c)
    p.poly([(0.04, 0.66), (0.96, 0.66), (0.78, 0.95), (0.2, 0.95)], c)
    for x in (0.34, 0.52, 0.7):
        p.ball(x, 0.79, 0.05, SNOW)


@prop("house", 1.05, P_ANY, True)
def _house(p: Pen, c, d):
    p.rect(0.68, 0.12, 0.11, 0.3, shade(d, 0.8))
    p.rect(0.14, 0.46, 0.72, 0.52, (250, 232, 196))
    p.poly([(0.03, 0.5), (0.5, 0.08), (0.97, 0.5)], c)
    p.rect(0.24, 0.66, 0.18, 0.32, d, 0.05)
    p.ball(0.38, 0.83, 0.02, GOLD, False)
    p.rect(0.55, 0.6, 0.22, 0.2, (140, 205, 245))
    p.line(0.66, 0.61, 0.66, 0.79, WHITE, 0.02)
    p.line(0.56, 0.7, 0.76, 0.7, WHITE, 0.02)


@prop("castle", 1.0, P_COOL + [(230, 90, 160)])
def _castle(p: Pen, c, d):
    stone = (205, 205, 222)
    p.rect(0.24, 0.5, 0.52, 0.48, stone)
    for x in (0.05, 0.71):
        p.rect(x, 0.36, 0.24, 0.62, stone)
        p.poly([(x - 0.02, 0.38), (x + 0.12, 0.08), (x + 0.26, 0.38)], c)
        p.rect(x + 0.08, 0.48, 0.08, 0.12, INK, 0.04)
    p.rect(0.38, 0.32, 0.24, 0.22, stone)
    p.poly([(0.35, 0.34), (0.5, 0.1), (0.65, 0.34)], c)
    p.line(0.5, 0.11, 0.5, 0.02, BROWN, 0.02)
    p.poly([(0.5, 0.01), (0.66, 0.05), (0.5, 0.09)], d)
    p.rect(0.4, 0.7, 0.2, 0.28, BROWN, 0.1)


def _wheels(p: Pen, xs, y, r):
    for x in xs:
        p.ball(x, y, r, (50, 50, 66))
        p.ball(x, y, r * 0.45, (210, 215, 225))


@prop("car", 1.7, P_ANY, True)
def _car(p: Pen, c, d):
    p.poly([(0.2, 0.5), (0.34, 0.14), (0.66, 0.14), (0.82, 0.5)], c)
    p.poly([(0.36, 0.22), (0.49, 0.22), (0.49, 0.46), (0.28, 0.46)], (170, 220, 250))
    p.poly([(0.54, 0.22), (0.64, 0.22), (0.74, 0.46), (0.54, 0.46)], (170, 220, 250))
    p.rect(0.03, 0.46, 0.94, 0.33, c, 0.14)
    p.ball(0.92, 0.57, 0.07, (255, 245, 150))
    p.rect(0.04, 0.54, 0.07, 0.1, RED)
    _wheels(p, (0.25, 0.75), 0.78, 0.2)


@prop("bus", 1.7, P_WARM, True)
def _bus(p: Pen, c, d):
    p.rect(0.03, 0.14, 0.94, 0.66, c, 0.12)
    for i in range(4):
        p.rect(0.08 + i * 0.19, 0.24, 0.15, 0.24, (170, 220, 250), 0.03)
    p.rect(0.84, 0.24, 0.1, 0.5, shade(c, 0.75))
    p.rect(0.06, 0.55, 0.74, 0.07, d, 0.02, False)
    _wheels(p, (0.23, 0.72), 0.8, 0.18)


@prop("balloon", 0.68, P_ANY)
def _balloon(p: Pen, c, d):
    p.oval(0.5, 0.33, 0.46, 0.32, c)
    p.oval(0.5, 0.33, 0.16, 0.31, d)
    p.line(0.28, 0.58, 0.41, 0.8, INK, 0.02)
    p.line(0.72, 0.58, 0.59, 0.8, INK, 0.02)
    p.rect(0.36, 0.78, 0.28, 0.2, BROWN, 0.05)


@prop("kite", 0.7, P_ANY, True)
def _kite(p: Pen, c, d):
    p.poly([(0.5, 0.02), (0.92, 0.3), (0.5, 0.66), (0.08, 0.3)], c)
    p.poly([(0.5, 0.02), (0.92, 0.3), (0.5, 0.3)], d)
    p.poly([(0.5, 0.3), (0.5, 0.66), (0.08, 0.3)], d)
    pts = [(0.5, 0.66), (0.36, 0.75), (0.6, 0.85), (0.44, 0.97)]
    for a, b in zip(pts, pts[1:]):
        p.line(a[0], a[1], b[0], b[1], INK, 0.025)
    for x, y in pts[1:]:
        p.ball(x, y, 0.06, GOLD)


@prop("rocket", 0.6, P_ANY)
def _rocket(p: Pen, c, d):
    p.poly([(0.34, 0.84), (0.5, 0.99), (0.66, 0.84)], ORANGE)
    p.poly([(0.42, 0.84), (0.5, 0.93), (0.58, 0.84)], (255, 230, 90), False)
    p.poly([(0.27, 0.56), (0.03, 0.86), (0.3, 0.8)], c)
    p.poly([(0.73, 0.56), (0.97, 0.86), (0.7, 0.8)], c)
    p.oval(0.5, 0.47, 0.29, 0.42, SNOW)
    p.poly([(0.29, 0.2), (0.5, 0.01), (0.71, 0.2)], c)
    p.ball(0.5, 0.4, 0.17, d)
    p.ball(0.5, 0.4, 0.11, (170, 225, 255))
    p.rect(0.28, 0.66, 0.44, 0.06, c, 0.02, False)


@prop("planet", 1.4, P_ANY, True)
def _planet(p: Pen, c, d):
    p.ball(0.5, 0.5, 0.38, c)
    p.oval(0.43, 0.36, 0.09, 0.07, shade(c, 0.75), False)
    p.oval(0.58, 0.66, 0.13, 0.06, shade(c, 0.75), False)
    pts = [(0.5 + 0.47 * math.cos(math.pi * i / 16),
            0.54 + 0.17 * math.sin(math.pi * i / 16) - 0.12 * math.cos(math.pi * i / 16))
           for i in range(17)]
    for a, b in zip(pts, pts[1:]):
        p.line(a[0], a[1], b[0], b[1], d, 0.07)


@prop("ufo", 1.6, P_COOL)
def _ufo(p: Pen, c, d):
    p.poly([(0.36, 0.66), (0.64, 0.66), (0.82, 0.98), (0.18, 0.98)], (255, 246, 170), False)
    p.oval(0.5, 0.36, 0.23, 0.32, (175, 232, 255))
    p.ball(0.5, 0.34, 0.13, (120, 220, 110))
    p.eyes(0.47, 0.53, 0.3, 0.05)
    p.oval(0.5, 0.58, 0.47, 0.19, c)
    for x in (0.18, 0.34, 0.5, 0.66, 0.82):
        p.ball(x, 0.6, 0.05, d)


@prop("robot", 0.75, P_ANY)
def _robot(p: Pen, c, d):
    p.line(0.5, 0.14, 0.5, 0.03, INK, 0.03)
    p.ball(0.5, 0.05, 0.06, d)
    for x in (0.04, 0.8):
        p.rect(x, 0.47, 0.16, 0.27, shade(c, 0.8), 0.06)
    for x in (0.28, 0.56):
        p.rect(x, 0.78, 0.16, 0.2, shade(c, 0.7), 0.04)
    p.rect(0.2, 0.42, 0.6, 0.4, c, 0.08)
    p.rect(0.23, 0.13, 0.54, 0.3, c, 0.1)
    p.eyes(0.37, 0.63, 0.25, 0.08)
    p.smile(0.5, 0.33, 0.13)
    p.rect(0.33, 0.52, 0.34, 0.18, SNOW, 0.04)
    for i, col in enumerate((RED, GOLD, GREEN)):
        p.ball(0.39 + i * 0.11, 0.61, 0.04, col)


@prop("snowman", 0.7, P_ANY)
def _snowman(p: Pen, c, d):
    p.line(0.28, 0.54, 0.03, 0.4, BROWN, 0.04)
    p.line(0.72, 0.54, 0.97, 0.4, BROWN, 0.04)
    p.ball(0.5, 0.77, 0.31, SNOW)
    p.ball(0.5, 0.36, 0.23, SNOW)
    p.rect(0.3, 0.46, 0.4, 0.08, c, 0.03)
    p.rect(0.57, 0.5, 0.11, 0.2, c, 0.03)
    p.rect(0.28, 0.2, 0.44, 0.05, d, 0.02)
    p.rect(0.36, 0.03, 0.28, 0.19, d, 0.03)
    p.eyes(0.41, 0.59, 0.31, 0.04)
    p.poly([(0.5, 0.36), (0.78, 0.4), (0.5, 0.42)], ORANGE)
    for y in (0.64, 0.75, 0.86):
        p.ball(0.5, y, 0.04, INK)


@prop("gift", 0.95, P_ANY)
def _gift(p: Pen, c, d):
    p.rect(0.12, 0.42, 0.76, 0.55, c, 0.04)
    p.rect(0.05, 0.28, 0.9, 0.18, c, 0.04)
    p.rect(0.43, 0.29, 0.14, 0.67, d, 0.01, False)
    p.oval(0.34, 0.19, 0.18, 0.11, d)
    p.oval(0.66, 0.19, 0.18, 0.11, d)
    p.ball(0.5, 0.25, 0.08, d)


@prop("ball", 1.0, P_ANY)
def _ball(p: Pen, c, d):
    p.ball(0.5, 0.52, 0.46, c)
    p.oval(0.5, 0.52, 0.16, 0.45, d)
    p.ball(0.5, 0.1, 0.07, WHITE)
    p.ball(0.34, 0.32, 0.08, shade(c, 1.6), False)


@prop("umbrella", 0.95, P_ANY, True)
def _umbrella(p: Pen, c, d):
    p.line(0.5, 0.3, 0.56, 0.97, BROWN, 0.04)
    top = [(0.5 - 0.48 * math.cos(math.pi * i / 12), 0.5 - 0.42 * math.sin(math.pi * i / 12))
           for i in range(13)]
    p.poly(top, c)
    p.poly([(0.5, 0.09), top[4], (0.34, 0.5), (0.5, 0.5)], d)
    p.poly([(0.5, 0.09), top[10], (0.82, 0.5), (0.66, 0.5)], d)
    p.ball(0.5, 0.07, 0.04, d)


@prop("bucket", 0.95, P_ANY, True)
def _bucket(p: Pen, c, d):
    p.line(0.2, 0.42, 0.34, 0.12, (120, 120, 135), 0.035)
    p.line(0.34, 0.12, 0.66, 0.12, (120, 120, 135), 0.035)
    p.line(0.66, 0.12, 0.8, 0.42, (120, 120, 135), 0.035)
    p.poly([(0.14, 0.42), (0.86, 0.42), (0.74, 0.97), (0.26, 0.97)], c)
    p.rect(0.1, 0.37, 0.8, 0.1, d, 0.04)
    p.star(0.5, 0.7, 0.15, GOLD)


@prop("apple", 0.95, [(225, 50, 60), (130, 200, 60), (250, 160, 40)], True)
def _apple(p: Pen, c, d):
    p.ball(0.35, 0.58, 0.32, c)
    p.ball(0.65, 0.58, 0.32, c)
    p.oval(0.5, 0.66, 0.3, 0.28, c)
    p.line(0.5, 0.35, 0.54, 0.08, BROWN, 0.05)
    p.oval(0.72, 0.17, 0.18, 0.09, (70, 170, 70))


@prop("mug", 1.1, P_ANY, True)
def _mug(p: Pen, c, d):
    for x in (0.28, 0.46, 0.62):
        p.line(x, 0.28, x + 0.05, 0.17, SNOW, 0.035)
        p.line(x + 0.05, 0.17, x, 0.05, SNOW, 0.035)
    p.ball(0.76, 0.62, 0.2, c)
    p.ball(0.76, 0.62, 0.1, shade(c, 0.6), False)
    p.rect(0.12, 0.36, 0.64, 0.6, c, 0.12)
    p.star(0.43, 0.66, 0.15, d)


@prop("pot", 1.25, P_ANY)
def _pot(p: Pen, c, d):
    for x in (0.03, 0.85):
        p.rect(x, 0.46, 0.12, 0.13, (70, 70, 85), 0.05)
    p.rect(0.12, 0.38, 0.76, 0.58, c, 0.14)
    p.oval(0.5, 0.36, 0.41, 0.1, shade(c, 1.25))
    p.ball(0.5, 0.2, 0.09, (70, 70, 85))
    p.rect(0.14, 0.63, 0.72, 0.1, d, 0.02, False)


@prop("kettle", 1.15, P_ANY, True)
def _kettle(p: Pen, c, d):
    p.line(0.3, 0.45, 0.36, 0.12, INK, 0.07)
    p.line(0.36, 0.12, 0.62, 0.12, INK, 0.07)
    p.line(0.62, 0.12, 0.68, 0.45, INK, 0.07)
    p.poly([(0.72, 0.56), (0.98, 0.36), (0.92, 0.3), (0.68, 0.42)], c)
    p.oval(0.48, 0.66, 0.37, 0.31, c)
    p.ball(0.49, 0.33, 0.08, d)
    p.ball(0.46, 0.68, 0.09, d)


@prop("teddy", 0.82, [(180, 120, 70), (235, 190, 120), (230, 130, 160), (120, 150, 220)])
def _teddy(p: Pen, c, d):
    for x in (0.28, 0.72):
        p.ball(x, 0.12, 0.13, c)
        p.ball(x, 0.12, 0.06, shade(c, 1.4))
        p.ball(x - (0.08 if x < 0.5 else -0.08), 0.62, 0.13, c)
        p.ball(x, 0.89, 0.14, c)
    p.oval(0.5, 0.68, 0.27, 0.25, c)
    p.ball(0.5, 0.3, 0.3, c)
    p.oval(0.5, 0.39, 0.15, 0.09, shade(c, 1.5))
    p.eyes(0.4, 0.6, 0.25, 0.04)
    p.ball(0.5, 0.36, 0.045, INK)
    p.poly([(0.36, 0.52), (0.5, 0.57), (0.36, 0.63)], RED)
    p.poly([(0.64, 0.52), (0.5, 0.57), (0.64, 0.63)], RED)


@prop("blocks", 1.0, P_ANY, True)
def _blocks(p: Pen, c, d):
    p.rect(0.04, 0.54, 0.44, 0.44, c, 0.05)
    p.rect(0.52, 0.54, 0.44, 0.44, d, 0.05)
    p.rect(0.24, 0.08, 0.44, 0.44, shade(c, 1.35), 0.05)
    p.star(0.26, 0.76, 0.13, GOLD)
    p.ball(0.74, 0.76, 0.12, SNOW)
    p.poly([(0.46, 0.18), (0.59, 0.42), (0.33, 0.42)], d)


@prop("books", 1.2, P_ANY, True)
def _books(p: Pen, c, d):
    p.rect(0.05, 0.72, 0.9, 0.25, c, 0.04)
    p.rect(0.12, 0.47, 0.72, 0.25, d, 0.04)
    p.rect(0.2, 0.22, 0.66, 0.25, shade(c, 1.3), 0.04)
    for x, y in ((0.18, 0.845), (0.24, 0.595), (0.32, 0.345)):
        p.rect(x, y - 0.045, 0.3, 0.09, SNOW, 0.02, False)


@prop("clock", 0.95, P_ANY)
def _clock(p: Pen, c, d):
    for x in (0.2, 0.8):
        p.ball(x, 0.16, 0.14, d)
    p.line(0.28, 0.84, 0.18, 0.97, INK, 0.05)
    p.line(0.72, 0.84, 0.82, 0.97, INK, 0.05)
    p.ball(0.5, 0.54, 0.42, c)
    p.ball(0.5, 0.54, 0.32, SNOW, False)
    for i in range(12):
        a = i * math.pi / 6
        p.ball(0.5 + 0.26 * math.cos(a), 0.54 + 0.26 * math.sin(a), 0.018, INK, False)
    p.line(0.5, 0.54, 0.5, 0.34, INK, 0.035)
    p.line(0.5, 0.54, 0.66, 0.6, RED, 0.035)


@prop("fence", 1.6, [(210, 160, 100), (240, 240, 250), (190, 110, 80)])
def _fence(p: Pen, c, d):
    p.rect(0.02, 0.48, 0.96, 0.1, c)
    p.rect(0.02, 0.74, 0.96, 0.1, c)
    for i in range(5):
        x = 0.05 + i * 0.195
        p.poly([(x, 0.97), (x, 0.3), (x + 0.06, 0.17), (x + 0.12, 0.3), (x + 0.12, 0.97)], c)


@prop("barn", 1.05, [(200, 60, 55), (60, 120, 180), (80, 150, 90)])
def _barn(p: Pen, c, d):
    p.poly([(0.08, 0.97), (0.08, 0.42), (0.24, 0.18), (0.5, 0.05), (0.76, 0.18), (0.92, 0.42), (0.92, 0.97)], c)
    p.rect(0.3, 0.54, 0.4, 0.44, shade(c, 0.7))
    p.line(0.32, 0.56, 0.68, 0.96, SNOW, 0.025)
    p.line(0.68, 0.56, 0.32, 0.96, SNOW, 0.025)
    p.rect(0.4, 0.24, 0.2, 0.17, GOLD, 0.03)


@prop("flag", 0.8, P_ANY, True)
def _flag(p: Pen, c, d):
    p.line(0.16, 0.04, 0.16, 0.97, (120, 120, 140), 0.055)
    p.poly([(0.2, 0.08), (0.55, 0.14), (0.94, 0.07), (0.9, 0.46), (0.55, 0.52), (0.2, 0.46)], c)
    p.star(0.55, 0.3, 0.17, d)
    p.ball(0.16, 0.05, 0.06, GOLD)


@prop("lamp", 0.55, [(255, 210, 90), (150, 230, 255), (255, 160, 200)])
def _lamp(p: Pen, c, d):
    p.rect(0.43, 0.22, 0.14, 0.74, (70, 80, 110), 0.03)
    p.rect(0.26, 0.91, 0.48, 0.08, (70, 80, 110), 0.03)
    p.ball(0.5, 0.18, 0.3, c)
    p.rect(0.24, 0.02, 0.52, 0.07, (70, 80, 110), 0.03)


@prop("icecream", 0.6, [(255, 150, 180), (150, 225, 200), (170, 120, 90), (255, 215, 110)])
def _ice(p: Pen, c, d):
    p.poly([(0.2, 0.54), (0.8, 0.54), (0.5, 0.99)], (222, 165, 90))
    p.line(0.28, 0.6, 0.62, 0.82, (170, 115, 60), 0.035)
    p.line(0.72, 0.6, 0.38, 0.82, (170, 115, 60), 0.035)
    p.ball(0.5, 0.45, 0.34, c)
    p.ball(0.5, 0.24, 0.27, d)
    p.ball(0.5, 0.08, 0.1, RED)


@prop("cupcake", 0.95, P_ANY)
def _cupcake(p: Pen, c, d):
    p.poly([(0.16, 0.58), (0.84, 0.58), (0.72, 0.97), (0.28, 0.97)], d)
    for x in (0.34, 0.5, 0.66):
        p.line(x, 0.62, 0.5 + (x - 0.5) * 0.7, 0.94, shade(d, 0.7), 0.025)
    p.oval(0.5, 0.52, 0.41, 0.17, c)
    p.oval(0.5, 0.37, 0.29, 0.15, c)
    p.oval(0.5, 0.24, 0.17, 0.11, c)
    p.ball(0.5, 0.12, 0.09, RED)


@prop("crown", 1.3, [(255, 200, 50), (200, 205, 220), (240, 150, 90)])
def _crown(p: Pen, c, d):
    p.poly([(0.08, 0.9), (0.04, 0.24), (0.28, 0.52), (0.5, 0.08), (0.72, 0.52), (0.96, 0.24), (0.92, 0.9)], c)
    p.rect(0.08, 0.76, 0.84, 0.17, shade(c, 0.85), 0.03)
    for x, col in ((0.28, RED), (0.5, BLUE), (0.72, GREEN)):
        p.ball(x, 0.845, 0.07, col)
    for x, y in ((0.04, 0.22), (0.5, 0.08), (0.96, 0.22)):
        p.ball(x * 0.92 + 0.04, y, 0.065, d)


@prop("duck", 1.15, [(255, 210, 50), (250, 250, 250), (150, 200, 90)], True)
def _duck(p: Pen, c, d):
    p.poly([(0.18, 0.66), (0.02, 0.38), (0.34, 0.54)], c)
    p.oval(0.44, 0.7, 0.36, 0.25, c)
    p.ball(0.68, 0.34, 0.26, c)
    p.poly([(0.82, 0.32), (0.99, 0.42), (0.82, 0.49)], ORANGE)
    p.ball(0.73, 0.27, 0.05, INK, False)
    p.oval(0.4, 0.68, 0.18, 0.11, shade(c, 0.85))


def _face(p: Pen, c, ears: str, muzzle: Color):
    for x in (0.2, 0.8):
        if ears == "round":
            p.ball(x, 0.22, 0.17, c)
            p.ball(x, 0.22, 0.08, muzzle)
        elif ears == "point":
            p.poly([(x - 0.14, 0.4), (x, 0.04), (x + 0.14, 0.3)], c)
        elif ears == "flap":
            p.oval(0.14 if x < 0.5 else 0.86, 0.46, 0.14, 0.27, shade(c, 0.85))
    p.ball(0.5, 0.56, 0.37, c)
    p.oval(0.5, 0.7, 0.21, 0.15, muzzle)
    p.eyes(0.37, 0.63, 0.47, 0.065)


@prop("lion", 1.0, [(240, 130, 40), (190, 90, 40), (220, 70, 60)])
def _lion(p: Pen, c, d):
    for i in range(12):
        a = i * math.pi / 6
        p.ball(0.5 + 0.35 * math.cos(a), 0.54 + 0.35 * math.sin(a), 0.13, c)
    _face(p, (250, 195, 90), "none", (255, 232, 190))
    p.ball(0.5, 0.65, 0.05, BROWN)
    p.smile(0.5, 0.73, 0.1)


@prop("cow", 1.0, [(240, 240, 245), (200, 150, 110), (250, 230, 200)])
def _cow(p: Pen, c, d):
    p.line(0.3, 0.26, 0.22, 0.07, (230, 205, 150), 0.07)
    p.line(0.7, 0.26, 0.78, 0.07, (230, 205, 150), 0.07)
    _face(p, c, "flap", (250, 170, 180))
    p.oval(0.3, 0.37, 0.11, 0.09, (60, 55, 70), False)
    p.ball(0.43, 0.7, 0.035, INK)
    p.ball(0.57, 0.7, 0.035, INK)


@prop("pig", 1.0, [(250, 165, 180), (235, 140, 160), (255, 195, 160)])
def _pig(p: Pen, c, d):
    _face(p, c, "point", shade(c, 0.88))
    p.ball(0.43, 0.7, 0.04, shade(c, 0.5))
    p.ball(0.57, 0.7, 0.04, shade(c, 0.5))
    p.smile(0.5, 0.86, 0.09)


@prop("cat", 1.0, [(255, 165, 70), (150, 150, 170), (90, 80, 100), (240, 210, 170)])
def _cat(p: Pen, c, d):
    _face(p, c, "point", SNOW)
    p.poly([(0.45, 0.62), (0.55, 0.62), (0.5, 0.68)], (240, 110, 140))
    for y in (0.68, 0.76):
        p.line(0.06, y - 0.03, 0.32, y, INK, 0.015)
        p.line(0.94, y - 0.03, 0.68, y, INK, 0.015)
    p.smile(0.5, 0.74, 0.07)


@prop("monkey", 1.0, [(150, 95, 60), (110, 75, 60), (190, 125, 70)])
def _monkey(p: Pen, c, d):
    _face(p, c, "round", (245, 205, 160))
    p.smile(0.5, 0.72, 0.12)
    p.ball(0.46, 0.65, 0.025, INK)
    p.ball(0.54, 0.65, 0.025, INK)


@prop("elephant", 1.2, [(150, 165, 190), (175, 150, 200), (130, 170, 180)], True)
def _elephant(p: Pen, c, d):
    for x in (0.22, 0.52):
        p.rect(x, 0.68, 0.15, 0.3, shade(c, 0.85), 0.05)
    p.oval(0.42, 0.55, 0.36, 0.3, c)
    p.ball(0.7, 0.4, 0.26, c)
    p.line(0.82, 0.48, 0.88, 0.76, c, 0.13)
    p.line(0.88, 0.76, 0.97, 0.68, c, 0.1)
    p.oval(0.6, 0.42, 0.13, 0.22, shade(c, 1.2))
    p.ball(0.77, 0.33, 0.045, INK)
    p.line(0.06, 0.48, 0.02, 0.68, shade(c, 0.7), 0.03)


@prop("giraffe", 0.65, [(250, 195, 70), (235, 170, 90), (255, 215, 110)], True)
def _giraffe(p: Pen, c, d):
    for x in (0.16, 0.44):
        p.rect(x, 0.72, 0.11, 0.27, shade(c, 0.85), 0.03)
    p.oval(0.36, 0.66, 0.32, 0.14, c)
    p.poly([(0.46, 0.62), (0.62, 0.2), (0.8, 0.22), (0.66, 0.66)], c)
    p.oval(0.76, 0.17, 0.2, 0.1, c)
    p.line(0.7, 0.1, 0.68, 0.02, BROWN, 0.05)
    p.ball(0.76, 0.14, 0.04, INK)
    for x, y in ((0.22, 0.64), (0.44, 0.68), (0.6, 0.52), (0.65, 0.36)):
        p.ball(x, y, 0.07, BROWN)


@prop("penguin", 0.75, [(50, 60, 100), (70, 110, 180), (90, 60, 120)])
def _penguin(p: Pen, c, d):
    p.oval(0.13, 0.56, 0.11, 0.22, c)
    p.oval(0.87, 0.56, 0.11, 0.22, c)
    p.oval(0.5, 0.54, 0.38, 0.42, c)
    p.oval(0.5, 0.62, 0.26, 0.3, SNOW)
    p.eyes(0.39, 0.61, 0.28, 0.065)
    p.poly([(0.41, 0.35), (0.59, 0.35), (0.5, 0.45)], ORANGE)
    p.oval(0.34, 0.95, 0.15, 0.045, ORANGE)
    p.oval(0.66, 0.95, 0.15, 0.045, ORANGE)


# ==============================================================================
# 5. THE 50 SCENES: 10 categories x 5 scenes
# ==============================================================================
# name, sky top, sky bottom, ground, backdrop style, sky props, mid props, ground props
CATEGORIES = [
    ("Jungle Safari", (90, 185, 235), (210, 240, 220), (110, 170, 70), "hills",
     "bird butterfly cloud sun balloon", "palm tree giraffe elephant monkey bush",
     "lion flower mushroom rock bush butterfly"),
    ("Underwater", (30, 140, 200), (8, 50, 110), (215, 185, 125), "water",
     "fish jellyfish bubbles fish", "fish seaweed coral jellyfish boat",
     "crab starfish shell coral seaweed rock"),
    ("Outer Space", (16, 14, 52), (60, 36, 110), (125, 110, 150), "space",
     "planet star ufo rocket moon", "rocket robot planet ufo flag",
     "robot rock flag star gift rocket"),
    ("Sunny Farm", (115, 190, 245), (225, 242, 255), (140, 190, 70), "hills",
     "sun cloud bird kite butterfly", "barn tree house fence cow",
     "cow pig duck apple flower bucket"),
    ("City Street", (140, 185, 240), (255, 225, 200), (90, 95, 112), "city",
     "cloud balloon bird sun kite", "house bus tree lamp flag clock",
     "car bus cat flower gift ball"),
    ("Happy Beach", (80, 180, 245), (220, 244, 255), (240, 212, 140), "sea",
     "sun cloud kite bird balloon", "boat palm umbrella flag duck",
     "crab shell starfish bucket ball icecream"),
    ("Winter Land", (130, 170, 225), (232, 240, 255), (232, 242, 252), "hills",
     "cloud star bird moon balloon", "pine snowman house penguin lamp",
     "penguin gift snowman rock pine cat"),
    ("Magic Kitchen", (255, 228, 190), (255, 205, 170), (176, 118, 72), "room",
     "clock cupcake lamp flag clock", "kettle pot mug books apple",
     "cupcake mug apple icecream pot cat"),
    ("Toy Playroom", (190, 220, 255), (232, 214, 250), (205, 160, 110), "room",
     "kite balloon clock star rocket", "teddy robot blocks books gift lamp",
     "ball blocks car duck teddy cupcake crown"),
    ("Fairytale Castle", (150, 130, 225), (255, 205, 220), (120, 180, 110), "hills",
     "cloud star bird balloon moon butterfly", "castle tree flag lamp castle pine",
     "crown mushroom flower duck bush gift"),
]
SCENE_NAMES = [
    ("Lion's Morning", "Giraffe Valley", "Monkey Canopy", "Elephant Trail", "Sunset Safari"),
    ("Coral Garden", "Jellyfish Lagoon", "Crab Cove", "Deep Blue Reef", "Sunken Voyage"),
    ("Rocket Base", "Robot Moon", "Saucer Visit", "Ringed Worlds", "Star Station"),
    ("Red Barn Day", "Duck Pond Yard", "Harvest Field", "Piglet Paddock", "Kite Meadow"),
    ("Morning Commute", "Balloon Parade", "Market Lane", "Bus Stop Corner", "Evening Town"),
    ("Sandy Shore", "Sailboat Bay", "Ice Cream Coast", "Tide Pool Fun", "Golden Sunset"),
    ("Snowman Village", "Penguin Party", "Pine Forest", "Holiday Gifts", "Frosty Twilight"),
    ("Baker's Counter", "Tea Time", "Breakfast Rush", "Cupcake Shop", "Supper Stove"),
    ("Teddy's Corner", "Block Builders", "Robot Workshop", "Birthday Room", "Reading Nook"),
    ("Royal Gate", "Mushroom Kingdom", "Twin Towers", "Crown Festival", "Moonlit Keep"),
]
# per variant: tint multiplier for the sky (time of day)
TINTS = ((1.0, 1.0, 1.0), (1.05, 0.96, 0.92), (0.88, 0.98, 1.05), (1.0, 0.9, 1.02), (1.08, 0.82, 0.72))


@dataclass(frozen=True)
class Obj:
    kind: str
    box: Box
    c1: Color
    c2: Color
    flip: bool = False
    zone: int = 0


@dataclass
class Scene:
    scene_id: int
    name: str
    category: str
    objects: List[Obj]
    background: pygame.Surface


def render_object(o: Obj) -> pygame.Surface:
    surf = pygame.Surface((o.box[2], o.box[3]), pygame.SRCALPHA)
    PROPS[o.kind][0](Pen(surf), o.c1, o.c2)
    return pygame.transform.flip(surf, True, False) if o.flip else surf


def render_background(cat_index: int, variant: int, rng: random.Random) -> pygame.Surface:
    _, top, bot, ground, style, *_ = CATEGORIES[cat_index]
    tint = TINTS[variant]

    def t(c: Color) -> Color:
        return tuple(int(clamp(v * k, 0, 255)) for v, k in zip(c, tint))  # type: ignore

    top, bot, ground = t(top), t(bot), t(ground)
    bg = pygame.Surface((IMAGE_W, IMAGE_H), 0, 32)
    bg.blit(vgrad(IMAGE_W, IMAGE_H, top, bot), (0, 0))

    def band(y0: float, amp: float, color: Color, waves: float) -> None:
        phase = rng.uniform(0, 6.28)
        pts = [(x, int(y0 + amp * math.sin(x / IMAGE_W * waves * 6.28 + phase)))
               for x in range(0, IMAGE_W + 41, 40)]
        pygame.draw.polygon(bg, color, pts + [(IMAGE_W, IMAGE_H), (0, IMAGE_H)])

    def dots(n: int, y0: int, y1: int, color: Color, r0: int, r1: int) -> None:
        for _ in range(n):
            pygame.draw.circle(bg, color, (rng.randrange(IMAGE_W), rng.randrange(y0, y1)),
                               rng.randint(r0, r1))

    if style == "hills":
        band(660, 70, shade(ground, 1.35), 1.3)
        band(760, 50, shade(ground, 1.15), 2.1)
        band(900, 26, ground, 1.6)
        for _ in range(420):
            x, y = rng.randrange(IMAGE_W), rng.randrange(940, IMAGE_H)
            pygame.draw.line(bg, shade(ground, 0.8), (x, y), (x + rng.randint(-8, 8), y - rng.randint(8, 22)), 4)
    elif style == "water":
        for i in range(6):
            x = 120 + i * 270 + rng.randint(-60, 60)
            pygame.draw.polygon(bg, shade(top, 1.1), [(x, 0), (x + 60, 0), (x + 10, 520), (x - 80, 520)])
        band(880, 45, shade(ground, 0.85), 1.4)
        band(950, 30, ground, 2.2)
        dots(500, 960, IMAGE_H, shade(ground, 0.8), 2, 6)
        dots(90, 0, 850, shade(bot, 1.35), 2, 6)
    elif style == "space":
        dots(520, 0, 860, (215, 220, 255), 1, 3)
        for _ in range(3):
            pygame.draw.circle(bg, shade(bot, 1.12), (rng.randrange(IMAGE_W), rng.randrange(200, 700)), rng.randint(70, 150))
        band(850, 40, shade(ground, 1.2), 1.7)
        band(920, 26, ground, 2.4)
        for _ in range(26):
            w = rng.randint(30, 120)
            x, y = rng.randrange(IMAGE_W), rng.randrange(970, IMAGE_H)
            pygame.draw.ellipse(bg, shade(ground, 0.75), (x, y, w, w // 3))
    elif style == "city":
        x = 0
        while x < IMAGE_W:
            w, h = rng.randint(130, 240), rng.randint(220, 480)
            col = shade(bot, rng.uniform(0.62, 0.8))
            pygame.draw.rect(bg, col, (x, 800 - h, w - 10, h))
            for wy in range(800 - h + 24, 770, 56):
                for wx in range(x + 20, x + w - 50, 48):
                    pygame.draw.rect(bg, shade(col, 1.45), (wx, wy, 24, 30))
            x += w
        pygame.draw.rect(bg, (185, 185, 195), (0, 780, IMAGE_W, 150))
        pygame.draw.rect(bg, ground, (0, 930, IMAGE_W, IMAGE_H - 930))
        for x in range(30, IMAGE_W, 190):
            pygame.draw.rect(bg, (245, 235, 160), (x, 1060, 100, 16))
    elif style == "sea":
        sea = t((45, 150, 215))
        pygame.draw.rect(bg, sea, (0, 600, IMAGE_W, 300))
        for _ in range(110):
            x, y = rng.randrange(IMAGE_W), rng.randrange(620, 850)
            pygame.draw.line(bg, shade(sea, 1.4), (x, y), (x + rng.randint(30, 90), y), 5)
        band(840, 30, shade(ground, 1.2), 1.5)
        band(920, 20, ground, 2.0)
        dots(600, 940, IMAGE_H, shade(ground, 0.85), 2, 5)
    else:  # room
        for x in range(0, IMAGE_W, 110):
            pygame.draw.rect(bg, shade(bot, 1.18), (x, 0, 40, 790))
        pygame.draw.rect(bg, shade(ground, 0.8), (0, 390, IMAGE_W, 34))   # shelf
        pygame.draw.rect(bg, shade(ground, 1.15), (0, 390, IMAGE_W, 12))
        pygame.draw.rect(bg, ground, (0, 780, IMAGE_W, IMAGE_H - 780))
        pygame.draw.rect(bg, shade(ground, 0.7), (0, 780, IMAGE_W, 24))
        for y in range(880, IMAGE_H, 90):
            pygame.draw.line(bg, shade(ground, 0.82), (0, y), (IMAGE_W, y), 5)
            for x in range((y // 90 % 2) * 180, IMAGE_W, 360):
                pygame.draw.line(bg, shade(ground, 0.82), (x, y), (x, y + 90), 5)
    return bg


# zone rows: (top, bottom, slot count)
ZONES = ((24, 384, 5), (432, 800, 5), (828, 1184, 6))


def make_scene(scene_id: int) -> Scene:
    """Deterministic: the same id always yields the same picture."""
    cat_i, variant = divmod(scene_id, 5)
    cat = CATEGORIES[cat_i]
    rng = random.Random(9173 + scene_id * 7919)
    background = render_background(cat_i, variant, rng)
    objects: List[Obj] = []
    for zone, (top, bottom, n) in enumerate(ZONES):
        pool = cat[5 + zone].split()
        rng.shuffle(pool)
        offset = variant % len(pool)
        pool = pool[offset:] + pool[:offset]
        slot_w = IMAGE_W / n
        for i in range(n):
            kind = pool[i % len(pool)]
            _, aspect, palette, can_flip = PROPS[kind]
            zh = bottom - top
            h = zh * rng.uniform(0.56, 0.74)
            w = h * aspect
            max_w = slot_w * 0.82
            if w > max_w:
                w, h = max_w, max_w / aspect
            x = i * slot_w + rng.uniform(6, max(7.0, slot_w - w - 6))
            y = top + rng.uniform(0, max(1.0, zh - h))
            c1 = rng.choice(palette)
            c2 = rng.choice([c for c in P_ANY if c != c1])
            objects.append(Obj(kind, (int(x), int(y), int(w), int(h)), c1, c2,
                               can_flip and rng.random() < 0.5, zone))
    return Scene(scene_id, SCENE_NAMES[cat_i][variant], cat[0], objects, background)


def compose(scene: Scene, objects: List[Obj]) -> pygame.Surface:
    surf = scene.background.copy()
    for o in objects:
        surf.blit(render_object(o), (o.box[0], o.box[1]))
    return surf


# ==============================================================================
# 6. MASKED-EDIT PAIR GENERATOR + PIXEL-EXACT VERIFIER
# ==============================================================================
MIN_CHANGED = 700   # strongly changed source pixels required per difference
PIX_THRESH = 30     # channel delta that counts as "strongly changed"


def to_array(surf: pygame.Surface) -> np.ndarray:
    return np.ascontiguousarray(pygame.surfarray.array3d(surf).swapaxes(0, 1))  # (h, w, 3)


def strong_pixels(a: np.ndarray, b: np.ndarray) -> int:
    return int((np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2) > PIX_THRESH).sum())


def verify_pair(a: np.ndarray, b: np.ndarray, masks: List[Box]) -> Tuple[bool, Dict[str, Any]]:
    """Pass only if every changed pixel is inside a mask and every mask is visible."""
    rep: Dict[str, Any] = {"outside": 0, "per_mask": [], "overlap": False}
    if a.shape != b.shape or not masks:
        return False, rep
    union = np.zeros(a.shape[:2], bool)
    for x, y, w, h in masks:
        if x < 0 or y < 0 or x + w > a.shape[1] or y + h > a.shape[0]:
            return False, rep
        if union[y:y + h, x:x + w].any():
            rep["overlap"] = True
        union[y:y + h, x:x + w] = True
        rep["per_mask"].append(strong_pixels(a[y:y + h, x:x + w], b[y:y + h, x:x + w]))
    rep["outside"] = int(((a != b).any(axis=2) & ~union).sum())
    ok = rep["outside"] == 0 and not rep["overlap"] and min(rep["per_mask"]) >= MIN_CHANGED
    return ok, rep


@dataclass
class Difference:
    kind: str
    box: Box            # mask in source-image pixels
    found: bool = False


@dataclass
class Pair:
    scene: Scene
    left: pygame.Surface
    right: pygame.Surface
    diffs: List[Difference]
    report: Dict[str, Any]


def _grown(box: Box, factor: float) -> Box:
    x, y, w, h = box
    nw, nh = int(w * factor), int(h * factor)
    return x + (w - nw) // 2, y + h - nh, nw, nh  # anchored at bottom-center


def _inside(box: Box) -> bool:
    return box[0] >= 4 and box[1] >= 4 and box[0] + box[2] <= IMAGE_W - 4 and box[1] + box[3] <= IMAGE_H - 4


def _mutate(kind: str, o: Obj, level: int, rng: random.Random) -> Optional[Obj]:
    if kind == "color":
        turn = rng.uniform(0.28, 0.5) if level < 4 else rng.uniform(0.2, 0.3)
        return replace(o, c1=hue_shift(o.c1, turn))
    if kind == "size":
        big = {2: 1.4, 3: 1.34, 4: 1.28, 5: 1.24}.get(level, 1.4)
        return replace(o, box=_grown(o.box, big if rng.random() < 0.5 else 1 / big))
    if kind == "flip":
        return replace(o, flip=not o.flip) if PROPS[o.kind][3] else None
    if kind == "swap":
        options = [k for k, v in PROPS.items() if k != o.kind and 0.8 < v[1] / PROPS[o.kind][1] < 1.25]
        if not options:
            return None
        new = rng.choice(sorted(options))
        return replace(o, kind=new, c1=rng.choice(PROPS[new][2]))
    return None


def _free_spot(objs: List[Obj], masks: List[Box], rng: random.Random, level: int) -> Optional[Obj]:
    size = {1: 150, 2: 135, 3: 120, 4: 105, 5: 95}[level]
    taken = [o.box for o in objs] + masks
    for _ in range(300):
        src = rng.choice(objs)  # an extra copy of something that belongs in the scene
        _, aspect, palette, _f = PROPS[src.kind]
        h = size
        w = int(min(size * 1.5, h * aspect))
        h = int(w / aspect)
        top, bottom, _n = ZONES[src.zone]
        box = (rng.randrange(8, IMAGE_W - w - 8), rng.randrange(top, max(top + 1, bottom - h)), w, h)
        if _inside(box) and not any(boxes_overlap(box, t, 10) for t in taken):
            return replace(src, box=box, c1=rng.choice(palette))
    return None


def generate_pair_steps(scene_id: int, level: int, seed: int):
    """Generator so the loading screen can animate: yields progress, then a Pair."""
    n_diffs, _, kinds = LEVELS[level]
    yield 0.05
    scene = make_scene(scene_id)
    yield 0.3
    left = compose(scene, scene.objects)
    yield 0.45
    rng = random.Random(seed)
    for _attempt in range(12):
        modified: List[Obj] = list(scene.objects)
        diffs: List[Difference] = []
        order = list(range(len(scene.objects)))
        rng.shuffle(order)
        kind_cycle = list(kinds)
        rng.shuffle(kind_cycle)
        added: List[Obj] = []
        tries = 0
        while len(diffs) < n_diffs and tries < 150:
            tries += 1
            kind = kind_cycle[(len(diffs) + tries // 8) % len(kind_cycle)]
            masks = [d.box for d in diffs]
            if kind == "added":
                new = _free_spot(scene.objects + added, masks, rng, level)
                if new is None:
                    continue
                idx, mask, before = None, new.box, None
            else:
                if not order:
                    break
                idx = order[tries % len(order)]
                before = scene.objects[idx]
                if kind == "missing":
                    new, mask = None, before.box
                else:
                    new = _mutate(kind, before, level, rng)
                    if new is None:
                        continue
                    mask = union_box(before.box, new.box)
                others = [o.box for j, o in enumerate(scene.objects) if j != idx] + [o.box for o in added]
                if not _inside(mask) or any(boxes_overlap(mask, b) for b in others):
                    continue
            if any(boxes_overlap(mask, m, 30) for m in masks):
                continue
            # local pixel test: the edit must be clearly visible
            x, y, w, h = mask
            a = scene.background.subsurface(pygame.Rect(mask)).copy()
            b = a.copy()
            if before is not None:
                a.blit(render_object(before), (before.box[0] - x, before.box[1] - y))
            if new is not None:
                b.blit(render_object(new), (new.box[0] - x, new.box[1] - y))
            if strong_pixels(to_array(a), to_array(b)) < MIN_CHANGED * (1.5 if level < 3 else 1.0):
                continue
            if idx is None:
                added.append(new)
            else:
                modified[idx] = new  # type: ignore
                order.remove(idx)
            diffs.append(Difference(kind, mask))
        yield 0.7
        if len(diffs) != n_diffs:
            continue
        edited = compose(scene, [o for o in modified if o is not None] + added)
        right = left.copy()
        for d in diffs:  # only masked regions are ever copied across
            right.blit(edited, (d.box[0], d.box[1]), pygame.Rect(d.box))
        ok, report = verify_pair(to_array(left), to_array(right), [d.box for d in diffs])
        yield 0.9
        if ok:
            if rng.random() < 0.5:  # so "missing" can appear on either side
                left, right = right, left
            yield Pair(scene, left, right, diffs, report)
            return
    raise RuntimeError(f"could not build a verified pair for scene {scene_id}, level {level}")


def generate_pair(scene_id: int, level: int, seed: int) -> Pair:
    for item in generate_pair_steps(scene_id, level, seed):
        if isinstance(item, Pair):
            return item
    raise RuntimeError("pair generator ended without a result")


# ==============================================================================
# 7. INPUT: ONE-EURO FILTER, HOMOGRAPHY, LIDAR ADAPTERS
# ==============================================================================
class OneEuro:
    def __init__(self, min_cutoff: float = 1.4, beta: float = 0.008, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x: Optional[np.ndarray] = None
        self.dx = np.zeros(2)

    def reset(self) -> None:
        self.x = None
        self.dx = np.zeros(2)

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, value: Tuple[float, float], dt: float) -> Tuple[float, float]:
        v = np.array(value, float)
        dt = max(1e-3, dt)
        if self.x is None:
            self.x = v
        else:
            d = (v - self.x) / dt
            a = self._alpha(self.d_cutoff, dt)
            self.dx = a * d + (1 - a) * self.dx
            a = self._alpha(self.min_cutoff + self.beta * float(np.linalg.norm(self.dx)), dt)
            self.x = a * v + (1 - a) * self.x
        return float(self.x[0]), float(self.x[1])


CAL_TARGETS = ((120, 120), (LOGICAL_W - 120, 120), (LOGICAL_W - 120, LOGICAL_H - 120), (120, LOGICAL_H - 120))


def solve_homography(src: List, dst: List) -> Optional[np.ndarray]:
    rows, rhs = [], []
    for (x, y), (u, v) in zip(src, dst):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs += [u, v]
    try:
        h = np.linalg.solve(np.array(rows, float), np.array(rhs, float))
    except np.linalg.LinAlgError:
        return None
    return np.append(h, 1.0).reshape(3, 3) if np.isfinite(h).all() else None


def apply_homography(h: np.ndarray, p: Tuple[float, float]) -> Optional[Tuple[float, float]]:
    q = h @ np.array([p[0], p[1], 1.0])
    if abs(q[2]) < 1e-9:
        return None
    return float(q[0] / q[2]), float(q[1] / q[2])


class InputAdapter:
    """Subclass and implement read() to support another sensor."""
    name = "base"
    needs_calibration = True

    def read(self) -> Optional[Tuple[float, float]]:
        raise NotImplementedError

    def status(self) -> str:
        return self.name

    def relearn(self) -> None:
        pass

    def close(self) -> None:
        pass


class SimulatorAdapter(InputAdapter):
    name = "simulator"
    needs_calibration = False

    def __init__(self):
        self.pos: Optional[Tuple[float, float]] = None

    def read(self):
        return self.pos

    def status(self) -> str:
        return "simulator (mouse = foot)"


class UdpAdapter(InputAdapter):
    name = "udp"
    STALE_S = 0.4

    def __init__(self, host: str, port: int):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, port))
        self.sock.setblocking(False)
        self.host, self.port = host, port
        self.point: Optional[Tuple[float, float]] = None
        self.stamp = 0.0
        self.packets = self.bad = 0
        self.relearn()

    def relearn(self) -> None:
        self.background = np.full(360, np.inf)
        self.learned = 0
        self.point = None

    def read(self):
        for _ in range(64):  # drain, keep the newest
            try:
                data, _addr = self.sock.recvfrom(65535)
            except (BlockingIOError, OSError):
                break
            self.feed(data)
        return self.point if time.monotonic() - self.stamp < self.STALE_S else None

    def feed(self, data: bytes) -> None:
        try:
            msg = json.loads(data.decode("utf-8"))
            if "scan" in msg:
                self._scan(np.array(msg["scan"], float).reshape(-1, 2))
            else:
                x, y = float(msg["x"]), float(msg["y"])
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise ValueError("non-finite")
                self.point, self.stamp = (x, y), time.monotonic()
            self.packets += 1
        except (ValueError, KeyError, TypeError, UnicodeDecodeError, OverflowError):
            self.bad += 1

    def _scan(self, scan: np.ndarray) -> None:
        scan = scan[np.isfinite(scan).all(axis=1)]
        scan = scan[(scan[:, 1] > 50) & (scan[:, 1] < 12000)]
        if not len(scan):
            return
        ang = scan[:, 0] % 360.0
        idx = ang.astype(int) % 360
        if self.learned < 30:
            np.minimum.at(self.background, idx, scan[:, 1])
            self.learned += 1
            return
        fg = scan[:, 1] < self.background[idx] - 80
        order = np.argsort(ang[fg])
        a, r = np.radians(ang[fg][order]), scan[fg, 1][order]
        pts = np.column_stack((r * np.cos(a), r * np.sin(a)))
        if len(pts) < 3:
            return
        cuts = np.where(np.linalg.norm(np.diff(pts, axis=0), axis=1) > 120)[0] + 1
        clusters = [c for c in np.split(pts, cuts)
                    if len(c) >= 3 and 25 <= np.linalg.norm(c.max(0) - c.min(0)) <= 380]
        if not clusters:
            return
        centers = [c.mean(0) for c in clusters]
        if self.point is not None and time.monotonic() - self.stamp < 1.0:
            best = min(centers, key=lambda c: float(np.hypot(*(c - self.point))))  # stay on one foot
        else:
            best = centers[max(range(len(clusters)), key=lambda i: len(clusters[i]))]
        self.point, self.stamp = (float(best[0]), float(best[1])), time.monotonic()

    def status(self) -> str:
        live = "live" if time.monotonic() - self.stamp < self.STALE_S else "no foot"
        return f"udp {self.host}:{self.port} {live} pkts={self.packets} bad={self.bad} bg={self.learned}/30"

    def close(self) -> None:
        self.sock.close()


# ==============================================================================
# 8. PROCEDURAL AUDIO: 19 SFX + 2 MUSIC LOOPS, DUCKING AND COOLDOWNS
# ==============================================================================
# name: (notes in Hz, seconds per note, waveform, cooldown s, ducks music)
SFX = {
    "hover": ((880,), 0.04, "sine", 0.12, False),
    "dwell_tick": ((660,), 0.03, "sine", 0.18, False),
    "select": ((523, 784), 0.07, "tri", 0.1, False),
    "back": ((523, 392), 0.07, "tri", 0.1, False),
    "correct": ((659, 784, 1047), 0.09, "bell", 0.15, True),
    "wrong": ((220, 165), 0.13, "soft", 0.4, True),
    "hint": ((988, 1319, 988), 0.09, "bell", 0.5, True),
    "zoom_in": ((440, 554, 659), 0.04, "sine", 0.15, False),
    "zoom_out": ((659, 554, 440), 0.04, "sine", 0.15, False),
    "pan": ((494,), 0.06, "tri", 0.1, False),
    "countdown": ((587,), 0.14, "bell", 0.3, True),
    "go": ((587, 880, 1175), 0.1, "bell", 0.5, True),
    "pause": ((659, 440), 0.09, "sine", 0.2, False),
    "resume": ((440, 659), 0.09, "sine", 0.2, False),
    "level_win": ((523, 659, 784, 1047, 784, 1047), 0.12, "bell", 1.0, True),
    "level_fail": ((392, 330, 262, 196), 0.18, "soft", 1.0, True),
    "star": ((1047, 1568), 0.09, "bell", 0.2, True),
    "achievement": ((523, 659, 784, 1047, 1319, 1568, 2093), 0.12, "bell", 2.0, True),
    "calibrate": ((784, 1175), 0.09, "tri", 0.3, False),
}


class Audio:
    RATE = 22050

    def __init__(self, settings: Settings, mute: bool = False):
        self.settings = settings
        self.ok = False
        self.sounds: Dict[str, Any] = {}
        self.music: Dict[str, Any] = {}
        self.last: Dict[str, float] = {}
        self.duck_until = 0.0
        self.current = ""
        self.channel = None
        if mute:
            return
        try:
            pygame.mixer.init(self.RATE, -16, 2, 512)
            self.channels = pygame.mixer.get_init()[2]
            pygame.mixer.set_num_channels(12)
            pygame.mixer.set_reserved(1)
            self.channel = pygame.mixer.Channel(0)
            for name, spec in SFX.items():
                self.sounds[name] = self._sound(self._sequence(spec[0], spec[1], spec[2]))
            self.music["menu"] = self._sound(self._loop(100, (262, 330, 392, 440, 524), 11))
            self.music["game"] = self._sound(self._loop(84, (220, 262, 294, 330, 392), 23))
            self.ok = True
        except (pygame.error, NotImplementedError, ValueError) as exc:
            print(f"[audio] disabled: {exc}", file=sys.stderr)

    def _tone(self, freq: float, dur: float, wave: str) -> np.ndarray:
        t = np.arange(int(self.RATE * dur)) / self.RATE
        phase = 2 * np.pi * freq * t
        if wave == "bell":
            y = np.sin(phase) + 0.35 * np.sin(2 * phase) + 0.15 * np.sin(3.01 * phase)
            y *= np.exp(-t * 5 / dur * 0.5)
        elif wave == "tri":
            y = 2 / np.pi * np.arcsin(np.sin(phase))
        elif wave == "soft":
            y = np.sin(phase) + 0.3 * np.sign(np.sin(phase))
        else:
            y = np.sin(phase)
        fade = max(1, int(self.RATE * 0.008))
        env = np.ones_like(y)
        env[:fade] = np.linspace(0, 1, fade)[:len(env[:fade])]
        env[-fade:] *= np.linspace(1, 0, fade)[-len(env[-fade:]):]
        return y * env

    def _sequence(self, notes, dur: float, wave: str) -> np.ndarray:
        return np.concatenate([self._tone(f, dur * (1.8 if i == len(notes) - 1 else 1), wave)
                               for i, f in enumerate(notes)]) * 0.32

    def _loop(self, bpm: int, scale, seed: int) -> np.ndarray:
        rng = random.Random(seed)
        beat = 60.0 / bpm
        total = int(self.RATE * beat * 32)
        out = np.zeros(total)

        def add(at: float, sig: np.ndarray, gain: float) -> None:
            i = int(at * beat * self.RATE)
            n = min(len(sig), total - i)
            out[i:i + n] += sig[:n] * gain

        roots = (scale[0], scale[3] / 2, scale[1] / 2, scale[2] / 2)
        step = 2
        for bar in range(8):
            root = roots[bar % 4]
            for b in (0, 2):
                add(bar * 4 + b, self._tone(root / 2, beat * 1.8, "sine"), 0.22)
            for eighth in range(8):
                if rng.random() < 0.62:
                    step = int(clamp(step + rng.choice((-2, -1, 1, 2)), 0, len(scale) - 1))
                    add(bar * 4 + eighth / 2, self._tone(scale[step] * 2, beat * 0.7, "bell"), 0.09)
        return out

    def _sound(self, mono: np.ndarray):
        pcm = (np.clip(mono, -1, 1) * 32767).astype(np.int16)
        if self.channels > 1:
            pcm = np.ascontiguousarray(np.repeat(pcm[:, None], self.channels, axis=1))
        return pygame.sndarray.make_sound(pcm)

    def play(self, name: str) -> None:
        now = time.monotonic()
        if not self.ok or now - self.last.get(name, -99) < SFX[name][3]:
            return
        self.last[name] = now
        snd = self.sounds[name]
        snd.set_volume(self.settings.sfx)
        snd.play()
        if SFX[name][4]:
            self.duck_until = now + len(SFX[name][0]) * SFX[name][1] + 0.35

    def set_music(self, name: str) -> None:
        if self.ok and name != self.current:
            self.current = name
            self.channel.play(self.music[name], loops=-1, fade_ms=600)

    def update(self) -> None:
        if self.ok:
            duck = 0.3 if time.monotonic() < self.duck_until else 1.0
            self.channel.set_volume(self.settings.music * 0.6 * duck)


# ==============================================================================
# 9. TYPOGRAPHY CACHE, PARTICLE POOL, DWELL CONTROLLER
# ==============================================================================
class TextCache:
    """LRU cache of pre-rendered outlined / rainbow / glossy text."""

    def __init__(self, limit: int = 320):
        self.cache: "OrderedDict[tuple, pygame.Surface]" = OrderedDict()
        self.fonts: Dict[int, pygame.font.Font] = {}
        self.limit = limit

    def get(self, text: str, size: int, style: Any = WHITE) -> pygame.Surface:
        key = (text, size, style)
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        if size not in self.fonts:
            self.fonts[size] = pygame.font.Font(None, size)
        font = self.fonts[size]
        face = font.render(text, True, WHITE).convert_alpha()
        w, h = face.get_size()
        o = max(2, size // 22)
        out = pygame.Surface((w + 2 * o, h + 3 * o), pygame.SRCALPHA)
        dark = font.render(text, True, INK).convert_alpha()
        for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, -o), (-o, o), (o, o), (0, 2 * o)):
            out.blit(dark, (o + dx, o + dy))
        if style == "rainbow":
            hue = np.linspace(0.0, 0.85, w)
            cols = np.array([colorsys.hsv_to_rgb(v, 0.72, 1.0) for v in hue]) * 255
        else:
            cols = np.tile(np.array(style, float), (w, 1))
        arr = np.repeat(cols[:, None, :], h, axis=1)
        gloss = np.where(np.arange(h) < h * 0.45, 0.35, 0.0)[None, :, None]
        arr = (arr + (255 - arr) * gloss).astype(np.uint8)
        tint = pygame.Surface((w, h), pygame.SRCALPHA)
        tint.blit(pygame.surfarray.make_surface(arr), (0, 0))
        face.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        out.blit(face, (o, o))
        self.cache[key] = out
        if len(self.cache) > self.limit:
            self.cache.popitem(last=False)
        return out


class Particles:
    def __init__(self, n: int = MAX_PARTICLES):
        self.pos = np.zeros((n, 2))
        self.vel = np.zeros((n, 2))
        self.life = np.zeros(n)
        self.size = np.zeros(n)
        self.color = np.zeros((n, 3), int)
        self.cursor = 0
        self.rng = np.random.default_rng(5)

    def burst(self, x: float, y: float, count: int = 40, speed: float = 420) -> None:
        n = len(self.life)
        idx = (self.cursor + np.arange(min(count, n))) % n
        self.cursor = (self.cursor + len(idx)) % n
        a = self.rng.uniform(0, 2 * np.pi, len(idx))
        s = self.rng.uniform(0.25, 1.0, len(idx)) * speed
        self.pos[idx] = (x, y)
        self.vel[idx] = np.column_stack((np.cos(a) * s, np.sin(a) * s - 120))
        self.life[idx] = self.rng.uniform(0.6, 1.4, len(idx))
        self.size[idx] = self.rng.uniform(4, 11, len(idx))
        palette = np.array((GOLD, GREEN, BLUE, PURPLE, ORANGE, RED, TEAL, WHITE))
        self.color[idx] = palette[self.rng.integers(0, len(palette), len(idx))]

    def clear(self) -> None:
        self.life[:] = 0

    def alive(self) -> int:
        return int((self.life > 0).sum())

    def update(self, dt: float) -> None:
        live = self.life > 0
        self.vel[live, 1] += 620 * dt
        self.pos[live] += self.vel[live] * dt
        self.life[live] -= dt

    def draw(self, surf: pygame.Surface) -> None:
        for i in np.nonzero(self.life > 0)[0]:
            r = max(1, int(self.size[i] * min(1.0, self.life[i] * 1.6)))
            pygame.draw.circle(surf, tuple(int(v) for v in self.color[i]),
                               (int(self.pos[i, 0]), int(self.pos[i, 1])), r)


@dataclass
class Button:
    key: str
    rect: pygame.Rect
    label: str
    action: Callable[[], None]
    color: Color = BLUE
    enabled: bool = True
    size: int = 56
    sub: str = ""
    sound: Optional[str] = "select"


class Dwell:
    """Turns a hovering foot into a press. After firing, the foot must move away."""

    BOARD_RADIUS = 34.0

    def __init__(self):
        self.key: Optional[str] = None
        self.t = 0.0
        self.anchor = (0.0, 0.0)
        self.block: Optional[Tuple[float, float]] = None
        self.block_key: Optional[str] = None
        self.progress = 0.0

    def reset(self, pointer: Optional[Tuple[float, float]] = None) -> None:
        """Call on every screen change: a foot already standing there must not fire."""
        self.key, self.t, self.progress = None, 0.0, 0.0
        self.block, self.block_key = pointer, None

    def update(self, pointer, key: Optional[str], need: float, dt: float) -> bool:
        if self.block is not None:
            if pointer is not None and math.dist(pointer, self.block) < 70:
                self.key, self.t, self.progress = None, 0.0, 0.0
                return False
            self.block = None
        if pointer is None or key is None:
            self.key, self.t, self.progress = None, 0.0, 0.0
            self.block_key = None
            return False
        if key != self.block_key:
            self.block_key = None
        if key == self.block_key:
            return False
        moved = key == "board" and math.dist(pointer, self.anchor) > self.BOARD_RADIUS
        if key != self.key or moved:
            self.key, self.t, self.anchor = key, 0.0, pointer
        self.t += dt
        self.progress = clamp(self.t / need, 0, 1)
        if self.t < need:
            return False
        self.key, self.t, self.progress = None, 0.0, 0.0
        if key == "board":
            self.block = pointer
        else:
            self.block_key = key
        return True


# ==============================================================================
# 10. APPLICATION: UI FLOW AND GAMEPLAY
# ==============================================================================
class Game:
    def __init__(self, args: argparse.Namespace):
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        pygame.mixer.pre_init(Audio.RATE, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption(APP_TITLE)
        self.store = SaveStore(Path(args.data_dir))
        if args.fullscreen:
            self.store.settings.fullscreen = True
        if args.windowed:
            self.store.settings.fullscreen = False
        self.set_display()
        self.canvas = pygame.Surface((LOGICAL_W, LOGICAL_H))
        self.rng = random.Random(args.seed)
        if args.input == "udp":
            self.adapter: InputAdapter = UdpAdapter(args.udp_host, args.udp_port)
        else:
            self.adapter = SimulatorAdapter()
        self.filter = OneEuro()
        self.homography: Optional[np.ndarray] = None
        self.load_calibration()
        self.audio = Audio(self.store.settings, args.mute)
        self.text = TextCache()
        self.particles = Particles()
        self.dwell = Dwell()
        self.clock = pygame.time.Clock()
        self.frame_times: deque = deque(maxlen=90)
        self.backdrop = self.build_backdrop()
        self.pointer: Optional[Tuple[float, float]] = None
        self.raw: Optional[Tuple[float, float]] = None
        self.buttons: List[Button] = []
        self.debug = False
        self.running = True
        self.state = "menu"
        self.state_t = 0.0
        self.session = self.store.new_session(self.rng)
        self.level = 1
        self.pair: Optional[Pair] = None
        self.loader = None
        self.load_progress = 0.0
        self.cal_points: List[Tuple[float, float]] = []
        self.cal_samples: List[Tuple[float, float]] = []
        self.cal_wait_move: Optional[Tuple[float, float]] = None
        self.cal_message = ""
        self.settings_return = "menu"
        self.confirm_reset = False
        self.reset_round()
        if self.adapter.needs_calibration and self.homography is None:
            self.start_calibration()

    # -- display ---------------------------------------------------------------
    def set_display(self) -> None:
        if self.store.settings.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode((1280, 800), pygame.RESIZABLE)

    def viewport(self) -> Tuple[float, int, int]:
        sw, sh = self.screen.get_size()
        s = min(sw / LOGICAL_W, sh / LOGICAL_H)
        return s, int((sw - LOGICAL_W * s) / 2), int((sh - LOGICAL_H * s) / 2)

    def to_logical(self, pos) -> Tuple[float, float]:
        s, ox, oy = self.viewport()
        return (pos[0] - ox) / s, (pos[1] - oy) / s

    def build_backdrop(self) -> pygame.Surface:
        bg = pygame.Surface((LOGICAL_W, LOGICAL_H))
        bg.blit(vgrad(LOGICAL_W, LOGICAL_H, (58, 44, 132), (20, 108, 150)), (0, 0))
        r = random.Random(3)
        for _ in range(150):
            pygame.draw.circle(bg, r.choice(((110, 105, 200), (90, 160, 205), (200, 180, 245))),
                               (r.randrange(LOGICAL_W), r.randrange(LOGICAL_H)), r.randint(2, 6))
        return bg

    # -- state changes ---------------------------------------------------------
    def go(self, state: str) -> None:
        self.state, self.state_t = state, 0.0
        self.dwell.reset(self.pointer)
        self.confirm_reset = False
        self.buttons = self.layout()

    def reset_round(self) -> None:
        self.time_left = 0.0
        self.score = 0
        self.wrong = 0
        self.hints = HINTS_PER_LEVEL
        self.hint_target: Optional[Difference] = None
        self.hint_t = 0.0
        self.zoom_i = 0
        self.center = [IMAGE_W / 2, IMAGE_H / 2]
        self.views: Optional[Tuple] = None
        self.marks: List[Tuple[float, float, float]] = []  # wrong guesses: image x, y, age
        self.result: Dict[str, Any] = {}

    def start_level(self, level: int) -> None:
        self.level = level
        self.reset_round()
        self.particles.clear()
        self.loader = generate_pair_steps(self.session[level - 1], level, self.rng.randrange(1 << 30))
        self.load_progress = 0.0
        self.go("loading")

    def new_session(self) -> None:
        self.session = self.store.new_session(self.rng)
        self.go("level_select")

    def quit(self) -> None:
        self.running = False

    # -- calibration -----------------------------------------------------------
    def load_calibration(self) -> None:
        self.homography = None
        m = self.store.calibration.get(self.adapter.name)
        if m and self.adapter.needs_calibration:
            try:
                self.homography = np.array(m, float).reshape(3, 3)
            except (ValueError, TypeError):
                pass

    def start_calibration(self) -> None:
        self.cal_points, self.cal_samples = [], []
        self.cal_wait_move = None
        self.cal_message = "Stand on the glowing target and hold still"
        self.go("calibration")

    def update_calibration(self, dt: float) -> None:
        if len(self.cal_points) >= 4:
            return
        raw = self.raw
        if raw is None:
            self.cal_samples = []
            return
        # sensor units are mm for LiDAR, logical pixels for the simulator
        jitter = 70.0 if self.adapter.needs_calibration else 30.0
        if self.cal_wait_move is not None:
            if math.dist(raw, self.cal_wait_move) < jitter * 4:
                return
            self.cal_wait_move = None
        if not self.adapter.needs_calibration and math.dist(raw, CAL_TARGETS[len(self.cal_points)]) > 90:
            self.cal_samples = []
            return
        if self.cal_samples and math.dist(raw, self.cal_samples[0]) > jitter:
            self.cal_samples = []
        self.cal_samples.append(raw)
        if len(self.cal_samples) * dt < 1.3:
            return
        point = tuple(np.median(np.array(self.cal_samples), axis=0))
        self.cal_points.append(point)  # type: ignore
        self.cal_samples, self.cal_wait_move = [], point  # type: ignore
        self.audio.play("calibrate")
        self.particles.burst(*CAL_TARGETS[len(self.cal_points) - 1], count=30)
        if len(self.cal_points) == 4:
            h = solve_homography(self.cal_points, list(CAL_TARGETS))
            far_apart = min(math.dist(a, b) for i, a in enumerate(self.cal_points)
                            for b in self.cal_points[i + 1:]) > jitter * 4
            if h is None or not far_apart:
                self.cal_points = []
                self.cal_message = "Those points were too close together. Try again."
                return
            if self.adapter.needs_calibration:
                self.homography = h
                self.store.calibration[self.adapter.name] = h.tolist()
                self.store.save()
                self.filter.reset()
                self.cal_message = "Calibration saved!"
            else:
                self.cal_message = "Practice complete. The simulator needs no calibration."
            self.go("calibration")

    # -- gameplay --------------------------------------------------------------
    def view_rect(self) -> pygame.Rect:
        z = ZOOMS[self.zoom_i]
        w, h = IMAGE_W / z, IMAGE_H / z
        self.center[0] = clamp(self.center[0], w / 2, IMAGE_W - w / 2)
        self.center[1] = clamp(self.center[1], h / 2, IMAGE_H - h / 2)
        return pygame.Rect(int(self.center[0] - w / 2), int(self.center[1] - h / 2), int(w), int(h))

    def card_to_image(self, p) -> Optional[Tuple[float, float]]:
        for cx in CARD_X:
            if cx <= p[0] < cx + CARD_IMG_W and CARD_Y <= p[1] < CARD_Y + CARD_IMG_H:
                v = self.view_rect()
                return v.x + (p[0] - cx) / CARD_IMG_W * v.w, v.y + (p[1] - CARD_Y) / CARD_IMG_H * v.h
        return None

    def image_to_card(self, x: float, y: float, card: int) -> Tuple[float, float, float]:
        v = self.view_rect()
        k = CARD_IMG_W / v.w
        return CARD_X[card] + (x - v.x) * k, CARD_Y + (y - v.y) * k, k

    def guess(self, p) -> None:
        img = self.card_to_image(p)
        if img is None or self.pair is None:
            return
        tol = 26 / ZOOMS[self.zoom_i]
        for d in self.pair.diffs:
            x, y, w, h = d.box
            if x - tol <= img[0] <= x + w + tol and y - tol <= img[1] <= y + h + tol:
                if d.found:
                    return  # no penalty for standing on a solved spot
                d.found = True
                self.score += 100
                self.audio.play("correct")
                for card in (0, 1):
                    sx, sy, _ = self.image_to_card(x + w / 2, y + h / 2, card)
                    self.particles.burst(sx, sy, 36)
                if d is self.hint_target:
                    self.hint_target = None
                if all(q.found for q in self.pair.diffs):
                    self.finish(True)
                return
        self.wrong += 1
        self.score = max(0, self.score - 25)
        self.marks.append((img[0], img[1], 0.0))
        self.audio.play("wrong")

    def finish(self, won: bool) -> None:
        assert self.pair is not None
        total = LEVELS[self.level][1]
        found = sum(d.found for d in self.pair.diffs)
        bonus = int(self.time_left) * 5 if won else 0
        self.score += bonus
        stars = 0
        if won:
            stars = 1 + (self.time_left > total * 0.35) + (self.wrong <= 2 and self.hints == HINTS_PER_LEVEL)
            key = str(self.level)
            self.store.best[key] = max(self.store.best.get(key, 0), self.score)
            self.store.stars[key] = max(self.store.stars.get(key, 0), stars)
            self.store.unlocked = max(self.store.unlocked, min(5, self.level + 1))
        self.store.save()
        self.result = {"won": won, "stars": stars, "bonus": bonus, "found": found,
                       "total": len(self.pair.diffs), "stars_played": 0}
        self.audio.play("level_win" if won else "level_fail")
        if won:
            self.particles.burst(LOGICAL_W / 2, 330, 220, 700)
        self.go("result")

    def use_hint(self) -> None:
        if self.pair is None or self.hints <= 0 or self.hint_target is not None:
            return
        left = [d for d in self.pair.diffs if not d.found]
        if not left:
            return
        self.hints -= 1
        self.score = max(0, self.score - 50)
        self.hint_target = self.rng.choice(left)
        self.hint_t = 4.0
        x, y, w, h = self.hint_target.box
        self.center = [x + w / 2, y + h / 2]  # keeps the hinted spot inside the zoomed view
        self.views = None
        self.audio.play("hint")

    def zoom(self, step: int) -> None:
        new = int(clamp(self.zoom_i + step, 0, len(ZOOMS) - 1))
        if new != self.zoom_i:
            self.zoom_i, self.views = new, None
            self.audio.play("zoom_in" if step > 0 else "zoom_out")

    def pan(self, dx: int, dy: int) -> None:
        if self.zoom_i:
            v = self.view_rect()
            self.center[0] += dx * v.w * 0.3
            self.center[1] += dy * v.h * 0.3
            self.views = None
            self.audio.play("pan")

    def pause(self) -> None:
        self.audio.play("pause")
        self.go("pause")

    def resume(self) -> None:
        self.audio.play("resume")
        self.go("play")

    # -- settings --------------------------------------------------------------
    def open_settings(self) -> None:
        self.settings_return = self.state
        self.go("settings")

    def adjust(self, name: str, delta: float) -> None:
        s = self.store.settings
        lo, hi = (0.5, 2.0) if name == "dwell" else (0.0, 1.0)
        setattr(s, name, round(clamp(getattr(s, name) + delta, lo, hi), 2))
        self.store.save()

    def toggle_fullscreen(self) -> None:
        self.store.settings.fullscreen = not self.store.settings.fullscreen
        self.set_display()
        self.store.save()

    def reset_progress(self) -> None:
        if not self.confirm_reset:
            self.confirm_reset = True
            self.buttons = self.layout()
            return
        st = self.store
        st.unlocked, st.best, st.stars, st.seen, st.cycles = 1, {}, {}, [], 0
        st.save()
        self.session = st.new_session(self.rng)
        self.go("settings")

    # -- layout (buttons per screen) ------------------------------------------
    def layout(self) -> List[Button]:
        def B(key, x, y, w, h, label, action, color=BLUE, **kw) -> Button:
            return Button(key, pygame.Rect(x, y, w, h), label, action, color, **kw)

        s = self.state
        out: List[Button] = []
        if s == "menu":
            out = [B("play", 560, 380, 480, 120, "PLAY", lambda: self.go("level_select"), GREEN, size=84),
                   B("how", 560, 525, 480, 95, "HOW TO PLAY", lambda: self.go("instructions")),
                   B("cal", 560, 640, 480, 95, "CALIBRATE", self.start_calibration, PURPLE),
                   B("set", 560, 755, 480, 95, "SETTINGS", self.open_settings, ORANGE),
                   B("quit", 1340, 870, 220, 90, "QUIT", self.quit, RED, size=44)]
        elif s == "level_select":
            for i in range(1, 6):
                n, secs, _ = LEVELS[i]
                stars = self.store.stars.get(str(i), 0)
                locked = i > self.store.unlocked
                sub = "LOCKED" if locked else f"{n} differences  |  {stars}/3 stars"
                out.append(B(f"lv{i}", 70 + (i - 1) * 298, 360, 268, 300, f"LEVEL {i}",
                             lambda i=i: self.start_level(i), (GREEN, TEAL, BLUE, PURPLE, ORANGE)[i - 1],
                             enabled=not locked, sub=sub))
            out += [B("back", 60, 860, 260, 100, "BACK", lambda: self.go("menu"), RED, sound="back"),
                    B("new", 1180, 860, 360, 100, "NEW PICTURES", self.new_session, ORANGE, size=48)]
        elif s == "instructions":
            out = [B("back", 660, 850, 280, 100, "BACK", lambda: self.go("menu"), GREEN, sound="back")]
        elif s == "calibration":
            out = [B("back", 660, 800, 280, 100, "DONE" if len(self.cal_points) == 4 else "CANCEL",
                     lambda: self.go("menu"), RED, sound="back")]
        elif s == "play":
            out = [B("hint", 640, 830, 320, 130, f"HINT {self.hints}", self.use_hint, GREEN,
                     enabled=self.hints > 0, size=64, sound=None)]
        elif s == "pause":
            out = [B("resume", 560, 330, 480, 120, "RESUME", self.resume, GREEN, size=76, sound=None),
                   B("restart", 560, 480, 480, 100, "RESTART", lambda: self.start_level(self.level)),
                   B("set", 560, 610, 480, 100, "SETTINGS", self.open_settings, ORANGE),
                   B("menu", 560, 740, 480, 100, "MAIN MENU", lambda: self.go("menu"), RED, sound="back")]
        elif s == "settings":
            for row, (name, _label) in enumerate((("music", "Music"), ("sfx", "Sound FX"), ("dwell", "Hold time"))):
                y = 220 + row * 140
                out += [B(f"{name}-", 850, y, 150, 100, "-", lambda n=name: self.adjust(n, -0.25 if n == "dwell" else -0.2), PURPLE),
                        B(f"{name}+", 1200, y, 150, 100, "+", lambda n=name: self.adjust(n, 0.25 if n == "dwell" else 0.2), PURPLE)]
            out += [B("full", 260, 660, 500, 100, "FULLSCREEN ON/OFF", self.toggle_fullscreen, TEAL, size=46),
                    B("reset", 840, 660, 500, 100, "CONFIRM RESET?" if self.confirm_reset else "RESET PROGRESS",
                      self.reset_progress, RED, size=46),
                    B("back", 660, 830, 280, 100, "BACK", lambda: self.go(self.settings_return), GREEN, sound="back")]
        elif s == "result":
            won = self.result.get("won", False)
            out = [B("menu", 260, 800, 300, 110, "MENU", lambda: self.go("menu"), RED, sound="back"),
                   B("again", 650, 800, 300, 110, "REPLAY" if won else "TRY AGAIN",
                     lambda: self.start_level(self.level), ORANGE)]
            if won and self.level < 5:
                out.append(B("next", 1040, 800, 300, 110, "NEXT", lambda: self.start_level(self.level + 1), GREEN))
            elif won:
                out.append(B("final", 1040, 800, 300, 110, "TROPHY", self.show_final, GREEN))
        elif s == "final":
            out = [B("menu", 420, 820, 300, 110, "MENU", lambda: self.go("menu"), RED, sound="back"),
                   B("again", 860, 820, 360, 110, "NEW SESSION", self.new_session, GREEN)]
        return out

    def show_final(self) -> None:
        self.audio.play("achievement")
        self.go("final")

    # -- input -----------------------------------------------------------------
    def press(self, b: Button) -> None:
        if not b.enabled:
            return
        if b.sound:
            self.audio.play(b.sound)
        state = self.state
        b.action()
        if self.state == state and self.running:
            self.buttons = self.layout()

    def button_at(self, p) -> Optional[Button]:
        if p is None:
            return None
        for b in self.buttons:
            if b.enabled and b.rect.collidepoint(int(p[0]), int(p[1])):
                return b
        return None

    def handle_events(self) -> None:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN:
                self.key(e.key)
            elif e.type == pygame.MOUSEWHEEL and self.state == "play":
                self.zoom(1 if e.y > 0 else -1)
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                self.click(self.to_logical(e.pos))  # also works for an operator in LiDAR mode
            elif isinstance(self.adapter, SimulatorAdapter):
                if e.type == pygame.MOUSEMOTION:
                    self.adapter.pos = self.to_logical(e.pos)
                elif e.type == pygame.WINDOWLEAVE:
                    self.adapter.pos = None

    def click(self, p) -> None:
        if isinstance(self.adapter, SimulatorAdapter):
            self.adapter.pos = p
        if self.state == "calibration" and len(self.cal_points) < 4:
            b = self.button_at(p)
            if b:
                self.press(b)
            return
        b = self.button_at(p)
        if b:
            self.press(b)
        elif self.state == "play":
            self.guess(p)
        else:
            return
        self.dwell.reset(p)

    def key(self, k: int) -> None:
        if k == pygame.K_F3:
            self.debug = not self.debug
        elif k == pygame.K_F11:
            self.toggle_fullscreen()
        elif k == pygame.K_b:
            self.adapter.relearn()
        elif k == pygame.K_c and self.state == "menu":
            self.start_calibration()
        elif k == pygame.K_ESCAPE:
            back = {"play": self.pause, "pause": self.resume, "menu": self.quit,
                    "settings": lambda: self.go(self.settings_return)}
            back.get(self.state, lambda: self.go("menu"))()
        elif self.state in ("play", "pause") and k == pygame.K_p:
            (self.pause if self.state == "play" else self.resume)()
        elif self.state == "play":
            actions = {pygame.K_h: self.use_hint, pygame.K_EQUALS: lambda: self.zoom(1),
                       pygame.K_PLUS: lambda: self.zoom(1), pygame.K_MINUS: lambda: self.zoom(-1),
                       pygame.K_LEFT: lambda: self.pan(-1, 0), pygame.K_RIGHT: lambda: self.pan(1, 0),
                       pygame.K_UP: lambda: self.pan(0, -1), pygame.K_DOWN: lambda: self.pan(0, 1)}
            if k in actions:
                actions[k]()
                self.buttons = self.layout()

    def update_pointer(self, dt: float) -> None:
        self.raw = self.adapter.read()
        p = self.raw
        if p is not None and self.adapter.needs_calibration:
            p = apply_homography(self.homography, p) if self.homography is not None else None
        if p is not None and not (-60 <= p[0] <= LOGICAL_W + 60 and -60 <= p[1] <= LOGICAL_H + 60):
            p = None
        if p is None:
            self.filter.reset()
            self.pointer = None
        else:
            self.pointer = self.filter(p, dt)

    # -- update ----------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.state_t += dt
        self.update_pointer(dt)
        self.particles.update(dt)
        self.audio.set_music("game" if self.state in ("play", "countdown", "pause", "loading") else "menu")
        self.audio.update()

        if self.state == "calibration":
            self.update_calibration(dt)
        elif self.state == "loading":
            self.update_loading()
        elif self.state == "countdown":
            before = math.ceil(COUNTDOWN_S - self.state_t + dt)
            now = math.ceil(COUNTDOWN_S - self.state_t)
            if self.state_t >= COUNTDOWN_S:
                self.audio.play("go")
                self.go("play")
            elif now != before:
                self.audio.play("countdown")
        elif self.state == "play":
            self.time_left -= dt
            self.marks = [(x, y, a + dt) for x, y, a in self.marks if a + dt < 1.0]
            if self.hint_target is not None:
                self.hint_t -= dt
                if self.hint_t <= 0:
                    self.hint_target = None
            if self.time_left <= 0:
                self.time_left = 0
                self.finish(False)
        elif self.state == "result":
            shown = min(self.result.get("stars", 0), int((self.state_t - 0.4) / 0.45) + 1) if self.state_t > 0.4 else 0
            if shown > self.result.get("stars_played", 0):
                self.result["stars_played"] = shown
                self.audio.play("star")
        elif self.state == "final" and int(self.state_t * 2) != int((self.state_t - dt) * 2):
            self.particles.burst(self.rng.randrange(200, 1400), self.rng.randrange(150, 500), 60)

        self.update_dwell(dt)

    def update_dwell(self, dt: float) -> None:
        if self.state == "calibration" and len(self.cal_points) < 4:
            if self.adapter.needs_calibration:
                return  # the foot position is not mapped yet
        b = self.button_at(self.pointer)
        key = b.key if b else None
        if key is None and self.state == "play" and self.pointer and self.card_to_image(self.pointer):
            key = "board"
        previous = self.dwell.key
        need = self.store.settings.dwell * (1.2 if key == "board" else 1.0)
        fired = self.dwell.update(self.pointer, key, need, dt)
        if self.dwell.key and self.dwell.key != previous and self.dwell.key != "board":
            self.audio.play("hover")
        elif self.dwell.key and self.dwell.progress > 0.5:
            self.audio.play("dwell_tick")
        if fired:
            if b:
                self.press(b)
            elif self.pointer:
                self.guess(self.pointer)

    def update_loading(self) -> None:
        if self.loader is None:
            if self.pair is not None and self.state_t > 0.5:
                self.go("countdown")
                self.audio.play("countdown")
            return
        if self.state_t < 0.05:
            return  # show the loading screen before the first heavy step
        try:
            item = next(self.loader)
        except (StopIteration, RuntimeError) as exc:
            print(f"[loading] {exc}", file=sys.stderr)
            self.loader = None
            self.go("level_select")
            return
        if isinstance(item, Pair):
            item.left, item.right = item.left.convert(), item.right.convert()
            self.pair, self.loader = item, None
            self.load_progress = 1.0
            self.time_left = float(LEVELS[self.level][1])
            self.store.mark_seen(item.scene.scene_id)
            self.store.save()
        else:
            self.load_progress = item

    # -- drawing ---------------------------------------------------------------
    def label(self, text: str, size: int, pos, style: Any = WHITE, anchor: str = "center") -> None:
        img = self.text.get(text, size, style)
        rect = img.get_rect()
        setattr(rect, anchor, (int(pos[0]), int(pos[1])))
        self.canvas.blit(img, rect)

    def panel(self, rect, color=(28, 30, 70), alpha=215, radius=30) -> None:
        r = pygame.Rect(rect)
        s = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(s, (*color, alpha), s.get_rect(), border_radius=radius)
        pygame.draw.rect(s, (255, 255, 255, 90), s.get_rect(), 4, border_radius=radius)
        self.canvas.blit(s, r.topleft)

    def draw_button(self, b: Button) -> None:
        c = b.color if b.enabled else (110, 112, 130)
        hot = self.dwell.key == b.key
        r = b.rect.inflate(12, 12) if hot else b.rect
        pygame.draw.rect(self.canvas, shade(c, 0.5), r.move(0, 8), border_radius=28)
        pygame.draw.rect(self.canvas, c, r, border_radius=28)
        pygame.draw.rect(self.canvas, shade(c, 1.3), (r.x + 16, r.y + 8, r.w - 32, r.h // 4), border_radius=18)
        pygame.draw.rect(self.canvas, WHITE if hot else shade(c, 1.5), r, 5, border_radius=28)
        if hot:
            pygame.draw.rect(self.canvas, GOLD, (r.x + 18, r.bottom - 20, int((r.w - 36) * self.dwell.progress), 12),
                             border_radius=6)
        if b.sub:
            self.label(b.label, b.size, (r.centerx, r.centery - 30))
            self.label(b.sub, 30, (r.centerx, r.centery + 45), GOLD)
        else:
            self.label(b.label, b.size, r.center)

    def draw_star(self, x, y, r, filled: bool) -> None:
        pts = [(x + math.cos(-math.pi / 2 + i * math.pi / 5) * (r if i % 2 == 0 else r * 0.45),
                y + math.sin(-math.pi / 2 + i * math.pi / 5) * (r if i % 2 == 0 else r * 0.45)) for i in range(10)]
        pygame.draw.polygon(self.canvas, GOLD if filled else (90, 90, 120), pts)
        pygame.draw.polygon(self.canvas, WHITE, pts, 4)

    def draw_cards(self) -> None:
        assert self.pair is not None
        v = self.view_rect()
        if self.views is None or self.views[0] != tuple(v):
            self.views = (tuple(v),) + tuple(
                pygame.transform.smoothscale(img.subsurface(v), (CARD_IMG_W, CARD_IMG_H))
                for img in (self.pair.left, self.pair.right))
        for card, cx in enumerate(CARD_X):
            frame = pygame.Rect(cx - 12, CARD_Y - 12, CARD_IMG_W + 24, CARD_IMG_H + 24)
            pygame.draw.rect(self.canvas, (15, 18, 45), frame.move(0, 10), border_radius=24)
            pygame.draw.rect(self.canvas, WHITE, frame, border_radius=24)
            self.canvas.blit(self.views[card + 1], (cx, CARD_Y))
            self.canvas.set_clip(pygame.Rect(cx, CARD_Y, CARD_IMG_W, CARD_IMG_H))
            for d in self.pair.diffs:
                x, y, w, h = d.box
                sx, sy, k = self.image_to_card(x + w / 2, y + h / 2, card)
                rad = int(max(w, h) * k * 0.56) + 6
                if d.found:
                    pygame.draw.circle(self.canvas, INK, (int(sx), int(sy)), rad + 3, 4)
                    pygame.draw.circle(self.canvas, GREEN, (int(sx), int(sy)), rad, 7)
                elif d is self.hint_target:  # approximate, pulsing
                    pulse = 1.5 + 0.2 * math.sin(self.state_t * 8)
                    pygame.draw.circle(self.canvas, GOLD, (int(sx + 18), int(sy - 14)), int(rad * pulse), 8)
            for x, y, age in self.marks:
                sx, sy, _ = self.image_to_card(x, y, card)
                n = int(24 + age * 12)
                for dx in (-n, n):
                    pygame.draw.line(self.canvas, RED, (sx - dx, sy - n), (sx + dx, sy + n), 9)
            self.canvas.set_clip(None)

    def draw_hud(self) -> None:
        assert self.pair is not None
        self.panel((40, 16, 1520, 104))
        self.label(f"LEVEL {self.level}", 58, (80, 68), GOLD, "midleft")
        self.label(f"{self.pair.scene.category}: {self.pair.scene.name}", 42, (300, 68), WHITE, "midleft")
        secs = int(math.ceil(self.time_left))
        self.label(f"TIME {secs // 60}:{secs % 60:02d}", 62, (1180, 68), RED if secs <= 20 else WHITE)
        self.label(f"SCORE {self.score}", 52, (1525, 68), GREEN, "midright")
        n = len(self.pair.diffs)
        for i in range(n):
            self.draw_star(800 + (i - (n - 1) / 2) * 68, 768, 27, i < sum(d.found for d in self.pair.diffs))
        if self.zoom_i:  # zoom is now keyboard / mouse wheel only
            self.label(f"ZOOM {ZOOMS[self.zoom_i]:g}x", 36, (60, 768), WHITE, "midleft")

    def draw_cursor(self) -> None:
        if self.pointer is None:
            return
        x, y = int(self.pointer[0]), int(self.pointer[1])
        pygame.draw.circle(self.canvas, INK, (x, y), 27, 8)
        pygame.draw.circle(self.canvas, WHITE, (x, y), 26, 4)
        pygame.draw.circle(self.canvas, GOLD, (x, y), 6)
        if self.dwell.progress > 0:
            steps = max(2, int(48 * self.dwell.progress))
            pts = [(x + 38 * math.cos(-math.pi / 2 + 2 * math.pi * self.dwell.progress * i / steps),
                    y + 38 * math.sin(-math.pi / 2 + 2 * math.pi * self.dwell.progress * i / steps))
                   for i in range(steps + 1)]
            pygame.draw.lines(self.canvas, GOLD, False, pts, 9)

    def draw(self) -> None:
        c = self.canvas
        c.blit(self.backdrop, (0, 0))
        s = self.state
        if s == "menu":
            self.label("SPOT THE DIFFERENCE", 156, (800, 150), "rainbow")
            self.label("LOOK.  FIND.  WIN!", 80, (800, 260), GOLD)
            self.label("Myra Academy LiDAR Interactive Floor", 36, (800, 325))
            self.label("Stand on a button to press it", 34, (800, 920), (200, 225, 255))
        elif s == "level_select":
            self.label("CHOOSE A LEVEL", 120, (800, 180), "rainbow")
            self.label(f"Picture set {self.store.cycles + 1}: {len(self.store.seen)}/50 seen", 38, (800, 280))
            for i in range(1, 6):
                self.label(f"Best {self.store.best.get(str(i), 0)}", 36, (204 + (i - 1) * 298, 710), GOLD)
        elif s == "instructions":
            self.label("HOW TO PLAY", 120, (800, 120), "rainbow")
            self.panel((150, 210, 1300, 590))
            for i, line in enumerate((
                    "Two pictures look the same, but they are not!",
                    "Stand still on a difference, in either picture, until the ring fills.",
                    "Step away before choosing the next spot.",
                    "A wrong spot costs 25 points. A hint costs 50 points.",
                    "Stuck? Stand on HINT. You get 3 hints in each level.",
                    "Find every difference before the time runs out.",
                    "3 stars: finish quickly, with at most 2 mistakes and no hints.",
                    "One player, one foot on the floor at a time.")):
                self.label(line, 44, (800, 270 + i * 68))
        elif s == "calibration":
            self.label("CALIBRATION", 110, (800, 260), "rainbow")
            self.label(self.cal_message, 48, (800, 380))
            self.label(self.adapter.status(), 34, (800, 440), (200, 225, 255))
            self.label(f"{min(4, len(self.cal_points))}/4 points", 60, (800, 540), GOLD)
            if len(self.cal_points) < 4:
                t = CAL_TARGETS[len(self.cal_points)]
                for r, col in ((74, WHITE), (52, RED), (30, WHITE), (12, RED)):
                    pygame.draw.circle(c, col, t, r + int(5 * math.sin(self.state_t * 6)))
                if self.cal_samples:
                    frac = clamp(len(self.cal_samples) / (1.3 * FPS_TARGET), 0, 1)
                    pygame.draw.rect(c, GREEN, (600, 620, int(400 * frac), 24), border_radius=12)
        elif s == "loading":
            self.label("GETTING YOUR PICTURES...", 90, (800, 400), "rainbow")
            pygame.draw.rect(c, INK, (400, 520, 800, 46), border_radius=23)
            pygame.draw.rect(c, GREEN, (406, 526, max(34, int(788 * self.load_progress)), 34), border_radius=17)
        elif s == "countdown":
            n = max(1, math.ceil(COUNTDOWN_S - self.state_t))
            self.label(f"LEVEL {self.level}", 110, (800, 260), GOLD)
            self.label(f"Find {LEVELS[self.level][0]} differences", 70, (800, 370))
            self.label(str(n), 320, (800, 610), "rainbow")
        elif s == "play":
            self.draw_hud()
            self.draw_cards()
        elif s == "pause":
            self.label("PAUSED", 150, (800, 200), "rainbow")  # pictures stay hidden
        elif s == "settings":
            self.label("SETTINGS", 120, (800, 110), "rainbow")
            st = self.store.settings
            for row, (title, value) in enumerate((("Music", f"{st.music:.0%}"), ("Sound FX", f"{st.sfx:.0%}"),
                                                  ("Hold time", f"{st.dwell:.2f}s"))):
                self.panel((260, 220 + row * 140, 540, 100))
                self.label(title, 60, (300, 270 + row * 140), WHITE, "midleft")
                self.label(value, 60, (1100, 270 + row * 140), GOLD)
        elif s == "result":
            r = self.result
            self.label("GREAT JOB!" if r["won"] else "TIME'S UP!", 150, (800, 160), "rainbow")
            for i in range(3):
                self.draw_star(800 + (i - 1) * 190, 350, 84, i < r["stars_played"])
            self.label(f"Found {r['found']} of {r['total']}", 62, (800, 500))
            self.label(f"Time bonus {r['bonus']}", 52, (800, 580), GOLD)
            self.label(f"SCORE {self.score}", 100, (800, 690), GREEN)
        elif s == "final":
            self.label("CHAMPION SPOTTER!", 140, (800, 150), "rainbow")
            pygame.draw.circle(c, GOLD, (690, 390), 75, 22)
            pygame.draw.circle(c, GOLD, (910, 390), 75, 22)
            pygame.draw.polygon(c, GOLD, [(680, 280), (920, 280), (870, 470), (730, 470)])
            pygame.draw.rect(c, GOLD, (775, 465, 50, 90))
            pygame.draw.rect(c, ORANGE, (690, 550, 220, 50), border_radius=14)
            self.draw_star(800, 370, 55, True)
            self.label("All five levels complete", 62, (800, 670))
            self.label(f"Total best score {sum(self.store.best.values())}   |   "
                       f"{sum(self.store.stars.values())}/15 stars", 52, (800, 745), GOLD)
        for b in self.buttons:
            self.draw_button(b)
        self.particles.draw(c)
        self.draw_cursor()
        if self.debug:
            self.draw_debug()

    def draw_debug(self) -> None:
        ft = list(self.frame_times) or [1 / FPS_TARGET]
        rep = self.pair.report if self.pair else {}

        def fmt(p):
            return "none" if p is None else f"({p[0]:.0f}, {p[1]:.0f})"

        lines = [f"FPS {len(ft) / max(1e-6, sum(ft)):.1f}  worst frame {max(ft) * 1000:.1f} ms",
                 f"state {self.state}  t={self.state_t:.1f}",
                 f"input {self.adapter.status()}",
                 f"raw {fmt(self.raw)}  filtered {fmt(self.pointer)}",
                 f"dwell {self.dwell.key} {self.dwell.progress:.0%}",
                 f"calibrated {self.homography is not None or not self.adapter.needs_calibration}",
                 f"particles {self.particles.alive()}/{MAX_PARTICLES}  text cache {len(self.text.cache)}",
                 f"audio {'on' if self.audio.ok else 'off'}  session {self.session}",
                 f"verify outside={rep.get('outside')} masks={rep.get('per_mask')}"]
        self.panel((12, 130, 860, 30 + 32 * len(lines)), (0, 0, 0), 205, 12)
        for i, line in enumerate(lines):
            self.label(line, 30, (30, 160 + i * 32), GREEN, "midleft")
        if self.debug and self.pair and self.state == "play":
            for d in self.pair.diffs:
                x, y, w, h = d.box
                for card in (0, 1):
                    sx, sy, k = self.image_to_card(x, y, card)
                    pygame.draw.rect(self.canvas, RED, (int(sx), int(sy), int(w * k), int(h * k)), 3)

    def present(self) -> None:
        s, ox, oy = self.viewport()
        self.screen.fill((0, 0, 0))
        size = (int(LOGICAL_W * s), int(LOGICAL_H * s))
        self.screen.blit(self.canvas if size == (LOGICAL_W, LOGICAL_H)
                         else pygame.transform.smoothscale(self.canvas, size), (ox, oy))
        pygame.display.flip()

    def frame(self, dt: float) -> None:
        self.handle_events()
        self.update(dt)
        self.draw()
        self.present()

    def run(self) -> None:
        self.buttons = self.layout()
        try:
            while self.running:
                dt = self.clock.tick(FPS_TARGET) / 1000.0
                self.frame_times.append(dt)
                self.frame(min(dt, 0.1))
        finally:
            self.close()

    def close(self) -> None:
        self.store.save()
        self.adapter.close()
        pygame.quit()


# ==============================================================================
# 11. VERIFICATION, SELF-TEST AND ENTRY POINT
# ==============================================================================
def verify_all(seeds: int = 1) -> int:
    """Build and verify every scene at every level; also check the 50 sources differ."""
    pygame.init()
    pygame.display.set_mode((1, 1))
    hashes, failures = set(), 0
    for scene_id in range(50):
        scene = make_scene(scene_id)
        hashes.add(hashlib.sha1(to_array(compose(scene, scene.objects)).tobytes()).hexdigest())
        for level in LEVELS:
            for seed in range(seeds):
                try:
                    pair = generate_pair(scene_id, level, seed * 1000 + scene_id * 10 + level)
                    assert len(pair.diffs) == LEVELS[level][0]
                except (RuntimeError, AssertionError) as exc:
                    failures += 1
                    print(f"FAIL scene {scene_id} level {level} seed {seed}: {exc}")
        print(f"scene {scene_id + 1:2d}/50  {scene.category}: {scene.name}")
    print(f"unique source images: {len(hashes)}/50 | pair failures: {failures}")
    pygame.quit()
    return 0 if len(hashes) == 50 and not failures else 1


def selftest(args: argparse.Namespace) -> int:
    """Scripted play-through with a virtual foot, using a temporary save folder."""
    import tempfile
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    args.data_dir = tempfile.mkdtemp(prefix="spotdiff_test_")
    args.input, args.windowed, args.fullscreen, args.mute, args.seed = "sim", True, False, True, 7
    game = Game(args)
    game.buttons = game.layout()
    dt = 1 / 30
    shots = Path(args.screenshots) if args.screenshots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    def snap(name: str) -> None:
        if shots:
            game.draw()
            pygame.image.save(game.canvas, str(shots / f"{name}.png"))

    def run(seconds: float, pos="keep") -> None:
        if pos != "keep":
            game.adapter.pos = pos  # type: ignore
        for _ in range(int(seconds / dt)):
            game.update(dt)

    def stand_on(key: str) -> None:
        b = next(b for b in game.buttons if b.key == key)
        run(0.3, None)
        run(1.6, b.rect.center)
        run(0.2, None)

    def expect(state: str) -> None:
        if game.state != state:
            raise AssertionError(f"expected screen '{state}', got '{game.state}'")

    expect("menu"); run(0.5); snap("01_menu")
    stand_on("how"); expect("instructions"); snap("02_instructions"); stand_on("back")
    stand_on("cal"); expect("calibration"); snap("03_calibration")
    for target in CAL_TARGETS:
        run(0.3, None); run(1.8, target)
    assert len(game.cal_points) == 4, "calibration did not capture 4 points"
    stand_on("back"); expect("menu")
    stand_on("set"); expect("settings"); snap("04_settings"); stand_on("back")
    stand_on("play"); expect("level_select"); snap("05_levels")
    stand_on("lv1"); run(4.0, None)
    for level in LEVELS:
        for _ in range(300):
            if game.state == "play":
                break
            run(0.1, None)
        expect("play")
        assert game.pair is not None and len(game.pair.diffs) == LEVELS[level][0]
        if level == 1:
            snap("06_play")
            run(1.6, (400, 140))   # HUD: not a button, not a picture
            assert game.wrong == 0
            assert [b.key for b in game.buttons] == ["hint"]
            game.key(pygame.K_EQUALS); assert game.zoom_i == 1
            game.key(pygame.K_RIGHT); stand_on("hint"); assert game.hints == HINTS_PER_LEVEL - 1
            snap("07_zoom_hint")
            game.key(pygame.K_MINUS); game.key(pygame.K_p); expect("pause"); snap("08_pause")
            stand_on("resume"); expect("play")
        for d in list(game.pair.diffs):
            x, y, w, h = d.box
            sx, sy, _ = game.image_to_card(x + w / 2, y + h / 2, 1)
            run(0.3, None); run(1.9, (sx, sy))
            assert d.found, f"difference not registered at level {level}"
            if level == 5 and sum(q.found for q in game.pair.diffs) == 6:
                snap("09_play_level5")
        expect("result"); run(2.5, None); snap(f"10_result_{level}")
        assert game.result["won"]
        stand_on("next" if level < 5 else "final")
    expect("final"); run(1.0); snap("11_final")
    stand_on("menu"); expect("menu")
    # timeout path
    game.start_level(2)
    for _ in range(300):
        if game.state == "play":
            break
        run(0.1, None)
    game.time_left = 0.05
    run(0.3, None); expect("result"); assert not game.result["won"]
    # input maths
    h = solve_homography([(0, 0), (2000, 0), (2000, 1200), (0, 1200)], list(CAL_TARGETS))
    q = apply_homography(h, (1000, 600))
    assert q is not None and math.dist(q, (800, 500)) < 1e-6
    udp = UdpAdapter("127.0.0.1", 0)
    udp.feed(b'{"x": 10, "y": 20}'); udp.feed(b"garbage"); udp.feed(b'[1]')
    assert udp.point == (10.0, 20.0) and udp.bad == 2
    udp.relearn()
    for _ in range(30):
        udp._scan(np.array([[a, 3000.0] for a in range(360)]))
    udp._scan(np.array([[a, 1000.0 if 40 <= a <= 47 else 3000.0] for a in range(360)]))
    assert udp.point is not None and 950 < math.hypot(*udp.point) < 1050
    udp.close()
    game.close()
    print("SELFTEST PASSED")
    return 0


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=APP_TITLE)
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--input", choices=("sim", "udp"), default="sim")
    ap.add_argument("--udp-host", default="127.0.0.1", help="0.0.0.0 to accept another computer")
    ap.add_argument("--udp-port", type=int, default=5005)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--mute", action="store_true")
    ap.add_argument("--verify-all", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--screenshots", default="", help="folder for --selftest screenshots")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args()
    if args.verify_all:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        return verify_all()
    if args.selftest:
        return selftest(args)
    try:
        Game(args).run()
    except OSError as exc:
        print(f"Could not start: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
