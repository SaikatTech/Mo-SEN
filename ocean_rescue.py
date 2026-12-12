
# -*- coding: utf-8 -*-
"""
OCEAN RESCUE - 2D LiDAR Interactive Floor Game  (Myra Academy)
================================================================
Strictly 2D, fixed top-down camera, SOLO mode only, Python 3 + pygame / pygame-ce.

INSTALL (Windows PowerShell)
    python -m venv .venv
    .\\.venv\\Scripts\\Activate.ps1
    pip install pygame-ce        # (or: pip install pygame)
    python ocean_rescue.py       # launches fullscreen immediately

OPTIONS
    --windowed    development window instead of fullscreen
    --debug       debug overlay + UI validator on (also F3 in game)
    --no-sound    disable audio
    --selftest    headless QA: renders every screen, plays a bot, validates UI

CONTROLS (simulators - same movement/interaction pipeline as LiDAR)
    W A S D / Arrows  move diver        Space / hold mouse button  interact
    Mouse position    moves diver       ESC  pause / back           F3  debug
    Menu: F2 settings, F4 calibration, ESC quits.  Menu buttons: hover 3 s
    (simulator shortcut: click / Space on a button selects instantly).

LiDAR HOOK-UP (no hardware protocol is invented)
    Your driver converts its data to the standard frame and calls
        app.hub.lidar.push_frame({"player_id":1,"x":0.45,"y":0.62,"detected":True,"timestamp":t})
    or registers a callable:  app.hub.lidar.connect(callable_returning_frames)
    Coordinates are normalised 0..1. While LiDAR frames arrive they override the simulators.

DATA / ASSETS (created next to this file on first run)
    data/settings.json  data/difficulty.json  data/missions.json  data/scores.json
    assets/images/<category>/<name>.png   optional PNG override of any procedural sprite
        names: diver turtle dolphin seahorse octopus crab whale stingray fish0..fish3
               wrapper bottle bag container fishline net oil debris toxic
               coral_small_d0 coral_small_h0 (also medium/large, d=damaged h=healthy, 0..2)
    assets/sounds/effects/<name>.wav|ogg  optional override:
        bubble turtle dolphin rescue collect coral correct wrong warning mission select
    assets/sounds/music/victory.ogg|wav , ambience.ogg|wav , theme.ogg|wav (background music)
    assets/fonts/  LuckiestGuy-Regular.ttf Bangers-Regular.ttf   (titles / big numbers)
                   Fallback chain: Luckiest Guy > Bangers > Impact > Arial Black.
                   Small text: Trebuchet MS (bold) > Arial Black.  (system fonts are used if files are absent)
Everything is drawn procedurally in 2D, so the game runs with an empty assets folder.

Code sections mirror the planned module layout: config/helpers, text+ui_validator, sprites,
background/effects, audio, input (lidar/keyboard/mouse/tracker/calibration), gameplay
(diver/animal/waste/coral/hazard/interaction/mission/scoring/ocean_health/solo_mode),
ui screens, game manager.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import os
import random
import sys
import time
from collections import deque

import pygame
from pygame import Vector2 as V2
from pygame import gfxdraw

# =====================================================================================
# CONFIG
# =====================================================================================
BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
ASSETS = os.path.join(BASE, "assets")
W, H = 1600, 1000                       # logical 16:10 canvas
SAFE_MX, SAFE_MY = int(W * 0.04), int(H * 0.04)
SAFE = pygame.Rect(SAFE_MX, SAFE_MY, W - 2 * SAFE_MX, H - 2 * SAFE_MY)
HUD_TOP = 110
WHITE, YELLOW, ORANGE = (255, 255, 255), (255, 224, 80), (255, 150, 40)
GREEN, RED, NAVY, CYAN = (90, 230, 140), (255, 110, 100), (8, 28, 60), (120, 230, 255)

DEFAULT_SETTINGS = {
    "fullscreen": True, "windowed_size": [1280, 800],
    "master_volume": 0.8, "music_volume": 0.6, "effects_volume": 0.8, "mute": False,
    "sensitivity": 65, "class_level": 3, "game_seconds": 180,
    "sim_auto_interact": False, "sim_click_selects": True, "quiz_enabled": True,
    "hold": {"menu": 3.0, "interact": 0.5, "settings": 1.0, "quiz": 2.0},
    "calibration": {"x_min": 0.0, "x_max": 1.0, "y_min": 0.0, "y_max": 1.0, "valid": False},
    "scoring": {
        "animal": {"fish": 50, "seahorse": 75, "turtle": 100, "octopus": 100,
                   "dolphin": 150, "whale": 200, "stingray": 200},
        "waste": {"wrapper": 25, "bottle": 50, "bag": 50, "container": 75, "fishline": 100},
        "coral": {"small": 100, "medium": 150, "large": 250},
        "bonus": {"streak3": 50, "streak5": 100, "mission": 150, "quiz": 100, "no_hazard": 100},
        "hazard_penalty": 25, "streak_window": 6.0},
    "health": {"start": 50, "animal": 4, "waste": 2, "coral": 5, "mission": 5, "hazard": -5, "quiz": 2},
}
DEFAULT_DIFFICULTY = {
    "class_map": {"1": "easy", "2": "easy", "3": "medium", "4": "medium", "5": "advanced",
                  "6": "advanced", "7": "advanced", "8": "advanced", "9": "advanced"},
    "levels": {
        "easy": {"target_scale": 1.35, "speed": 0.7, "max_waste": 6, "max_trapped": 3, "max_coral": 3,
                 "max_hazards": 2, "spawn_every": 4.0, "mission_scale": 0.7, "ambient": 7, "stars": [500, 1000]},
        "medium": {"target_scale": 1.1, "speed": 1.0, "max_waste": 9, "max_trapped": 4, "max_coral": 4,
                   "max_hazards": 4, "spawn_every": 3.0, "mission_scale": 1.0, "ambient": 9, "stars": [800, 1600]},
        "advanced": {"target_scale": 0.9, "speed": 1.3, "max_waste": 12, "max_trapped": 5, "max_coral": 5,
                     "max_hazards": 6, "spawn_every": 2.2, "mission_scale": 1.3, "ambient": 11, "stars": [1200, 2400]}}}
DEFAULT_MISSIONS = [
    {"id": "turtles", "name": "SAVE THE TURTLES", "icon": "turtle", "type": "turtles", "target": 3, "label": "TURTLES"},
    {"id": "clean", "name": "CLEAN THE OCEAN", "icon": "bottle", "type": "waste", "target": 8, "label": "WASTE"},
    {"id": "reef", "name": "RESTORE THE REEF", "icon": "coral", "type": "coral", "target": 3, "label": "CORAL"},
    {"id": "life", "name": "PROTECT MARINE LIFE", "icon": "fish0", "type": "animals", "target": 5, "label": "ANIMALS"},
    {"id": "guardian", "name": "OCEAN GUARDIAN", "icon": "star", "type": "health", "target": 80, "label": "HEALTH"}]


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out(t):
    return 1 - (1 - clamp(t, 0, 1)) ** 3


def deep_merge(base, over):
    out = json.loads(json.dumps(base))
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def save_json(name, data):
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, name), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def load_json(name, default):
    path = os.path.join(DATA, name)
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        data = deep_merge(default, raw) if isinstance(default, dict) else (raw if isinstance(raw, list) and raw else default)
    except Exception:
        data = default
    if not os.path.exists(path):
        save_json(name, data)
    return data


def ensure_dirs():
    for sub in ("images/backgrounds", "images/animals", "images/diver", "images/plastic", "images/coral",
                "images/hazards", "images/ui", "images/effects", "sounds/music", "sounds/effects", "fonts"):
        try:
            os.makedirs(os.path.join(ASSETS, *sub.split("/")), exist_ok=True)
        except OSError:
            pass
    os.makedirs(DATA, exist_ok=True)


# =====================================================================================
# TEXT SYSTEM + UI VALIDATOR   (fit_text_to_width, wrap_text, ... validate_ui_bounds)
# =====================================================================================
DISPLAY_FONTS = ("luckiestguy,bangers,impact,arialblack", False)   # titles, numbers, banners
TEXT_FONTS = ("trebuchetms,arialblack", True)                      # general text (bold)
FONT_SPECS = {   # role: (font files looked up in assets/fonts, (system fallback chain, bold))
    "title": (("LuckiestGuy-Regular.ttf", "Bangers-Regular.ttf"), DISPLAY_FONTS),
    "score": (("LuckiestGuy-Regular.ttf", "Bangers-Regular.ttf"), DISPLAY_FONTS),
    "reward": (("LuckiestGuy-Regular.ttf", "Bangers-Regular.ttf"), DISPLAY_FONTS),
    "menu": ((), TEXT_FONTS),
    "instr": ((), TEXT_FONTS),
}
_fonts, _text_cache = {}, {}


def get_font(role, size):
    key = (role, int(size))
    f = _fonts.get(key)
    if f is None:
        files, (chain, bold) = FONT_SPECS[role]
        for fn in files:
            for d in (os.path.join(ASSETS, "fonts"), os.path.join(BASE, "fonts")):
                path = os.path.join(d, fn)
                if os.path.exists(path):
                    try:
                        f = pygame.font.Font(path, int(size))
                    except pygame.error:
                        f = None
                if f is not None:
                    break
            if f is not None:
                break
        if f is None:
            f = pygame.font.SysFont(chain, int(size), bold=bold)
        _fonts[key] = f
    return f


class UIValidator:
    """Collects element/text rects each frame and reports bounds, overflow and overlap problems."""

    def __init__(self):
        self.enabled = False
        self.items, self.texts = [], []

    def reset(self):
        self.items, self.texts = [], []

    def add(self, rect, kind, tag=""):
        if self.enabled:
            self.items.append((pygame.Rect(rect), kind, tag))

    def add_text(self, rect, container, tag):
        if self.enabled:
            self.texts.append((pygame.Rect(rect), pygame.Rect(container) if container else None, tag))

    def check(self):
        issues, screen = [], pygame.Rect(0, 0, W, H)
        for r, k, t in self.items:
            if not screen.contains(r):
                issues.append(f"off-screen {k}:{t}")
        for r, c, t in self.texts:
            if not screen.contains(r):
                issues.append(f"text off-screen:{t}")
            if c and not c.inflate(2, 2).contains(r):
                issues.append(f"text overflow:{t}")
        boxes = [x for x in self.items if x[1] in ("button", "hud", "card")]
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                if boxes[i][0].colliderect(boxes[j][0]):
                    issues.append(f"overlap {boxes[i][2]} / {boxes[j][2]}")
        for i in range(len(self.texts)):
            for j in range(i + 1, len(self.texts)):
                if self.texts[i][0].colliderect(self.texts[j][0]):
                    issues.append(f"text overlap {self.texts[i][2]} / {self.texts[j][2]}")
        return issues


VALID = UIValidator()


def validate_ui_bounds():
    return VALID.check()


def fit_text_to_width(text, role, max_w, size, min_size=14):
    sz = int(size)
    f = get_font(role, sz)
    while sz > min_size and f.size(text)[0] > max_w:
        sz -= 2
        f = get_font(role, sz)
    return f


def wrap_text(text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        while font.size(word)[0] > max_w and len(word) > 1:      # break overlong words
            k = len(word)
            while k > 1 and font.size(word[:k])[0] > max_w:
                k -= 1
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:k])
            word = word[k:]
        trial = (cur + " " + word).strip()
        if font.size(trial)[0] <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines or [""]


def calculate_text_height(lines, font, spacing=1.08):
    return int(len(lines) * font.get_linesize() * spacing)


def render_text(font, text, color, outline=0, shadow=0):
    key = (id(font), text, color, outline, shadow)
    hit = _text_cache.get(key)
    if hit:
        return hit
    base = font.render(text, True, color)
    pad = outline + shadow
    if pad == 0:
        res = (base, 0)
    else:
        s = pygame.Surface((base.get_width() + 2 * pad, base.get_height() + 2 * pad), pygame.SRCALPHA)
        dark = font.render(text, True, NAVY)
        if shadow:
            s.blit(dark, (pad + shadow, pad + shadow))
        for i in range(12 if outline else 0):
            a = i * math.pi / 6
            s.blit(dark, (pad + round(math.cos(a) * outline), pad + round(math.sin(a) * outline)))
        s.blit(base, (pad, pad))
        res = (s, pad)
    if len(_text_cache) > 900:
        _text_cache.clear()
    _text_cache[key] = res
    return res


def _blit_core(surf, s, pad, core):
    surf.blit(s, (core.x - pad, core.y - pad))


def draw_text_centered(surf, text, role, size, center, max_w, color=WHITE, outline=0, shadow=2,
                       min_size=14, tag="", container=None):
    font = fit_text_to_width(text, role, max_w, size, min_size)
    s, pad = render_text(font, text, color, outline, shadow)
    core = pygame.Rect(0, 0, s.get_width() - 2 * pad, s.get_height() - 2 * pad)
    core.center = (int(center[0]), int(center[1]))
    _blit_core(surf, s, pad, core)
    cont = container or pygame.Rect(core.centerx - max_w // 2, core.y, max_w, core.h)
    VALID.add_text(core, cont, tag or text)
    return core


def draw_text_in_container(surf, text, role, size, rect, color=WHITE, align="center", valign="middle",
                           pad=8, min_size=14, outline=0, shadow=2, tag=""):
    rect = pygame.Rect(rect)
    inner_w, inner_h = rect.w - 2 * pad, rect.h - 2 * pad
    sz = int(size)
    while True:
        font = get_font(role, sz)
        lines = wrap_text(text, font, inner_w)
        h = calculate_text_height(lines, font)
        if (h <= inner_h and all(font.size(l)[0] <= inner_w for l in lines)) or sz <= min_size:
            break
        sz -= 2
    lh = font.get_linesize() * 1.08
    y0 = rect.y + pad + (0 if valign == "top" else (inner_h - h) / 2 if valign == "middle" else inner_h - h)
    bound = None
    for i, line in enumerate(lines):
        s, p = render_text(font, line, color, outline, shadow)
        cw, ch = s.get_width() - 2 * p, s.get_height() - 2 * p
        x = rect.x + pad + (0 if align == "left" else (inner_w - cw) / 2 if align == "center" else inner_w - cw)
        core = pygame.Rect(int(x), int(y0 + i * lh), cw, ch)
        _blit_core(surf, s, p, core)
        bound = core if bound is None else bound.union(core)
    VALID.add_text(bound, rect, tag or text)
    return bound


def ease_back(t):
    """Overshoot ("bouncy") ease used for pop-in animations."""
    t = clamp(t, 0.0, 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def draw_text_fx(surf, text, role, size, rect, color=WHITE, align="center", scale=1.0, angle=0.0,
                 pad=8, outline=0, shadow=2, alpha=255, tag=""):
    """Like draw_text_in_container (same fitting + UI validation) but the drawn text can be scaled,
    rotated and faded for pop / wobble animations.  The validator sees the unscaled text."""
    rect = pygame.Rect(rect)
    inner_w = rect.w - 2 * pad
    font = fit_text_to_width(text, role, inner_w, size)
    s, p = render_text(font, text, color, outline, shadow)
    cw, ch = s.get_width() - 2 * p, s.get_height() - 2 * p
    x = rect.x + pad + (0 if align == "left" else (inner_w - cw) / 2 if align == "center" else inner_w - cw)
    core = pygame.Rect(int(x), int(rect.centery - ch / 2), cw, ch)
    VALID.add_text(core, rect, tag or text)
    if scale == 1.0 and not angle and alpha >= 255:
        _blit_core(surf, s, p, core)
        return core
    img = s
    if scale != 1.0:
        img = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))))
    if angle:
        img = pygame.transform.rotozoom(img, angle, 1.0)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(int(alpha))
    if align == "left":
        r = img.get_rect(midleft=(core.x, core.centery))
    elif align == "right":
        r = img.get_rect(midright=(core.right, core.centery))
    else:
        r = img.get_rect(center=core.center)
    surf.blit(img, r)
    return core


def glow_ring(surf, rect, color, u, radius=26, reach=44, width=5):
    """Expanding, fading outline around a rect (u runs 0 -> 1)."""
    infl = int(u * reach)
    r = pygame.Rect(rect).inflate(infl * 2, infl * 2)
    s = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*color, int(235 * (1 - u))), s.get_rect(), width, border_radius=radius + infl // 2)
    surf.blit(s, r.topleft)


def tint_rect(surf, rect, color, alpha, radius=24):
    if alpha <= 0:
        return
    r = pygame.Rect(rect)
    s = pygame.Surface(r.size, pygame.SRCALPHA)
    pygame.draw.rect(s, (*color, int(alpha)), s.get_rect(), border_radius=radius)
    surf.blit(s, r.topleft)


# =====================================================================================
# 2D SPRITE FACTORY (procedural, supersampled).  PNG files in assets/images override.
# =====================================================================================
def ell_pts(cx, cy, rx, ry, ang=0.0, n=26):
    a = math.radians(ang)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(n):
        t = i * 2 * math.pi / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return pts


class Canvas:
    def __init__(self, w, h, ss=2):
        self.w, self.h, self.k = w, h, ss
        self.s = pygame.Surface((w * ss, h * ss), pygame.SRCALPHA)

    def _p(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def ellipse(self, c, cx, cy, rx, ry, width=0):
        k = self.k
        r = pygame.Rect(int((cx - rx) * k), int((cy - ry) * k), max(2, int(2 * rx * k)), max(2, int(2 * ry * k)))
        pygame.draw.ellipse(self.s, c, r, int(width * k) if width else 0)

    def circle(self, c, cx, cy, r, width=0):
        pygame.draw.circle(self.s, c, (int(cx * self.k), int(cy * self.k)), max(1, int(r * self.k)),
                           int(width * self.k) if width else 0)

    def poly(self, c, pts, width=0):
        pygame.draw.polygon(self.s, c, self._p(pts), int(width * self.k) if width else 0)

    def rot_ellipse(self, c, cx, cy, rx, ry, ang, width=0):
        self.poly(c, ell_pts(cx, cy, rx, ry, ang), width)

    def line(self, c, a, b, w=1):
        pygame.draw.line(self.s, c, (int(a[0] * self.k), int(a[1] * self.k)),
                         (int(b[0] * self.k), int(b[1] * self.k)), max(1, int(w * self.k)))

    def thick(self, c, pts, w):
        for a, b in zip(pts, pts[1:]):
            self.line(c, a, b, w)
        for p in pts:
            self.circle(c, p[0], p[1], w / 2)

    def rrect(self, c, x, y, w, h, rad=0, width=0):
        k = self.k
        pygame.draw.rect(self.s, c, (int(x * k), int(y * k), int(w * k), int(h * k)),
                         int(width * k) if width else 0, border_radius=int(rad * k))

    def out(self):
        return pygame.transform.smoothscale(self.s, (self.w, self.h)) if self.k > 1 else self.s


def spr_diver(frame):                     # 0 idle, 1-4 swim, 5 rescue
    c = Canvas(150, 190)
    cx, cy = 75, 100
    sw = [0, 1, 0, -1][(frame - 1) % 4] if 1 <= frame <= 4 else 0
    for sx in (-1, 1):                    # fins + legs
        kick = sw * 9 * sx
        c.ellipse((30, 60, 90), cx + sx * 11, cy + 36 + kick * 0.4, 8, 24)
        c.rot_ellipse((40, 190, 200), cx + sx * 13, cy + 68 + kick, 11, 21, sx * 12)
    c.rrect((150, 165, 185), cx - 13, cy - 24, 26, 54, 9)           # tank
    c.rrect((215, 225, 240), cx - 13, cy - 24, 26, 54, 9, 2)
    c.ellipse((255, 135, 35), cx, cy - 2, 27, 40)                   # suit
    c.ellipse((255, 215, 60), cx, cy - 2, 7, 36)
    for sx in (-1, 1):                    # arms
        if frame == 5:
            c.rot_ellipse((255, 135, 35), cx + sx * 21, cy - 44, 8, 26, -sx * 10)
            c.circle((255, 214, 165), cx + sx * 25, cy - 70, 7)
        else:
            c.rot_ellipse((255, 135, 35), cx + sx * 31, cy - 12 - sx * sw * 8, 8, 23, sx * 22)
            c.circle((255, 214, 165), cx + sx * 36, cy + 8 - sx * sw * 8, 6)
    c.circle((255, 205, 40), cx, cy - 44, 18)                       # cap
    c.circle((200, 140, 20), cx, cy - 44, 18, 2)
    c.ellipse((150, 225, 255), cx, cy - 58, 13, 7)                  # mask
    c.ellipse((25, 60, 100), cx, cy - 58, 13, 7, 2)
    return c.out()


def spr_turtle(frame):
    c = Canvas(150, 150)
    cx, cy = 75, 78
    sw = math.sin(frame * math.pi / 2) * 12
    for sx in (-1, 1):
        c.rot_ellipse((90, 170, 100), cx + sx * 44, cy - 20, 11, 30, sx * (68 + sw))
        c.rot_ellipse((90, 170, 100), cx + sx * 30, cy + 38, 9, 18, sx * (28 - sw))
    c.poly((90, 170, 100), [(cx - 7, cy + 42), (cx + 7, cy + 42), (cx, cy + 62)])
    c.circle((110, 190, 115), cx, cy - 50, 14)
    c.circle(NAVY, cx - 6, cy - 54, 2.5)
    c.circle(NAVY, cx + 6, cy - 54, 2.5)
    c.ellipse((40, 120, 70), cx, cy, 40, 48)
    c.ellipse((70, 160, 90), cx, cy, 33, 41)
    c.rot_ellipse((30, 100, 60), cx, cy, 13, 15, 0)
    for a in range(0, 360, 60):
        x, y = cx + 15 * math.cos(math.radians(a)), cy + 17 * math.sin(math.radians(a))
        x2, y2 = cx + 33 * math.cos(math.radians(a)), cy + 40 * math.sin(math.radians(a))
        c.line((30, 100, 60), (x, y), (x2, y2), 2)
    c.ellipse((30, 100, 60), cx, cy, 40, 48, 3)
    return c.out()


def spr_dolphin(frame):
    c = Canvas(110, 190)
    cx = 55
    sway = math.sin(frame * math.pi / 2) * 10
    for sx in (-1, 1):
        c.rot_ellipse((90, 130, 175), cx + sx * 33, 82, 7, 22, sx * 52)
        c.rot_ellipse((90, 130, 175), cx + sx * 20 + sx * sway * 0.3, 176, 8, 17, sx * (60 + sway))
    c.ellipse((100, 140, 185), cx + sway * 0.25, 150, 12, 30)
    c.ellipse((100, 140, 185), cx, 95, 30, 72)
    c.ellipse((200, 225, 245), cx, 100, 17, 60)
    c.ellipse((100, 140, 185), cx, 32, 17, 24)
    c.ellipse((130, 170, 205), cx, 14, 8, 15)
    c.rot_ellipse((75, 112, 158), cx, 108, 5, 14, 0)
    c.circle(NAVY, cx - 11, 38, 2.5)
    c.circle(NAVY, cx + 11, 38, 2.5)
    return c.out()


FISH_COLORS = [((255, 150, 40), (255, 255, 255)), ((70, 170, 255), (255, 230, 80)),
               ((255, 90, 140), (255, 255, 255)), ((120, 220, 120), (40, 110, 70))]


def spr_fish(frame, cols):
    c = Canvas(80, 80)
    body, stripe = cols
    sw = math.sin(frame * math.pi / 2) * 8
    c.poly(body, [(40, 52), (40 + sw - 12, 76), (40 + sw + 12, 76)])
    for sx in (-1, 1):
        c.rot_ellipse(body, 40 + sx * 17, 34, 5, 11, sx * 40)
    c.ellipse(body, 40, 36, 15, 28)
    for y in (26, 38, 48):
        c.line(stripe, (28, y), (52, y), 3)
    c.circle(WHITE, 33, 18, 4)
    c.circle(WHITE, 47, 18, 4)
    c.circle(NAVY, 33, 18, 2)
    c.circle(NAVY, 47, 18, 2)
    return c.out()


def spr_seahorse(frame):
    c = Canvas(70, 100)
    sw = math.sin(frame * math.pi / 2) * 3
    pts = [(35 + math.sin(i * 0.8) * 7 + sw * i * 0.2, 24 + i * 7) for i in range(9)]
    for i, (x, y) in enumerate(pts):
        c.circle((255, 190, 40), x, y, max(4, 13 - i * 1.1))
    c.circle((255, 190, 40), pts[-1][0] + 5, pts[-1][1] + 3, 5, 3)
    c.circle((255, 190, 40), 35, 16, 11)
    c.ellipse((255, 190, 40), 25, 12, 11, 4)
    c.circle(NAVY, 36, 13, 2.5)
    for i in range(1, 6):
        c.poly((255, 130, 60), [(pts[i][0] + 9, pts[i][1] - 3), (pts[i][0] + 18, pts[i][1]), (pts[i][0] + 9, pts[i][1] + 4)])
    return c.out()


def spr_octopus(frame):
    c = Canvas(140, 140)
    cx = cy = 70
    for i in range(8):
        a = i * math.pi / 4 + math.pi / 8
        pts = []
        for j in range(7):
            d = 22 + j * 7
            wob = math.sin(j * 1.1 + frame * 1.6 + i) * 5
            pts.append((cx + math.cos(a) * d - math.sin(a) * wob, cy + math.sin(a) * d + math.cos(a) * wob))
        c.thick((190, 100, 215), pts, 9)
        c.circle((235, 170, 245), pts[-1][0], pts[-1][1], 3)
    c.circle((175, 85, 205), cx, cy, 30)
    c.circle((215, 130, 235), cx - 6, cy - 7, 12)
    c.circle(WHITE, cx - 10, cy - 14, 6)
    c.circle(WHITE, cx + 10, cy - 14, 6)
    c.circle(NAVY, cx - 10, cy - 15, 3)
    c.circle(NAVY, cx + 10, cy - 15, 3)
    return c.out()


def spr_crab(frame):
    c = Canvas(100, 80)
    sw = math.sin(frame * math.pi / 2) * 4
    red = (235, 70, 55)
    for sx in (-1, 1):
        for i in range(3):
            y = 36 + i * 8
            c.thick(red, [(50 + sx * 20, y), (50 + sx * 34, y + 2 + sw * sx * (1 if i % 2 else -1)), (50 + sx * 42, y + 10)], 4)
        c.thick(red, [(50 + sx * 20, 28), (50 + sx * 30, 16)], 5)
        c.circle(red, 50 + sx * 32, 12, 11)
        c.poly((255, 120, 100), [(50 + sx * 32, 10), (50 + sx * 38, -2 + 4), (50 + sx * 26, 2 + 4)])
        c.circle(WHITE, 50 + sx * 7, 22, 4)
        c.circle(NAVY, 50 + sx * 7, 22, 2)
    c.ellipse(red, 50, 40, 25, 18)
    c.ellipse((255, 130, 110), 50, 36, 15, 9)
    return c.out()


def spr_whale(frame):
    c = Canvas(160, 340)
    cx = 80
    sway = math.sin(frame * math.pi / 2) * 10
    for sx in (-1, 1):
        c.rot_ellipse((60, 90, 140), cx + sx * 50, 120, 12, 42, sx * 62)
        c.rot_ellipse((60, 90, 140), cx + sx * 26 + sx * sway * 0.4, 314, 11, 25, sx * (65 + sway))
    c.ellipse((70, 105, 155), cx + sway * 0.4, 270, 16, 50)
    c.ellipse((70, 105, 155), cx, 160, 48, 140)
    c.ellipse((200, 220, 240), cx, 175, 28, 118)
    for y in range(120, 260, 14):
        c.line((150, 175, 210), (cx - 22, y), (cx + 22, y), 2)
    c.circle(NAVY, cx - 30, 64, 3.5)
    c.circle(NAVY, cx + 30, 64, 3.5)
    c.circle((40, 70, 120), cx, 30, 4)
    return c.out()


def spr_stingray(frame):
    c = Canvas(190, 190)
    flap = math.sin(frame * math.pi / 2) * 14
    c.thick((90, 80, 120), [(95, 140), (95, 186)], 4)
    pts = [(95, 30), (140, 70 + flap * 0.4), (178, 104 + flap), (150, 130 + flap * 0.3), (95, 150),
           (40, 130 + flap * 0.3), (12, 104 + flap), (50, 70 + flap * 0.4)]
    c.poly((125, 115, 160), pts)
    c.ellipse((150, 140, 185), 95, 88, 34, 46)
    for x, y in ((80, 70), (110, 80), (92, 105), (70, 95), (115, 112)):
        c.circle((95, 85, 130), x, y, 4)
    c.circle(NAVY, 82, 50, 3.5)
    c.circle(NAVY, 108, 50, 3.5)
    return c.out()


def spr_wrapper():
    c = Canvas(70, 70)
    c.poly((255, 90, 80), [(14, 24), (28, 14), (42, 18), (56, 12), (60, 34), (54, 56), (36, 50), (20, 58)])
    c.poly((255, 225, 80), [(24, 26), (44, 24), (48, 40), (30, 44)])
    c.poly((255, 90, 80), [(2, 30), (14, 24), (14, 40)])
    c.poly((255, 90, 80), [(68, 30), (56, 24), (56, 42)])
    c.poly(NAVY, [(14, 24), (28, 14), (42, 18), (56, 12), (60, 34), (54, 56), (36, 50), (20, 58)], 2)
    return c.out()


def spr_bottle():
    c = Canvas(70, 70)
    c.rrect((150, 215, 245), 22, 10, 26, 50, 10)
    c.rrect((100, 170, 225), 22, 10, 26, 50, 10, 3)
    c.rrect((70, 170, 100), 28, 2, 14, 11, 3)
    c.rrect((255, 255, 255), 28, 28, 14, 18, 4)
    c.line((255, 255, 255), (26, 16), (26, 56), 3)
    return c.out()


def spr_bag():
    c = Canvas(70, 70)
    c.poly((235, 245, 255), ell_pts(35, 40, 24, 24, 0, 12))
    c.thick((200, 220, 240), [(22, 20), (24, 6), (30, 10)], 3)
    c.thick((200, 220, 240), [(48, 20), (46, 6), (40, 10)], 3)
    c.poly(NAVY, ell_pts(35, 40, 24, 24, 0, 12), 2)
    c.line((160, 190, 220), (24, 34), (46, 50), 2)
    c.line((160, 190, 220), (46, 32), (28, 54), 2)
    return c.out()


def spr_container():
    c = Canvas(80, 70)
    c.rrect((255, 205, 60), 12, 14, 56, 44, 7)
    c.rrect((235, 120, 40), 8, 10, 64, 14, 5)
    c.rrect(NAVY, 12, 14, 56, 44, 7, 2)
    c.line((255, 255, 255), (22, 36), (58, 36), 3)
    return c.out()


def spr_fishline():
    c = Canvas(100, 100)
    rnd = random.Random(5)
    for i in range(9):
        pts = [(50 + rnd.uniform(-38, 38), 50 + rnd.uniform(-38, 38)) for _ in range(5)]
        c.thick((200, 235, 215), pts, 2)
    c.circle((255, 120, 60), 28, 70, 8)
    c.circle(WHITE, 28, 70, 8, 2)
    c.circle(RED, 74, 30, 6)
    return c.out()


def spr_coral(R, healthy, variant):
    size = int(R * 2 + 12)
    c = Canvas(size, size)
    cx = cy = size / 2
    rnd = random.Random(variant * 31 + R)
    pal = [(255, 105, 140), (255, 150, 60), (190, 100, 230), (60, 200, 170)][variant % 4]
    col = pal if healthy else (150, 135, 125)
    tipc = tuple(min(255, v + 70) for v in pal) if healthy else (225, 220, 210)
    n = 7 + variant
    for i in range(n):
        ang = i * 2 * math.pi / n + rnd.uniform(-0.2, 0.2)
        ln = R * rnd.uniform(0.62, 1.0) * (1 if healthy else rnd.choice((1, 1, 0.65)))
        pts = [(cx + math.cos(ang + 0.15 * math.sin(j)) * ln * j / 4, cy + math.sin(ang + 0.15 * math.sin(j)) * ln * j / 4) for j in range(5)]
        c.thick(col, pts, R * 0.17)
        for s2 in (-0.7, 0.7):
            px, py = pts[3]
            c.thick(col, [(px, py), (px + math.cos(ang + s2) * ln * 0.3, py + math.sin(ang + s2) * ln * 0.3)], R * 0.11)
        c.circle(tipc, pts[-1][0], pts[-1][1], R * 0.1)
        if healthy:
            for j in (2, 3):
                c.circle(tipc, pts[j][0] + rnd.uniform(-3, 3), pts[j][1] + rnd.uniform(-3, 3), 2)
        else:
            c.circle((90, 80, 75), pts[2][0], pts[2][1], 3)
    c.circle(tuple(int(v * 0.8) for v in col), cx, cy, R * 0.28)
    return c.out()


def spr_net():
    c = Canvas(240, 180)
    cols, rows = 8, 6
    pts = {}
    rnd = random.Random(2)
    for i in range(cols):
        for j in range(rows):
            x, y = 20 + i * 200 / (cols - 1), 14 + j * 150 / (rows - 1)
            if ((x - 120) / 108) ** 2 + ((y - 90) / 80) ** 2 <= 1.0:
                pts[(i, j)] = (x + rnd.uniform(-4, 4), y + rnd.uniform(-4, 4))
    for (i, j), p in pts.items():
        for d in ((1, 0), (0, 1), (1, 1)):
            q = pts.get((i + d[0], j + d[1]))
            if q:
                c.line((150, 125, 80), p, q, 3)
        c.circle((190, 160, 100), p[0], p[1], 3)
    for k, (key, p) in enumerate(pts.items()):
        if k % 5 == 0:
            c.circle((255, 120, 40), p[0], p[1], 8)
            c.circle(WHITE, p[0], p[1], 8, 2)
    return c.out()


def spr_oil():
    c = Canvas(260, 200)
    rnd = random.Random(9)
    pts = []
    for i in range(22):
        a = i * 2 * math.pi / 22
        r = rnd.uniform(0.8, 1.0)
        pts.append((130 + math.cos(a) * 120 * r, 100 + math.sin(a) * 88 * r))
    c.poly((18, 18, 30), pts)
    for col, off, sc in (((90, 60, 150), (-20, -14), 0.5), ((40, 130, 160), (22, 12), 0.38), ((150, 70, 120), (4, 26), 0.28)):
        c.poly(col, [(130 + off[0] + (x - 130) * sc, 100 + off[1] + (y - 100) * sc) for x, y in pts])
    s = c.out()
    s.set_alpha(225)
    return s


def spr_debris():
    c = Canvas(120, 100)
    c.poly((125, 125, 140), [(10, 70), (40, 20), (62, 54), (30, 86)])
    c.poly((150, 85, 55), [(58, 30), (100, 18), (108, 60), (74, 72)])
    c.poly((90, 150, 170), [(70, 76), (92, 66), (110, 90), (84, 94)])
    c.circle((170, 170, 180), 44, 62, 16)
    c.circle(NAVY, 44, 62, 16, 3)
    c.circle((70, 70, 80), 44, 62, 8)
    c.poly(NAVY, [(10, 70), (40, 20), (62, 54), (30, 86)], 2)
    return c.out()


def spr_toxic():
    c = Canvas(260, 260, 1)
    for r in range(130, 0, -6):
        t = r / 130
        c.circle((120, 220, 60, int(30 + (1 - t) * 70)), 130, 130, r)
    c.circle((200, 255, 90, 160), 130, 130, 128, 4)
    return c.out()


def spr_ring():
    c = Canvas(200, 200)
    for i, (x, y) in enumerate(((60, 70), (100, 60), (140, 70), (60, 130), (100, 140), (140, 130))):
        c.circle((235, 245, 255, 235), x, y, 24, 6)
        c.circle((120, 150, 190), x, y, 24, 2)
    return c.out()


def spr_trapnet():
    c = Canvas(200, 200)
    for i in range(0, 200, 28):
        c.line((150, 125, 80), (i, 0), (i, 200), 3)
        c.line((150, 125, 80), (0, i), (200, i), 3)
    for i in range(-200, 200, 40):
        c.line((190, 160, 100), (i, 0), (i + 200, 200), 2)
    s = c.out()
    s.set_alpha(215)
    return s


def spr_star(R=40, col=(255, 210, 60)):
    c = Canvas(R * 2 + 6, R * 2 + 6)
    c.poly(col, star_pts(R + 3, R + 3, R, R * 0.45))
    c.poly((255, 160, 20), star_pts(R + 3, R + 3, R, R * 0.45), 3)
    return c.out()


def star_pts(cx, cy, R, r, n=5):
    out = []
    for i in range(n * 2):
        a = -math.pi / 2 + i * math.pi / n
        d = R if i % 2 == 0 else r
        out.append((cx + math.cos(a) * d, cy + math.sin(a) * d))
    return out


def find_png(name):
    root = os.path.join(ASSETS, "images")
    if os.path.isdir(root):
        for dp, _, files in os.walk(root):
            if name + ".png" in files:
                return os.path.join(dp, name + ".png")
    return None


class Bank:
    """Sprite cache: base frames, scaled copies, rotated copies (10 degree bins)."""

    def __init__(self):
        self.base, self.scaled, self.rotc, self.shadows = {}, {}, {}, {}
        self.build()

    def _add(self, name, frames):
        png = find_png(name)
        if png:
            try:
                img = pygame.image.load(png).convert_alpha()
                frames = [img] * len(frames)
            except pygame.error:
                pass
        self.base[name] = frames

    def build(self):
        self._add("diver", [spr_diver(i) for i in range(6)])
        for k, f in (("turtle", spr_turtle), ("dolphin", spr_dolphin), ("seahorse", spr_seahorse),
                     ("octopus", spr_octopus), ("crab", spr_crab), ("whale", spr_whale), ("stingray", spr_stingray)):
            self._add(k, [f(i) for i in range(4)])
        for i, col in enumerate(FISH_COLORS):
            self._add(f"fish{i}", [spr_fish(j, col) for j in range(4)])
        for k, f in (("wrapper", spr_wrapper), ("bottle", spr_bottle), ("bag", spr_bag),
                     ("container", spr_container), ("fishline", spr_fishline), ("net", spr_net), ("oil", spr_oil),
                     ("debris", spr_debris), ("toxic", spr_toxic), ("trap_ring", spr_ring), ("trap_net", spr_trapnet),
                     ("star", spr_star)):
            self._add(k, [f()])
        for size, R in CORAL_R.items():
            for v in range(3):
                self._add(f"coral_{size}_d{v}", [spr_coral(R, False, v)])
                self._add(f"coral_{size}_h{v}", [spr_coral(R, True, v)])

    def get(self, name, frame=0, scale=1.0):
        fr = self.base[name]
        img = fr[frame % len(fr)]
        if abs(scale - 1) < 0.02:
            return img
        key = (id(img), round(scale, 2))
        r = self.scaled.get(key)
        if r is None:
            w, h = img.get_size()
            r = pygame.transform.smoothscale(img, (max(1, int(w * scale)), max(1, int(h * scale))))
            self.scaled[key] = r
        return r

    def fit(self, name, frame, box):
        w, h = self.base[name][0].get_size()
        return self.get(name, frame, box / max(w, h))

    def rot(self, img, deg):
        b = int(round(deg / 10.0)) % 36
        if b == 0:
            return img
        key = (id(img), b)
        r = self.rotc.get(key)
        if r is None:
            r = pygame.transform.rotate(img, b * 10)
            self.rotc[key] = r
        return r

    def shadow(self, r):
        r = int(r // 6 * 6) + 6
        s = self.shadows.get(r)
        if s is None:
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (0, 20, 50, 70), (0, r // 3, r * 2, int(r * 1.4)))
            self.shadows[r] = s
        return s

    def blit_c(self, surf, img, pos, deg=0.0):
        if deg:
            img = self.rot(img, deg)
        surf.blit(img, (int(pos[0] - img.get_width() / 2), int(pos[1] - img.get_height() / 2)))


CORAL_R = {"small": 52, "medium": 72, "large": 96}


def heading_deg(d):
    return math.degrees(math.atan2(-d.x, -d.y)) if d.length_squared() > 1e-6 else 0.0


def draw_ring(surf, center, r, frac, color=YELLOW, width=8, back=True):
    cx, cy = int(center[0]), int(center[1])
    if back:
        pygame.draw.circle(surf, (255, 255, 255), (cx, cy), int(r), 2)
    if frac <= 0:
        return
    n = max(3, int(56 * min(1, frac)))
    pts = [(cx + r * math.cos(-math.pi / 2 + 2 * math.pi * min(1, frac) * i / n),
            cy + r * math.sin(-math.pi / 2 + 2 * math.pi * min(1, frac) * i / n)) for i in range(n + 1)]
    pygame.draw.lines(surf, color, False, pts, width)


_pill_cache = {}


def pill(surf, rect, color=(6, 30, 66, 175), radius=24, border=(255, 255, 255, 90)):
    rect = pygame.Rect(rect)
    key = (rect.w, rect.h, color, radius)
    s = _pill_cache.get(key)
    if s is None:
        s = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(s, color, s.get_rect(), border_radius=radius)
        pygame.draw.rect(s, border, s.get_rect(), 2, border_radius=radius)
        _pill_cache[key] = s
    surf.blit(s, rect.topleft)


# =====================================================================================
# BACKGROUND + EFFECTS  (layered 2D art, bubbles, schools, plants, particles, floating text)
# =====================================================================================
class Background:
    def __init__(self, bank):
        self.bank, self.t = bank, 0.0
        rnd = random.Random(7)
        b = self.base = pygame.Surface((W, H)).convert()
        for y in range(0, H, 4):
            t = y / H
            pygame.draw.rect(b, (int(lerp(16, 6, t)), int(lerp(125, 52, t)), int(lerp(190, 112, t))), (0, y, W, 4))
        for i in range(16):                                     # rocks near edges
            side = rnd.choice("LRTB")
            x = rnd.randint(0, 150) if side == "L" else W - rnd.randint(0, 150) if side == "R" else rnd.randint(0, W)
            y = rnd.randint(0, H) if side in "LR" else (rnd.randint(0, 70) if side == "T" else H - rnd.randint(0, 70))
            r = rnd.randint(34, 100)
            pygame.draw.ellipse(b, (38, 62, 88), (x - r, y - int(r * .7), 2 * r, int(1.4 * r)))
            pygame.draw.ellipse(b, (66, 98, 128), (x - int(r * .8), y - int(r * .6), int(1.3 * r), int(r * .8)))
        for cx, cy, rx, ry in ((90, 640, 120, 85), (W - 100, 300, 120, 90), (880, H + 5, 170, 75)):   # caves
            pygame.draw.ellipse(b, (50, 88, 114), (cx - rx - 16, cy - ry - 14, 2 * rx + 32, 2 * ry + 28))
            pygame.draw.ellipse(b, (7, 22, 44), (cx - rx, cy - ry, 2 * rx, 2 * ry))
            pygame.draw.ellipse(b, (2, 10, 26), (cx - rx + 22, cy - ry + 18, 2 * rx - 44, 2 * ry - 30))
        self.dull = pygame.Surface((W, H), pygame.SRCALPHA)
        self.vivid = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(18):
            side = rnd.choice("LRTB")
            x = rnd.randint(20, 210) if side == "L" else W - rnd.randint(20, 210) if side == "R" else rnd.randint(150, W - 150)
            y = rnd.randint(130, H - 80) if side in "LR" else (rnd.randint(20, 80) if side == "T" else H - rnd.randint(20, 70))
            v, sz = rnd.randrange(3), rnd.choice(("small", "small", "medium"))
            for layer, tag in ((self.dull, "d"), (self.vivid, "h")):
                img = bank.get(f"coral_{sz}_{tag}{v}", 0, 0.8)
                layer.blit(img, (x - img.get_width() // 2, y - img.get_height() // 2))
        self.rays = pygame.Surface((W + 600, H), pygame.SRCALPHA)
        for i in range(0, W + 600, 200):
            wd = 60 if (i // 200) % 2 else 120
            pygame.draw.polygon(self.rays, (255, 255, 255, 34), [(i, 0), (i + wd, 0), (i + wd - 250, H), (i - 250, H)])
        self.caus = pygame.Surface((W + 400, H + 400), pygame.SRCALPHA)
        for i in range(260):
            x, y, rx, ry = rnd.randint(0, W + 400), rnd.randint(0, H + 400), rnd.randint(16, 60), rnd.randint(8, 28)
            pygame.draw.ellipse(self.caus, (255, 255, 255, 34), (x, y, rx * 2, ry * 2), 2)
        self.murk = pygame.Surface((W, H))
        self.murk.fill((70, 88, 48))
        self.plants = [(rnd.choice((rnd.randint(10, 230), W - rnd.randint(10, 230))), rnd.randint(150, H - 40),
                        rnd.randint(50, 100), rnd.choice(((40, 170, 100), (70, 190, 90), (30, 140, 120))),
                        rnd.random() * 6) for _ in range(22)]
        self.bubbles = [[rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice((3, 4, 5, 7, 9)), rnd.uniform(30, 90), rnd.random() * 6]
                        for _ in range(42)]
        self.bub_img = {}
        for r in (3, 4, 5, 7, 9):
            s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(s, (220, 245, 255, 150), (r + 2, r + 2), r, 2)
            pygame.draw.circle(s, (255, 255, 255, 200), (r + 2 - r // 3, r + 2 - r // 3), max(1, r // 4))
            self.bub_img[r] = s
        self.schools = [{"x": rnd.uniform(0, W), "y": rnd.uniform(160, H - 160), "d": rnd.choice((-1, 1)),
                         "sp": rnd.uniform(40, 80), "c": i % 4, "m": [(rnd.uniform(-60, 60), rnd.uniform(-40, 40)) for _ in range(7)],
                         "ph": rnd.random() * 6} for i in range(4)]
        self.dirt = [[rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(8, 25), rnd.uniform(-10, 10)] for _ in range(40)]
        self.shown_health = 0.5

    def update(self, dt, health01=0.5):
        self.t += dt
        self.shown_health += (health01 - self.shown_health) * min(1, dt * 2.0)
        for b in self.bubbles:
            b[1] -= b[3] * dt
            b[0] += math.sin(self.t * 1.5 + b[4]) * 12 * dt
            if b[1] < -20:
                b[0], b[1] = random.uniform(0, W), H + 20
        for s in self.schools:
            s["x"] += s["d"] * s["sp"] * dt
            if s["x"] > W + 200 or s["x"] < -200:
                s["x"] = -150 if s["d"] > 0 else W + 150
                s["y"] = random.uniform(160, H - 160)
        for d in self.dirt:
            d[0] += d[3] * dt
            d[1] += 6 * dt
            if d[1] > H + 20 or d[0] < -20 or d[0] > W + 20:
                d[0], d[1] = random.uniform(0, W), -10

    def draw(self, surf):
        t, h = self.t, clamp(self.shown_health, 0, 1)
        surf.blit(self.base, (0, 0))
        self.dull.set_alpha(255)
        surf.blit(self.dull, (0, 0))
        self.vivid.set_alpha(int(255 * h))
        surf.blit(self.vivid, (0, 0))
        self.caus.set_alpha(int(30 + 40 * h))
        surf.blit(self.caus, (-int(200 + 150 * math.sin(t * 0.3)), -int(200 + 120 * math.cos(t * 0.23))))
        for x, y, ln, col, ph in self.plants:
            for k in range(4):
                pts_l, pts_r = [], []
                for i in range(7):
                    u = i / 6
                    off = math.sin(t * 1.3 + ph + k * 0.7 + u * 2.2) * 14 * u + (k - 1.5) * 9
                    px, py = x + off, y - ln * u * (0.85 + k * 0.06)
                    wd = 7 * (1 - u) + 1
                    pts_l.append((px - wd, py))
                    pts_r.append((px + wd, py))
                pygame.draw.polygon(surf, col, pts_l + pts_r[::-1])
        for s in self.schools:
            for i, (dx, dy) in enumerate(s["m"]):
                img = self.bank.get(f"fish{s['c']}", int(t * 8 + i) % 4, 0.5)
                img = self.bank.rot(img, -90 if s["d"] > 0 else 90)
                x = s["x"] + dx - s["d"] * abs(dx) * 0.4
                y = s["y"] + dy + math.sin(t * 2 + s["ph"] + i) * 10
                surf.blit(img, (int(x - img.get_width() / 2), int(y - img.get_height() / 2)))
        self.rays.set_alpha(int(110 + 90 * h + 25 * math.sin(t * 0.7)))
        surf.blit(self.rays, (-int(100 + 100 * math.sin(t * 0.15)), 0))
        for x, y, r, sp, ph in self.bubbles:
            img = self.bub_img[r]
            surf.blit(img, (int(x), int(y)))
        a = int(160 * (1 - h) ** 1.5)
        if a > 2:
            self.murk.set_alpha(a)
            surf.blit(self.murk, (0, 0))
            for d in self.dirt[:int((1 - h) * 40)]:
                pygame.draw.circle(surf, (96, 80, 50), (int(d[0]), int(d[1])), int(d[2] * 0.35))


class Particles:
    """Pooled 2D particles: bubble, spark (4-point star), conf (confetti rect), dot."""

    def __init__(self, bg, n=520):
        self.pool = [dict(on=False) for _ in range(n)]
        self.cur = 0
        self.bg = bg

    def emit(self, x, y, n, kind="spark", color=WHITE, speed=140, life=0.8, size=6, gravity=0.0, up=False):
        for _ in range(n):
            for _try in range(len(self.pool)):
                p = self.pool[self.cur]
                self.cur = (self.cur + 1) % len(self.pool)
                if not p["on"]:
                    break
            a = random.uniform(0, 2 * math.pi) if not up else random.uniform(-2.4, -0.7)
            sp = random.uniform(0.3, 1.0) * speed
            p.update(on=True, kind=kind, x=x, y=y, vx=math.cos(a) * sp, vy=math.sin(a) * sp, life=life * random.uniform(.7, 1.1),
                     max=life, size=size * random.uniform(.6, 1.3), color=color, g=gravity, rot=random.uniform(0, 6))

    def update(self, dt):
        for p in self.pool:
            if p["on"]:
                p["life"] -= dt
                if p["life"] <= 0:
                    p["on"] = False
                    continue
                p["x"] += p["vx"] * dt
                p["y"] += p["vy"] * dt
                p["vy"] += p["g"] * dt
                p["vx"] *= (1 - 0.8 * dt)
                p["rot"] += dt * 5

    def draw(self, surf):
        for p in self.pool:
            if not p["on"]:
                continue
            f = clamp(p["life"] / p["max"], 0, 1)
            x, y, s, col = p["x"], p["y"], p["size"] * (0.4 + 0.6 * f), p["color"]
            if p["kind"] == "bubble":
                pygame.draw.circle(surf, (225, 248, 255), (int(x), int(y)), max(2, int(s)), 2)
            elif p["kind"] == "spark":
                pygame.draw.polygon(surf, col, [(x, y - s * 1.6), (x + s * .4, y - s * .4), (x + s * 1.6, y), (x + s * .4, y + s * .4),
                                                (x, y + s * 1.6), (x - s * .4, y + s * .4), (x - s * 1.6, y), (x - s * .4, y - s * .4)])
            elif p["kind"] == "conf":
                c, sn = math.cos(p["rot"]) * s, math.sin(p["rot"]) * s
                pygame.draw.polygon(surf, col, [(x - c, y - sn * .5), (x + sn, y - c * .5), (x + c, y + sn * .5), (x - sn, y + c * .5)])
            else:
                pygame.draw.circle(surf, col, (int(x), int(y)), max(1, int(s)))


class FloatTexts:
    def __init__(self):
        self.items = []

    def add(self, text, x, y, color=YELLOW, size=44, life=1.3):
        font = get_font("score", size)
        s, pad = render_text(font, text, color, 3, 0)
        self.items.append([s, x, y, life, life])

    def update(self, dt):
        for it in self.items:
            it[3] -= dt
            it[2] -= 55 * dt
        self.items = [i for i in self.items if i[3] > 0]

    def draw(self, surf):
        for s, x, y, life, mx in self.items:
            sw, sh = s.get_size()
            xx = clamp(x - sw / 2, SAFE_MX, W - SAFE_MX - sw)
            yy = clamp(y - sh / 2, HUD_TOP, H - SAFE_MY - sh)
            s.set_alpha(int(255 * clamp(life / (mx * 0.5), 0, 1)))
            surf.blit(s, (int(xx), int(yy)))


# =====================================================================================
# AUDIO  (synthesised fallback sounds; optional files override; never required)
# =====================================================================================
class Audio:
    def __init__(self, cfg, enabled=True):
        self.cfg, self.ok, self.sounds, self.amb = cfg, False, {}, None
        self.music, self.duck_until = None, 0.0
        if not enabled:
            return
        try:
            pygame.mixer.init(22050, -16, 1, 512)
            self.rate, _, self.ch = pygame.mixer.get_init()
            self.ok = True
            self._build()
        except Exception:
            self.ok = False

    def _tone(self, notes, vol=0.4):
        data = array.array("h")
        ph = 0.0
        for f0, f1, dur in notes:
            n = int(dur * self.rate)
            for i in range(n):
                u = i / max(1, n)
                f = f0 + (f1 - f0) * u
                ph += 2 * math.pi * f / self.rate
                env = min(1, i / (0.006 * self.rate)) * math.exp(-2.2 * u)
                v = int(32767 * vol * env * (math.sin(ph) + 0.25 * math.sin(2 * ph)) / 1.25)
                data.extend([v] * self.ch)
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _theme(self):
        """Original looping tune: bright, bouncy 8 bars in C major (marimba, bass, bells, shaker)."""
        beat = 60.0 / 108
        n = int(32 * beat * self.rate)
        mix = [0.0] * n

        def note(at, midi, dur, vol, decay, harm):
            step = 2 * math.pi * 440.0 * 2 ** ((midi - 69) / 12) / self.rate
            start, length = int(at * beat * self.rate), int(dur * self.rate)
            attack = 0.008 * self.rate
            for i in range(length):
                u = i / length
                env = min(1.0, i / attack) * math.exp(-decay * u) * (1 - u)
                v = math.sin(step * i) + harm * math.sin(2 * step * i)
                mix[(start + i) % n] += vol * env * v          # tails wrap round: seamless loop

        chords = ((48, 60, 64, 67), (45, 57, 60, 64), (41, 57, 60, 65), (43, 55, 59, 62),
                  (48, 60, 64, 67), (45, 57, 60, 64), (38, 57, 62, 65), (43, 59, 62, 67))
        tune = (((0, 76), (1, 79), (2.5, 81), (3, 79)), ((0, 76), (1.5, 72), (2, 74), (3, 76)),
                ((0, 77), (1, 81), (2.5, 84), (3, 81)), ((0, 79), (1.5, 74), (2, 79), (3, 83)),
                ((0, 84), (1, 79), (2.5, 76), (3, 79)), ((0, 81), (1.5, 76), (2, 72), (3, 76)),
                ((0, 77), (1, 74), (2, 77), (3, 81)), ((0, 79), (1, 83), (2, 86), (3, 79)))
        rnd = random.Random(4)
        for bar, (chord, melody) in enumerate(zip(chords, tune)):
            b0 = bar * 4
            for k, idx in enumerate((1, 2, 3, 2, 1, 2, 3, 2)):
                note(b0 + k * 0.5, chord[idx], 0.30, 0.16, 4.0, 0.3)
            for off, up in ((0, 0), (1.5, 0), (2, 7), (3, 0)):
                note(b0 + off, chord[0] + up, 0.45, 0.30, 2.5, 0.15)
            for off, midi in melody:
                note(b0 + off, midi, 0.70, 0.17, 3.5, 0.2)
            for k in range(8):                                 # shaker on the off-beats
                start = int((b0 + k * 0.5) * beat * self.rate)
                length, amp = int(0.05 * self.rate), 0.07 if k % 2 else 0.03
                for i in range(length):
                    mix[(start + i) % n] += amp * (1 - i / length) ** 2 * rnd.uniform(-1, 1)
        gain = 0.7 * 32767 / max(abs(v) for v in mix)
        data = array.array("h")
        for v in mix:
            data.extend([int(v * gain)] * self.ch)
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _build(self):
        recipes = {
            "bubble": ([(500, 900, 0.08)], .3), "select": ([(600, 800, 0.07)], .3),
            "turtle": ([(392, 392, .12), (523, 523, .22)], .4), "dolphin": ([(1200, 2400, .1), (2400, 1500, .1), (1500, 2600, .14)], .3),
            "rescue": ([(440, 660, .15), (660, 880, .22)], .4), "collect": ([(700, 1400, .1)], .35),
            "coral": ([(523, 523, .08), (659, 659, .08), (784, 784, .08), (1047, 1047, .26)], .35),
            "correct": ([(523, 523, .1), (659, 659, .1), (784, 784, .1), (1047, 1047, .3)], .4),
            "wrong": ([(330, 262, .35)], .25), "warning": ([(330, 330, .15), (262, 262, .28)], .22),
            "mission": ([(523, 523, .12), (659, 659, .12), (784, 784, .12), (659, 659, .1), (784, 784, .1), (1047, 1047, .4)], .4),
            "victory": ([(n, n, .22) for n in (523, 659, 784, 1047, 784, 1047, 1319, 1047, 1319, 1568)] + [(1568, 1568, .9)], .4)}
        for name, (notes, vol) in recipes.items():
            self.sounds[name] = self._tone(notes, vol)
        n, lp, data = int(4 * self.rate), 0.0, array.array("h")
        for i in range(n):
            lp += (random.uniform(-1, 1) - lp) * 0.02
            v = int(32767 * 0.5 * lp * (0.7 + 0.3 * math.sin(2 * math.pi * i / n)))
            data.extend([v] * self.ch)
        self.sounds["ambience"] = pygame.mixer.Sound(buffer=data.tobytes())
        self.sounds["theme"] = self._theme()
        for sub, names in (("effects", list(recipes)), ("music", ["victory", "ambience", "theme"])):
            for nm in names:
                for ext in ("wav", "ogg", "mp3"):
                    p = os.path.join(ASSETS, "sounds", sub, f"{nm}.{ext}")
                    if os.path.exists(p):
                        try:
                            self.sounds[nm] = pygame.mixer.Sound(p)
                        except pygame.error:
                            pass

    def vol(self, kind):
        return 0.0 if self.cfg["mute"] else self.cfg["master_volume"] * self.cfg[f"{kind}_volume"]

    def play(self, name):
        s = self.sounds.get(name) if self.ok else None
        if s:
            s.set_volume(self.vol("music" if name == "victory" else "effects"))
            s.play()
            if name == "victory":                            # let the fanfare be heard over the music
                self.duck_until = time.time() + s.get_length()
                self.refresh()

    def start_ambience(self):
        if self.ok and self.amb is None and "ambience" in self.sounds:
            pygame.mixer.set_reserved(1)                     # channel 0 is kept for the music
            self.music = pygame.mixer.Channel(0)
            self.music.play(self.sounds["theme"], loops=-1)
            self.amb = self.sounds["ambience"].play(-1)
        self.refresh()

    def refresh(self):
        if self.ok and self.amb is not None:
            self.sounds["ambience"].set_volume(self.vol("music") * 0.6)
        if self.ok and self.music is not None:
            duck = 0.2 if time.time() < self.duck_until else 1.0
            self.music.set_volume(self.vol("music") * 0.55 * duck)


# =====================================================================================
# INPUT  (lidar_adapter, keyboard/mouse simulators, player_tracker)
# =====================================================================================
class LidarAdapter:
    """Standard frame: {"player_id":1,"x":0..1,"y":0..1,"detected":bool,"timestamp":float}.
    A hardware driver calls push_frame() or registers a polling callable via connect()."""

    def __init__(self):
        self.connected, self._q, self._source, self.last_ts = False, [], None, 0.0

    def connect(self, source=None):
        self._source = source
        self.connected = source is not None

    def disconnect(self):
        self._source, self.connected, self._q = None, False, []

    def push_frame(self, f):
        try:
            if int(f.get("player_id", 1)) != 1:
                return                                       # solo mode: one player only
            self._q.append({"player_id": 1, "x": clamp(float(f["x"]), 0, 1), "y": clamp(float(f["y"]), 0, 1),
                            "detected": bool(f.get("detected", True)), "timestamp": float(f.get("timestamp", time.time()))})
            self.connected, self.last_ts = True, time.time()
        except (KeyError, TypeError, ValueError):
            pass

    def poll(self):
        if self._source:
            try:
                data = self._source()
                for f in ([data] if isinstance(data, dict) else (data or [])):
                    self.push_frame(f)
            except Exception:
                self.connected = False                       # safe on disconnection
        out, self._q = self._q, []
        if self.connected and not self._source and time.time() - self.last_ts > 2.0:
            self.connected = False
        return out


class PlayerTracker:
    """Calibration mapping, sensitivity (debounce / deadzone / smoothing / tolerance), tracking loss."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.raw = (0.5, 0.5)
        self.x = self.y = 0.5
        self.detected, self.seen, self.lost = False, 0.0, 0.0
        self.hist = deque(maxlen=24)

    def params(self):
        s = clamp(self.cfg["sensitivity"] / 100.0, 0, 1)
        return {"debounce": lerp(0.25, 0.02, s), "deadzone": lerp(0.012, 0.002, s), "k": lerp(8, 30, s),
                "grace": lerp(0.25, 0.9, s), "tol": lerp(0.85, 1.3, s)}

    def update(self, frame, dt, use_cal):
        p = self.params()
        if frame and frame["detected"]:
            self.seen += dt
            self.lost = 0.0
            rx, ry = frame["x"], frame["y"]
            self.raw = (rx, ry)
            if use_cal and self.cfg["calibration"].get("valid"):
                c = self.cfg["calibration"]
                rx = clamp((rx - c["x_min"]) / max(0.05, c["x_max"] - c["x_min"]), 0, 1)
                ry = clamp((ry - c["y_min"]) / max(0.05, c["y_max"] - c["y_min"]), 0, 1)
            if self.seen >= p["debounce"]:
                if not self.detected:
                    self.x, self.y = rx, ry
                elif math.hypot(rx - self.x, ry - self.y) >= p["deadzone"]:
                    a = 1 - math.exp(-dt * p["k"])
                    self.x += (rx - self.x) * a
                    self.y += (ry - self.y) * a
                self.detected = True
            self.hist.append((frame["x"], frame["y"]))
        else:
            self.seen = 0.0
            self.lost += dt
            if self.lost > p["grace"]:
                self.detected = False
        return p["tol"]

    def stability(self):
        h = list(self.hist)
        if len(h) < 8:
            return 0.0
        step = sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(h, h[1:])) / (len(h) - 1)
        return clamp(1 - step / 0.01, 0, 1)


class Pointer:
    def __init__(self):
        self.x = self.y = 0.0
        self.detected, self.interact, self.click = True, False, False
        self.source, self.stability, self.tol = "mouse", 0.0, 1.0

    @property
    def pos(self):
        return V2(self.x, self.y)


class InputHub:
    def __init__(self, app):
        self.app, self.cfg = app, app.cfg
        self.lidar = LidarAdapter()
        self.tracker = PlayerTracker(self.cfg)
        self.ptr = Pointer()
        self.kx = self.ky = 0.5
        self.mx, self.my = 0.5, 0.5
        self.mouse_down = False
        self.pending_click = False
        self.last_kb = self.last_mouse = 0.0
        self.override = None                       # (x_px, y_px, interact) used by the self-test bot

    def on_event(self, e):
        if e.type == pygame.MOUSEMOTION:
            self.mx, self.my = self.app.to_norm(e.pos)
            self.last_mouse = time.time()
        elif e.type == pygame.MOUSEBUTTONDOWN:
            self.mx, self.my = self.app.to_norm(e.pos)
            self.mouse_down, self.pending_click = True, True
            self.last_mouse = time.time()
        elif e.type == pygame.MOUSEBUTTONUP:
            self.mouse_down = False
        elif e.type == pygame.KEYDOWN and e.key in (pygame.K_SPACE, pygame.K_RETURN):
            self.pending_click = True

    def update(self, dt):
        keys = pygame.key.get_pressed()
        dx = (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT])
        dy = (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP])
        if dx or dy:
            n = math.hypot(dx, dy)
            self.kx = clamp(self.kx + dx / n * 0.5 * dt, 0, 1)
            self.ky = clamp(self.ky + dy / n * 0.5 * dt, 0, 1)
            self.last_kb = time.time()
        frames = self.lidar.poll()
        frame, use_cal, source = None, False, "mouse"
        if frames:
            frame, use_cal, source = frames[-1], True, "lidar"
        elif self.lidar.connected:
            frame, use_cal, source = {"detected": False, "x": 0, "y": 0}, True, "lidar"
        else:
            kb = self.last_kb > self.last_mouse
            source = "keyboard" if kb else "mouse"
            x, y = (self.kx, self.ky) if kb else (self.mx, self.my)
            frame = {"player_id": 1, "x": x, "y": y, "detected": True, "timestamp": time.time()}
        if self.override:
            ox, oy, oi = self.override
            frame = {"player_id": 1, "x": ox / W, "y": oy / H, "detected": True, "timestamp": 0}
            source = "mouse"
        tol = self.tracker.update(frame, dt, use_cal)
        p = self.ptr
        p.x, p.y = self.tracker.x * W, self.tracker.y * H
        p.detected, p.source, p.tol = self.tracker.detected, source, tol
        p.stability = self.tracker.stability()
        if source == "lidar":
            p.interact = p.detected
        else:
            p.interact = bool(keys[pygame.K_SPACE] or self.mouse_down or self.cfg["sim_auto_interact"])
        if self.override:
            p.interact = self.override[2]
        p.click, self.pending_click = self.pending_click and source != "lidar", False
        if source == "keyboard" or self.override is None and source == "mouse":
            self.kx, self.ky = (self.kx, self.ky)
        return p


# =====================================================================================
# GAMEPLAY ENTITIES
# =====================================================================================
ANIMALS = {"fish": (36, 70), "seahorse": (40, 35), "turtle": (62, 45), "octopus": (62, 40), "dolphin": (80, 110),
           "whale": (120, 50), "stingray": (85, 60), "crab": (38, 40)}
ANIMAL_NAMES = {"fish": "FISH", "seahorse": "SEAHORSE", "turtle": "TURTLE", "octopus": "OCTOPUS",
                "dolphin": "DOLPHIN", "whale": "WHALE", "stingray": "STINGRAY"}
PLAY_RECT = pygame.Rect(SAFE_MX + 40, HUD_TOP + 30, W - 2 * SAFE_MX - 80, H - HUD_TOP - SAFE_MY - 130)


class Diver:
    def __init__(self, bank):
        self.bank, self.pos, self.heading = bank, V2(W / 2, H / 2), 0.0
        self.t, self.state, self.speed, self.flash = 0.0, "idle", 0.0, 0.0
        self.reach = 66.0

    def update(self, dt, target, detected, rescuing, tol):
        self.t += dt
        self.reach = 66.0 * tol
        self.flash = max(0, self.flash - dt)
        delta = V2(target) - self.pos
        d = delta.length()
        if detected and d > 0.5:
            sp = min(d * 9.0, 1500.0)                       # capped speed: no teleporting
            step = min(sp * dt, d)
            self.pos += delta.normalize() * step
            self.speed = step / max(dt, 1e-6)
            if self.speed > 40:
                want = heading_deg(delta)
                diff = (want - self.heading + 180) % 360 - 180
                self.heading += diff * min(1, dt * 10)
        else:
            self.speed *= 0.8
        self.pos.x = clamp(self.pos.x, SAFE_MX * 0.6, W - SAFE_MX * 0.6)
        self.pos.y = clamp(self.pos.y, SAFE_MY * 0.6, H - SAFE_MY * 0.6)
        self.state = "rescue" if rescuing else ("swim" if self.speed > 60 else "idle")

    def frame(self):
        if self.state == "rescue":
            return 5
        if self.state == "swim":
            return 1 + int(self.t * 10) % 4
        return 0

    def draw(self, surf, bank, scale=1.0):
        bob = math.sin(self.t * 3) * 2 if self.state == "idle" else 0
        surf.blit(bank.shadow(60), (int(self.pos.x - 60 + 8), int(self.pos.y - 30 + 14)))
        bank.blit_c(surf, bank.get("diver", self.frame(), scale), (self.pos.x, self.pos.y + bob), self.heading)
        ring = pygame.Surface((int(self.reach * 2 + 8),) * 2, pygame.SRCALPHA)
        pygame.draw.circle(ring, (255, 255, 255, 70), (ring.get_width() // 2,) * 2, int(self.reach), 3)
        surf.blit(ring, (int(self.pos.x - ring.get_width() / 2), int(self.pos.y - ring.get_height() / 2)))
        if self.flash > 0:
            pygame.draw.circle(surf, ORANGE, (int(self.pos.x), int(self.pos.y)), int(self.reach + 18 * (1 - self.flash)), 5)


class Target:
    """Shared interaction fields."""
    hold = 0.5
    progress = 0.0
    hot = False
    need_exit = False
    active = True
    pos = V2()
    r = 40.0


class Animal(Target):
    def __init__(self, kind, pos, state="ambient", trap=None, variant=0, scale=1.0, speedmul=1.0):
        self.kind, self.pos, self.state, self.trap = kind, V2(pos), state, trap
        self.variant, self.scale, self.speedmul = variant, scale, speedmul
        self.r = ANIMALS[kind][0] * scale
        self.speed = ANIMALS[kind][1]
        a = random.uniform(0, 6.283)
        self.dir = V2(math.cos(a), math.sin(a))
        if kind == "crab":
            self.dir = V2(random.choice((-1, 1)), 0)
        self.t = random.uniform(0, 10)
        self.heading, self.alpha, self.timer, self.startle = heading_deg(self.dir), 255, 0.0, 0.0
        self.dest, self.dead, self.progress, self.hot = None, False, 0.0, False
        self.name = "fish%d" % (variant % 4) if kind == "fish" else kind

    @property
    def active(self):
        return self.state == "trapped"

    def release(self, dest=None):
        self.state, self.timer = "released", 0.0
        self.dest = V2(dest) if dest is not None else None
        if self.dest is None:
            away = self.pos - V2(W / 2, H / 2)
            away = away.normalize() if away.length() > 1 else V2(1, 0)
            self.dest = self.pos + away * 1500

    def update(self, dt):
        self.t += dt
        self.startle = max(0, self.startle - dt)
        if self.state == "trapped":
            self.dir = self.dir.rotate_rad(math.sin(self.t * 0.7) * dt * 0.8)
            self.pos += self.dir * 9 * dt
            self.pos.x = clamp(self.pos.x, PLAY_RECT.left, PLAY_RECT.right)
            self.pos.y = clamp(self.pos.y, PLAY_RECT.top, PLAY_RECT.bottom)
        elif self.state == "ambient":
            sp = self.speed * self.speedmul * (2.6 if self.startle > 0 else 1) * 0.8
            if self.kind != "crab":
                self.dir = self.dir.rotate_rad(math.sin(self.t * 0.9 + self.variant) * dt * 0.35)
            self.pos += self.dir * sp * dt
            m = 160
            if self.pos.x < -m or self.pos.x > W + m or self.pos.y < -m or self.pos.y > H + m or (
                    self.kind == "crab" and not (SAFE_MX < self.pos.x < W - SAFE_MX)):
                to = V2(W / 2, H / 2) - self.pos
                self.dir = (V2(-self.dir.x, 0) if self.kind == "crab" else to.rotate(random.uniform(-30, 30))).normalize()
        elif self.state == "released":
            v = self.dest - self.pos
            if v.length() < 24 or not pygame.Rect(-300, -300, W + 600, H + 600).collidepoint(self.pos):
                self.state, self.timer = ("safe" if self.kind == "dolphin" and v.length() < 40 else "fading"), 0.0
            else:
                self.dir = v.normalize()
                self.pos += self.dir * 300 * dt
        elif self.state == "safe":
            self.timer += dt
            if self.timer > 4.0:
                self.state, self.timer = "fading", 0.0
        elif self.state == "fading":
            self.timer += dt
            self.alpha = int(255 * clamp(1 - self.timer / 0.8, 0, 1))
            if self.timer >= 0.8:
                self.dead = True
        if self.dir.length_squared() > 0 and self.kind != "crab":
            diff = (heading_deg(self.dir) - self.heading + 180) % 360 - 180
            self.heading += diff * min(1, dt * 5)

    def draw(self, surf, bank):
        fr = int(self.t * 8 * (1.6 if self.state == "released" else 1)) % 4
        sc = self.scale * (1 + 0.15 * math.sin(self.timer * 6) if self.state == "safe" else 1)
        img = bank.get(self.name, fr, sc)
        surf.blit(bank.shadow(self.r), (int(self.pos.x - self.r + 8), int(self.pos.y - self.r * 0.6 + 12)))
        if self.alpha < 255:
            img = img.copy()
            img.set_alpha(self.alpha)
        bank.blit_c(surf, img, self.pos, 0 if self.kind == "crab" else self.heading)
        if self.state == "trapped":
            ov = bank.fit("trap_ring" if self.trap == "ring" else "trap_net", 0, self.r * 2.3)
            surf.blit(ov, (int(self.pos.x - ov.get_width() / 2 + math.sin(self.t * 2) * 3), int(self.pos.y - ov.get_height() / 2)))
            pulse = 0.5 + 0.5 * math.sin(self.t * 4)
            pygame.draw.circle(surf, (255, int(170 + 60 * pulse), 40), (int(self.pos.x), int(self.pos.y)), int(self.r * (1.32 + 0.08 * pulse)), 4)


WASTE = {"wrapper": 30, "bottle": 34, "bag": 34, "container": 38, "fishline": 46}


class Waste(Target):
    def __init__(self, kind, pos, scale=1.0):
        self.kind, self.p0, self.pos, self.scale = kind, V2(pos), V2(pos), scale
        self.r = WASTE[kind] * scale
        self.t, self.rot = random.uniform(0, 9), random.uniform(0, 360)
        self.collect, self.dead, self.progress, self.hot = None, False, 0.0, False

    @property
    def active(self):
        return self.collect is None

    def update(self, dt):
        self.t += dt
        self.pos = self.p0 + V2(math.sin(self.t * 0.8) * 14, math.cos(self.t * 0.6) * 10)
        self.rot += dt * 8
        if self.collect is not None:
            self.collect += dt
            self.dead = self.collect > 0.35

    def draw(self, surf, bank):
        sc = self.scale * (1 - (self.collect or 0) / 0.35 if self.collect is not None else 1)
        if sc <= 0.05:
            return
        img = bank.get(self.kind, 0, max(0.05, sc))
        surf.blit(bank.shadow(self.r), (int(self.pos.x - self.r + 6), int(self.pos.y - self.r * .5 + 10)))
        bank.blit_c(surf, img, self.pos, self.rot % 360)


CORAL_INFO = {"small": 52, "medium": 72, "large": 96}


class Coral(Target):
    def __init__(self, size, pos, variant, scale=1.0):
        self.size, self.pos, self.variant, self.scale = size, V2(pos), variant, scale
        self.r = CORAL_INFO[size] * scale * 0.9
        self.healthy, self.grow, self.t, self.life = False, 0.0, random.uniform(0, 9), 0.0
        self.dead, self.progress, self.hot = False, 0.0, False
        self.fish = [(random.uniform(0, 6), random.uniform(0.8, 1.6), random.randrange(4)) for _ in range(3)]

    @property
    def active(self):
        return not self.healthy

    def update(self, dt):
        self.t += dt
        if self.healthy:
            self.grow += dt
            self.life += dt
            self.dead = self.life > 14

    def draw(self, surf, bank):
        dm, hm = f"coral_{self.size}_d{self.variant}", f"coral_{self.size}_h{self.variant}"
        a = 255 if self.life < 12 else int(255 * (14 - self.life) / 2)
        if not self.healthy:
            bank.blit_c(surf, bank.get(dm, 0, self.scale), self.pos)
            return
        u = ease_out(self.grow / 1.2)
        d = bank.get(dm, 0, self.scale)
        if u < 1:
            bank.blit_c(surf, d, self.pos)
        h = bank.get(hm, 0, self.scale * (0.6 + 0.4 * u) * (1 + 0.1 * math.sin(clamp(self.grow / 1.2, 0, 1) * math.pi)))
        h = h.copy()
        h.set_alpha(int(a * u))
        bank.blit_c(surf, h, self.pos)
        if u >= 1:
            for ph, sp, c in self.fish:
                ang = self.t * sp + ph
                p = self.pos + V2(math.cos(ang), math.sin(ang)) * (self.r * 1.25)
                f = bank.rot(bank.get(f"fish{c}", int(self.t * 8) % 4, 0.4), heading_deg(V2(-math.sin(ang), math.cos(ang))))
                f.set_alpha(a)
                surf.blit(f, (int(p.x - f.get_width() / 2), int(p.y - f.get_height() / 2)))


HAZARD_R = {"net": 78, "oil": 82, "debris": 46, "toxic": 100}


class Hazard:
    def __init__(self, kind, pos, speedmul=1.0):
        self.kind, self.pos, self.t, self.life = kind, V2(pos), 0.0, random.uniform(28, 42)
        self.r = HAZARD_R[kind]
        self.vel = V2(random.choice((-1, 1)) * random.uniform(10, 22) * speedmul, random.uniform(-6, 6)) if kind in ("net", "debris") else V2()
        self.cd, self.dead, self.rot = 0.0, False, random.uniform(0, 360)

    def armed(self):
        return self.t > 1.0 and self.cd <= 0

    def update(self, dt):
        self.t += dt
        self.cd = max(0, self.cd - dt)
        self.pos += self.vel * dt
        if self.kind == "debris":
            self.rot += 12 * dt
        if not PLAY_RECT.inflate(40, 40).collidepoint(self.pos):
            self.vel.x, self.vel.y = -self.vel.x, -self.vel.y
        self.dead = self.t > self.life

    def draw(self, surf, bank):
        a = int(255 * clamp(min(self.t, self.life - self.t) / 1.0, 0, 1))
        sc = 1 + (0.04 * math.sin(self.t * 2) if self.kind in ("oil", "toxic") else 0)
        img = bank.get(self.kind, 0, sc).copy() if a < 255 else bank.get(self.kind, 0, sc)
        if a < 255:
            img.set_alpha(a)
        bank.blit_c(surf, img, self.pos, self.rot % 360 if self.kind == "debris" else 0)
        if self.kind == "toxic":
            pygame.draw.polygon(surf, ORANGE, [(self.pos.x, self.pos.y - 22), (self.pos.x + 20, self.pos.y + 14), (self.pos.x - 20, self.pos.y + 14)])
            pygame.draw.rect(surf, NAVY, (self.pos.x - 2, self.pos.y - 8, 4, 12))
            pygame.draw.circle(surf, NAVY, (int(self.pos.x), int(self.pos.y + 10)), 2)


class InteractionManager:
    """One reusable hold-to-activate system. Only the nearest target in reach progresses."""

    def update(self, dt, diver, targets, can_interact):
        done, best, bd = [], None, 1e9
        for t in targets:
            d = diver.pos.distance_to(t.pos)
            if d <= diver.reach + t.r * 0.55 and t.active:
                if t.need_exit:
                    t.hot = False
                    continue
                if d < bd:
                    best, bd = t, d
            else:
                t.need_exit = False
        for t in targets:
            if t is best and can_interact:
                t.hot = True
                t.progress += dt / t.hold
                if t.progress >= 1:
                    t.progress, t.hot, t.need_exit = 0.0, False, True
                    done.append(t)
            else:
                t.hot = t is best
                t.progress = max(0.0, t.progress - dt * 3.0)
        return done


class Scoring:
    def __init__(self, cfg):
        self.cfg = cfg["scoring"]
        self.reset()

    def reset(self):
        self.score = self.animals = self.turtles = self.dolphins = self.waste = self.coral = 0
        self.hazards = self.streak = self.missions = self.quiz = 0
        self.streak_t = 0.0

    def add(self, pts):
        self.score = max(0, self.score + int(pts))

    def interaction(self, dt_clock):
        """Register a successful interaction; returns (bonus, label) when a streak bonus triggers."""
        self.streak += 1
        self.streak_t = self.cfg["streak_window"]
        b = self.cfg["bonus"]
        if self.streak == 3:
            self.add(b["streak3"])
            return b["streak3"], "COMBO x3!"
        if self.streak >= 5:
            self.streak = 0
            self.add(b["streak5"])
            return b["streak5"], "COMBO x5!"
        return 0, ""

    def tick(self, dt):
        if self.streak_t > 0:
            self.streak_t -= dt
            if self.streak_t <= 0:
                self.streak = 0


class OceanHealth:
    def __init__(self, start):
        self.value = float(start)

    def add(self, d):
        self.value = clamp(self.value + d, 0, 100)

    @property
    def state(self):
        return 0 if self.value <= 25 else 1 if self.value <= 50 else 2 if self.value <= 75 else 3


class MissionManager:
    def __init__(self, missions, params):
        self.missions, self.scale = missions, params["mission_scale"]
        self.index, self.round, self.count = 0, 0, 0

    def cur(self):
        return self.missions[self.index % len(self.missions)]

    def target(self):
        m = self.cur()
        if m["type"] == "health":
            return int(clamp(round(m["target"] + (self.scale - 1) * 15 + self.round * 3), 50, 95))
        return max(1, round(m["target"] * self.scale) + self.round)

    def progress(self, health):
        m = self.cur()
        v = health if m["type"] == "health" else self.count
        return min(1.0, v / self.target()), int(v)

    def event(self, typ, kind=None):
        m = self.cur()["type"]
        if (typ == "animal" and (m == "animals" or (m == "turtles" and kind == "turtle"))) or (typ == m and typ in ("waste", "coral")):
            self.count += 1

    def check(self, health):
        frac, _ = self.progress(health)
        if frac >= 1:
            self.index += 1
            self.count = 0
            if self.index % len(self.missions) == 0:
                self.round += 1
            return True
        return False


QUIZ = [("WHICH ANIMAL HAS A HARD SHELL?", "turtle", ["turtle", "dolphin", "octopus"], "TURTLES CARRY A HARD SHELL ON THEIR BACK!"),
        ("WHICH ANIMAL IS A MAMMAL?", "dolphin", ["fish0", "dolphin", "crab"], "DOLPHINS BREATHE AIR AND FEED MILK TO THEIR BABIES!"),
        ("WHICH ANIMAL HAS EIGHT ARMS?", "octopus", ["crab", "octopus", "seahorse"], "AN OCTOPUS HAS EIGHT ARMS AND THREE HEARTS!"),
        ("WHICH ANIMAL USES FLIPPERS TO SWIM?", "turtle", ["crab", "turtle", "seahorse"], "SEA TURTLES PADDLE THROUGH THE WATER WITH FLIPPERS!"),
        ("WHICH ANIMAL IS THE BIGGEST?", "whale", ["dolphin", "whale", "turtle"], "WHALES ARE THE BIGGEST ANIMALS ON EARTH!"),
        ("WHICH ANIMAL WALKS SIDEWAYS?", "crab", ["crab", "stingray", "dolphin"], "CRABS SCUTTLE SIDEWAYS ON THEIR LEGS!"),
        ("WHICH ANIMAL SWIMS UPRIGHT?", "seahorse", ["octopus", "seahorse", "whale"], "SEAHORSES SWIM STANDING UP STRAIGHT!"),
        ("WHICH ANIMAL FLAPS WING-LIKE FINS?", "stingray", ["stingray", "turtle", "fish1"], "STINGRAYS GLIDE BY FLAPPING THEIR WIDE FINS!")]


# =====================================================================================
# SOLO MODE SESSION
# =====================================================================================
class SoloMode:
    def __init__(self, app):
        self.app, self.cfg, self.bank = app, app.cfg, app.bank
        self.level, self.p = app.level_params()
        self.reset()

    def reset(self):
        cfg, p = self.cfg, self.p
        self.diver = Diver(self.bank)
        self.score = Scoring(cfg)
        self.health = OceanHealth(cfg["health"]["start"])
        self.missions = MissionManager(self.app.missions, p)
        self.inter = InteractionManager()
        self.parts, self.floats = Particles(self.app.bg), FloatTexts()
        self.animals, self.waste, self.corals, self.hazards = [], [], [], []
        self.zones = [V2(150, 560), V2(W - 150, 560)]
        self.time_left, self.t, self.phase, self.phase_t = float(cfg["game_seconds"]), 0.0, "play", 0.0
        self.pending_quiz, self.banner, self.quiz_order = False, None, random.sample(range(len(QUIZ)), len(QUIZ))
        self.quizzes, self.final_bonus, self.spawn_t, self.saved = 0, 0, 0.0, False
        self.scale = p["target_scale"]
        for _ in range(p["ambient"]):
            self.spawn_ambient()
        for _ in range(int((p["max_trapped"] + p["max_waste"] + p["max_coral"]) * 0.6)):
            self.spawn_tick(force=True)
        self.diver.pos = V2(W / 2, H / 2)
        # animated HUD state
        self.hud_t, self.hud_score, self.last_score = 0.0, 0.0, 0
        self.score_pop = self.score_shake = self.tick_pop = 0.0
        self.hud_gain = []                                   # floating "+N" under the score pill
        self.hud_health = self.last_health = float(self.health.value)
        self.health_flash, self.hud_mfrac, self.last_tl = 0.0, 0.0, -1
        self.total_time = max(1.0, float(cfg["game_seconds"]))

    # ---- spawning -------------------------------------------------------------
    def free_pos(self, r):
        items = [(a.pos, a.r) for a in self.animals if a.state == "trapped"] + [(w.pos, w.r) for w in self.waste] + \
                [(c.pos, c.r) for c in self.corals] + [(h.pos, h.r) for h in self.hazards] + [(z, 110) for z in self.zones]
        best = None
        for _ in range(40):
            pos = V2(random.uniform(PLAY_RECT.left + r, PLAY_RECT.right - r), random.uniform(PLAY_RECT.top + r, PLAY_RECT.bottom - r))
            best = pos
            if pos.distance_to(self.diver.pos) > 170 and all(pos.distance_to(q) > r + qr + 30 for q, qr in items):
                return pos
        return best

    def spawn_ambient(self):
        kind = random.choice(("turtle", "dolphin", "stingray", "crab", "seahorse", "whale", "octopus", "fish", "fish"))
        pos = V2(random.choice((-120, W + 120)), random.uniform(160, H - 100))
        if kind == "crab":
            pos = V2(random.uniform(300, W - 300), random.choice((H - 60, 150)))
        a = Animal(kind, pos, "ambient", variant=random.randrange(4), scale=0.9 if kind in ("whale", "dolphin") else 1.0, speedmul=self.p["speed"])
        if kind != "crab":
            a.dir = (V2(W / 2, H / 2) - pos).normalize().rotate(random.uniform(-40, 40))
        self.animals.append(a)

    def spawn_trapped(self, kind=None):
        weights = {"turtle": 3, "dolphin": 2, "fish": 3, "seahorse": 2, "octopus": 2, "whale": 1, "stingray": 1}
        m = self.missions.cur()["type"]
        if m == "turtles":
            weights["turtle"] *= 5
        kind = kind or random.choices(list(weights), list(weights.values()))[0]
        sc = self.scale * (0.85 if kind in ("whale",) else 1)
        a = Animal(kind, self.free_pos(ANIMALS[kind][0] * sc), "trapped", trap=random.choice(("ring", "net")),
                   variant=random.randrange(4), scale=sc)
        self.animals.append(a)

    def spawn_tick(self, dt=0.0, force=False):
        self.spawn_t -= dt
        if self.spawn_t > 0 and not force:
            return
        p, m = self.p, self.missions.cur()["type"]
        self.spawn_t = p["spawn_every"] * random.uniform(0.8, 1.2)
        nt = sum(1 for a in self.animals if a.state == "trapped")
        nw, nc, nh = len(self.waste), sum(1 for c in self.corals if not c.healthy), len(self.hazards)
        if m == "turtles" and not any(a.kind == "turtle" and a.state == "trapped" for a in self.animals):
            return self.spawn_trapped("turtle")
        if m == "waste" and nw == 0:
            return self.spawn_waste()
        if m == "coral" and nc == 0:
            return self.spawn_coral()
        cats = []
        if nt < p["max_trapped"]:
            cats.append(("t", 3 + (2 if m == "animals" else 0)))
        if nw < p["max_waste"]:
            cats.append(("w", 4 + (3 if m == "waste" else 0)))
        if nc < p["max_coral"]:
            cats.append(("c", 2 + (3 if m == "coral" else 0)))
        if nh < p["max_hazards"] and (self.t > 8 or force is False and self.t > 8):
            cats.append(("h", 1.5))
        if not cats:
            return
        c = random.choices([x[0] for x in cats], [x[1] for x in cats])[0]
        {"t": self.spawn_trapped, "w": self.spawn_waste, "c": self.spawn_coral, "h": self.spawn_hazard}[c]()

    def spawn_waste(self):
        kind = random.choice(list(WASTE))
        self.waste.append(Waste(kind, self.free_pos(WASTE[kind] * self.scale), self.scale))

    def spawn_coral(self):
        size = random.choices(list(CORAL_INFO), [3, 2, 1])[0]
        self.corals.append(Coral(size, self.free_pos(CORAL_INFO[size] * self.scale), random.randrange(3), self.scale))

    def spawn_hazard(self):
        kind = random.choice(list(HAZARD_R))
        self.hazards.append(Hazard(kind, self.free_pos(HAZARD_R[kind]), self.p["speed"]))

    # ---- effects --------------------------------------------------------------
    def show_banner(self, text, color=WHITE, dur=1.4):
        self.banner = [text, color, dur, 0.0]

    def award(self, pts, pos, color=YELLOW):
        self.score.add(pts)
        self.floats.add(f"+{pts}", pos.x, pos.y - 30, color)

    def streak_bonus(self, pos):
        b, label = self.score.interaction(0)
        if b:
            self.floats.add(f"{label} +{b}", pos.x, pos.y - 80, (255, 170, 255), 40, 1.8)

    # ---- success handlers -----------------------------------------------------
    def on_animal(self, a):
        pts = self.cfg["scoring"]["animal"][a.kind]
        self.award(pts, a.pos)
        self.score.animals += 1
        self.score.turtles += a.kind == "turtle"
        self.score.dolphins += a.kind == "dolphin"
        self.health.add(self.cfg["health"]["animal"])
        self.missions.event("animal", a.kind)
        word = {"turtle": "TURTLE RESCUED!", "dolphin": "DOLPHIN SAVED!"}.get(a.kind, f"{ANIMAL_NAMES.get(a.kind, 'ANIMAL')} RESCUED!")
        self.show_banner(word, (130, 255, 190))
        self.parts.emit(a.pos.x, a.pos.y, 22, "spark", (255, 240, 120), 260, 0.9, 5)
        self.parts.emit(a.pos.x, a.pos.y, 14, "bubble", WHITE, 160, 1.2, 8, up=True)
        self.parts.emit(a.pos.x, a.pos.y, 10, "dot", (190, 160, 100), 220, 0.7, 4)    # net/ring pieces
        a.trap = None
        a.release(min(self.zones, key=lambda z: z.distance_to(a.pos)) if a.kind == "dolphin" else None)
        self.app.audio.play("dolphin" if a.kind == "dolphin" else "turtle" if a.kind == "turtle" else "rescue")
        self.streak_bonus(a.pos)

    def on_waste(self, w):
        self.award(self.cfg["scoring"]["waste"][w.kind], w.pos)
        self.score.waste += 1
        self.health.add(self.cfg["health"]["waste"])
        self.missions.event("waste")
        w.collect = 0.0
        self.show_banner("OCEAN CLEANED!", CYAN, 1.0)
        self.parts.emit(w.pos.x, w.pos.y, 12, "bubble", WHITE, 150, 1.0, 7, up=True)
        self.parts.emit(w.pos.x, w.pos.y, 8, "spark", (200, 255, 255), 200, 0.6, 4)
        self.app.audio.play("collect")
        self.streak_bonus(w.pos)

    def on_coral(self, c):
        self.award(self.cfg["scoring"]["coral"][c.size], c.pos, (255, 160, 220))
        self.score.coral += 1
        self.health.add(self.cfg["health"]["coral"])
        self.missions.event("coral")
        c.healthy, c.grow = True, 0.0
        self.show_banner("CORAL RESTORED!", (255, 170, 220))
        self.parts.emit(c.pos.x, c.pos.y, 30, "spark", (255, 190, 240), 260, 1.1, 5)
        self.parts.emit(c.pos.x, c.pos.y, 16, "bubble", WHITE, 150, 1.3, 8, up=True)
        self.app.audio.play("coral")
        self.streak_bonus(c.pos)

    def on_hazard(self, h):
        self.score.hazards += 1
        self.score.add(-self.cfg["scoring"]["hazard_penalty"])
        self.health.add(self.cfg["health"]["hazard"])
        h.cd = 2.5
        self.diver.flash = 0.6
        self.show_banner("WATCH OUT!", ORANGE, 1.0)
        self.floats.add(f"-{self.cfg['scoring']['hazard_penalty']}", self.diver.pos.x, self.diver.pos.y - 60, ORANGE)
        self.parts.emit(self.diver.pos.x, self.diver.pos.y, 10, "dot", (255, 190, 80), 160, 0.6, 4)
        self.app.audio.play("warning")

    def quiz_result(self, correct):
        if correct:
            b = self.cfg["scoring"]["bonus"]["quiz"]
            self.score.add(b)
            self.score.quiz += 1
            self.health.add(self.cfg["health"]["quiz"])
            self.floats.add(f"+{b}", self.diver.pos.x, self.diver.pos.y - 70, GREEN)

    def next_quiz(self):
        q = QUIZ[self.quiz_order[self.quizzes % len(QUIZ)]]
        self.quizzes += 1
        return q

    # ---- HUD animation --------------------------------------------------------
    def update_hud(self, dt):
        self.hud_t += dt
        sc = self.score.score
        if sc != self.last_score:
            d = sc - self.last_score
            if d > 0:
                self.score_pop = 1.0
                if self.hud_gain and self.hud_gain[-1][1] < 0.6:      # points close together -> one bubble
                    self.hud_gain[-1][0] += d
                    self.hud_gain[-1][1] = 0.0
                else:
                    self.hud_gain = [[d, 0.0]]
                self.parts.emit(SAFE_MX + 60, 96, 10, "spark", (255, 235, 120), 220, 0.8, 4)
                self.parts.emit(SAFE_MX + 280, 96, 6, "spark", (255, 255, 255), 160, 0.6, 3)
            else:
                self.score_shake = 1.0
            self.last_score = sc
        self.score_pop = max(0.0, self.score_pop - dt * 1.4)
        self.score_shake = max(0.0, self.score_shake - dt * 2.5)
        diff = sc - self.hud_score
        self.hud_score = sc if abs(diff) < 1.0 else self.hud_score + diff * min(1.0, dt * 9)     # count-up
        for g in self.hud_gain:
            g[1] += dt
        self.hud_gain = [g for g in self.hud_gain if g[1] < 1.2]
        hv = self.health.value
        if abs(hv - self.last_health) > 0.01:
            self.health_flash = 1.0 if hv > self.last_health else -1.0
            self.last_health = hv
        mag = max(0.0, abs(self.health_flash) - dt * 1.6)
        self.health_flash = mag if self.health_flash >= 0 else -mag
        self.hud_health += (hv - self.hud_health) * min(1.0, dt * 6)
        frac, _ = self.missions.progress(hv)
        self.hud_mfrac += (frac - self.hud_mfrac) * min(1.0, dt * 6)
        tl = int(math.ceil(self.time_left))
        if tl != self.last_tl:
            if tl <= 10 and self.phase == "play":
                self.tick_pop = 1.0
            self.last_tl = tl
        self.tick_pop = max(0.0, self.tick_pop - dt * 3.0)

    # ---- main update -----------------------------------------------------------
    def update(self, dt, ptr):
        self.t += dt
        self.phase_t += dt
        self.update_hud(dt)
        playing = self.phase == "play"
        can = playing and ptr.detected and ptr.interact
        targets = [a for a in self.animals if a.state == "trapped"] + [w for w in self.waste if w.active] + [c for c in self.corals if not c.healthy]
        rescuing = any(t.hot and t.progress > 0.02 for t in targets) and can
        self.diver.update(dt, (ptr.x, ptr.y), ptr.detected, rescuing, ptr.tol)
        if playing:
            for t in self.inter.update(dt, self.diver, targets, can):
                (self.on_animal if isinstance(t, Animal) else self.on_waste if isinstance(t, Waste) else self.on_coral)(t)
            for h in self.hazards:
                if h.armed() and self.diver.pos.distance_to(h.pos) < h.r + 24:
                    self.on_hazard(h)
            for a in self.animals:                                  # harmless touch: startle only, never a penalty
                if a.state == "ambient" and a.startle <= 0 and self.diver.pos.distance_to(a.pos) < a.r + 40:
                    a.startle = 1.0
                    self.parts.emit(a.pos.x, a.pos.y, 5, "bubble", WHITE, 90, 0.9, 6, up=True)
                    self.app.audio.play("bubble")
            self.time_left -= dt
            self.score.tick(dt)
            self.spawn_tick(dt)
            if len([a for a in self.animals if a.state == "ambient"]) < self.p["ambient"]:
                self.spawn_ambient()
            if self.missions.check(self.health.value):
                self.score.add(self.cfg["scoring"]["bonus"]["mission"])
                self.score.missions += 1
                self.health.add(self.cfg["health"]["mission"])
                self.show_banner("MISSION COMPLETE!", YELLOW, 1.8)
                self.floats.add(f"+{self.cfg['scoring']['bonus']['mission']}", W / 2, 260, YELLOW, 56, 1.8)
                self.parts.emit(W / 2, 300, 40, "conf", YELLOW, 380, 1.6, 7, 260)
                self.app.audio.play("mission")
                self.pending_quiz = bool(self.cfg["quiz_enabled"]) and self.health.value < 100
            if self.health.value >= 100 and not self.saved:
                self.saved, self.phase, self.phase_t = True, "celebrate", 0.0
                self.app.audio.play("victory")
            elif self.time_left <= 0:
                self.finish()
        elif self.phase == "celebrate":
            if int(self.phase_t * 12) != int((self.phase_t - dt) * 12):
                self.parts.emit(random.uniform(200, W - 200), random.uniform(120, 400), 6, "conf", random.choice((YELLOW, CYAN, (255, 140, 200), GREEN)), 300, 2.0, 7, 240)
            if self.phase_t > 4.5:
                self.finish()
        for lst in (self.animals, self.waste, self.corals, self.hazards):
            for e in lst:
                e.update(dt)
        self.animals = [a for a in self.animals if not a.dead]
        self.waste = [w for w in self.waste if not w.dead]
        self.corals = [c for c in self.corals if not c.dead]
        self.hazards = [h for h in self.hazards if not h.dead]
        self.parts.update(dt)
        self.floats.update(dt)
        if self.banner:
            self.banner[3] += dt
            if self.banner[3] > self.banner[2]:
                self.banner = None
        if self.t % 1.0 < dt and random.random() < 0.3:
            self.parts.emit(self.diver.pos.x, self.diver.pos.y - 20, 1, "bubble", WHITE, 40, 1.4, 5, up=True)

    def finish(self):
        if self.phase != "end":
            self.phase = "end"
            if self.score.hazards == 0:
                self.final_bonus = self.cfg["scoring"]["bonus"]["no_hazard"]
                self.score.add(self.final_bonus)

    def stars(self):
        a, b = self.p["stars"]
        return 3 if self.saved else 1 + (self.score.score >= a) + (self.score.score >= b)

    # ---- drawing ---------------------------------------------------------------
    def draw(self, surf):
        bank = self.bank
        for z in self.zones:                                          # dolphin safe zones (2D glow rings)
            for i, r in enumerate((110, 78, 46)):
                pygame.draw.circle(surf, (120 + i * 40, 255, 200), (int(z.x), int(z.y)), r + int(4 * math.sin(self.t * 2 + i)), 3)
            pygame.draw.polygon(surf, (255, 240, 140), star_pts(z.x, z.y, 22, 10))
        for h in self.hazards:
            h.draw(surf, bank)
        for c in self.corals:
            c.draw(surf, bank)
        for w in self.waste:
            w.draw(surf, bank)
        for a in sorted(self.animals, key=lambda a: a.state == "trapped"):
            a.draw(surf, bank)
        self.diver.draw(surf, bank)
        for t in [a for a in self.animals if a.state == "trapped"] + [w for w in self.waste if w.active] + [c for c in self.corals if not c.healthy]:
            if t.hot:
                pygame.draw.circle(surf, WHITE, (int(t.pos.x), int(t.pos.y)), int(t.r * 1.15), 4)
                draw_ring(surf, t.pos, t.r * 1.3, t.progress, YELLOW, 9)
        self.parts.draw(surf)
        self.floats.draw(surf)
        self.draw_banner(surf)
        self.draw_hud(surf)

    def draw_banner(self, surf):
        if self.phase == "celebrate":
            self.draw_celebration(surf)
            return
        if self.banner:
            text, col, dur, age = self.banner
            k = max(0.05, ease_back(age / 0.4))
            fade = clamp((dur - age) / 0.3, 0.0, 1.0)
            wob = 5 * math.sin(age * 14) * clamp(1 - age / 0.8, 0, 1)
            font = fit_text_to_width(text, "reward", 1100 - 16 - 190, 86)
            tw = font.size(text)[0]
            pw, ph = tw + 190, 118
            pr = pygame.Rect(0, 0, max(8, int(pw * k)), max(8, int(ph * k)))
            pr.center = (W // 2, 190)
            ov = pygame.Surface(pr.size, pygame.SRCALPHA)
            pygame.draw.rect(ov, (6, 30, 66, int(200 * fade)), ov.get_rect(), border_radius=pr.h // 2)
            pygame.draw.rect(ov, (*col, int(255 * fade)), ov.get_rect(), 5, border_radius=pr.h // 2)
            surf.blit(ov, pr.topleft)
            for sgn in (-1, 1):                                     # twinkling stars on both ends
                sx = W // 2 + sgn * (pw // 2 - 50) * k
                R = 28 * k * (1.0 + 0.15 * math.sin(age * 12 + sgn))
                if fade > 0.2:
                    pygame.draw.polygon(surf, col, star_pts(sx, 190, R, R * 0.45))
            draw_text_fx(surf, text, "reward", 86, pygame.Rect(W // 2 - pw // 2 + 80, 140, pw - 160, 100), col,
                         "center", scale=k, angle=wob, alpha=255 * fade, outline=4, tag="banner")

    def draw_celebration(self, surf):
        t = self.phase_t
        fade = clamp(t / 0.3, 0.0, 1.0)
        cx, cy = W // 2, 420
        n = 20
        for i in range(0, n, 2):                                    # spinning sun rays
            a0 = t * 0.4 + i * math.tau / n
            a1 = a0 + math.tau / n
            pts = [(cx, cy), (int(cx + 1800 * math.cos(a0)), int(cy + 1800 * math.sin(a0))),
                   (int(cx + 1800 * math.cos(a1)), int(cy + 1800 * math.sin(a1)))]
            gfxdraw.filled_polygon(surf, pts, (255, 240, 150, int(36 * fade)))
        text = "OCEAN SAVED!"
        font = fit_text_to_width(text, "title", 1300, 170)
        widths = [font.size(ch)[0] for ch in text]
        total = sum(widths)
        x = cx - total / 2
        cols = [YELLOW, CYAN, (255, 140, 200), GREEN, ORANGE, WHITE]
        for i, ch in enumerate(text):                               # bouncing rainbow letters
            w = widths[i]
            k = ease_back(clamp((t - i * 0.05) / 0.4, 0.0, 1.0))
            if ch != " " and k > 0.02:
                bounce = -abs(math.sin(t * 5 + i * 0.6)) * 24 if t > 0.8 else 0.0
                s, _p = render_text(font, ch, cols[(int(t * 6) + i) % len(cols)], 6, 4)
                if abs(k - 1.0) > 0.01:
                    s = pygame.transform.smoothscale(s, (max(1, int(s.get_width() * k)), max(1, int(s.get_height() * k))))
                s = pygame.transform.rotozoom(s, 6 * math.sin(t * 4 + i), 1.0)
                surf.blit(s, s.get_rect(center=(int(x + w / 2), int(cy + bounce))))
            x += w
        core = pygame.Rect(0, 0, int(total), font.get_linesize())
        core.center = (cx, cy)
        VALID.add_text(core, pygame.Rect(cx - 650, core.y, 1300, core.h), "saved")

    def draw_hud(self, surf):
        t = self.hud_t
        # ---- score pill: counts up, pops, glows, shakes when points are lost
        pop, shake = self.score_pop, self.score_shake
        u = 1.0 - pop
        r1 = pygame.Rect(SAFE_MX, 22, 340, 68)
        rr = r1.move(int(math.sin(t * 60) * 6 * shake), 0)
        pill(surf, rr)
        VALID.add(r1, "hud", "score")
        tint_rect(surf, rr, (255, 214, 64), 80 * pop)
        tint_rect(surf, rr, (255, 90, 80), 90 * shake)
        if pop > 0:
            glow_ring(surf, rr, (255, 214, 64), u)
        star = self.bank.get("star", 0, 0.55)
        k_star = 1.0 + 0.6 * math.sin(min(1.0, u * 1.4) * math.pi) * (1 if pop > 0 else 0)
        if pop > 0:
            star = pygame.transform.rotozoom(star, u * 360, k_star)
        surf.blit(star, star.get_rect(center=(rr.x + 12 + 22, rr.y + 10 + 22)))
        col = tuple(int(c + (255 - c) * pop * 0.8) for c in YELLOW)
        draw_text_fx(surf, str(int(round(self.hud_score))), "score", 40,
                     pygame.Rect(rr.x + 70, rr.y + 6, rr.w - 82, rr.h - 12), col, "left",
                     scale=1.0 + 0.5 * pop * math.cos(u * 10), angle=8 * pop * math.sin(u * 25), tag="score_val")
        for gain, age in self.hud_gain:                              # "+50" bubbles drifting down from the pill
            a = 255 * clamp(1.2 - age, 0, 1) if age > 0.8 else 255
            draw_text_fx(surf, f"+{gain}", "score", 36, pygame.Rect(r1.x + 80, r1.bottom + 2 + int(age * 30), 150, 46),
                         (255, 235, 120), "left", scale=max(0.1, ease_back(age / 0.3)), alpha=a, outline=2, shadow=0,
                         tag="gain")
        # ---- timer pill: bar drains, pulses red in the last 15 seconds
        r2 = pygame.Rect(W // 2 - 110, 22, 220, 68)
        tl = max(0, int(math.ceil(self.time_left)))
        low = tl <= 15
        pill(surf, r2)
        VALID.add(r2, "hud", "timer")
        if low and self.phase == "play":
            glow_ring(surf, r2, (255, 100, 90), (t * 1.6) % 1.0, reach=26, width=4)
            tint_rect(surf, r2, (255, 70, 60), 40 + 40 * abs(math.sin(t * 6)))
        frac_t = clamp(self.time_left / self.total_time, 0.0, 1.0)
        bar_t = pygame.Rect(r2.x + 24, r2.bottom - 14, r2.w - 48, 6)
        pygame.draw.rect(surf, (10, 40, 80), bar_t, border_radius=3)
        if frac_t > 0.01:
            bc = (90, 230, 120) if frac_t > 0.5 else (255, 214, 64) if frac_t > 0.2 else (255, 100, 90)
            pygame.draw.rect(surf, bc, (bar_t.x, bar_t.y, int(bar_t.w * frac_t), bar_t.h), border_radius=3)
        tcol = WHITE if not low else (RED if int(t * 3) % 2 == 0 else WHITE)
        draw_text_fx(surf, f"{tl // 60}:{tl % 60:02d}", "score", 42, pygame.Rect(r2.x, r2.y, r2.w, r2.h - 12), tcol,
                     scale=1.0 + 0.25 * self.tick_pop + (0.08 * abs(math.sin(t * 6)) if low else 0.0), tag="timer_val")
        # ---- health pill: smooth bar, moving shine, green/red flash when it changes
        r3 = pygame.Rect(W - SAFE_MX - 460, 22, 460, 68)
        pill(surf, r3)
        VALID.add(r3, "hud", "health")
        hf = self.health_flash
        if hf:
            tint_rect(surf, r3, (90, 255, 140) if hf > 0 else (255, 90, 80), 70 * abs(hf))
            glow_ring(surf, r3, (90, 255, 140) if hf > 0 else (255, 90, 80), 1.0 - abs(hf), reach=30)
        bar = pygame.Rect(r3.x + 64, r3.y + 22, 270, 24)
        pygame.draw.rect(surf, (10, 40, 80), bar, border_radius=12)
        hv = clamp(self.hud_health, 0, 100)
        bcol = [(230, 90, 70), (255, 170, 50), (150, 220, 90), (60, 230, 200)][self.health.state]
        fw = int(bar.w * hv / 100)
        if fw > 4:
            pygame.draw.rect(surf, bcol, (bar.x, bar.y, fw, bar.h), border_radius=12)
            clip = surf.get_clip()
            surf.set_clip(pygame.Rect(bar.x + 6, bar.y + 2, max(1, fw - 12), bar.h - 4))
            sx = bar.x + int(((t * 0.6) % 1.4 - 0.2) * bar.w)
            light = tuple(min(255, c + 70) for c in bcol)
            pygame.draw.polygon(surf, light, [(sx, bar.y), (sx + 36, bar.y), (sx + 12, bar.bottom), (sx - 24, bar.bottom)])
            surf.set_clip(clip)
        pygame.draw.rect(surf, WHITE, bar, 2, border_radius=12)
        dy = -int(8 * abs(hf) * abs(math.sin((1 - abs(hf)) * 12)))
        pygame.draw.circle(surf, CYAN, (r3.x + 34, r3.y + 34 + dy), 14)
        pygame.draw.polygon(surf, CYAN, [(r3.x + 34, r3.y + 10 + dy), (r3.x + 22, r3.y + 30 + dy), (r3.x + 46, r3.y + 30 + dy)])
        draw_text_fx(surf, f"{int(self.health.value)}%", "score", 34,
                     pygame.Rect(bar.right + 8, r3.y + 6, r3.right - bar.right - 20, r3.h - 12), WHITE,
                     scale=1.0 + 0.3 * abs(hf), tag="health_val")
        if getattr(self, "quiz_mode", False):          # quiz screen: its answer text needs this corner
            return
        # ---- mission pill: smooth progress with a moving shine
        r4 = pygame.Rect(SAFE_MX, H - SAFE_MY - 78, 500, 78)
        pill(surf, r4)
        VALID.add(r4, "hud", "mission")
        m = self.missions.cur()
        icon = self.bank.fit(m["icon"], 0, 50)
        surf.blit(icon, (r4.x + 14 + (50 - icon.get_width()) // 2, r4.y + (r4.h - icon.get_height()) // 2))
        frac, val = self.missions.progress(self.health.value)
        tgt = self.missions.target()
        label = f"{m.get('label', m['name'])} {val}/{tgt}" + ("%" if m["type"] == "health" else "")
        draw_text_in_container(surf, label, "instr", 26, pygame.Rect(r4.x + 76, r4.y + 6, r4.w - 92, 34), WHITE, "left", tag="mission_txt")
        b = pygame.Rect(r4.x + 82, r4.y + 46, r4.w - 108, 16)
        pygame.draw.rect(surf, (10, 40, 80), b, border_radius=8)
        mw = int(b.w * clamp(self.hud_mfrac, 0, 1))
        if mw > 4:
            pygame.draw.rect(surf, YELLOW, (b.x, b.y, mw, b.h), border_radius=8)
            clip = surf.get_clip()
            surf.set_clip(pygame.Rect(b.x + 4, b.y + 2, max(1, mw - 8), b.h - 4))
            sx = b.x + int(((t * 0.5) % 1.4 - 0.2) * b.w)
            pygame.draw.polygon(surf, (255, 246, 190), [(sx, b.y), (sx + 26, b.y), (sx + 8, b.bottom), (sx - 18, b.bottom)])
            surf.set_clip(clip)
        pygame.draw.rect(surf, WHITE, b, 2, border_radius=8)


# =====================================================================================
# UI WIDGETS + SCREENS
# =====================================================================================
class Button:
    def __init__(self, rect, label, action, size=46, role="menu", dwell="menu", small=False, painter=None, color=(24, 130, 210)):
        self.rect, self.label, self.action, self.size, self.role = pygame.Rect(rect), label, action, size, role
        self.dwell, self.small, self.painter, self.color = dwell, small, painter, color
        self.progress, self.over, self.cool = 0.0, False, 0.0

    def reset(self):
        self.progress, self.over, self.cool = 0.0, False, 0.0

    def update(self, dt, ptr, enabled, app):
        self.cool = max(0, self.cool - dt)
        self.over = bool(ptr.detected and self.rect.collidepoint(ptr.x, ptr.y))
        if not enabled or self.cool > 0:
            self.progress = 0.0
            return
        if self.over:
            self.progress += dt / app.cfg["hold"][self.dwell]
            if self.progress >= 1 or (ptr.click and app.cfg["sim_click_selects"]):
                self.progress, self.cool = 0.0, 0.7
                app.audio.play("select")
                self.action()
        else:
            self.progress = 0.0                                 # moving away resets progress

    def draw(self, surf, ptr):
        r = self.rect.inflate(16, 16) if self.over else self.rect
        if self.painter:
            self.painter(surf, r, self)
        else:
            col = tuple(min(255, c + 40) for c in self.color) if self.over else self.color
            pygame.draw.rect(surf, (255, 255, 255), r.inflate(8, 8), border_radius=int(r.h * 0.3))
            pygame.draw.rect(surf, col, r, border_radius=int(r.h * 0.3))
            if self.progress > 0:
                clip = surf.get_clip()
                surf.set_clip(pygame.Rect(r.x, r.y, int(r.w * self.progress), r.h))
                pygame.draw.rect(surf, (255, 225, 90), r, border_radius=int(r.h * 0.3))
                surf.set_clip(clip)
            draw_text_in_container(surf, self.label, self.role, self.size, r, WHITE, pad=14, outline=2, shadow=2, tag="btn:" + self.label)
        if self.progress > 0:
            draw_ring(surf, (ptr.x, ptr.y), 46, self.progress, YELLOW, 8)
        VALID.add(self.rect.inflate(16, 16) if self.over else self.rect, "button", self.label)


def draw_pointer(surf, ptr, t):
    if not ptr.detected:
        return
    x, y = int(ptr.x), int(ptr.y)
    pygame.draw.circle(surf, WHITE, (x, y), 22 + int(4 * math.sin(t * 5)), 3)
    pygame.draw.circle(surf, YELLOW, (x, y), 8)


class Screen:
    def __init__(self, app):
        self.app, self.buttons, self.lock = app, [], 0.0

    def enter(self, **kw):
        self.lock = 0.8
        for b in self.buttons:
            b.reset()

    def handle_event(self, e):
        pass

    def update(self, dt):
        self.lock = max(0, self.lock - dt)
        for b in self.buttons:
            b.update(dt, self.app.ptr, self.lock <= 0, self.app)

    def draw_buttons(self, surf):
        for b in self.buttons:
            b.draw(surf, self.app.ptr)


class MenuScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((W // 2 - 270, 520, 540, 160), "PLAY", lambda: app.change("ready"), 90),
                        Button((W // 2 - 170, 740, 340, 84), "INSTRUCTIONS", lambda: app.change("instructions"), 34, small=True, color=(20, 100, 170))]
        self.deco = [Animal("turtle", (-100, 900), scale=1.4), Animal("dolphin", (W + 100, 880), scale=1.1), Animal("seahorse", (200, 150), scale=1.2)]
        self.deco[0].dir, self.deco[1].dir, self.deco[2].dir = V2(1, -0.2).normalize(), V2(-1, -0.15).normalize(), V2(1, 0.3).normalize()

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.app.running = False
            elif e.key == pygame.K_F2:
                self.app.change("settings")
            elif e.key == pygame.K_F4:
                self.app.change("calibration")

    def update(self, dt):
        super().update(dt)
        for a in self.deco:
            a.update(dt)

    def draw(self, surf):
        for a in self.deco:
            a.draw(surf, self.app.bank)
        t = self.app.bg.t
        draw_text_centered(surf, "OCEAN RESCUE", "title", 168, (W // 2, 250 + int(math.sin(t * 1.5) * 6)), 1300, (255, 214, 70), outline=7, shadow=5, tag="title")
        draw_text_centered(surf, "BECOME AN OCEAN HERO!", "reward", 62, (W // 2, 395), 1100, WHITE, outline=3, tag="subtitle")
        self.draw_buttons(surf)


class InstructionsScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((W // 2 - 160, 840, 320, 90), "BACK", lambda: app.change("menu"), 44)]
        self.cards = [("turtle", "RESCUE SEA ANIMALS"), ("bottle", "COLLECT PLASTIC WASTE"), ("coral_medium_h1", "RESTORE CORAL REEFS")]

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("menu")

    def draw(self, surf):
        draw_text_centered(surf, "HOW TO PLAY", "title", 100, (W // 2, 110), 1000, YELLOW, outline=5, tag="howto")
        for i, (spr, label) in enumerate(self.cards):
            r = pygame.Rect(SAFE_MX + 30 + i * 490, 200, 440, 580)
            pygame.draw.rect(surf, (6, 40, 84), r, border_radius=34)
            pygame.draw.rect(surf, WHITE, r, 4, border_radius=34)
            VALID.add(r, "card", label)
            img = self.app.bank.fit(spr, int(self.app.bg.t * 6), 300)
            surf.blit(img, (r.centerx - img.get_width() // 2, r.y + 40 + (300 - img.get_height()) // 2))
            if i == 0:
                ov = self.app.bank.fit("trap_ring", 0, 300)
                surf.blit(ov, (r.centerx - ov.get_width() // 2, r.y + 40))
            draw_text_in_container(surf, label, "reward", 48, pygame.Rect(r.x + 16, r.y + 380, r.w - 32, 170), WHITE, outline=2, tag="card:" + label)
        self.draw_buttons(surf)


class ReadyScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((W // 2 - 250, 790, 500, 140), "START", self.start, 84, color=(30, 170, 90))]
        self.t = 0.0

    def start(self):
        self.app.session = None
        self.app.change("play")

    def enter(self, **kw):
        super().enter()
        self.t = 0.0

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("menu")

    def update(self, dt):
        self.t += dt
        super().update(dt)

    def draw(self, surf):
        img = self.app.bank.get("diver", int(self.t * 6) % 5 + 1 if self.t % 3 < 1.5 else 0, 2.0)
        surf.blit(self.app.bank.shadow(120), (W // 2 - 110, 450))
        self.app.bank.blit_c(surf, img, (W // 2, 400 + math.sin(self.t * 2) * 10), math.sin(self.t) * 12)
        draw_text_centered(surf, "MOVE YOUR FEET TO RESCUE THE OCEAN!", "reward", 62, (W // 2, 650), 1400, WHITE, outline=3, tag="ready_msg")
        self.draw_buttons(surf)
        if self.t < 0.8:                                          # 2D circular wipe transition
            r = int(lerp(1300, 0, ease_out(self.t / 0.8)))
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((6, 40, 90, 255))
            pygame.draw.circle(ov, (0, 0, 0, 0), (W // 2, H // 2), max(1, 1300 - r))
            surf.blit(ov, (0, 0))


class PlayScreen(Screen):
    def enter(self, resume=False, **kw):
        super().enter()
        if not resume or self.app.session is None:
            self.app.session = SoloMode(self.app)
            self.app.audio.start_ambience()

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("pause")

    def update(self, dt):
        s = self.app.session
        s.update(dt, self.app.ptr)
        if s.phase == "end":
            self.app.change("results")
        elif s.pending_quiz:
            s.pending_quiz = False
            self.app.change("quiz")

    def draw(self, surf):
        self.app.session.draw(surf)
        if not self.app.ptr.detected:
            draw_text_centered(surf, "STEP ONTO THE FLOOR!", "reward", 60, (W // 2, 880), 900, YELLOW, outline=3, tag="lost")


class PauseScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((W // 2 - 270, 330, 540, 120), "RESUME", lambda: app.change("play", resume=True), 62, color=(30, 170, 90)),
                        Button((W // 2 - 270, 500, 540, 120), "RESTART", self.restart, 62),
                        Button((W // 2 - 270, 670, 540, 120), "MAIN MENU", lambda: app.change("menu"), 62, color=(180, 90, 60))]

    def restart(self):
        self.app.session = None
        self.app.change("play")

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("play", resume=True)

    def draw(self, surf):
        self.app.states["play"].draw(surf)
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 20, 50, 170))
        surf.blit(dim, (0, 0))
        draw_text_centered(surf, "PAUSED", "title", 130, (W // 2, 200), 800, YELLOW, outline=6, tag="paused")
        self.draw_buttons(surf)


class QuizScreen(Screen):
    def enter(self, **kw):
        super().enter()
        self.app.session.banner = None
        self.q = self.app.session.next_quiz()
        self.opts = random.sample(self.q[2], len(self.q[2]))
        self.answered, self.correct, self.t, self.done_t = None, False, 0.0, 0.0
        self.buttons = []
        for i, name in enumerate(self.opts):
            r = pygame.Rect(100 + i * 500, 520, 400, 290)
            self.buttons.append(Button(r, name, (lambda n=name: self.answer(n)), 30, dwell="quiz", painter=self.paint))

    def answer(self, name):
        if self.answered:
            return
        self.answered, self.correct = name, name == self.q[1]
        self.app.audio.play("correct" if self.correct else "wrong")
        self.app.session.quiz_result(self.correct)
        self.app.session.parts.emit(W / 2, 400, 30 if self.correct else 8, "spark", YELLOW if self.correct else CYAN, 300, 1.0, 6)

    def paint(self, surf, r, b):
        col = (24, 100, 170)
        if self.answered:
            col = (40, 170, 90) if b.label == self.q[1] else (170, 70, 70) if b.label == self.answered else (24, 70, 120)
        pygame.draw.rect(surf, WHITE, r.inflate(8, 8), border_radius=34)
        pygame.draw.rect(surf, col, r, border_radius=34)
        if b.progress > 0:
            clip = surf.get_clip()
            surf.set_clip(pygame.Rect(r.x, r.y, int(r.w * b.progress), r.h))
            pygame.draw.rect(surf, (255, 225, 90), r, border_radius=34)
            surf.set_clip(clip)
        img = self.app.bank.fit(b.label, int(self.t * 6), 220)
        surf.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2))

    def update(self, dt):
        self.t += dt
        if self.answered:
            self.done_t += dt
            for b in self.buttons:
                b.progress = 0
            if self.done_t > 3.8:
                self.app.change("play", resume=True)
            return
        super().update(dt)

    def draw(self, surf):
        self.app.session.quiz_mode = True
        self.app.states["play"].draw(surf)
        self.app.session.quiz_mode = False
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 25, 60, 200))
        surf.blit(dim, (0, 0))
        head = ("CORRECT! +%d" % self.app.cfg["scoring"]["bonus"]["quiz"]) if self.answered and self.correct else \
            ("GOOD TRY!" if self.answered else self.q[0])
        draw_text_in_container(surf, head, "reward", 58, pygame.Rect(150, 110, 1300, 110), GREEN if self.answered and self.correct else WHITE, outline=3, tag="quiz_q")
        sil = self.app.bank.fit(self.q[1], int(self.t * 6), 250)
        if not self.answered:
            sil = sil.copy()
            sil.fill((10, 30, 60, 255), special_flags=pygame.BLEND_RGBA_MIN)
        surf.blit(sil, (W // 2 - sil.get_width() // 2, 250 + (250 - sil.get_height()) // 2))
        self.draw_buttons(surf)
        if self.answered:
            draw_text_in_container(surf, self.q[3], "instr", 38, pygame.Rect(150, 830, 1300, 110), WHITE, tag="quiz_fact")


class ResultsScreen(Screen):
    def enter(self, **kw):
        super().enter()
        s = self.app.session
        self.t, self.stars = 0.0, s.stars()
        self.saved = s.saved
        scores = load_json("scores.json", {"best": []})
        best = list(scores.get("best", []))
        best.append(s.score.score)
        scores["best"] = sorted(best, reverse=True)[:5]
        save_json("scores.json", scores)
        self.best = scores["best"][0]
        self.buttons = [Button((W // 2 - 460, 850, 420, 100), "PLAY AGAIN", self.again, 46, color=(30, 170, 90)),
                        Button((W // 2 + 40, 850, 420, 100), "MAIN MENU", lambda: self.app.change("menu"), 46)]
        if self.saved:
            self.app.session.parts.emit(W / 2, 200, 60, "conf", YELLOW, 400, 2.0, 7, 240)

    def again(self):
        self.app.session = None
        self.app.change("play")

    def update(self, dt):
        old = self.t
        self.t += dt
        super().update(dt)
        parts = self.app.session.parts
        parts.update(dt)
        for i in range(self.stars):                                   # sparkle + chime as each earned star pops in
            tt = i * 0.35 + 0.25
            if old < tt <= self.t:
                parts.emit(W // 2 - 170 + i * 170, 260, 18, "spark", YELLOW, 300, 0.9, 6)
                self.app.audio.play("correct")
        if old < 2.3 <= self.t:                                       # score finished counting up
            parts.emit(W // 2, 400, 26, "spark", YELLOW, 320, 0.9, 6)
            self.app.audio.play("collect")
        if self.saved and int(self.t * 6) != int((self.t - dt) * 6) and self.t < 6:
            parts.emit(random.uniform(200, W - 200), 80, 5, "conf", random.choice((YELLOW, CYAN, GREEN, (255, 140, 200))), 200, 2.0, 7, 240)

    def draw(self, surf):
        s = self.app.session
        t = self.t
        cols = [YELLOW, CYAN, (255, 140, 200), GREEN]
        draw_text_fx(surf, "OCEAN SAVED!" if self.saved else "GREAT JOB!", "title", 120, pygame.Rect(W // 2 - 550, 30, 1100, 160),
                     cols[int(t * 3) % 4] if self.saved else YELLOW, "center", scale=max(0.05, ease_back(t / 0.5)),
                     angle=4 * math.sin(t * 3), outline=6, tag="res_title")
        for i in range(3):
            raw = (t - i * 0.35) / 0.45
            k = ease_back(clamp(raw, 0.0, 1.0))
            on = i < self.stars
            img = self.app.bank.get("star", 0, 1.9)
            if not on:
                img = img.copy()
                img.fill((70, 90, 120, 255), special_flags=pygame.BLEND_RGBA_MIN)
            if k > 0.02:
                sc = pygame.transform.smoothscale(img, (max(1, int(img.get_width() * k)), max(1, int(img.get_height() * k))))
                if on and raw < 1.4:
                    sc = pygame.transform.rotozoom(sc, 360 * (1 - ease_out(clamp(raw / 1.4, 0, 1))), 1.0)
                elif on:
                    sc = pygame.transform.rotozoom(sc, 6 * math.sin(t * 3 + i), 1.0 + 0.04 * math.sin(t * 5 + i))
                surf.blit(sc, sc.get_rect(center=(W // 2 - 170 + i * 170, 260)))
        shown = int(s.score.score * ease_out(clamp((t - 0.8) / 1.5, 0.0, 1.0)))
        u = (t - 2.3) / 0.6
        pk = 1.0 + (0.35 * max(0.0, 1 - u) * abs(math.cos(u * 9)) if 0 <= u < 1 else 0.0)
        draw_text_fx(surf, f"SCORE {shown}", "score", 92, pygame.Rect(W // 2 - 450, 340, 900, 120), WHITE, "center",
                     scale=pk, outline=4, tag="res_score")
        rows = [("ANIMALS RESCUED", s.score.animals), ("WASTE COLLECTED", s.score.waste), ("CORAL RESTORED", s.score.coral),
                ("OCEAN HEALTH", f"{int(s.health.value)}%")]
        for i, (lab, val) in enumerate(rows):
            ur = ease_out((t - 1.0 - i * 0.18) / 0.4)
            y = 475 + i * 66
            r = pygame.Rect(W // 2 - 400, y, 800, 56)
            VALID.add(r, "hud", "row" + lab)
            if ur <= 0:
                continue
            rm = r.move(int((1 - ur) * -90), 0)
            pill(surf, rm, radius=18)
            draw_text_in_container(surf, lab, "instr", 30, pygame.Rect(rm.x + 12, rm.y, 540, rm.h), WHITE, "left", tag="rl" + lab)
            draw_text_in_container(surf, str(val), "score", 32, pygame.Rect(rm.x + 560, rm.y, 228, rm.h), YELLOW, "right", tag="rv" + lab)
        extra = f"BEST {self.best}" + (f"   NO HAZARD BONUS +{s.final_bonus}" if s.final_bonus else "")
        draw_text_centered(surf, extra, "instr", 30, (W // 2, 780), 1100, CYAN, tag="res_extra")
        s.parts.draw(surf)
        self.draw_buttons(surf)


class SettingsScreen(Screen):
    def __init__(self, app):
        super().__init__(app)

    def enter(self, **kw):
        super().enter()
        c = self.app.cfg
        self.rows, self.buttons = [], []

        def step(key, d, lo, hi, scale):
            def f():
                c[key] = round(clamp(c[key] + d * scale, lo, hi), 2)
                self.app.audio.refresh()
            return f

        def toggle(key):
            def f():
                c[key] = not c[key]
                self.app.audio.refresh()
            return f

        spec = [("MASTER", "master_volume", 0, 1, 0.1, lambda: f"{int(c['master_volume'] * 100)}%"),
                ("MUSIC", "music_volume", 0, 1, 0.1, lambda: f"{int(c['music_volume'] * 100)}%"),
                ("EFFECTS", "effects_volume", 0, 1, 0.1, lambda: f"{int(c['effects_volume'] * 100)}%"),
                ("SENSITIVITY", "sensitivity", 0, 100, 5, lambda: f"{int(c['sensitivity'])}%"),
                ("CLASS", "class_level", 1, 9, 1, lambda: f"{int(c['class_level'])}  {self.app.level_params(c['class_level'])[0].upper()}")]
        for i, (lab, key, lo, hi, sc, txt) in enumerate(spec):
            y = 190 + i * 88
            self.rows.append((lab, pygame.Rect(300, y, 420, 70), pygame.Rect(860, y, 380, 70), txt))
            self.buttons += [Button((750, y, 90, 70), "-", step(key, -1, lo, hi, sc), 50, dwell="settings"),
                             Button((1260, y, 90, 70), "+", step(key, 1, lo, hi, sc), 50, dwell="settings")]
        for j, (lab, key) in enumerate((("MUTE", "mute"), ("SIM AUTO", "sim_auto_interact"))):
            y = 190 + (5 + j) * 88
            self.rows.append((lab, pygame.Rect(300, y, 420, 70), pygame.Rect(860, y, 380, 70), (lambda k=key: "ON" if c[k] else "OFF")))
            self.buttons.append(Button((750, y, 90, 70), "TAP", toggle(key), 28, dwell="settings"))
        self.buttons += [Button((420, 860, 380, 90), "CALIBRATE", lambda: self.leave("calibration"), 40, dwell="settings", color=(20, 100, 170)),
                         Button((860, 860, 320, 90), "BACK", lambda: self.leave("menu"), 44, dwell="settings", color=(30, 170, 90))]

    def leave(self, nxt):
        self.app.save_settings()
        self.app.change(nxt)

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.leave("menu")

    def draw(self, surf):
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 25, 60, 150))
        surf.blit(dim, (0, 0))
        draw_text_centered(surf, "SETTINGS", "title", 100, (W // 2, 100), 800, YELLOW, outline=5, tag="settings")
        for lab, rl, rv, txt in self.rows:
            pill(surf, rl, radius=20)
            pill(surf, rv, radius=20)
            VALID.add(rl, "hud", "L" + lab)
            VALID.add(rv, "hud", "V" + lab)
            draw_text_in_container(surf, lab, "menu", 36, rl, WHITE, "left", pad=18, tag="sl" + lab)
            draw_text_in_container(surf, txt(), "score", 34, rv, YELLOW, tag="sv" + lab)
        self.draw_buttons(surf)


class CalibrationScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.arena = pygame.Rect(200, 230, 1200, 480)

    def enter(self, **kw):
        super().enter()
        self.reset()
        self.buttons = [Button((220, 860, 360, 90), "SAVE", self.save, 44, dwell="settings", color=(30, 170, 90)),
                        Button((620, 860, 360, 90), "RESET", self.reset, 44, dwell="settings", color=(200, 120, 40)),
                        Button((1020, 860, 360, 90), "BACK", lambda: self.app.change("settings"), 44, dwell="settings")]

    def reset(self):
        self.lo, self.hi = [1.0, 1.0], [0.0, 0.0]

    def save(self):
        if self.hi[0] - self.lo[0] > 0.2 and self.hi[1] - self.lo[1] > 0.2:
            self.app.cfg["calibration"] = {"x_min": self.lo[0], "x_max": self.hi[0], "y_min": self.lo[1], "y_max": self.hi[1], "valid": True}
        self.app.save_settings()
        self.app.change("settings")

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("settings")

    def update(self, dt):
        super().update(dt)
        if self.app.ptr.detected:
            x, y = self.app.hub.tracker.raw
            self.lo = [min(self.lo[0], x), min(self.lo[1], y)]
            self.hi = [max(self.hi[0], x), max(self.hi[1], y)]

    def draw(self, surf):
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 25, 60, 150))
        surf.blit(dim, (0, 0))
        draw_text_centered(surf, "CALIBRATION", "title", 96, (W // 2, 100), 900, YELLOW, outline=5, tag="calib")
        draw_text_centered(surf, "WALK TO EVERY EDGE OF THE FLOOR", "reward", 44, (W // 2, 180), 1300, WHITE, tag="calib_hint")
        a = self.arena
        pygame.draw.rect(surf, (10, 50, 100), a, border_radius=20)
        pygame.draw.rect(surf, WHITE, a, 3, border_radius=20)
        VALID.add(a, "card", "arena")
        if self.hi[0] > self.lo[0]:
            m = pygame.Rect(a.x + self.lo[0] * a.w, a.y + self.lo[1] * a.h, (self.hi[0] - self.lo[0]) * a.w, (self.hi[1] - self.lo[1]) * a.h)
            pygame.draw.rect(surf, GREEN, m, 3, border_radius=8)
        rx, ry = self.app.hub.tracker.raw
        pygame.draw.circle(surf, YELLOW, (int(a.x + rx * a.w), int(a.y + ry * a.h)), 16)
        pygame.draw.circle(surf, WHITE, (int(a.x + rx * a.w), int(a.y + ry * a.h)), 24, 3)
        st = self.app.ptr.stability
        bar = pygame.Rect(400, 745, 800, 36)
        pygame.draw.rect(surf, (10, 40, 80), bar, border_radius=18)
        if st > 0.02:
            pygame.draw.rect(surf, GREEN if st > 0.6 else ORANGE, (bar.x, bar.y, int(bar.w * st), bar.h), border_radius=18)
        pygame.draw.rect(surf, WHITE, bar, 2, border_radius=18)
        draw_text_centered(surf, f"STABILITY {int(st * 100)}%   LIDAR {'ON' if self.app.hub.lidar.connected else 'OFF'}", "instr", 28, (W // 2, 810), 1000, WHITE, tag="calib_stab")
        self.draw_buttons(surf)


# =====================================================================================
# GAME MANAGER  (display, loop, state manager)
# =====================================================================================
def _prepare_display_env():
    """Crisp graphics on Windows with display scaling (125%/150%): without this Windows runs the game
    at low resolution and stretches it.  Also asks SDL for smooth (linear) scaling."""
    os.environ.setdefault("SDL_RENDER_SCALE_QUALITY", "linear")
    if sys.platform == "win32":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class App:
    def __init__(self, windowed=False, debug=False, sound=True, headless=False):
        _prepare_display_env()
        ensure_dirs()
        pygame.init()
        pygame.font.init()
        self.cfg = load_json("settings.json", DEFAULT_SETTINGS)
        self.diff = load_json("difficulty.json", DEFAULT_DIFFICULTY)
        self.missions = load_json("missions.json", DEFAULT_MISSIONS)
        self.headless, self.debug, self.running = headless, debug, True
        VALID.enabled = debug or headless
        self.init_display(windowed or not self.cfg["fullscreen"])
        self.canvas = pygame.Surface((W, H)).convert()
        self.clock = pygame.time.Clock()
        pygame.display.set_caption("OCEAN RESCUE")
        pygame.mouse.set_visible(False)
        self.audio = Audio(self.cfg, sound and not headless)
        self.bank = Bank()
        self.bg = Background(self.bank)
        self.hub = InputHub(self)
        self.ptr, self.session, self.issues, self.fps = self.hub.ptr, None, [], 0.0
        self.states = {"menu": MenuScreen(self), "instructions": InstructionsScreen(self), "ready": ReadyScreen(self),
                       "play": PlayScreen(self), "pause": PauseScreen(self), "quiz": QuizScreen(self), "results": ResultsScreen(self),
                       "settings": SettingsScreen(self), "calibration": CalibrationScreen(self)}
        self.state, self.state_name = None, ""
        self.change("menu")

    # ---- display (fullscreen immediately, scaled 16:10 canvas) -----------------------
    def init_display(self, windowed):
        self.ox = self.oy = 0
        self.manual = False
        try:
            dw, dh = pygame.display.get_desktop_sizes()[0]
        except Exception:
            info = pygame.display.Info()
            dw, dh = info.current_w or W, info.current_h or H
        self.desktop = (dw, dh)
        if self.headless:
            self.disp = pygame.display.set_mode((W, H))
            self.vsync = False
            return
        if windowed:
            fit = min(1.0, dw * 0.96 / W, dh * 0.84 / H)         # the window must fit on the screen
            if fit < 1.0:
                self.manual, self.vsync = True, False
                self.disp = pygame.display.set_mode((int(W * fit), int(H * fit)), pygame.RESIZABLE)
                self.fill = self.make_fill(self.disp.get_size())
                return
        flags = pygame.SCALED | (pygame.RESIZABLE if windowed else pygame.FULLSCREEN | pygame.NOFRAME)
        aspect = dw / max(1, dh)
        size = (W, H)
        if not windowed:                              # extend the logical display so no black bars appear
            size = (max(W, int(round(H * aspect))), H) if aspect > W / H else (W, max(H, int(round(W / aspect))))
        try:
            self.disp = pygame.display.set_mode(size, flags, vsync=1)
            self.vsync = True
        except Exception:
            try:
                self.disp = pygame.display.set_mode(size, flags)
                self.vsync = False
            except Exception:
                self.manual = True
                self.disp = pygame.display.set_mode((0, 0) if not windowed else tuple(self.cfg["windowed_size"]),
                                                    pygame.FULLSCREEN if not windowed else pygame.RESIZABLE)
                self.vsync = False
        dsz = self.disp.get_size()
        if not self.manual:
            self.ox, self.oy = (dsz[0] - W) // 2, (dsz[1] - H) // 2
        self.fill = self.make_fill(dsz)

    def make_fill(self, size):
        s = pygame.Surface(size).convert()
        for y in range(0, size[1], 4):
            t = clamp((y - 0) / max(1, size[1]), 0, 1)
            pygame.draw.rect(s, (int(lerp(16, 6, t)), int(lerp(125, 52, t)), int(lerp(190, 112, t))), (0, y, size[0], 4))
        return s

    def to_norm(self, pos):
        if self.manual:
            dw, dh = self.disp.get_size()
            sc = min(dw / W, dh / H)
            x, y = (pos[0] - (dw - W * sc) / 2) / sc, (pos[1] - (dh - H * sc) / 2) / sc
        else:
            x, y = pos[0] - self.ox, pos[1] - self.oy
        return clamp(x / W, 0, 1), clamp(y / H, 0, 1)

    def present(self):
        if self.headless:
            self.disp.blit(self.canvas, (0, 0))
        elif self.manual:
            dw, dh = self.disp.get_size()
            sc = min(dw / W, dh / H)
            tw, th = int(W * sc), int(H * sc)
            self.disp.fill((6, 40, 90))
            self.disp.blit(pygame.transform.smoothscale(self.canvas, (tw, th)), ((dw - tw) // 2, (dh - th) // 2))
        else:
            if self.ox or self.oy:
                self.disp.blit(self.fill, (0, 0))
            self.disp.blit(self.canvas, (self.ox, self.oy))
        pygame.display.flip()

    # ---- helpers -----------------------------------------------------------------
    def level_params(self, cls=None):
        cls = str(int(cls if cls is not None else self.cfg["class_level"]))
        lvl = self.diff["class_map"].get(cls, "medium")
        return lvl, self.diff["levels"].get(lvl, DEFAULT_DIFFICULTY["levels"]["medium"])

    def save_settings(self):
        save_json("settings.json", self.cfg)

    def change(self, name, **kw):
        self.state_name = name
        self.state = self.states[name]
        self.state.enter(**kw)

    # ---- loop ----------------------------------------------------------------------
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_F3:
                self.debug = not self.debug
                VALID.enabled = self.debug or self.headless
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_q and (e.mod & pygame.KMOD_CTRL):
                self.running = False
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_F11 and not self.headless:
                self.cfg["fullscreen"] = not self.cfg["fullscreen"]       # F11: fullscreen <-> window
                self.init_display(not self.cfg["fullscreen"])
                pygame.mouse.set_visible(False)
            else:
                self.hub.on_event(e)
                self.state.handle_event(e)

    def frame(self, dt, draw=True):
        self.hub.update(dt)
        if self.audio.duck_until and time.time() >= self.audio.duck_until:
            self.audio.duck_until = 0.0
            self.audio.refresh()                                 # music back to normal level
        s = self.session
        self.bg.update(dt, (s.health.value / 100.0) if s and self.state_name in ("play", "pause", "quiz", "results") else 0.5)
        self.state.update(dt)
        if draw:
            VALID.reset()
            self.bg.draw(self.canvas)
            self.state.draw(self.canvas)
            if self.state_name not in ("play",):
                draw_pointer(self.canvas, self.ptr, self.bg.t)
            if VALID.enabled:
                self.issues = VALID.check()
            if self.debug:
                self.draw_debug()
            self.present()

    def draw_debug(self):
        en, VALID.enabled = VALID.enabled, False
        f = get_font("instr", 22)
        s = self.session
        lines = [f"FPS {self.fps:.0f} vsync={self.vsync} desktop={self.desktop[0]}x{self.desktop[1]}",
                 f"input={self.ptr.source} detected={self.ptr.detected} stab={self.ptr.stability:.2f} lidar={self.hub.lidar.connected}",
                 f"UI issues: {len(self.issues)} {self.issues[:2]}"]
        if s:
            lines.append(f"animals={len(s.animals)} waste={len(s.waste)} coral={len(s.corals)} haz={len(s.hazards)} level={s.level}")
        for i, l in enumerate(lines):
            self.canvas.blit(f.render(l, True, (255, 255, 120), (0, 0, 0)), (SAFE_MX, 110 + i * 26))
        VALID.enabled = en

    def run(self):
        self.audio.start_ambience()
        last = time.perf_counter()
        while self.running:
            now = time.perf_counter()
            dt = min(0.05, now - last)
            last = now
            self.handle_events()
            self.frame(dt)
            self.clock.tick(0 if self.vsync else 240)           # uncapped when vsync is active
            self.fps = self.clock.get_fps()
        self.save_settings()
        pygame.quit()


# =====================================================================================
# SELF TEST (headless QA)
# =====================================================================================
def selftest():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    app = App(headless=True, debug=True, sound=False)
    app.cfg["game_seconds"] = 70
    problems = []

    def check(tag):
        if app.issues:
            problems.append((tag, sorted(set(app.issues))[:4]))

    def run(n, tag, dt=1 / 30):
        for _ in range(n):
            app.frame(dt)
        check(tag)

    for name in ("menu", "instructions", "ready", "settings", "calibration"):
        app.change(name)
        run(60 if name == "ready" else 8, name)
    app.change("play")
    s = app.session
    app.hub.override = (W / 2, H / 2, False)
    run(10, "play-start")
    app.change("pause")
    run(3, "pause")
    app.change("play", resume=True)
    quizzes, bot_frames = 0, 0
    while app.state_name in ("play", "quiz") and bot_frames < 4000:
        bot_frames += 1
        if app.state_name == "quiz":
            q = app.state
            if bot_frames % 7 == 0 and not q.answered:
                b = next(b for b in q.buttons if b.label == q.q[1]) if random.random() < 0.7 else q.buttons[0]
                app.hub.override = (b.rect.centerx, b.rect.centery, True)
                quizzes += 1
            if q.answered:
                app.hub.override = (W / 2, H / 2, False)
            app.frame(1 / 30, draw=bot_frames % 20 == 0)
            if bot_frames % 20 == 0:
                check("quiz")
            if not q.answered:
                for _ in range(70):
                    app.frame(1 / 30, draw=False)
            continue
        s = app.session
        tg = [a for a in s.animals if a.state == "trapped"] + [w for w in s.waste if w.active] + [c for c in s.corals if not c.healthy]
        if tg:
            t = min(tg, key=lambda t: s.diver.pos.distance_to(t.pos))
            app.hub.override = (t.pos.x, t.pos.y, True)
        app.frame(1 / 30, draw=bot_frames % 25 == 0)
        if bot_frames % 25 == 0:
            check("play")
    app.hub.override = None
    s = app.session
    print(f"bot: frames={bot_frames} state={app.state_name} phase={s.phase} score={s.score.score} animals={s.score.animals} "
          f"waste={s.score.waste} coral={s.score.coral} hazards={s.score.hazards} missions={s.score.missions} "
          f"health={s.health.value:.0f} quizzes={quizzes}")
    if app.state_name == "results":
        run(40, "results")
    print("UI issues:", problems if problems else "NONE")
    ok = not problems and s.score.score > 0
    pygame.quit()
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="OCEAN RESCUE - 2D LiDAR floor game")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    App(windowed=a.windowed, debug=a.debug, sound=not a.no_sound).run()


if __name__ == "__main__":
    main()
