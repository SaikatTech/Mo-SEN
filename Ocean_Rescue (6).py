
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
    --skip-intro  go straight to the menu (no opening film)
    --debug       debug overlay + UI validator on (also F3 in game)
    --no-sound    disable audio
    --selftest    headless QA: renders every screen, plays a bot, validates UI

CONTROLS (simulators - same movement/interaction pipeline as LiDAR)
    W A S D / Arrows  move diver        Hover for 1.5 s to select (no click)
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
    Fonts are EMBEDDED in this file (single file). Optional override: fonts/ or assets/fonts/  Fredoka-Bold.ttf  Nunito-ExtraBold.ttf  Bungee-Regular.ttf  Poppins-SemiBold.ttf
                   Same font set as Lava Bridge: Fredoka = titles/banners, Bungee = scores/timer,
                   Nunito = buttons, Poppins = instructions.  System fonts are used if files are absent.
Everything is drawn procedurally in 2D, so the game runs with an empty assets folder.

Code sections mirror the planned module layout: config/helpers, text+ui_validator, sprites,
background/effects, audio, input (lidar/keyboard/mouse/tracker/calibration), gameplay
(diver/animal/waste/coral/hazard/interaction/mission/scoring/ocean_health/solo_mode),
ui screens, game manager.
"""
from __future__ import annotations

import argparse
import array
import base64
import io
import zlib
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
    "sim_auto_interact": False, "sim_click_selects": False, "quiz_enabled": True,
    "hold": {"menu": 1.5, "interact": 1.5, "settings": 1.5, "quiz": 1.5},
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
DISPLAY_FONTS = ("fredoka,fredokaone,arialrounded,arialblack,impact", True)   # Fredoka Bold: titles, banners
BUNGEE_FONTS = ("bungee,arialblack,impact", False)                            # Bungee: scores, timer
MENU_FONTS = ("nunito,trebuchetms,arialblack", True)                          # Nunito ExtraBold: buttons
TEXT_FONTS = ("poppins,trebuchetms,arialblack", True)                         # Poppins SemiBold: instructions
FONT_SPECS = {   # role: (font files looked up in assets/fonts or fonts, (system fallback chain, bold))
    "title": (("Fredoka-Bold.ttf",), DISPLAY_FONTS),
    "reward": (("Fredoka-Bold.ttf",), DISPLAY_FONTS),
    "score": (("Bungee-Regular.ttf",), BUNGEE_FONTS),
    "menu": (("Nunito-ExtraBold.ttf",), MENU_FONTS),
    "instr": (("Poppins-SemiBold.ttf",), TEXT_FONTS),
}
_fonts, _text_cache, _font_bytes = {}, {}, {}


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
        if f is None:                                            # embedded copy (single-file mode)
            for fn in files:
                if fn in EMBEDDED_FONTS:
                    try:
                        raw = _font_bytes.get(fn)
                        if raw is None:
                            raw = _font_bytes[fn] = zlib.decompress(base64.b64decode("".join(EMBEDDED_FONTS[fn])))
                        f = pygame.font.Font(io.BytesIO(raw), int(size))
                        break
                    except Exception:
                        f = None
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


def draw_text_centered(surf, text, role, size, center, max_w, color=WHITE, outline=None, shadow=2,
                       min_size=14, tag="", container=None, glow=None):
    font = fit_text_to_width(text, role, max_w, size, min_size)
    if outline is None:
        outline = auto_outline(font)
    s, pad = render_text(font, text, color, outline, shadow)
    core = pygame.Rect(0, 0, s.get_width() - 2 * pad, s.get_height() - 2 * pad)
    core.center = (int(center[0]), int(center[1]))
    if glow is None and role in ("title", "reward"):
        glow = mix((0, 0, 0), color, 0.5)
    if glow:
        add_glow(surf, core.center, max(core.w, core.h) * 0.6, glow, 0.6)
    _blit_core(surf, s, pad, core)
    cont = container or pygame.Rect(core.centerx - max_w // 2, core.y, max_w, core.h)
    VALID.add_text(core, cont, tag or text)
    return core


def draw_text_in_container(surf, text, role, size, rect, color=WHITE, align="center", valign="middle",
                           pad=8, min_size=14, outline=None, shadow=2, tag=""):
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
    if outline is None:
        outline = auto_outline(font)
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
                 pad=8, outline=None, shadow=2, alpha=255, tag="", glow=None):
    """Like draw_text_in_container (same fitting + UI validation) but the drawn text can be scaled,
    rotated and faded for pop / wobble animations.  The validator sees the unscaled text."""
    rect = pygame.Rect(rect)
    inner_w = rect.w - 2 * pad
    font = fit_text_to_width(text, role, inner_w, size)
    if outline is None:
        outline = auto_outline(font)
    s, p = render_text(font, text, color, outline, shadow)
    cw, ch = s.get_width() - 2 * p, s.get_height() - 2 * p
    x = rect.x + pad + (0 if align == "left" else (inner_w - cw) / 2 if align == "center" else inner_w - cw)
    core = pygame.Rect(int(x), int(rect.centery - ch / 2), cw, ch)
    VALID.add_text(core, rect, tag or text)
    if glow is None and role in ("title", "reward"):
        glow = mix((0, 0, 0), color, 0.5)
    if glow and alpha > 20:
        add_glow(surf, core.center, max(core.w, core.h) * 0.6 * max(scale, 0.2), glow, 0.6 * clamp(alpha / 255, 0, 1))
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


def mix(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return tuple(int(lerp(c1[i], c2[i], t)) for i in range(3))


def auto_outline(font):
    """Dark outline that scales with the font size (same rule as Lava Bridge)."""
    sz = font.get_height() / 1.2
    return max(2, int(sz * (0.055 if sz < 60 else 0.032)))


_glows, _ov = {}, {}


def add_glow(surf, center, radius, color, strength=1.0):
    """Soft additive glow (pre-built radial gradients, cached) - the Lava Bridge look."""
    q = int(clamp(strength, 0.0, 1.0) * 10 + 0.5)
    if q <= 0:
        return
    rq = max(8, int(radius) // 8 * 8)
    key = (rq, tuple(color[:3]), q)
    g = _glows.get(key)
    if g is None:
        g = pygame.Surface((rq * 2, rq * 2))
        steps = min(36, max(8, rq // 3))
        k = q / 10.0
        for i in range(steps):
            f = (i / steps) ** 2.2 * k
            pygame.draw.circle(g, tuple(int(ch * f) for ch in color[:3]), (rq, rq), int(rq * (1 - i / steps)))
        if len(_glows) > 600:
            _glows.clear()
        _glows[key] = g
    surf.blit(g, g.get_rect(center=(int(center[0]), int(center[1]))), special_flags=pygame.BLEND_RGB_ADD)


def vignette(surf):
    v = _ov.get("vig")
    if v is None:
        sm = pygame.Surface((48, 30), pygame.SRCALPHA)
        for y in range(30):
            for x in range(48):
                d = math.hypot((x / 47 - 0.5) * 1.25, (y / 29 - 0.5))
                sm.set_at((x, y), (2, 12, 30, int(150 * clamp((d - 0.35) / 0.5, 0, 1))))
        v = pygame.transform.smoothscale(sm, (W, H))
        _ov["vig"] = v
    surf.blit(v, (0, 0))


def hud_gradient(surf):
    v = _ov.get("hud")
    if v is None:
        hh = int(HUD_TOP * 1.35)
        v = pygame.Surface((W, hh), pygame.SRCALPHA)
        for y in range(hh):
            pygame.draw.line(v, (2, 14, 34, int(190 * (1 - y / hh) ** 1.3)), (0, y), (W, y))
        _ov["hud"] = v
    surf.blit(v, (0, 0))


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


def smooth(pts, n=8):
    """Closed Catmull-Rom curve through pts."""
    out = []
    for i in range(len(pts)):
        a, b, c, d = (pts[(i + j - 1) % len(pts)] for j in range(4))
        for s in range(n):
            u = s / n
            out.append(tuple(0.5 * (2 * b[k] + (c[k] - a[k]) * u + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * u * u
                             + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * u ** 3) for k in (0, 1)))
    return out


def blob(c, col, pts, edge=None):
    s = smooth(pts)
    c.poly(col, s)
    if edge:
        c.poly(edge, s, 1.2)


def spr_turtle(frame):
    c = Canvas(150, 150, 3)
    sw = math.sin(frame * math.pi / 2) * 9
    skin, dark, rnd = (118, 138, 92), (62, 74, 48), random.Random(7)
    for m in (-1, 1):
        def P(x, y):
            return (75 + m * x, y)
        front = [P(24, 46), P(48, 38 + sw), P(70, 52 + sw * 1.6), P(73, 74 + sw * 2), P(56, 60 + sw), P(30, 66)]
        rear = [P(20, 108), P(40, 118 - sw), P(42, 138 - sw), P(28, 134), P(13, 120)]
        for limb in (front, rear):
            blob(c, skin, limb, dark)
        for x, y in ((38, 50), (47, 49), (56, 54), (63, 62), (45, 57), (31, 124)):
            c.circle(dark, *P(x, y + (sw if x > 35 else -sw)), 3)
    blob(c, skin, [(75, 8), (86, 17), (85, 34), (75, 42), (65, 34), (64, 17)], dark)
    for x in (68, 82):
        c.circle((20, 20, 15), x, 21, 3)
        c.circle(WHITE, x - 1, 20, 1)
    for x, y in ((75, 16), (71, 29), (79, 29), (75, 35)):
        c.circle(dark, x, y, 2.5)
    blob(c, (92, 70, 40), [(75, 32), (104, 47), (114, 76), (103, 108), (75, 132), (47, 108), (36, 76), (46, 47)], (40, 30, 18))
    plates = [(75, 53, 15), (75, 79, 16), (75, 105, 14), (53, 64, 13), (97, 64, 13), (51, 91, 13), (99, 91, 13)]
    for x, y, r in plates:
        hexa = [(x + r * math.sin(i * math.pi / 3), y - r * math.cos(i * math.pi / 3)) for i in range(6)]
        c.poly((126, 100, 56), hexa)
        for _ in range(7):
            c.line((168, 136, 74), (x, y), (x + rnd.uniform(-r, r) * .7, y + rnd.uniform(-r, r) * .7), 1.5)
        c.poly((52, 38, 22), hexa, 1.5)
    return c.out()


def spr_dolphin(frame):
    c = Canvas(110, 190, 3)
    s = math.sin(frame * math.pi / 2) * 8
    back, mid, edge = (92, 110, 130), (130, 148, 166), (52, 66, 84)
    for m in (-1, 1):
        blob(c, back, [(55 + m * 22, 66), (55 + m * 44, 84), (55 + m * 50, 106), (55 + m * 35, 96), (55 + m * 22, 90)], edge)
        blob(c, back, [(55 + s, 160), (55 + s + m * 26, 172), (55 + s + m * 32, 188), (55 + s + m * 12, 181), (55 + s, 176)], edge)
    blob(c, mid, [(55, 2), (59, 20), (70, 34), (82, 66), (80, 100), (68, 140), (60 + s, 168), (50 + s, 168), (42, 140), (30, 100), (28, 66), (40, 34), (51, 20)], edge)
    blob(c, back, [(55, 22), (66, 46), (70, 80), (62, 130), (55 + s, 165), (48, 130), (40, 80), (44, 46)])
    blob(c, edge, [(55, 80), (60, 100), (58, 122), (55, 112), (52, 100)])
    c.ellipse(edge, 55, 36, 4, 2)
    c.line(edge, (46, 24), (64, 24), 1.5)
    for x in (39, 71):
        c.circle((15, 20, 28), x, 40, 3)
        c.circle(WHITE, x - 1, 39, 1)
    return c.out()


FISH_COLORS = [((255, 150, 40), (255, 255, 255)), ((70, 170, 255), (255, 230, 80)),
               ((255, 90, 140), (255, 255, 255)), ((120, 220, 120), (40, 110, 70))]


def spr_fish(frame, cols):
    c = Canvas(80, 80, 3)
    body, stripe = cols
    s = math.sin(frame * math.pi / 2) * 6
    dark = mix(body, (0, 0, 0), .55)
    blob(c, body, [(40, 56), (52 + s, 72), (46 + s, 78), (40 + s, 72), (34 + s, 78), (28 + s, 72)], dark)
    for m in (-1, 1):
        blob(c, mix(body, WHITE, .25), [(40 + m * 17, 30), (40 + m * 34, 40), (40 + m * 30, 50), (40 + m * 16, 42)], dark)
    blob(c, body, [(40, 4), (55, 14), (61, 32), (55, 50), (44, 64), (36, 64), (25, 50), (19, 32), (25, 14)], dark)
    for y, w in ((24, 19), (41, 19), (56, 10)):
        pts = [(40 - w, y), (40, y - 4), (40 + w, y), (40 + w - 2, y + 6), (40, y + 2), (40 - w + 2, y + 6)]
        blob(c, stripe, pts, dark)
    c.line(dark, (40, 28), (40, 52), 2)
    for x in (27, 53):
        c.circle(WHITE, x, 17, 5)
        c.circle((10, 10, 20), x, 16, 3.2)
        c.circle(WHITE, x - 1, 15, 1)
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
    c = Canvas(140, 140, 3)
    skin, dark, pale = (196, 86, 70), (128, 46, 44), (242, 180, 160)
    for i in range(8):
        a = i * math.pi / 4 + math.pi / 8
        pts = []
        for j in range(12):
            d = 16 + j * 4.6
            b = a + math.sin(j * .45 + frame * 1.57 + i * 2) * j * .045
            pts.append((70 + math.cos(b) * d, 70 + math.sin(b) * d))
        for j, q in enumerate(pts):
            c.circle(dark, q[0], q[1], 9 - j * .62)
        for j, q in enumerate(pts):
            c.circle(skin, q[0], q[1], 7.8 - j * .6)
        for q in pts[2:10:2]:
            c.circle(pale, q[0], q[1], 2)
    blob(c, skin, [(70, 36), (92, 48), (96, 74), (84, 94), (56, 94), (44, 74), (48, 48)], dark)
    rnd = random.Random(3)
    for _ in range(22):
        c.circle(mix(skin, dark, .5), 70 + rnd.uniform(-18, 18), 76 + rnd.uniform(-10, 14), rnd.uniform(1, 2.6))
    c.ellipse(mix(skin, WHITE, .25), 62, 50, 9, 6)
    for x in (57, 83):
        c.circle(dark, x, 64, 10)
        c.circle((250, 214, 90), x, 63, 8)
        c.ellipse((20, 10, 10), x, 63, 6, 3.5)
        c.circle(WHITE, x - 3, 60, 1.6)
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
    rope, light = (112, 82, 46), (214, 180, 112)
    for col, w in ((rope, 5), (light, 2)):
        for i in range(-200, 201, 34):
            for flip in (1, -1):
                pts = []
                for j in range(0, 201, 8):
                    x, y = (j + i if flip > 0 else i + 200 - j), j + math.sin(j / 11) * 3
                    if math.hypot(x - 100, y - 100) < 92:
                        pts.append((x, y))
                if len(pts) > 1:
                    c.thick(col, pts, w)
        c.circle(col, 100, 100, 93, w + 2)
    return c.out()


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
        name = "coral_medium_h0" if name == "coral" else name   # reef mission icon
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
        self.motes = [[rnd.uniform(0, W), rnd.uniform(0, H * 1.1), rnd.uniform(25, 70), rnd.randint(2, 4), rnd.uniform(0, 6.28)]
                      for _ in range(55)]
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
        for m in self.motes:
            m[1] -= m[2] * dt
            m[0] += math.sin(self.t * 1.3 + m[4]) * 18 * dt
            if m[1] < -20:
                m[0], m[1] = random.uniform(0, W), H + 20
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
        for mx, my, sp, sz, ph in self.motes:                       # rising glowing plankton (Lava Bridge embers)
            tw = 0.5 + 0.5 * math.sin(t * 3 + ph)
            al = (0.35 + 0.65 * tw) * clamp(1.3 - my / H * 0.8, 0, 1)
            add_glow(surf, (mx, my), 9 + sz * 3, (60, 170, 220), 0.55 * al)
            pygame.draw.circle(surf, mix((30, 90, 120), (210, 250, 255), al), (int(mx), int(my)), max(1, sz - 1))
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
                add_glow(surf, (x, y), 14 + s * 2, mix((0, 0, 0), col, 0.5 * f), 1.0)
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
            p.interact = p.detected                              # hovering is enough, no click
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
        add_glow(surf, self.pos, 110, (10, 70, 95), 0.7)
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
_face_cache = {}


def button_face(size, col):
    """Rounded gradient capsule (cached), the Lava Bridge button look."""
    key = (tuple(size), tuple(col))
    f = _face_cache.get(key)
    if f is None:
        w, h = size
        f = pygame.Surface(size, pygame.SRCALPHA)
        light = tuple(min(255, c + 55) for c in col)
        for x in range(w):
            pygame.draw.line(f, (*mix(col, light, x / max(1, w)), 255), (x, 0), (x, h))
        hi = pygame.Surface((w, h // 2), pygame.SRCALPHA)
        hi.fill((255, 255, 255, 38))
        f.blit(hi, (0, 0))
        mask = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=h // 2)
        f.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        _face_cache[key] = f
    return f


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
            add_glow(surf, r.center, r.w * 0.6, mix((0, 0, 0), col, 0.6), 0.95 if self.over else 0.45)
            pygame.draw.rect(surf, (255, 255, 255), r.inflate(8, 8), border_radius=r.h // 2 + 4)
            surf.blit(button_face(r.size, col), r.topleft)
            if self.progress > 0:
                clip = surf.get_clip()
                surf.set_clip(pygame.Rect(r.x, r.y, int(r.w * self.progress), r.h))
                surf.blit(button_face(r.size, (255, 225, 90)), r.topleft)
                surf.set_clip(clip)
            draw_text_in_container(surf, self.label, self.role, self.size, r, WHITE, pad=14, shadow=2, tag="btn:" + self.label)
        if self.progress > 0:
            draw_ring(surf, (ptr.x, ptr.y), 46, self.progress, YELLOW, 8)
        VALID.add(self.rect.inflate(16, 16) if self.over else self.rect, "button", self.label)


def draw_pointer(surf, ptr, t):
    if not ptr.detected:
        return
    x, y = int(ptr.x), int(ptr.y)
    add_glow(surf, (x, y), 60, (120, 100, 20), 0.8)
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


class IntroScreen(Screen):
    """Opening film (like the Lava Bridge intro): letterbox bars, fade in, friends swim past,
    flash, then the title pops in."""
    LENGTH = 6.5

    def enter(self, **kw):
        super().enter()
        self.t, self.flashed, self.bubbles = 0.0, False, []
        self.lock = 99.0
        self._dim = pygame.Surface((W, H))
        self._dim.fill((2, 12, 30))

    def handle_event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            self.app.change("menu")

    def update(self, dt):
        self.t += dt
        t = self.t
        if 0.8 < t < 3.0 and int(t * 20) != int((t - dt) * 20):
            x = lerp(-150, W + 150, (t - 0.8) / 2.2)
            self.bubbles.append([x - 70 + random.uniform(-10, 10), 520 + random.uniform(-20, 20), 1.0, random.randint(4, 9)])
        for b in self.bubbles:
            b[1] -= 60 * dt
            b[2] -= dt
        self.bubbles = [b for b in self.bubbles if b[2] > 0]
        if t >= 3.0 and not self.flashed:
            self.flashed = True
            self.app.shake = 10.0
            self.app.audio.play("mission")
        if t > self.LENGTH:
            self.app.change("menu")

    def draw(self, surf):
        t, bank = self.t, self.app.bank
        smooth = lambda x: clamp(x, 0, 1) ** 2 * (3 - 2 * clamp(x, 0, 1))
        for name, t0, dur, y, deg, x0, x1, sc in (("dolphin", 0.6, 2.2, 330, -90, -150, W + 150, 1.0),
                                                   ("diver", 0.8, 2.2, 520, -90, -150, W + 150, 1.6),
                                                   ("turtle", 1.2, 2.2, 760, 90, W + 150, -150, 1.3)):
            u = (t - t0) / dur
            if 0 <= u <= 1:
                x, yy = lerp(x0, x1, u), y + math.sin(t * 3 + x0) * 14
                fr = 1 + int(t * 10) % 4 if name == "diver" else int(t * 8) % 4
                surf.blit(bank.shadow(70), (int(x - 70 + 8), int(yy - 20 + 14)))
                add_glow(surf, (x, yy), 120, (10, 70, 95), 0.7)
                bank.blit_c(surf, bank.get(name, fr, sc), (x, yy), deg)
        for bx, by, life, r in self.bubbles:
            pygame.draw.circle(surf, (225, 248, 255), (int(bx), int(by)), r, 2)
        a = int(225 * (1 - ease_out(t / 2.4)))
        if a > 2:
            self._dim.set_alpha(a)
            surf.blit(self._dim, (0, 0))
        if t >= 3.0:
            p = ease_out((t - 3.0) / 0.55)
            draw_text_fx(surf, "OCEAN RESCUE", "title", 168, pygame.Rect(W // 2 - 650, 140, 1300, 220), (255, 226, 150),
                         "center", scale=lerp(1.5, 1.0, p), alpha=255 * p, outline=7, shadow=5, tag="intro_title",
                         glow=(200, 110, 20))
        if t >= 3.6:
            draw_text_fx(surf, "BECOME AN OCEAN HERO!", "reward", 62, pygame.Rect(W // 2 - 550, 335, 1100, 120), WHITE,
                         "center", alpha=255 * clamp((t - 3.6) / 0.7, 0, 1), outline=3, tag="intro_sub")
        if 3.0 <= t < 3.55:
            fl = pygame.Surface((W, H))
            fl.fill((235, 250, 255))
            fl.set_alpha(int(235 * (1 - (t - 3.0) / 0.55)))
            surf.blit(fl, (0, 0))
        bars = int(H * 0.09 * smooth((t - 0.2) / 1.0))
        if bars > 0:
            pygame.draw.rect(surf, (0, 0, 0), (0, 0, W, bars))
            pygame.draw.rect(surf, (0, 0, 0), (0, H - bars, W, bars))
        fade = max(1 - clamp(t / 0.8, 0, 1), clamp((t - (self.LENGTH - 0.8)) / 0.8, 0, 1))
        if fade > 0:
            f = pygame.Surface((W, H))
            f.set_alpha(int(255 * fade))
            surf.blit(f, (0, 0))


class MenuScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button((W // 2 - 270, 560, 540, 170), "PLAY", lambda: app.change("story"), 90)]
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
        draw_text_centered(surf, "OCEAN RESCUE", "title", 168, (W // 2, 250 + int(math.sin(t * 1.5) * 6)), 1300, mix((255, 170, 50), (255, 226, 130), 0.5 + 0.5 * math.sin(t * 2.2)), outline=7, shadow=5, tag="title",
                           glow=(200, 110, 20))
        draw_text_centered(surf, "BECOME AN OCEAN HERO!", "reward", 62, (W // 2, 395), 1100, WHITE, outline=3, tag="subtitle")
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
        draw_text_centered(surf, "CALIBRATION", "title", 96, (W // 2, 84), 900, YELLOW, outline=5, tag="calib")
        draw_text_centered(surf, "WALK TO EVERY EDGE OF THE FLOOR", "reward", 44, (W // 2, 200), 1300, WHITE, tag="calib_hint")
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
        if not self.cfg.get("hover_15"):                       # update older saved settings once
            self.cfg.update(hover_15=True, sim_click_selects=False, hold=dict(DEFAULT_SETTINGS["hold"]))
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
        self.shake = self.flash = 0.0
        self.states = {"intro": IntroScreen(self), "menu": MenuScreen(self), "story": StoryMode(self),
                       "settings": SettingsScreen(self), "calibration": CalibrationScreen(self)}
        self.state, self.state_name = None, ""
        self.change("intro")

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
        self.shake = max(0.0, self.shake - dt * 30)
        self.flash = max(0.0, self.flash - dt * 1.6)
        if self.audio.duck_until and time.time() >= self.audio.duck_until:
            self.audio.duck_until = 0.0
            self.audio.refresh()                                 # music back to normal level
        s = self.session
        self.bg.update(dt, (s.health.value / 100.0) if s and self.state_name in ("play", "pause", "quiz", "results") else 0.5)
        self.state.update(dt)
        # arrow pointer on every menu screen; hidden during play and when the LiDAR floor is in use
        pygame.mouse.set_visible(self.state_name not in ("play", "story") and not self.hub.lidar.connected)
        if draw:
            VALID.reset()
            self.bg.draw(self.canvas)
            vignette(self.canvas)
            self.state.draw(self.canvas)
            if self.flash > 0:
                fl = pygame.Surface((W, H))
                fl.fill((255, 140, 60))
                fl.set_alpha(int(110 * self.flash))
                self.canvas.blit(fl, (0, 0))
            if self.shake > 0.5:
                snap = self.canvas.copy()
                self.canvas.fill((6, 40, 90))
                self.canvas.blit(snap, (int(random.uniform(-self.shake, self.shake)), int(random.uniform(-self.shake, self.shake))))
            if self.state_name not in ("play", "story"):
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
# STORY MODE: Baby Turtle's Way Home
# =====================================================================================
STORY_STEPS = ["opening", "net", "litter", "friends", "shells", "door", "reef", "shark", "current", "home"]
STORY_LINES = {   # optional voice recording per key: assets/sounds/story/<key>.wav
    "opening": "Tiko loves swimming with Mummy.", "wave": "Oh no! A big wave took Tiko away!",
    "net": "Tiko is stuck! Stand on the knots.", "litter": "Let's clean the sea!", "friends": "Help our friends get free!",
    "shells": "Oh no! Octopus lost his shells. Can you find five?", "door": "Watch the pearls, then step in the same order.",
    "reef": "The reef is grey. Stand on the corals!", "shark": "Shhh! The shark is sleeping. Walk slowly.",
    "current": "The water is pushing! Follow the bubbles.", "home": "There is Mummy! Swim to her.",
    "party": "Hooray! Pop the bubbles!", "end": "The End"}
STORY_ICONS = {"net": "net", "litter": "bottle", "friends": "fish0", "shells": "shell", "door": "pearl",
               "reef": "coral_small_h0", "shark": "shark", "current": "bubbles", "home": "turtle"}
PEARLS = [((255, 90, 90), "circle", (480, 760)), ((255, 220, 60), "star", (800, 450)), ((90, 220, 120), "square", (1120, 760))]
PATH = [V2(220 + i * 19.5, 610 + 210 * math.sin(i / 60 * math.pi * 3)) for i in range(61)]


def draw_shell(s, p, r):
    pts = [(p[0], p[1] + r * .6)] + [(p[0] + r * math.cos(a), p[1] - r * .7 * math.sin(a)) for a in [math.pi * i / 8 for i in range(9)]]
    pygame.draw.polygon(s, (255, 190, 170), pts)
    for q in pts[1:]:
        pygame.draw.line(s, (210, 120, 120), pts[0], q, 3)


def draw_shark(s, p, k, awake):
    """Side view, facing left."""
    def P(pts):
        return [(p[0] + x * k, p[1] + y * k) for x, y in pts]
    def shape(col, pts, curve=True):
        q = P(smooth(pts) if curve else pts)
        pygame.draw.polygon(s, col, q)
        pygame.draw.polygon(s, (50, 66, 84), q, max(1, int(3 * k)))
    grey = (104, 126, 146)
    shape(grey, [(170, -8), (290, -105), (262, -6), (278, 66), (170, 14)], False)
    shape(grey, [(-50, -55), (35, -148), (52, -130), (75, -48)], False)
    shape(grey, [(-250, 4), (-180, -44), (-60, -74), (60, -62), (185, -12), (190, 10), (80, 56), (-60, 76), (-180, 52)])
    pygame.draw.polygon(s, (232, 240, 244), P(smooth([(-240, 12), (-120, 24), (20, 28), (175, 8), (80, 52), (-60, 72), (-180, 48)])))
    shape(grey, [(-70, 32), (30, 112), (48, 100), (0, 30)], False)
    for i in range(5):
        pygame.draw.arc(s, (56, 74, 92), (p[0] + (-108 + i * 17) * k, p[1] - 28 * k, 20 * k, 52 * k), 2.0, 4.3, max(1, int(4 * k)))
    eye = (int(p[0] - 178 * k), int(p[1] - 14 * k))
    if awake:
        pygame.draw.circle(s, WHITE, eye, int(13 * k))
        pygame.draw.circle(s, (12, 16, 24), eye, int(8 * k))
        pygame.draw.ellipse(s, (110, 40, 52), (p[0] - 232 * k, p[1] + 10 * k, 72 * k, 56 * k))   # big yawn
    else:
        pygame.draw.arc(s, (20, 28, 40), (eye[0] - 14 * k, eye[1] - 14 * k, 28 * k, 24 * k), math.pi, 2 * math.pi, max(2, int(5 * k)))
        pygame.draw.arc(s, (20, 28, 40), (p[0] - 238 * k, p[1] - 6 * k, 96 * k, 34 * k), math.pi, 2 * math.pi, max(2, int(4 * k)))


class StoryMode(Screen):
    def enter(self, **kw):
        super().enter()
        a = self.app.audio
        if a.ok:
            for i, f in enumerate((523, 587, 659, 784, 880)):
                a.sounds[f"note{i}"] = a._tone([(f, f, .35)], .4)
        a.start_ambience()
        self.diver = Diver(self.app.bank)
        self.t = 0.0
        self.friends, self.trail, self.k = [], [], -1
        self.next_scene()

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            self.app.change("menu")

    def say(self, key):
        self.line = key
        a = self.app.audio
        if a.ok:
            p = os.path.join(ASSETS, "sounds", "story", f"{key}.wav")
            if f"say_{key}" not in a.sounds and os.path.exists(p):
                a.sounds[f"say_{key}"] = pygame.mixer.Sound(p)
            a.play(f"say_{key}" if f"say_{key}" in a.sounds else "select")

    def next_scene(self):
        self.k += 1
        self.scene = sc = STORY_STEPS[self.k]
        self.st = self.idle = self.wait = self.done = 0.0
        self.got, self.hold, self.on = set(), {}, None
        self.say(sc)
        spots = {"net": [(600, 480), (1000, 480), (800, 750)],
                 "litter": [(300, 420), (650, 760), (850, 400), (1100, 700), (1350, 450)],
                 "friends": [(350, 700), (800, 420), (1250, 700)],
                 "shells": [(280, 500), (550, 780), (800, 450), (1060, 780), (1330, 500)],
                 "reef": [(280, 760), (540, 520), (800, 780), (1060, 520), (1320, 760)]}
        self.spots = [V2(p) for p in spots.get(sc, [])]
        if sc == "door":
            self.round, self.mistakes = 0, 0
            self.new_round()
        elif sc == "shark":
            self.ready, self.awake, self.wakes, self.hist, self.smooth = False, 0.0, 0, [], None
        elif sc == "current":
            self.p = 0.0
        elif sc == "home":
            self.phase, self.pt = "swim", 0.0
            self.bubbles = [V2(230 + i % 5 * 285, 480 + i // 5 * 260) for i in range(10)]

    def new_round(self):
        self.seq = random.sample(range(3), 2 + self.round)
        self.replay()

    def replay(self):
        self.show, self.step, self.lit = 0.0, 0, -1

    def progress(self, sound):
        self.idle = 0.0
        self.app.audio.play(sound)

    def touch(self, key, pos, r, dt, need=1.5):
        """True once the child has stood on a spot for `need` seconds."""
        ptr = self.app.ptr
        if ptr.detected and (self.diver.pos.distance_to(pos) < r):
            self.hold[key] = self.hold.get(key, 0) + dt
            if self.hold[key] >= need:
                self.hold[key] = 0
                return True
        else:
            self.hold[key] = 0
        return False

    def finish_scene(self, delay=1.5):
        if not self.done:
            self.done = delay
            self.progress("correct")

    def goal(self):
        """Where the child should go next (used for the hint and the self-test)."""
        sc = self.scene
        left = [p for i, p in enumerate(self.spots) if i not in self.got]
        if left:
            return min(left, key=self.diver.pos.distance_to)
        if sc == "door" and self.lit < 0 and self.step < len(self.seq) and self.show > self.show_len():
            return V2(PEARLS[self.seq[self.step]][2])
        if sc == "shark":
            return V2(1380, 420) if self.ready else V2(220, 420)
        if sc == "current":
            return PATH[min(60, int(self.p) + 4)]
        if sc == "home":
            if self.phase == "swim":
                return V2(1250, 600)
            if self.phase == "party" and self.bubbles:
                return self.bubbles[0]
        return None

    def show_len(self):
        return len(self.seq) * (1.4 if self.mistakes >= 2 else 0.9)

    def update(self, dt):
        ptr = self.app.ptr
        self.t += dt
        self.st += dt
        self.idle += dt
        self.wait = max(0, self.wait - dt)
        sc = self.scene
        target = V2(ptr.pos)
        if sc == "current":
            target += V2(0, 30 * math.sin(self.t * 1.3))            # weak push
        self.diver.update(dt, target, ptr.detected, False, ptr.tol)
        self.trail = [V2(self.diver.pos)] + self.trail[:60]
        if self.done:
            self.done -= dt
            if self.done <= 0:
                self.next_scene()
            return
        if self.idle > 5 and sc != "opening":
            self.idle = 0.0
            self.say(self.line)
            self.hint = self.t + 3
        if sc == "opening":
            if self.st > 4 and self.line == "opening":
                self.say("wave")
                self.app.audio.play("warning")
            if self.st > 8:
                self.next_scene()
        elif sc in ("net", "litter", "friends", "shells", "reef"):
            for i, p in enumerate(self.spots):
                if i not in self.got and self.touch(i, p, 130, dt):
                    self.got.add(i)
                    self.num_at, self.num_pos = self.t, p
                    self.progress(f"note{len(self.got) - 1}" if sc == "shells" else "coral" if sc == "reef" else "collect")
                    if sc == "friends":
                        self.friends.append(("fish0", "octopus", "dolphin")[i])
            if len(self.got) == len(self.spots):
                self.finish_scene(5.0 if sc == "shells" else 2.0)
        elif sc == "door":
            self.door_update(dt)
        elif sc == "shark":
            self.shark_update(dt)
        elif sc == "current":
            near = self.diver.pos.distance_to(PATH[min(60, int(self.p) + 3)]) < 170
            if ptr.detected:
                self.p = min(60, self.p + dt * (12 if near else 1.0))   # off the path is only slower
                if near:
                    self.idle = 0.0
            if self.p >= 60:
                self.finish_scene()
        elif sc == "home":
            self.pt += dt
            if self.phase == "swim" and self.touch("mum", V2(1250, 600), 170, dt):
                self.phase, self.pt = "hug", 0.0
                self.progress("victory")
            elif self.phase == "hug" and self.pt > 4:
                self.phase, self.pt = "party", 0.0
                self.say("party")
            elif self.phase == "party":
                for b in list(self.bubbles):
                    if self.touch(f"b{b.x},{b.y}", b, 120, dt):
                        self.bubbles.remove(b)
                        self.progress("bubble")
                if not self.bubbles or self.pt > 40:
                    self.phase, self.pt = "end", 0.0
                    self.say("end")
            elif self.phase == "end" and self.pt > 8:
                self.app.change("menu")

    def door_update(self, dt):
        was = self.show
        self.show += dt
        if self.show <= self.show_len():                       # pearls light up one by one
            gap = self.show_len() / len(self.seq)
            i = min(len(self.seq) - 1, int(self.show / gap))
            lit = self.seq[i] if self.show % gap < gap * .7 else -1
            if lit >= 0 and lit != self.lit:
                self.app.audio.play(f"note{lit * 2}")
            self.lit, self.idle = lit, 0.0
            return
        self.lit = -1
        here = next((i for i, p in enumerate(PEARLS) if self.diver.pos.distance_to(p[2]) < 130), None)
        for i in range(3):
            if i != here:
                self.hold[f"pearl{i}"] = 0
        if was <= self.show_len():
            self.on = here                                     # must step off before it counts
        if here is not None and (here != self.on or here == self.seq[self.step]):
            if not self.touch(f"pearl{here}", V2(PEARLS[here][2]), 130, dt):
                return
            if here == self.seq[self.step]:
                self.step += 1
                self.progress(f"note{here * 2}")
                if self.step == len(self.seq):
                    if self.round:
                        self.finish_scene(2.5)
                    else:
                        self.round = 1
                        self.mistakes = 0
                        self.new_round()
            else:                                              # giggly clam, then watch again
                self.mistakes += 1
                self.wait = 1.2
                self.progress("wrong")
                self.replay()
                self.show = -1.2
        self.on = here

    def shark_update(self, dt):
        ptr, raw = self.app.ptr, V2(self.app.ptr.pos)
        if self.awake > 0 or not ptr.detected:
            self.awake = max(0, self.awake - dt)
            self.hist, self.smooth = [], None
            return
        self.smooth = raw if self.smooth is None else self.smooth.lerp(raw, min(1, dt * 6))   # ignore jitter
        self.hist = [(t, p) for t, p in self.hist if self.t - t < 0.6] + [(self.t, V2(self.smooth))]
        dist = self.hist[0][1].distance_to(self.smooth)
        fast = dist > 60 and dist / 0.6 > 420 + 120 * self.wakes
        if not self.ready:
            if self.touch("start", V2(220, 420), 140, dt):
                self.ready, self.hist = True, [(self.t, V2(self.smooth))]
                self.progress("select")
        elif fast and 420 < self.diver.pos.x < 1180:
            self.ready, self.awake = False, 2.5
            self.wakes += 1
            self.progress("wrong")
        elif self.diver.pos.x > 420:
            self.idle = 0.0 if dist > 20 else self.idle
            if self.touch("goal", V2(1380, 420), 140, dt):
                self.finish_scene()

    def sprite(self, surf, name, pos, scale=1.0, flip=False):
        img = self.app.bank.get(name, int(self.t * 6) % 4, scale)
        surf.blit(pygame.transform.flip(img, True, False) if flip else img, img.get_rect(center=(int(pos[0]), int(pos[1]))))

    def marker(self, surf, pos, r, key):
        pygame.draw.circle(surf, WHITE, (int(pos[0]), int(pos[1])), r, 6)
        if self.hold.get(key):
            draw_ring(surf, pos, r + 14, min(1, self.hold[key] / 1.5))

    def pearl(self, surf, i, pos, r, glow):
        col, shape, _ = PEARLS[i]
        if glow:
            add_glow(surf, pos, r * 2.2, col, 1.0)
        pygame.draw.circle(surf, col if glow else mix(col, (40, 60, 90), .45), pos, r)
        if shape == "star":
            pygame.draw.polygon(surf, WHITE, star_pts(pos[0], pos[1], r * .6, r * .28))
        elif shape == "square":
            pygame.draw.rect(surf, WHITE, (pos[0] - r * .4, pos[1] - r * .4, r * .8, r * .8))
        else:
            pygame.draw.circle(surf, WHITE, pos, int(r * .45))

    def draw(self, surf):
        sc, t, bank = self.scene, self.t, self.app.bank
        if sc == "opening":
            away = max(0, self.st - 4)
            self.sprite(surf, "turtle", (600 + self.st * 40, 560), 2.0)
            self.sprite(surf, "turtle", (800 + self.st * 40 - away * 280, 650 + math.sin(t * 3) * 20 - away * 60), 1.0)
            if away:
                x = 1800 - away * 550
                for i in range(12):
                    pygame.draw.circle(surf, (150, 220, 255), (int(x + math.sin(t * 4 + i) * 40), 250 + i * 65), 70, 12)
        elif sc == "net":
            self.sprite(surf, "turtle", (800, 580), 1.6)
            if len(self.got) < 3:
                self.sprite(surf, "trap_net", (800, 580), 2.4)
        elif sc == "shells":
            self.sprite(surf, "octopus", (800, 640), 1.7)
        elif sc == "door":
            opened = 130 if self.done else 0
            wob = math.sin(t * 30) * 15 if self.wait else 0
            for sign in (-1, 1):
                hx, hy = 1520 + wob, 560 + sign * (12 + opened)
                rim = [(hx - (250 + 16 * (i % 2)) * math.cos(a), hy + sign * 160 * math.sin(a)) for i, a in enumerate(math.pi / 2 * j / 12 for j in range(13))]
                pygame.draw.polygon(surf, (178, 150, 128), [(hx, hy)] + rim)
                pygame.draw.lines(surf, (96, 72, 66), False, rim, 7)
                for q in rim[1::2]:
                    pygame.draw.line(surf, (128, 100, 88), (hx, hy), q, 6)
                pygame.draw.line(surf, (116, 70, 150), (hx - 250, hy), (hx, hy), 16)
            if self.wait:
                pygame.draw.ellipse(surf, (255, 110, 140), (1330 + wob, 490, 80, 130))   # silly tongue
        for i, p in enumerate(self.spots):
            got = i in self.got
            if sc == "litter" and not got:
                self.sprite(surf, ("wrapper", "bottle", "bag", "container", "fishline")[i], p, 1.8)
            elif sc == "friends" and not got:
                self.sprite(surf, ("fish0", "octopus", "dolphin")[i], p, 1.2)
                pygame.draw.circle(surf, (170, 230, 255), p, 125, 5)
            elif sc == "reef":
                self.sprite(surf, f"coral_large_{'h' if got else 'd'}{i % 3}", p, 1.2)
            elif sc == "shells":
                if got:
                    a = t * 3 + i * 1.26
                    q = V2(800 + 190 * math.cos(a), 430 + 110 * math.sin(a)) if self.done and self.done < 4 else p
                    draw_shell(surf, q, 60)
                else:
                    for j in range(-3, 4):
                        pts = [(p.x + j * 22 + math.sin(t * 4 + j + h) * 12, p.y + 60 - h * 28) for h in range(5)]
                        pygame.draw.lines(surf, (60, 190, 110), False, pts, 14)
            if not got and sc != "shells":
                self.marker(surf, p, 105, i)
        if sc == "shells" and self.got and t - self.num_at < 1.5:
            draw_text_centered(surf, str(len(self.got)), "title", 180, (int(self.num_pos.x), max(390, int(self.num_pos.y) - 100)), 300, YELLOW, outline=7)
        if sc == "door" and not self.done:
            for i, (_, _, p) in enumerate(PEARLS):
                glow = self.lit == i or (self.mistakes >= 2 and self.lit < 0 and self.show > self.show_len() and i == self.seq[self.step] and int(t * 3) % 2 == 0)
                self.pearl(surf, i, p, 105 if self.lit == i else 90, glow)
                if self.hold.get(f"pearl{i}"):
                    draw_ring(surf, p, 120, min(1, self.hold[f"pearl{i}"] / 1.5))
        elif sc == "shark":
            draw_shark(surf, (800, 720 + math.sin(t * 2) * 6), 1.5, self.awake > 0)
            if not self.awake:
                for i in range(3):
                    draw_text_centered(surf, "z", "title", 50 + i * 22, (600 + i * 60, 560 - i * 55), 100, WHITE, outline=3)
            for key, p in (("start", (220, 420)), ("goal", (1380, 420))):
                if (key == "goal") == self.ready:
                    self.marker(surf, p, 120, key)
                    pygame.draw.polygon(surf, YELLOW, star_pts(p[0], p[1], 60, 28))
        elif sc == "current":
            for i, p in enumerate(PATH):
                pygame.draw.circle(surf, YELLOW if i <= self.p else (170, 230, 255), (int(p.x), int(p.y + math.sin(t * 3 + i) * 5)), 24 if i % 2 else 34, 5)
            pygame.draw.polygon(surf, YELLOW, star_pts(PATH[-1].x, PATH[-1].y, 70, 32))
        elif sc == "home":
            self.sprite(surf, "turtle", (1270, 600), 2.2, True)
            if self.phase != "swim":
                for i in range(6):
                    x, y = 1100 + i * 60, 520 - (t * 70 + i * 50) % 220
                    pygame.draw.circle(surf, PEARLS[0][0], (x - 12, int(y)), 15)
                    pygame.draw.circle(surf, PEARLS[0][0], (x + 12, int(y)), 15)
                    pygame.draw.polygon(surf, PEARLS[0][0], [(x - 26, y + 5), (x + 26, y + 5), (x, y + 34)])
            if self.phase == "swim" and self.hold.get("mum"):
                draw_ring(surf, (1250, 600), 180, min(1, self.hold["mum"] / 1.5))
            if self.phase == "party":
                for b in self.bubbles:
                    pygame.draw.circle(surf, (190, 240, 255), (int(b.x), int(b.y + math.sin(t * 3 + b.x) * 10)), 75, 7)
                    if self.hold.get(f"b{b.x},{b.y}"):
                        draw_ring(surf, b, 90, min(1, self.hold[f"b{b.x},{b.y}"] / 1.5))
        for i, name in enumerate(self.friends):                 # friends follow the diver
            if sc != "home" or self.phase == "swim":
                self.sprite(surf, name, self.trail[min(len(self.trail) - 1, 18 * (i + 1))] + V2(0, 50), .9 if name == "fish0" else .65)
        if sc not in ("opening", "net"):                        # Tiko swims with the child
            pos = V2(1100, 650) if sc == "home" and self.phase != "swim" else self.trail[min(len(self.trail) - 1, 10)] + V2(-60, -40)
            self.sprite(surf, "turtle", pos, .8)
        if sc != "opening":
            self.diver.draw(surf, bank)
        g = self.goal()
        if g is not None and getattr(self, "hint", 0) > t:
            y = g.y - 170 + math.sin(t * 8) * 20
            draw_ring(surf, g, 140 + math.sin(t * 8) * 15, 1.0, back=False)
            pygame.draw.polygon(surf, YELLOW, [(g.x - 45, y), (g.x + 45, y), (g.x, y + 65)])
        self.draw_row(surf)
        pill(surf, (200, 160, 1200, 100))
        draw_text_centered(surf, STORY_LINES[self.line], "title", 50, (800, 210), 1140, WHITE, outline=3, tag="story-line")

    def draw_row(self, surf):
        for i, key in enumerate(STORY_STEPS[1:], 1):
            c = (240 + (i - 1) * 140, 95)
            pygame.draw.circle(surf, (40, 150, 90) if i < self.k else (6, 30, 66), c, 48)
            pygame.draw.circle(surf, YELLOW if i == self.k else WHITE, c, 48, 8 if i == self.k else 3)
            icon = STORY_ICONS[key]
            if icon == "net":
                for d in (-20, 0, 20):
                    pygame.draw.line(surf, (230, 196, 128), (c[0] - 28 + d // 2, c[1] - 28 - d // 2), (c[0] + 28 + d // 2, c[1] + 28 - d // 2), 4)
                    pygame.draw.line(surf, (230, 196, 128), (c[0] + 28 + d // 2, c[1] - 28 + d // 2), (c[0] - 28 + d // 2, c[1] + 28 + d // 2), 4)
            elif icon == "shell":
                draw_shell(surf, c, 30)
            elif icon == "pearl":
                self.pearl(surf, 1, c, 28, True)
            elif icon == "shark":
                draw_shark(surf, (c[0] - 4, c[1] + 4), .15, False)
            elif icon == "bubbles":
                for dx, dy, r in ((-16, 12, 10), (0, -2, 14), (18, -18, 8)):
                    pygame.draw.circle(surf, WHITE, (c[0] + dx, c[1] + dy), r, 3)
            else:
                img = bank_fit = self.app.bank.fit(icon, 0, 70)
                surf.blit(img, bank_fit.get_rect(center=c))


# =====================================================================================
# SELF TEST (headless QA)
# =====================================================================================
def selftest():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    app = App(headless=True, debug=True, sound=False)
    problems = []

    def check(tag):
        if app.issues:
            problems.append((tag, sorted(set(app.issues))[:4]))

    def run(n, tag, dt=1 / 30):
        for _ in range(n):
            app.frame(dt)
        check(tag)

    for name in ("intro", "menu", "settings", "calibration"):
        app.change(name)
        run(8, name)
        if name == "intro":
            run(120, "intro-late")
    app.change("story")
    s, pos, frames, seen = app.state, V2(800, 600), 0, []
    woke = missed = False
    while app.state_name == "story" and frames < 30 * 600:
        frames += 1
        if not seen or seen[-1] != s.scene:
            seen.append(s.scene)
        g, speed = s.goal(), 250
        if s.scene == "shark" and s.ready and not woke and pos.x > 450:
            speed = 1500                                   # deliberately rush once
        woke = woke or (s.scene == "shark" and s.wakes > 0)
        if s.scene == "door" and g is not None and not missed:
            g = V2(PEARLS[(s.seq[s.step] + 1) % 3][2])       # deliberately miss once
        missed = missed or (s.scene == "door" and s.mistakes > 0)
        if g is not None and g.distance_to(pos) > 1:
            pos += (g - pos).normalize() * min(speed / 30, g.distance_to(pos))
        app.hub.override = (pos.x, pos.y, True)
        app.frame(1 / 30, draw=frames % 15 == 0)
        if frames % 15 == 0:
            check("story-" + s.scene)
    story_ok = seen == STORY_STEPS and app.state_name == "menu" and woke and missed
    print(f"story bot: ok={story_ok} seconds={frames / 30:.0f} woke={woke} missed={missed} scenes={seen}")
    print("UI issues:", problems if problems else "NONE")
    ok = story_ok and not problems
    pygame.quit()
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="OCEAN RESCUE - 2D LiDAR floor game")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--no-sound", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--skip-intro", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    app = App(windowed=a.windowed, debug=a.debug, sound=not a.no_sound)
    if a.skip_intro:
        app.change("menu")
    app.run()


# Fonts embedded so this is a single file (Fredoka, Nunito, Bungee, Poppins - SIL Open Font License)
EMBEDDED_FONTS = {
    "Bungee-Regular.ttf": (
        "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"
        "offRh+gjdBKdQufQ1+gb9C36Af2KLtIKmqW1tI42ge1wO7oTbf7fPPss6ljzpOwWrEwT4P9Iqg50xQJqNbWBOkd9R11EhagV6j6IDgN1n8OaVBwt0BV0DT2F"
        "nk0vodfSm+htoP3OMgyMiwBI9TCQhBUgV0/CyHiTOcqcYb5mfoUe6i0rk82RLZXtlD0l+5fslOwLuUs+Sr5Evla+Sb5VvlN+Wv6V/BcFozAonAq/IldRqJih"
        "2KE4rfhK8QvLsL3ZMraKvZN9kH2MfZt9n21XapVxSkHZXdlHWa6sVk5SzlQuUu5R/qDqrSpTVakmqmaoPlBz6gR1qjpfXaRuVreqV6hvUr+tYTQ1mjWaWzRv"
        "an7WurWjtOu1B7Xf69J0Y3WNunm6Zbp1ujt0n+p+0AX1ffSz9Iv1a/Qb9Vv1O/VP6182yAxGg9cw1LDQcL3hr4Z7DA8b9ho+NJwzXDaqjGZjqXGO8T7jaU7N"
        "WTkPl8n15BZza7iN3FZuJ9du4kwJplRTvqnItNT0Ck/zPfhafhN/hP/FLJjrzTebz1gSLbmWcssES4vlXsvrlk+sjLXMepP1vK3K9nWcOq5/3KS4lXH3x70U"
        "95s92z7cfqP9GfunjgGOLY7zzgTnYuctzt3OZ50HnT/GO+KL4pfE743/Z/znCfIEZ0JhwraEL109XNe5HnDtcr3kOpVoTuyROCRxSeKuxI8Tg2AXTkm6J+lo"
        "Urs70d3TPcO9x/0T2MAlntWe9zzfJNuTByc/kPy1YBXGC7cLh7xZ3oXeQz6Zb5rved9X/kH+Xf69/hf8r/nf9X/oP+P/wv+D/2KKLEWXYk1JTBmQMjlleco9"
        "KY+kPJ2KUvWpztSU1PzUhanbUl9L/TqNT+uXNi3t9rSX0oLpfdPnpW9PP5ahyRiX8WjGpcwhmX/PsmQtzjrVbWq377svzWayH84ZnPND7ubc3/Jq857PT8vf"
        "nP9bQXPB+4E5PdQ9tvcs6vlbr7/3ntonkfzP7NO7T1Wf6X1W99nS560+v/T19q3uu6jvPX1f7Hu2n7lfab9F/Xb1e77fO/1O9fuuUFuYUlhSOKlwceHGwp2F"
        "rxR+2Z/r36P/xP5r+z/Z/4P+l4vSisYU3VD096I3ij4vVhanFBcXjy9eWLypeHfx68XtxRcHWAZ0GzBhwE0DnhvwWYmuJLektmQl/H+x5O2SD0rOlnxb8vvA"
        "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"
    ),
    "Fredoka-Bold.ttf": (
        "eNq0vQecHMWxMD49s7OzeSfspM1pZvPuxd3T3Um6U87plBOSQCCTo4QBI7INONs4gzHi2QaDwQYbHMA4wnMOgLHBxgn7mWCewSCwuN2vumd2b+8kwXv/7/tL"
        "v76Z6Z3trq6urtTVtRSiKIqHPw6KWrxg4SL5E+5vUNT7fgy19y9es3oitZaqU9T7r6Ko2l8WT2yY95+upyIU9dA+iqIvXT1R6zu4cuQ3FIXeBe/vmlg/vv5f"
        "mafh8+/8FzyPnXjG7rPPePKKOymKy1IU89lTdp93Nu4N2v8eXF2nnP72kz/53l9C2/7zKerA+fv27j4pfpB6Cdrzwef1fVDB3UI/Dc8L4Dm774zzLzzvB/ot"
        "8Azts6Onn3Xi7sRjs1dQlOdRgOfmM3ZfeDbaSf0ZPgf4qOSZu8/Yyz578ESKugred7z77LPOO/8DZ7AmRV0L/TlXnn3u3rP3Od99NXwfj5ejMC5oat7g8y98"
        "/oTg6CsUw+BxUI+ufOoJfP3b4j+4Wpe0OMcG5q/w6IR3rX/wPeanrRD0cU7rkqbHsYG01PUPrcY18Pcd0MtJgOvpnzPw7KBj9DcpFgC4jt4MdcutK4ynD5W7"
        "X76Mcp01RlHL2s/nnXfSXuohKnlkuQUD8zfqDahOkX7/BW0CJqD1BNVHPwzX4xRHufUyvZuK0weoACnvo6L0f1MhehtlHlX2QvkZlaGvo6LUi7i0/gjlbiif"
        "gXIbLVFBegOVp2dBnx+iPEwB2rrJLr+AtmeWv1IavjKvwf0EtLuTyjMBuN8O93HKS8pl0OYh+P7M8gQVYu6h3PSXKBd9KaZKu2yE7+NSge8dpzCr4PMiFUeH"
        "KR39jdLhPkgPACwqXGcUdIhi6TS83w/jPUJlqBfg+gLM1wutO6HcDOUX1LOtS4AkMqgB5Z5Wi1EBvjrgFJcqfPc4hTkTrjEqTEfg/QTlQXcDTP8JfUKhV1JR"
        "dCfloYegjZllHMb9R8pJh6GMdZUUtIfLcxTLPAlwvwLlJii/pVj0IsC4Ffr5E9zfRAXQx8h8i9PKPkrFBX2bYnChV8NzV6Feo1JoNoz9tdYzAGsACkfvp3L0"
        "ufD5udbn8NkP6CQ841KkfKT4KD8pW6D/66D+OrutuykJF/piqMNlHoyrCnDgMgo0iEsV5mUYYB0mdKGSIsI9Lt+F+2OVL9plEGC8GMZfh3fhns7B2GHuaDfc"
        "e+Aagyvco38CbM9TKfpJKM8DTZQoGn0O6m+jAtRzsI5weYryoocoGVUB9qeg/mkqSP0OrnDPZCgdxhOlXoc5ewr6eJLy4Ho0B8qjrUn6a60W+ntrEj0H1w9B"
        "n3GY348DHQIzQ3sBB3vhuscuC6CNBYDjp4E7P0QpUCTcL7TnxzDQ74XvXk/50ElQ9gHNvA9g+Db083zrMLMC2r4fygjg1A3v3gD3UBg/tHsxvPdDgPERaP9Z"
        "eIYC65RFH4Z39sPYvk75mDuoBn0+1O8HDvIs1Eeh3Wfgs0fh+gA8LwaaWAzf+SWsmTLA9ne4/zvQb42KMl4q6jgH2qcAP1YpQlkNZbTruWg/93e9p9lcK9VV"
        "V7FLDQqs6lYTrhNQ1kLx2fXjUK6EMg9KA4pOOF7nO9TJ9vvkXTpAVVAQykNUDdbypeihVpPupSaAvtaiHYDLXVCfgPc2U1eiJdQ81E/apAmXpqgQ4dX46mA+"
        "CNfN1BjMkQZtz4K+7qBaqBfNQxNoN7oQXYo+SD9M/45xMC7Gx+TZb7LfYr/DPsw+y/4rGUqGk/FkOmkme5LDyQXJ25N3pNJp8Qh9pH5k9MicI+NHFhxZ3mqR"
        "kfRQw9TN1Beh5XG0Du2Clt8BLf+AfoKhGCfjYXLs3eyD7Leh5Z+zLyelpJaMJpOk5VldLaMjxSND0PLYkflHFpGW32fJj1bGuja/C/f7mpe35UpTOHIGvh7Z"
        "S1H/fvoPv7Rq/3DPH577wwN/uPoPu/+w7emnfz/JHsS17CkdSYhl1/nUGwgkEboXfRXdD9f7yUdfRQ+hR9CPyf2P0U/h70/JfZOmaSd11D/0Gg2aAq3QGvA3"
        "ivo59VtYW39EHhQG+fY69V/U36k/oAD1OPUX6jHqT9SvqSdQCIlIgtVxBOBww9rzAa1LMFcypVDAW6kYlQB8poH6ykBVVcBsL2g3DWoIZm+Ueh40hxeQRv0N"
        "1t0cahG1mFpKLafWAO2sA5rbQm2ltlE7qJ3ULmofdSp1GnU6dRZ1NnUBtZ86QF1IXUw9ixjqOaRQv6CeRC7kQ27kRw6qieZRLepq6l9IRRRagWgkUz+lfoYW"
        "Ip2apH6PVlI/oa6hXqF+BKvyx8BJWKA1BrQEB+gXLspLicBfeEqgwrAeNKBtP6wPE+RPlspTBuKpHDVI9cE6GgAqKVFnwiqYCzS5AFbFfGohtQRW3gpqJbUK"
        "5mUDtZHaBHrDCaCB7Kb2wLo4EQnUXpitc6hzqfOot1Nvoy6i4tR2qkCdAhR9BjWbugQtRfPRMrQKLUeLUA31oD5URw00gKqoggaBJvupR1ERRYFXvpO6nnoP"
        "UNUHqA9RH6E+Rn2c+iR1I/Vp6jPUIepW6rPU56jbqC/AGvkidTf1Jeoe6ivUfdQDoO29TP2D+m/qn9SLiEVO4Hf3U1+jvk59g3oXdS11HfVu6r3U+6kPUh+m"
        "Pkp9gvoUdROshVuoz1O3U3dSd1Ffpu6lvkp9k3qQugEUVtS6+m7HezDxyDDOjTDGM2FE18C3/wJwX4tuQN9HP6fdtEyn6Ao9iz6N/j7DMGmmygwzi5h1zHuY"
        "h5kXHEXHeY4vOO5z/NMxybpZmU2x57EH2R85kXO28xrnz7g+bg53GneIu4v7Bvcw9ysX5Vrpus71ddcPXL90O92ie7v7FPe57ne43+X+kPsmT9VziecRz6+8"
        "Ke/7vb/2/sn7gvc1H+Nb5Pu87xl/2D/Lv8C/xr/df4r/Fv/vAu7AisAXAi8G/h2sBYeDC4NrgtuCdwe/wffyl/E/ExLCNuE+4TtiRjxFvF38iviQ+CPxcbEl"
        "LZaulb4iPST9SJoMuUKXyTn5U/Ln5XuVqnJQeUmdpe5V71G/pf5I/bUW0Uxtv3a5drf2DW1Sd+t5vV+fo1+sX6N/XT8cZsKpcDm8JXxS+Nbw3eHnw4cj1cjl"
        "kfdE7og8E/nvaDSaj54RvTP6tRgdC8RWxz4c+3TspVgzXowPxq+LfyT+mfiX4g/Ff5zwJbTEhsTViV8m68kzkj9PhVOrUvemmulU+s6MkXk488/saPbj5P8t"
        "2buyP8n+1dCMBca1xseNHxpHzHXmbea3zCdz0dz1uTtyP849m3flzfyC/EX5uwvewkmFDxQeLPyg8MtiT3F28azihcWriu8vPlh8rmSUFpY+W+4pf6n818qp"
        "laera6pfrv6+OlkbrJ1V+0HPWM/Nvb29n+/z9Z3X97N+Z3+2f1//Z/t/N+AdGB5418AjAy8MRgb3Df6ovrJ+Yv1d9ScbQmN949TG+xrfbTzReGNIHMoP7Rg6"
        "b+jg0A1D3xz6xyzPrNys+bMOzLp51g9n/XM4Nrx++Nzh24b/NPzs8EvD/x5hRnwj8khsxBypjtRH5owsGrlo5IqR60Y+OPKJkVtGbh/58sjXYYX3UTn0Av1R"
        "stKpA0JKMFJCqg99o3kRWtu8K0efPfn+QcwUacrR+hv9XfoeWPsgU/cqipNzmjmGcTpzpllvSPV6f5+iqEyjX6W/HKSjiZ4B9fbPawO1RIwOHvHVdDERdr20"
        "4j9W7I8Xk7wq9KLtzUM1QQ0mi3HapcX8mtD0fupTFEgE0hPzUadJJByHeoB3PNipv7lT3wd88ZFj1FeAM07V39qprwFPmKr/a6d+ENbu4536d3fq68Cd7qXo"
        "1sutZx1x+l7g0YMUtTBtmoMCcsLg8bgRjDsFA5dDTmcmJfe3bzNyp9Zo9Mv0hFbUm4fUcklWA7yMHvOlZPRhpRgJ5+Xm3+9QC5FwUfsC0uS8Hi0qk+X3vtul"
        "l3Q0t3lZmBe0WD6r0aw/4DKr5ZxrhStXqZiu5W4TX6698UY8O/HWa/RKgDECMoTaRGAcANDa8HBxWga1MNffV68PDlSZTCZtDg7gz+fQgwNmJvN2aAqaf3b2"
        "riEu6BU0H8rMWVP5+Ps4TWI9fsHjz6eNos/l4xxy4u2uSEmlHQD9yJ5ZUs4Q5N7+cM/E7Mx9rBoJSF6wT0qFFO0K+lUeS+JA6wX6VPrrwMUBe1VmcGAOQ2iF"
        "gMYBhtJmrkpn0gFaDsVpDGKDUJP9QoBGF+Z27V7b27tm955C/6peZyjj9YYyApAMp5iJ8Ox6OlOfrYezMZ837BfSktebCXHVVZJe33jh6hXnrx/Q9YjDnwj7"
        "o8Fo2Odl/V6pML/WM68guXmXyxeNCTGfHvc5ohpQQaC1DEMLVOAhVDAEGqoHMBwFDF8OGA6B7J7CsNrfB6gNBeg2bk1A5oGS6QFk3rH40t2Nxu6DS1etrayo"
        "VFZU17hglmkWEIfqJ1y6eOlluxv3VZZXqysq0G8I2n+EvtdhUr7F2Kb/i3Mr4M5sHYZ5vQeka6fPt6K3y2EqC4PoTCCqSFFtPv81Nasopnofkq0ad6Sk0OxA"
        "DiCEN7dwybyZcm6xngAO0iPzGRh/wF5988mqsepv7tT3ASc4Vn0FJPZU/a2d+hqsnkfsEa2AEaXeckTwd2osYTyWF+5XDVkx1Ptc5sxRpPJm0vkVQC2muAxQ"
        "3C30t0D/wBQHFD6HPibFOZ1ySFEIxQ1mMDBkzcCE2nR35ZKDexpDJ16xLLlscVjO+LySKXjVkDNdC9dWVXtWV8VM2r9MTIaUtHBXPsn1FPQ5i6Xhk69ZsfTg"
        "7oZPFwNJzRflo7rX5/B7K6t6eif6aSe7kUvmckknipjyT6Ijsl9wA//F9HUm4EUAnSrX5jMDFluVBcBF6qgaaTAl06K1cqsG/G02uh7iyOHCSMILFZA3+Qa+"
        "znhGQWC5CPo+TP2K9N3FO9q9HOhq08K63cARjO1Wq/XH1mHEE36tWBTTOhHz69bdUD9GKMOq72vtwJTR+gzUb+iqr7TOJ/W3ARSPE4qx6mutiwjFBFsvgIy6"
        "B/RMgK5K95J5slkE5hfAwroADtD/VVxQ0/2KIApJPpTyOwIKz0ckjztXLRvu/JITJC2pBWISn5JEUQswXrdXjolom1qNR0tK82ODOxbnodd86+/0HPrboN/O"
        "wIkMXWNS4jgVC0EQBDlMqld20PRFNV/UC3T6e9832EK8mFXumo646x7WQz7NGMo+8n1jJK355PDD78GoRFQfrI0ijFQ9ah46y+I9nW7+JWVULSN1t9wcdaZy"
        "ZorDEsEDbV0EbfkpAyQ7Flf1hoEBd3LMcdo+JWN63XIGxY2shwulPj+zq0mvnDMN9xqXnDEMT/O2Y/aMqek1xk9/Gaya6aNQpYxkLURCV2TBCbDM8E0uh6v2"
        "l0mPiZif+5nzpx4hFrFAgL8XOPh4JJLgHee7TMJGHUoh4vK5mq8it9fntAk6DCCh6KfZEM9Lzpuaf4YaC6LD9BUAUWY6RKo0jdAxV0AdMHKVctL/bxCyhPCr"
        "6YyvOYnnsajSnJIPK0LzbpSAm/ZS8vJoY/NZuAHeR/ojmkTS1iRWYE0CZMvzoEN9A2zBXDdnsiRIjsjiKUGIzlh6cFdjcOc7FsO1PnjCxSvSoxU9XBlJpUcq"
        "YbiGGnsuX7riqpOGGnuuXLHsihOH7ovUxg1jrDcS6R0zsnCliDx73tam0jY/X0+0Kav+5k59H9hmjxyjvgKW2VT9rZ36GliejwDf0loP0D+h/0bGNPjWo+JM"
        "EytNeP2AEoUOHHeM1vVjVUFC5VBvuTcgNx8L1d58zMZYT+QXSqlAn1cMKFq5NPmhYmAKB+/uwF4Hm9Oaj8PMs7BGCmC1UguJakIfT7zW2+pcv5DBQ1EUtHXR"
        "hdv6B7ZfuJDuV4sRUNyaz92FZWxJvROELamZ/MkpJ5cW5PML3I6hEy5auPSyPQ2LnldYl9W0k1zvQevo6vJqeXkVr90MyIKFAJc+nft0dA0iG6UpheNSa5k8"
        "bG5e3de3enPuNHg43Z8Oh1LyaR0ZkBjbNW9819zELsz3z/Uno3JKgr7y0Ncy6CsOWJjJ6Y7b4RSzO/1N+8Srpd0vjfsNdfoNtJ5lHLAWYqBXY3vC4qR4FXYT"
        "kJNjZxAQ/bOSJ6FkC9Ghwp56N/UIfPMHM6jnpmijnFB8Yjae7qab/IqMPpNsgJIzrX/QGwjWM9hHdzTeOYIGA8PZAAJ2Ilt9npqB/zQ3r+qLDC7v+YzLRBdU"
        "BuL3//ySkFdpfvJMt64EQ6nQ6dOmo7pmvDewGx60tD//7/DnQNFH8zkhKmMUAd/ygh7D0w+C/4SsK2JxWMLHVuTpXNVBlBaAUCU47NKk1TiDoUbB2RvqUSbk"
        "lnWwP0JaWomk+XRjQSpkpjT/7NMW9C6qaEzKGYkPmy4+EvGEAu7k4Fgq0meqfau3SPFC2qHn85rCampE8kdkQQoIAZeWKNXTYC7wisTES/mSV3MGvZyXd8uq"
        "z+dxR8vjtfFtDR1WHxkFcwhWX5Wsvv7Wq7ZcP0yfAxo12JPjnYU2JRk6ChltSGlVzUjXuYxq2eSuFzOqmhXpe51JkDjOZl0B5bCgoP8ErQp0QIvfP0+/E1o2"
        "bH7UxeZt1E1TGNCaFeetwppk1XQpjT5zKGGx/fzq80OzT7pwBGkqJmWt+ffUkv7c4hqKKrlwFITe30YPnDhK+D30R3hsr81jZxMea9Xf3KnvAx/fI8eor9i8"
        "16q/tVNfA16NMYVtg+/DWlGJXphjbDKQJFsTASscnZmqel+QpGqykvTddJM/WY338aEXPDWXrtPucr8ioniieTG6OhGnBa23PHlYiWLvJMjqW6HlqqVxWk1j"
        "UW1LanIDWhbH2HKagRuUTmZ5+t6gPJAuRr371jHBbNo0Asy6fd5IOZ2NI889NFSlTR7t3Il4wxVOsLSjr1fw0sl08+eo5Enq0aSr+SjqS6UcPn+smJp8wxkP"
        "J1IMGmj+hE3FgT+4QP+6HXZPgtje2ouZAwLRgQeMFIW1TG+izWBbnL48UjDVZjGFcpFCTkGPp+nJa/IojR5XzUIkT6eaRSVX4LWgFKYdmeGsHpQik0eMRjbb"
        "MGg2IgX17HBm8o2wFMS2f+sV+hL6IbClqXGMXLlNkoNtxKv4L72k7Ao/bFHNw1FfKVHOCldfL2XK9K3xhtl8/C6ib4MoKOaGojKnRx9/PKZhC4u0T6hllk0t"
        "RUItVv3NnfoKNUJmPwD1S4CaLYsJ676oszZAWGEmiTqS6m3mIDwq31PKMawL7cePzWcfV4jp5x3MB1QXupwzygB0HT80D7qMkmX5kX7IOh211in4fB+BmQi2"
        "XqeD6GWQnX2EShr9mBa6zKqMOaVE5doywjau0L2VEgqwsZ5MZWLcNOetq6RrMdaLSpUK6FXGr6SEJCVDwBnlNBeXOFUqLNnW17t1cSGkufRoBGTqN0CJ+0oo"
        "JYXIa/AylugEJvo3AOscvAOOesyp2ic6tX2vH6u2Ik7VPtWprY13ahm+Uzt40rFaqAfxLkyg9Q9mDB0B3W4zeOKpCYyKjtzKZOIMFg8dPwYhoRxZRTbHZlSL"
        "V3POdM4caMyhWWBNbdxhsdfo2KitxMigqg3Py4xsHIo0Kj9leBV8GYau+MW418nN3tlbWDJbEwfWztm8rWfrHHBzqCE3LSZ1jxAMcOmFUSMbbKxAo6d6/X5V"
        "4FNa81dCIqa53bEs2FABHR0JRuVQJGCOLogPzXcHfRzn4RTVp3mTeVFIacByV68qDCdp1ulmk0WZYT1cNlVqpANx+Xcej09wC5EHnN6gm3GyrNsl8Bg/2CcV"
        "gX1xCeTpgMWJG9j101YMpxMK1616cAJwtIHeJVUFIbW6qKc8Mc80xycWYgJIhQgxfKBici5wgWWdiMtxpaXbenu2LioUF2/t6du+uHAvfofQDLz/FSAjukR8"
        "CMrknWEN1pTeegn9Ab3ehmumhwCTd7d7oL/tkCJugURh2xrQebblzaGsK5TxeLNZXgupQiiNQQtIHhTQ/UJWkdlojMkMB1Lje8bHdo+leIn1gRcqIjS8AS/o"
        "SXIa+nIF9Gi4khNpSQRK01tjGC7wAi0mlDZ0IcZkEDDpm8Lkpi4VSVWORqUKMmKaZfOqtfYmyj2LqipCSnVxGNaRlJQxitL35fMcmyV2jsEVFm/v69m6uFhY"
        "tLWnd9vS0r0dLGJEamF6AnstC+rkY8TXQoP+/w86Qb8Ouz7LCL90clyc4cDZOIVWFQifa3tMG13mu0IYKTOTZZwi+h1uoW9JWWCZ0uItfZVtK6qVpRvyiRov"
        "ltSQV5IDoaDT61MkjvPGBG9IcgleUZkdNKIhQ5MzcsSgn/PKSlAxTzjrovHezQvM7Pydw0Pb5mU9Lj3nj/KwZnwhJch7JcGj+FXZ6WJ1PkhP3h7IxMHQlTNq"
        "PB2gCO97nnahJmgSvW1KsbQta4lj7wMztcSZrgWMksv3jcUXXbJmzuZGeKj8mEM3FSWty4JLjPs4Z+/2D58d8AfDopaVQr2rt5dWX7ggP2dRfNYor/pZl4vV"
        "NL/qiedl1Ovz+UW3FCN8CKAhXG+5xfWiVKf2iU5t34vHqq24pmqf6tTWGniUbOtVdBNEZUTwHret99qWOmFcoE8KZHiNdlUuQ6bxXrCUtf7VDYUYO5zHybhy"
        "n7rgOixtCurBK9PhpAdLoe8mF44YoL3BkqVhq7g5C15Ah1mQnUXTw9D5aqlE+GmWdqBXQM4MtjXeNqW03TxdSltuup1wtOBxZ5bOMYNBXhOC4LyIBMOSz1Es"
        "lbNcZdnmheW1oPaPry2VZ6UC+ljGkkJSEnjGU1LSEENpHvoQAn41IaJPxcPhgtI8OLJ9bupP+UVbemubFxay87Y1Vpw5cncoKYbga0kJvIC2p0GFlVo8ypZq"
        "XzvKhAUrhyv227zMcAX702Mnj2JFN+fi43Kk6nAZbsy+yph9FdSvBmLzz11yq0I2DA4pCTGt3IudHNhmPEw9AT0L3Z7VKRbAtDUGewbf0enSmpf2Pe4MLbLU"
        "BSJ66TLUWLxzyptC/QK9dGxv4f43awtTIAvevwFCw+stGn4n9iHeCbWzCbWut32FWylcfzPUr++qr7TOI/W/ABiahI6tVmoQjEdDTJxB/ZT+NdAx+FcWd0Y8"
        "00EoWZsfRHUqy3mgVcWlqUGXWS4bXHXZ5v39hjkA5UmXUSkabpaP6+iykKnDe83LR3fMTTIU/tzoHzBtbzN6HVZPtsuO7UzzVMcNW1/l0M8MNhvJmeGLu1G/"
        "QSsW1ByTXfup1IgZFQT1vAb2Z8HUV9qe/AlVCOrFgexiq9fDqA96jRJ5wHSPMN5Zui9VF/bEA1YHiPV6/DFZjrtdWmVpA33DbnZtUHAhLgNKIPYbAm4Poy9D"
        "u35MwzP9hsfrZ20s4fXKBsonkh6XnK4dq9tJl4LdhsR7aLqbt70JFNY6egP9C6IfptGYnOuxBbXNnmYuJ+dxaiyyrFYKQjAGtvdAifeag6mRiRJxw3BemRdk"
        "t3XvgZGFOOLqU9BioPxMjpWjMihN4N0YPXftIYvZHdISfCAR6Twlg8AE/gMTOSKaTxg05tqMFeJUOdPmWMcG80KLHAqGB4HY0Qs1uW9FfxjIBNR1IaEqKdFl"
        "uDBcS5W8Lsd1xhmM60Fz4fb6rRaxHFKTgphU8BOsNQIHWT07Lb1Vpojn5R90ErVAu09P136OpZYhrbpzda249IT6sguX9KzaUQvmYrKpK1klaorGwt2jjV1L"
        "i4svXDZ3z4LMfcFsQs+GZEOLZ4OW3w16Imt9l7XWc1O1T3Rq+/59rNqKNFX7VKe2Ng9HCAdae6D2WoitEUEyg9dxPNcgPkUwfcBIbKiwCBtvNbAffqo3VKsk"
        "dcbXPBmQ2feJnlDluuMPFt26bG/BH+JjZmzyHKlWOHnZSUX/u/9nGJgaVZ234H+O2WPPwBLMwd5qFtj/lebxJlOGzpumlfzSEc6GpmklHzo14PNpAp/W33R2"
        "v967ZkplWegNeVnOVlkShRDqt00CrLuGWxlagrUgAX8E3XXvdCugW+tXBQWcjDOnqXyUFfBXcAKBBZupemi3eX6XScDkF26esgK2zDf/EM4rNDjpI1Jo8m5w"
        "E6Hrus0Ciuy6GeBhewagI3T0JtDZW24zwSscDV4xw3HZYjHjcmX2W9DJyWNB93uQJ4zf8l698RJsJaB3TQOPgT2cDM0Q3GUwdAfeQu8HuWY2hK4tln++qd5/"
        "L+gYiNMMFaQeZzDm/C1Tmv/mhfnbuzX/5n5Qgeg1AcEVySuTfwRgKcLnDqPPoteO1nYsNo39j7YpFaC7+VvZcPF8ohRxRxIRoZSReM7tC+qSx9onQ4uA6Wox"
        "l1PURMbFh6W+RSzLchBZ8F1bAwm2/oG+jiZxpOUme2V01EQS35DDvvxutyhmtRaabL+o88nowvGim/dxkl9Mpw1Zkvyg9ItqOSP37FwopDMZ0aAVn+7nzaLs"
        "E1xBPSWFG9XoOaJfTysePS54PEEp6HK5PJzT5eRUs54bWJR1uPwufhaok6LIup1ev8vJOITkUGXDZqJ9A9z0k8ANTifcoP+Hlqz7DT2X/j62+KZjMUT8uMSJ"
        "i/emphS4dhgHJgaLAGwN/QJYGoNnb1p4Qo+W0FI9PSmlsqAiFNRErz8S4uMxn8vDJqq1hByWuaBfikpul5HDztO71p1USc6uVEZMzS3o8eL8/vK8suJg2Ag4"
        "gTM+v1sMepRovm7ke+Iaz4KeH9T45mJCB2SvER2iP2nZDzM9rlNawtH2A6oOrurXMUWYLsbpcYFhGS2+Ps2AcGsgAtFVak7HzqBrvUGXw5XOAx2hV6cbEB25"
        "+y8sdwkUHYW3bcdP1Vh+ZnhH7QGLHvVMzEm7iNNXSClKUnTZ+36VlMEzAtAqh4XsIUtZucUWspZW3LwPsBBUVRcr6URmWVIXS72zLalXpqbJYqu2r3Ws2oo2"
        "VftUp7ZGND536yW6TiOIKZzyAlu+yLYPOBkteL+k8NVaXdm5U61XawH5S958ANjU2tKwogb6Hn98wKeqI4XmXYoCLTpb/6L/SjMQhUooDzdpt2lrWZ3G27u0"
        "4P54Lpnh2atdKBKrjvjrNQefiaeyIlPtERqVYlK8huXTiWRacFarrkDSF0570eJoLuoNCfkbLvfEdT3huezqMvCVwVzzG760rqT4iy+WkyKmIyfsFIRALvJY"
        "MyG+hO5AK9Z2/lqb7iDo6+i5cFDQmt9WzVxYD4oKmmsMNPfpuZyK5qpiIBI2DR0+FYLo1+G8qTUfBN+XFs6Dg3h+hjF1sA2bD6hmHr4rqGgeuIoJDBDnDzjx"
        "4yiETcBQpQ5+G22UP9DLyy/LPX09gvRKqDfxj7CnVOuP3PK4MliikzUxpPQVJ5+sSS+hffnBSMxfeAXm1GoXU8WFFlX0U53aJzq1lYQVMXWYyMwpj29jpseX"
        "61jn+4xBf+Ch05RiFPRQVDMGA75vvNOyFt11Q0z577AU8QFDynjvIMFjHNFMoA/Ciy62eNGruGewzoAinoQYY4sXDXKWraQOTnMIYHXVktlH13fWONDolJab"
        "nqogToNUNJ6Wp1wHbh/rr4TEnE/rI1U4TsnL9qmED9BZn5uwCE7VvGJfwJXDYuJ5utRTK9HmlG8BnI9FiOFGuWlVBYfFJmj0ImYr8EWErHuQsDBe5gEy3tOp"
        "S/5/HHPqLQ3y/wdYoa9oW5McWK5d9/9v0IXlxAILsOY3QW2h89GibHsGCpE29fw3YHPT/xyTnaCajmSwePWUz/x/RDtVWSn7LM1iwAKpn/V5iDiR5+7oc8Eq"
        "FHvfknA2WFJmLWNZgsz+IM9ZwqZ365yDHbIhXoxX6Yvp34Kfdg05sTcB57La9Y911W/D9RBZekkrgX5FPwp7ywWIiV9vx3eR0U/fjQQVcwZhoOO8SfwY098M"
        "gzMjmFQ9HgcH4zK48roM1u3MMnHHNKvwMahx3nQYPsaujuWb9rc/Byr5IxBNPCe5Uxl0kaWVNi9bddYIgyJF2XqGv5OU5RTxplJTb41uH0vCa+QF6y9FIiZf"
        "h0i/J8FDMWRHfjLH0gpSM7wKipJpj+fFwrzelIBw3KvpolmvO5UXQ4XmQ+ZIMeK3uBqNHOGEP5jg+FTveAF9k3iblOY4BA4gMZ9K5KVAomd+eeoDl4ux6m16"
        "/T3oLRvt+eii1zZd9uFr//+STqc+QIV523stgrW0HG9BlsELTSh1EGCKFpQBoNQIodR5O3rwYuar/jbxumtbxw5a9LreIs7VCE0cl0zJ20CmUzXY3ofTElfQ"
        "N0MsUs3eabdBHlQtsd4encrV69yUTUHsm7npiNMZTadTsjOalUsraz0rSuGMzIooOeEP+f3gio8FVPpmOc7/nU+GwjG3X/YNbuipTQwEJI6Ph/8roPgCqj8u"
        "+xQ/8T7Arux19I2wrwssY2IGBeeIFWv1/dOBTYMDm/oHN/b3b6iryXhYSSRRun8j1Az0b6wPbOy7JqnpsaSqJrElJ7ZepE+m14FXMgrnT2DHOG3pCO0tYydL"
        "4tRVUGWMHOg3xFsA6gxdMmqJQPPWgBg0jEoiiLYHpGDTV44zzl2fWM6KZVRYvoQLVUqlCMtV3KleTyTOo08IZiUcRTGxeQrclbxGWUZzVjefDGUD3937TwU0"
        "Zr9RUm9S0wbmCmLrSgwbyNp3Ei9mlvp860lSH5tWb3TqX5xWX6B+2eoB3KlArxvoZRAzU2tTLI6MmQpdbXuWUl3agkWg6NZyzh2M11Ir1RKWI8vXXLDShIjR"
        "W/Aj2FzXWCEOcBZD/nxhJCeCngA+p8L6g5sOwRvWEya3HN4ptuEA+K4nukPhrDfwaSGwAr4G5zIT+DQdiSYAM8wyXBpYj4R1BHue4EiECBriVpzjaKgBB9oI"
        "y5jRHQ6PpisxX8CPGDrVC6eU5q8uyp60q9R8Jt4To5lwPtrb01tPIDWXzdXcek7+UqxRidCcO6XXkhEg++rqU0Yf6604HGzKGCoh5JcjieAeraeU1fEs2PAB"
        "1O+xoO5/w8ZpA3CK6WaKHjt4s2IlVcyYz7dRtc9C1Ymwa36fK4c+2I2c5l7Y8kdnCc1PQii/jakGwdT7rD73vNLVp20vtb2AXfNoL9KU9VnX3gF6qmK6w43y"
        "+yxg3nPqdfOBs5/bHaOLp7CxMGWBtfQj5x+yXr3BkpY3WFG7XZB9wKaxx1uvAE9MkX2EZcf27l8yIxYYfcrWB06yW8Xe/TK9DOTfh9aT8f4F6KX1DGnzv6Gv"
        "DxEsmD89w4q+Qx+HnkJwjozY8Tmi6atOJ97DBDphpuEDz8YzmWyQZXjOE4zeJgZdHoZ3Fb5sEfSvbALmI0l+Q273CdkgV5k9PkvYXC2iT86gXw56vp1A+RGB"
        "QPlXF4w8BxjZCfBMixJtzHDW4uWGMXGl1d6tay5YYRIlgiyu5VaEKPqkUoii/PrLyOJpL6nmdzQS5avCHhzup3gMKxWEfG4mJXA4RGloxRmL0lawycDQSB+N"
        "skmfairQmWf5WaNMec3bIFTpwMhdFha+uGb5snVm2Rr2indtHTtrokrmnPQM8/Bxe87/CbUw53DazZ7zA0dRXPecPw1zfa815ffa0d8/sL4LuPykReH/cRYZ"
        "42lwvg1zqnYk+1F8CmMRfREjLlFL7bJodCfhSsYNcCwG9U9nQ00I7IySMZCWYQw3Wv2d/Sfoz9d6Ds5nLsOcfxPhODlz6hSJHbc4Y30BVl8d2xDRIdLW5wkm"
        "lUDYEyopxkBkpPc8NafAOr5o1SVLBjacIieCgRxoTVJYE1z+QKyeGxy34Fp97cYV560wASq7f4Dq0zZmb4QzwjTlhygmN/17sGizljU5hwGeR+MoghwsbqB4"
        "W/Sq+O83e8VocniwV7k+Ont+1herIP5AszlYZDjkKVSqGSdi7m/MDzKR2fnKth0n9Jw7/vazBwU4SfCuVG7gBividGj2iQCP3S/A8xkLS2tYopEdphcBlpLd"
        "caX9x9hIscLwGin1Qhhl7+Cnt165xCJyuZZb44IIXnQlIoT+4YHayutP+JZF5d+tzooQIr//fsrmcmfQa8G7AJvMe63wvs4MtN1WnBUADoJ5jgMDwjKmHYKm"
        "0md4zNJnFUwY6lI+FckWFS8bc3DZ6qyiuzomQoTv6vlLThyYfGM5Sycq5ZLAliZvL+U81jJZPrQwGa819M8DoZZ7UXBlftO68dzqj3wTldRSxuMWDfnHNh8E"
        "KAFTt1ozh3ibD572P+ODNwDS6by1KCafsKMiJOAwNxAOb745h5+q4dAsENFCOuqz1oJ36/5ZLvOwxd0eQ24bwRblzb/u1G915PL9mPPaPcI4PmfN+KAlaf4G"
        "o1sG9BftwDHFT3P2pgHEtYLXdeu1K4aKP9j+zuXLrt4+OCfSnz1/rr7y+u0/Lg0te+e2He9e9bUFw7A6zh9eQLBG2oXebrPp/fUWlqbu1o/pHMx5lPiEifMG"
        "XEqgbk3xFMzOOLxCc+2Zlg4q+RQcrimqXwPLAuv1eTeKzNo+/9xwgV/BOWLlckV27q2Ag6uULyvO3kCm3/gyxGACYVy54tyJUeVSb6b6slI0fD6lJDfvxLao"
        "CHwiTC/HUc02ByL4d+IzI0T3c+KAWjBLO5OKHoBZFTKRMUliAi4+6FJdsVR0zpAB+sjYpgFx/YG51myj3dmaJuo+Z8DPSYWyjhXefvAgZhZcvq35SVsS2v0D"
        "hu6wMfTH1sdILOdh2gC4+my6sqiBuCYJfE4VhyHhM3vTACS0cqm1GN4fK6qVwiAfQj7W45Bk3akO9qYdjvjsjf3RDRfNW3DpJre1BsK9aV/frGAIDEJHwDRj"
        "rOTMzSv0bhjPLrp8i7j1ikUUOXlGIAJIv2hD+ljrBRLZczLwtJU2DWOdDTvWaUujBk0OkOhk8MZbn7XzdiFegUKhdzjjVr3gbK7mhfzSOVU/4+Rii8672h+r"
        "mWZA8n3QxWflJVe+/dxGABigqHglffj6Gz6ykDeNKBq+9GUxGtbLYJ6RiJBX6F7InoJ1M3xiAhR6i2KQjSOjo6+puY5Sjz57cvPFiGzAQRI/or28K6gWm7db"
        "6wjN9fZddJ4vUs3nxKDXfT7alh3SIygmNe/0KwF99iCcW7TW1Nf2H5HwIEuFkB0bCZAAjr5kra7CjwA+tTUbLNzl7d2jhZi/E50WmBp7FNNAuUxHL2ehEu0Y"
        "TAhwqkXX/Z/yyLKiQVB1qflaF2tB7/10FtaapXY25q5UvEK9Uli1avWa4unZhQvnL8iETP4O/OEmexv9NqA+up60xoDquy1Nj0AJsN9jz+/PQUcnXkb0apeM"
        "Po4tgT5py+iNFgo3WCrPcSwFy7OI24X+vmLhautvCCd6nr4DejNwdOlbeeexcDYGceRGw3ZFczikDO1cd/G6vEXaqfHa8FjYncORrIWJS5t/7AkqghtsXxy7"
        "nXPRDKv3rZ9L4re/aClFd/YvzJaXFL5sBW/fhWO3HzgQKszO9ylgT5e06vx9i7K2lnQH/TzAfx/BVxQOQJ9xVL0TlUpH1+ZAfpzf+v1xv9X+fPq3l3X6sj5F"
        "RCp9FCir1M0lBFCNreg5vAiOIbIztokiXGIsGU4PjX/29PcutuR2pFE2eipumy4yo07OncmO9AO6ln30vLaSCkZD81eDs9rWwUcJzTxgw1VvvWKd2gD+/gBE"
        "ohe7T/OSTSoGzvowg9N2R+OLdo+mfL7E6O5FC04YSfn8qZEdi8OwvUJLRixuipKp9K7ZtTuf3bl7or9v7e5dZn73rjU99+v5WoVnh1cX8mtGZq0uWDFqr6Cd"
        "5DxbhNArUV36yMpirCiVhh0PzvTl8/1QPppuJFOO/MHUrESSzXvz/bS7L1/on3ytL49ujdPpzJzMuXE2nZ6dpewo6xqMbKjtc8f2aWdzrSOpO3v0jkxjKuja"
        "qLt5b3jFuiUVdzIjx0UrlMSVWbBr9tL9i5L9w/Wsw3OTis+nqd4hOM+Q8KfqPT1DaU9C98qJkIwJUKluX15dfGBZ75q5lViAd+VwEBiB7DmC8yXtOAGiMPZ0"
        "9Foz0+0htNHPkYP5jVB7MxufASeR7Eiv71pePCkaE93+bAaOoIbSqnUyFOJ/g1FJiwZZaW655At5432r6nNPGE/pKa87GpEWXSRn564tz/Xoqq4HwkIo7HNC"
        "2GiGZSGQUfb6JHdR0MLDeaTDdkx+bKVp9MdAnGVr8YWnzSHettdoL+QBy7T5jQ13e4eF65+2O4dtA9fLUBC90t/XZxScc64EnECF28SnaPZhHSnAoUZD8XmM"
        "cOsVrBDgY6kqicFhW8+ip+mvWLuqM06NTsOds30iGN7Apx7UzlkUrt7XPvzjdD5fW9KrB1VRCib4YELx6oocC/JREQIdkCccCiYh2tqgfWb+GWDFsJo+gb3K"
        "DFvbOD83dqYCAUR+cuRUEIKiC2J+RSEcBFp1Bz0eIcyjaLCUQq5crWRwgwgZ89bXFp09j6y359ARoPqsFalMKJDpCsxkenM909xn06MTvKvPmZ2df8KBhdZB"
        "xcrcgub2ySlx7qljY2csVqJ+PI0J3heRF16+ZcUVb1uWtwhXy2Y1r9s1vHNobN/sL3g1Maj4fHJA0r2215TtOk05ADIvM91xEnBgcL4NjAdimMop9hEcNJyT"
        "0WoQa+mB0YG0O+cOGerArs0r51YDViYDgC+3aduO7ZvySjZkSf9nIer+2yD5G3gW26PnlHYsDOmJaZjWFvlR0RAzkSEsvWChEted/qA3po+dMW/81Lm8IjIe"
        "n1OPydXlWyqwrQux7mpKEFOaoPpwpLzm82vK3DMWphp5lXV7uGQ9O+fEkZGT52qlVMjhdrNavpGctXVO8i5YOlIkEIhIUjSIMh7J75c81l8r5upVmMcHrXnc"
        "NBWZyPSqPV1GgD2kmaBfQPgDnj4V3KtpcQ5M3+nzV58Lc7vrwjFwvfojCkxmMOyxDi6R6XO5h3c2xvfNXnjZ1hVXvm1ZDt3nVQIhzetVpYDqg3n0t36D/kL/"
        "hVg4ZIu1rT8F6F7d63agvaw/rOget6P5CUdAi/jVkIs+5OYZwIzkntwBdzBLqdZv6YdIKyUc47TJ7BzNUUJk+5bsUgy2l1jDWoLTdjrAKJ4a7VHYoLkpRns5"
        "bOVy6BSXpAX5INf8iFNUczCjnI/zKG6Z1tZDNHc8yUaelROCEIO9gozC+HwBH+OKJmMaW1hUKi0qKOmkF40CUUOai4hHCPnpzwX9jNstSv7JDT4fg04QdfeN"
        "NONzy2VlhccTDTd/6dHE5jf5REiBIxVeWUvKCKI/gigQleS4t7S4WFxcjlYzGudhw8lEmLXxcgfByyDOOnY0Xow2D7QEeh2fsprJAo+LuquORgT6TTzsvEyP"
        "0kzOlUyrGuvUCmwkAdCw4WbpWFg61uCjou6px8NuyXtjOuTiQglt18X+sChF/M0n3LqI5h8TNzBevfUk/Sj9ZxjvKsjidIzxdm14qnagjmmnIWl7/W1O3LUj"
        "wHXtgb05rr4g8JDt6hS3pFoY4QSVL8zLaVFWlRjEhaRg1JvxCyFPSFQD/gDHODyyYsZmV0tzMrpLVNML0H1TCEylpiMw4hFDPkCVj26jysugHdmRpMg7Ai5a"
        "lUXRK0LKIbcgBAKcl/OISdnXk8vUY+mE019Qk3NyzQe7UKt4jkItrEiaeggFgUvobT+cPfX17qn/FhxydIEjKu7TOfU0bzRo5rnUQ2rc94jDIfrjPepuny+d"
        "bF4JQbdEr4E2D9Hfs+LH/ifrjeFynfV2UtiUgxEhPAJ7W3Cknnd4MmY27hzYVG9sGhAiiZgnvtsfV+R44KGQoatGwhdKJnM6CgRCkAMtrYYzgfqWgYEtjWhP"
        "PqECXqwjmhiq+9EnAar5U1B16MImjLZKM400cl0qGMlqA1D+ArqA6Oxw2Ik8mhKSnL5oQA/wqleCcE0+AOqhHA5GBQ1ioaoD6/tEMSB7B7bdX1tZEcN+XmB0"
        "SMnDSB42mtRlNih6+YDg9IaA8Ud8lVqytLQcLQu+ZEbsX4t9qF7IzPdj+h4HB/7yN9Ak1MjoBHQb/WVHDnLAOdEbsOv7OPUbuIIWjz6IVMuHNHGUL9vW1ZdY"
        "xsn0bQSi9b0K+dm+CvpuWx+1AtadZw6WpGJ2sCgWPcUBoyiV6pmiaEXFnQiW3VdJfpqetrrTMIlig3HWyadT9PsFlk46/LIrwCJXoaeuwJVma4tudIhKWER0"
        "JMF4uUBRUkoxJVAIeST3rO0NW45BzrinLS18YhpczLSnszpQGp07lJgCuPnrLuBxu3uon0K7CXICZSb0pNkO+NK0jgqdwXBBViiadbylhGAs0UaBL5mzTFf+"
        "JoekhAUESakYDxfISdCvAhde5GbtaKBvVnqNklRqwIlJipzAepXxUF+F2XwM4YyEcKVHSZbdx7zWrvar1FP0fTCnCZt2pxn53DTguv2E1WHTne8Zybryz2tG"
        "COWAZPVcqPkb0INerQxA7+VBDALuIU09hf5s9zA9XQZevRYB2SvkEkwzJD4c/GY9eVd2pCfvNl9QDdxyTtdN3JOhvRorqYPQhTJYts/7/BRWXw8+z2h7/Imx"
        "QxYaqFI4CtbR5geZhnzUwJ6HIFc5ZaZkOAmseBmPbibTCQYyDUZ7lw7Me9vsaLGUYDhXtjIMx6h7IM6i8KyalbikqQaDaigWdnmd8TTnC0DSJiZRKkZHTpxT"
        "GS9qHp9HSIX+RTBhoYNEF8bQr9BzNrS2e8BhbZbUG9bxZDDH2soxN2ghqb3JDU9d0Aqyj/ZqucQUtOOntqE1ynh2CLSHVUghNQWtj41nnD5/pA3tSbNtaOHU"
        "jwVtZUAtxSx++y2g5IOQMRFjtnPO5Kx6qVQfLBa/VRy07qx3b4C9+ftgL7ybCxLIP90zlkqN9ZC/NyTHezqP8L3WJOS1fBwswhw5dYoz0lgnS1QrK1vONv4a"
        "OXJiWsXhDM/WzJ5MHlTEWiQhBrJmfzgUVfpMA4w5owAn4cp506QfgK3woDtcqtR4VzkOG9xuM5KL0ZFwTwZMwGqtFg74suUsOSXyb/p+yHW8nOg24L/HFgB2"
        "1fRP3RA+DWK6cwN/cC6JqRvL9d/ANxJ88VA66xD6zbDLqSX5gUC/EbHugg5nqpzNOeQLwbMGd6YjlDU1J6sn+Jw/i9/X43wOshlm8ynDIRzAdxsv9O93KsoZ"
        "qXw66lyfxH83QyC4rh/EF027PNn+IOZcFsoCczkDX5C5HuO39S30d9Blgtaeja3GkGjEUZKQJBArxFIRR6D5mFSrkoQjUc0R4GNGbPJDJbCRAD/fQc9CXHkA"
        "e05JtCKJHESQNOIuSFXobf5KDJXKfRIqiGI1QId1+oJsVQ4Fc5MfLPUQyvgiuhpNdHbkpkmOrcEsZDsL/o7P6lpG/CKXKRZSHJcuFDLk7EyQuh3Oa0//bmc/"
        "exuf0cMGj/YIhq5lQ7e7IFI9zUETEK9uf/e6t/ru74Wsrh79XRai1d9ofbWzYzLtu4uD4OVIBOlzrevvnImskXA6E1idgO9KrbVoF+O2MzYw06zcdtx2J6Ym"
        "0tg0pyCJ+TmbhoVESIrxrNRnCLGcAk9y8q6Rky6+anT4qnecPBv89zC9iz58YPFF2wecsQw8EDjXogmrr03dZ8SmbdDYLq1lPATLJ3klFxOM3hAbjENIPD+8"
        "aW5OCuXnbrzLGUtnYs6B7RctPvDhRfCQirlmn/yOK0dGr7r4pBErIm4C7WQ4HKlOfDc528dqTyj02ugKjeOsc0Bg8kDvXHcYkZAZKWnIwwedbEyXwi6GFQQv"
        "0krDmVAG58aAVCos2KsCnB1FtIORMpqWuTNcGze/7gtwEPBiJjlgkv4HjbnVMJc0skkXcnh9N2VrCcXt0ZLlxE0O8FckTUs764J6U7dvCetejart4+s6kUJm"
        "x4Y1Ywf7B+h1QlbTIDIYQPNh0HwspCAWs5C8Q8oMlzWvAMd73bqkx1hnkPfopZE7LQAYznFTopzUPG4lUcve5PM6kCuZNZJcuDrXeBBUdxo4c86guaDva+Z4"
        "zT6TOIHmAsSxY2U/BN9o5/acYhafzng/NtdjwZFR63onhLgxFIRjOYmCOnkpZLMyrFwiGBf5rpYtT+z0jTwinxcE4tBUYGTYur6vBB1lSjAmI5dy0lfA2CDn"
        "G0THTVKytUPEg772C9A0nNTjCD8rrRMhw/pXYSf9cY4iWuTvSMZnCbI4fw7yPyQgoy413tNOYscpU5kFLCUJGG3mzT9G7ybaUoIlqp8734s1Pxo5q4u/cLwP"
        "ICUh6IQCjSJJxuMCZbBLJ9xRf7PPqDfVjf1oN5zVxKOiJt4c6Hv+v4F2TF09CF7eK9DLgONXGYzjVyHmiiL795B7g9QfpnH9YZQiWaShHu2ASGzdzkGSa/vf"
        "bYnAkTxAs1UjI38m6PcHD8mZrAL7cfLJe+FEQFTlg6GbgzGejwZvkf28qmVTyt69SjqD2/ZA29ustg+Qk/Gd/D62qovj3IuaS1P2nhzSOE2FfdpDuJPPhDJG"
        "VMukcVOprKbyfvmWYJTnY8GbQ0GexNhtQZeD15DkGRtPtw/D2OrcjGdUEcIhvxNLkTTn9IciTwuQ5gd4UfsZbTFGFswJadV4oqqG5iwYMWY+E10GbaHuIX2C"
        "XTC9h11v2SBIzMMtE/0NMtEs7Kyzhs11JGux4QwZ/WqjLRhCRHsAVsM1pp5zTIBZDsEbEKpbGXD7XRnI2KgjNl5U4Gh6orGuHjI15IjBeV/IZOroI0/wYX/W"
        "m60v/60zHHcGuHIRDu6gWVw8xXpZCIyFSJv5I1mIgWS9XAkCTh2sI+dwRjOs11k03UzzuwNLa4plG13KzIHfLVgHWavb3spOHjTC8wd625lTBuxx4JBLrA4x"
        "WJttJ7pq552wT83gXbB2BiyOeDLfftahLcNve/+G3TeeNQKOy+L8DZwcEeJ12N90ZOtjKTkT4VQ6bSTTTB64JLjjc8veNm/NgfGBk5dHo7DhwHkk3oucPt7t"
        "CfEe2he6Yscd509cf/JQ/aT3bll+5pLsqnHkYD3OSHU05fQ6s/MG4j6VdyYiit78EefwZ+Y3hrbMSY2etnTi7FnuWDwVdaJtroDoYT28zwk3XrCgvcSH+yJ4"
        "wR6FTDYrIJ93J+q5Mc2FC+KOVttZX/FpLW6YtrRmO2dKrq+vH/aeAwzx6xLvRcer61x71pBay8A2b9+exbM31SLVoRgPB1K8QQdby+dA0NFhlWYcsGWbrUXq"
        "g+HY6Kjq9IL3Rw55QCDROEtkVHCBZ17xgFit7ViYHZ8bj/T1KHM3lIqrGpnhvlIoZKaDQkbU1VDEm5qfKhYGTLeIdz1u9Chw7JH1eDwszpq7CVwOfhBnLsHv"
        "DhH/i9RK0AF6vnXWFksm+wxfarphRyJuEMomnIsWa570olHEgmbkhFSMCWefM/5HfOj3XLq8orcwVlaxFHmfTAKa6S2T/yEXSMyJt2WAj/lR0Ml3tPOFEaWz"
        "7VTB2cKss3JdIb9TScOIksW2fW6gkVvkmCP1DGIGVw/G2ShnGPUE4CEQTgajPcPx7FjeIwUUeeTk8cKcBljY4RgkRQmEw341kGqMjzfgEGFI6lm5gcNh+moq"
        "JKgeKZx4MgKpu4yBTFKKCRDAHwkFRV/A66+sGFFLeUEfzw9vr0OqsXDRKEJisYDHK3pxXjG1uHjIGIuoc825Gwc1dBvrD/k8Aa+HdSgBr+Bzc2TfgFoD2b/g"
        "dypAXk5YZzqnZSTsjni2DxP1mNOyvfSRD4AuZ6ZkXLbqwOp8fs2BVWv2r84VVh+YP7Slv39jX2U0iRhImybyXDwElmMoE5JDYjDg88tI5TPZ6Oj6PlUfXDc8"
        "MtGv6fV1a4yVF6xeu3+VYa7cv2bt/uXG2/u3zILcsLEUx2e8sG3kCEHKMzkVggATPlLggbghQGzd8Og6gKx/YnR0ba9MzhF3RpqDHZI1OLq7zW2sMUszBgBp"
        "6yw3Wi4zPUOBzWxykPKv3oDVhZbbI1zVHvGsCUijPDWEr2RZOSv6ZTZWYNVoVGP9cXVlcdzkP53y8UgI0A+1x9Ye6+RL2sDaWd1D+NIuH7iv/QtMyJQrhT3I"
        "L8ru7FhBL+8eCHj8QbLrSz1K/xN+AyOMMwEc6N41bMNs5Sbsx5WS7UVUG0cl27C9h+QMyVeTUa7hCUui5nnNr/GDQ87ob5MRyPkfS4c1ZtE8OgxeCacT0pHF"
        "uSjHuzjBFXbGHg1FfT9gI8lUhGUjqbGHfVFJjPqRy53QQ449Ox2qngk0AxG8rzdbdzidTm0kGBWtiPdz0BmwLt8y4v3B2tqentU9vat7amt6Q/Eo7BrG0Dk9"
        "a3r6oH5NX++anoMxVYnEYK/H0nkT1BdJxo9jRKidhLkH2Fj4L2YeDGsfNP63zS2irRx1B/l2xobq6ONJx2gxQ7hS1modoymOEpGUG1Li5UmWlGfcqUjThY8K"
        "hT2pSCTlaT6Dj4Ngn9Ni9AzQqtCxu459HEqdOmHxCkkHax1h+okA+Tdywo03iWZYM+UbvwbHI+j/hCBrzAuH8dnu17lsASsYRNHIcE5yumuqz1nH6rXNCzDJ"
        "2POR+99CcvNbQfYEBixD0p1iJSsLdygyE1gC7et0iX4MoucX4hNU2A4mGiF44rpsYfDPO3EQW1elcZS1fXQN2gUZwqopNwg82lMeHpsbPl/BIKpncwKwKocT"
        "ouZBbomi+xw4PwXB9c23BSKCFPGig76IJEQCzSumP3NycXR1j7lqRXps66wkOY0D2X3gxIeWXrYkpcQFFw11JdP1N1aPx1QHq8WiOvtxVo/BRhxUAcsgXu4v"
        "oGvg930WtE+M2RJqKhKIROvZSbnMo9m07RMmaXT+nIiwlQWGsaAC2zbJMOsLCSwfc7vjcV5VJR405Ahk01cDgYTo8Wgq7NXAdt0GMFEX+oY39A+sG/KuAxcQ"
        "JGRax3Ac444qHi1QhQxCEUGI8LClofogri0ZcHpYer6UVS2Z+y/49Y7fg863h2jxDZK1DSuvdggyBlEl1jFRcOzztM72xhbWfCynnUlSklv54LBQaszYA55l"
        "uOE8jexzhSXIJ57x8O6kWZIcLgddmJvxmSNZBmL85GLWcAreiBSO+BTBJYfYkDtrFEL4tdxcU4qWU7ID5loxf12dFQ7Xy6WGHh70hnoSfl1ze2uLa0M7M56c"
        "nKzImpCCDUOnx+mE8+0+J+xoK+WUaAbS2xuZsVmqKxx2pYuqzqedfpbzwiaLm4X3s55X9Ea5XIe2S8VGlFhQX0B3QD4ZOA6wN2RPVMae6tyMfKYkxJA4Gabm"
        "v62jTP1GAEYog+4IGYOQtDQJc65XjKDqTEhGJiDAhmzY17ssK6XDQTHTm2DxGxCEosI+YDCVDnF+GcxIL5foj4X7i/qfjJFK3FWX8LSLdacSl5KluMBKYkjw"
        "yLwY5AV32OhNpeqFKFe1smCXHJKkpdNaCAbuc7Fun1MUAUuh7DDQQ6P1PHOARLktmYq3bQsjWxGbHuV23JMG7TBsemTPtYvgwF4VTupp/aXaSMTa5M+suLDJ"
        "WDtGP1x9/kqTJHXkpKLxXrcZGrt0e9DaWGKjhbAvuahhh719aeTAnlGvdUYB5+OddfomVu1JxiuyG361wDqiYMd4nAXRM8vt3SfiHst1h2/XG+1EFArn7KTT"
        "70qZbBN4p+IjZk3URZbu4eMhJSV4AwF5+e7G4Kp6FIXpeGK+QgtmMtOrbwIvHsSkDMKBTIZ5HSIfIHDEXTO1eMSI07qHS0CGUWfImBMvzUmrcY1OzI5FIdoO"
        "cnWVkxIozOk45wmz7lAIUhSWwPGPfy+LZPT8HljaJbBEjpnV09Ia0PE4qX3s2pmZmfWz1gi/612xweb1fFoLZ3mUEzK6mhaav4RnM4tqZgaejpURNMkXfvvb"
        "smfyMjZMOKIWj+nsZ+Aho+kZuCWaA6Whp+AXz4iMPnBc6TUF7SsF7I/FkoVLfw9cbbDBhPJg5YKHUMNbQQXYCtLMUPPXUPdheNFy38Lr1m7E7XTgeL7f7Xw2"
        "3PYb61npdoxb8uVSBv9epRe0nCfht+bA37BXbR/R70r6N+Xa6LhO0L6VahByExiGsmoV/qsEeGXlGjkQUFTDkFetggheqAvIr6yU8afBIH4P/sK7MryXNRR4"
        "F78HfxUjK1sxQ6+jH9A6jCGGI7+PHgfXtSfDdN1vDmbI/MV47NuW3gexyj01w6zZ1wfA5WiCvzppgh/ye0a1l1Sj/e07a7bWoLvQPV0a1bSe2aNqNgXSmpYO"
        "Ij/QipoRmi8H05qOn+EKVINkZxoMWA5+oSOfcn4fP6Sc1gNgnAGanke/m3iP2nH2hgEbdxi/rCUX3yMaOUVxxEUUar4gxhmIMzRE9B5vPOL3eX1iJlMKew8d"
        "8kZK6azo8z7vjBpR0/Lkv0IvsNrea1i+GMPKXgbHatk4llAm+nrzPH8k4UG4E1mGTpovoJAYdyhy3vA97zKhMefz0Es2XYrgXsIlSKniI5Eir8E5PD/B0+Cx"
        "MMUddQaJO+qdPTaufBh3afGaLsK/e/pHECQfN4gebGTj7D5YBt+3VsH3YRHc0f0ZjFyhroPMC2/DGTEm+qZncCVWFYNFEPFKkLM8j0bMaIh3BXi/Aj/p4IeV"
        "PzQej+SikE8pEMSSRpQ8hktxqIVR9DYfL/jgJKHbwyeCal8x7BMEn6iKIEQS+RQbT+sY89Rp6Bk4M65guxVjofskpxWO/Slgf83XghCgkgmipSVIm3sajHYE"
        "di/hHGXGuA0+was5DL/+9jOaxnM40Udcikctynr9FUH3vMsnOsNhM+LZsMETMSJhTvJe69ZpOui51hsxIKpC9Gzc6MHvGBHvtZ4gsTyKgKV/4V/knZHl8Lh5"
        "VnJqgGkf4sdZajhyeltI4mQrXDsPYSwtcijoCEJ8lZSA4/yPg1uetg+V36IkIOmKfIuddOUBqPWKIUg4K0o+D3c9sWpYgOy39IskCgmv/0H8m4ybYE3MDETq"
        "LPtu8wsdp/47AQGSse1ziWCs8i4SWRRcvm3LitWbN66FKNCwLsvoluXbt65YvWnD2rBMKiIuQYHQqoAf4oUkyTe5IeBxoFNPWrf+pN0bN+26IhyNqWospjdL"
        "J63bcOKuTZtPuAL0YlUDSYC9zzAKx4Zpo1gJv/v3fz8S9v9ihLfOGCG6tF0Bb0T00P/FkK/ANbs3Qk04GlcIEiB2hpapS2iyjz7RBfbSUDwO6gGoSklFTiRk"
        "JUnOFkSoS1qvwbtqO1rGHuT0byYgWi8u4xbg+gzELaWA/uIXxOEPLkA/xVYEXW+3hH8FYMSKNW+3kTlO2/3HuUdb5Bh0Fos9rsQhfXU0ugrDDNfdUCdDOce+"
        "doDpAkpOtAHrLljKrQYo8Xj9sLqJNd0+1QULEPSNY8N4dkoMnhYUU2fZIMl22Zx0BEWwAJPvORoh0Neo3Zfa+VUEvNff3WEG5MJxe/0EL9DuHHR9KXQNBqLA"
        "3zmj/wclfn4bhAVBKXcMKPB5iOthhl/G1LBpJjXAXHa9S8McXo/c5N0Z1NA9e7+2e3+vPSGdFhIyxrucwGPH1MB2qOG4lNU94x87zkQ/c9yJhdGNtj5P/R3O"
        "XPm65hJjdgfg7fRkksxQypGEN/tb86iX4U31+DPxAcC4y7QxnuNonp+BYYJP0JEuoa88anWRuYlHaT2h4gGoiTd5t70S9c5KxL8Gw6EieCbfAmPd1HKYYCge"
        "fwg3Ikej4zbGXm8j6AZrSpT48gTuiMwNPrM8SZ0L2uqMOJulgqphI39SlwRdFySdvAu/tPxDOMkGlsDEYL+cug3/lMb/isdgCoxTd0Pslz4V79KFeqeF+xN5"
        "Afk1jOlN+I8eoAXhTxJ/rhhE+Bn+nMtLmEYrkIHzj+B9I79uMD7DJ0hk/lRUALoKW3k5K8ar+Tg+wMPZT3QS7AnrWIllW3TuAeIKfRX1J2YYR7HM9Dq+s2K4"
        "2ll66auiJIEPZCKxvlejnWg7jX/fmZpoRxARE7x5o+H3+dPwE5mwC5mi/X3+fL4c8tR8hUIJ/8wudSlIkTvp35Bv2nGrliv922LY4+ez94thd0BM0654oljw"
        "1uOJfBHH1MEvH6fQ48xCK6pw3GkHOxPDn532hE7w52JGUDrZn48YAbH5rWmPdMXnENRC6hYfK8ilxKFpTxi+CdqP/gxYl0keFHtUWCNqx9iiqMvPXJ4EfS4t"
        "HNgvpQKCP3UFTv3vgB+tGEhG0lylxGX0ZJ+3BD+pCy2upWX0J8hxA+txvJPgN405TSbX/rkKfaU/C1n0+eTljB+OftCXJ3hezCR99B1p1gVOi15PiWVL7oFU"
        "NsQ6sMeEHvw/7Z15fJTVucfPmZkks4eEgCEBjICALBFCgIAUSSARFMPmgtgKgQRICARDWOQq4lI7tdaltdYl1/3jWttcb7F26kIpt63WznWpOFjba6da2t4U"
        "xeudq1w/zv2e5z0zmSRgtfbTv+7M5znvc857znmf53fW9yzvMd88NnE6KE6RxY9mZF6yGzJ3zVoe9PCCX+xxDys+YZjbUzx+MItzV7imzp9WVGBK0aBBhUVT"
        "55PTTkXnye4Bf330uWvkaSNHzmRXGOaootLSQQOHDnWFcMRlxGmjMJdyRkBJKS290bzaNUT/DClHOCcf9AzI2RO9zLetnWVos12vlJQODOQXDhroLwqcFC4M"
        "jmc2ZFhRsLTE6x849ETfwPCEya54MT+vd/Apw4pGs79okD/kHVxM73qU9Gavck1mxeLdx15J+4S/uKCg2P92gA0bJwRdk3OKh5Yy4Dh46NATTJ++hm/q53K+"
        "kTPuPKbSmR3IrCzu/WlFE+G3hlV4Asy5hILhnMLCXH9BKFiQ48ktHVN4QuXJZZV7hw3OD4YCTFGE/fmFeV7m+zgpYdLokyqG8bTpqdOpmdJP6z3RZLKFYD2l"
        "Ig1Wbu5D5XNPnjp44MklLk5XyCkIMdXFiFJu2JfvK2BcyeWa+uM5k0ZPLg4VBfIKfF4+xBgOMefFzJB3oHz/fQh1yS/5hhxfj+s29jLXSNasHvTk6vL/ugu7"
        "Lc/cP1XWOuxy/VQ/5v62x5w8ouTkkbWuV3WSk0fMCTUD5SSaJa7f6ARngZhTQJS4nOoqJR/xqsR5qWHs1a5f6p9xppY5TUup7+Ni6zSeO1GeY+sfI4fYrRye"
        "HjmktsBu5PgH1QI819YCPLdC5LBlGPsUZy2IU/6wV1q5pQR5jOZKNJecj32a2G3exD5d7Da/Ya8Su80R2GfIgeJDeK52OHPqrsNrs8I4z/LmPTBk+Vxa00LL"
        "h/Ez2Jz87vFhfYhd0Q5v3vb2W96MQ/zW8m7WzHZb3pPlJ0eV6HTYXPhplveqmXqx5X2qSF9r+YAare+0fDCLD+kynY4zrCrZ7eLwA1TYXWz5AuV3j7b8kB53"
        "FAq6J1metTDuWZbntHF3neXD+Kmva29qbNvQcH5T87r1Hec3N3asr2lrbaxva9/Y0Mr+AXP2+SXsOGlm1cV6zhAvY2e9c556GWPO6zm9roy5w3aujfjdwJm+"
        "ZcyUtsO34LZGQlRzenoHftvk/PEyTpo0MXUQ8xbOtTiV/zriNz62Ms5fTqg2TiU/FXsDJ8m1cbp3B/cbcOn9pImsjt2E/ZR+EizMyLsU93XE24p7O7Kb0+CN"
        "/Kfx7C2EaILrG2tP6PNwNzI3ixRlWeGPH+ZsuFbubRJJaghhzHZsm/D/e0JMEJcmibEe9w7RdNMx3dJIOTj1RSSNlUmJZsG2zt4tY26+Db8dnFrfILKWWR+t"
        "XNfIk7aIBmWgs0mQaIfvsGm6jNOfF3JdxLMdqXpiXtgrBqNNX5wmI9lk0bxHst7PTUvToLZBzZI+qwW3MiR2ckOZIFhH/lkifAcolPVBZAtxmty5GbctPHGL"
        "xFUuec2cbr+I8Av/pjC9U7gnfc/HtYdvxoeRtQZ/rfD1EstGQrRSV8gv1Wm+RtH/p1nbzY7F59TP0PwxZPquupF2bTSxjFF/opRwMqR6Xv2C/D2OkfUJ6gX1"
        "S/as/Du5rRwpE5IP1xL3i6xzXKde4UtT31NdzG/+hV2QUymhb7Gzs0r9Sr2KfAeYoZ1JXp+l/lP9iPPT/sCcYDOatVJONyHv3cyKmhQ+Q/2ZuZXNkpoXkwfO"
        "ZI5ioXoNHbeRLlvJ3fXg83vK+BK+qbqUuuGf+LLnTr6DcxnfblimDpPi55If3lZfBZ3lapfara5QlzO+skJdyBqlbhVl/cwhdsa76eLtVT/WrAzQeXxt6E72"
        "l7HXVwd0UId0WOdrFjroQj1QF+lBejBfLCvWQ3SJLtV8GE4zL07teBJfuxupR+mT9Wg9Ro9lH/04PV5P0BN1uT6Vtf+TdYWeoiv1VD1NT9dVeoaeqU/Ts/QX"
        "9Gx9Om1xEX3VwfQEi6k7S2gXh6qn1Pvqv1m3OEdX6xrl1nP1PF2r66hn8xktGq4epaa/j17ZveonfD0uRP1eyDqYAepxvv5QQ00e5CyAVeykmENr8G+cgrmH"
        "HUM/4Csuj6hn2LmQw1nXD/Dm5lMRdQ1fd7tWXaeuUivVH9WVap8+Q13N9wDy9Hz1ZXULNf476l31JDn+JN5ivkmOul9V6wW0Ij/VZ+qz9EJ9tq7Xi/RivUQv"
        "1cv0OfpcfZ4+Xy9ndeIKVj5+kZWVF7E+dBXrW1frNbpRN+m1ep1er5t1i96gW/VGvUm3qevVG9TzXzffmVK/U79mVexB9Tpt3JvutSvX5kArm+E63C0rW9yt"
        "K1vdHSs78rZuap40dd4kc62rqai11zrnOmWSvT/Z2idbe4W1V1j7FGufYu2V1l5p7VOt3V4ra6z7NOs+zdqn22uVda+y9hnWPsPaq6292tprrD0d71xrn2vt"
        "8+zV6jel1trrnGut1b/S6ltr9a20+tZaPWutnpVWz1qrZ6XVs3aqvVq9Kq1etdOt3epXa/WrtPrVWv0qrF4VVp8Kq0fFPOvf6l9r/VU6+k+qmWGvFfbqyDep"
        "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"
    ),
    "Nunito-ExtraBold.ttf": (
        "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"
        "oPi2ElPJmpKXS42l80rvLz1U5ijrKHuinJQXlFeUt5RfVv52RWrF6IqLKl6vjFSWVNZUtlVeW/l1lalqVNWVVd9XHan6q5qpTq82V/uq86qrqi+svqL65up7"
        "qr+vPlL9V426xlDjrsmqKas5r+bDmn21xbXLatfVbqp9rk5T11R3Xt22uqvrbq67s+6RuufqXqtPr2+rn1W/rP7K+ufrf20oaVjasLZhc8NlDX80tjSubdzc"
        "eFnjyabypuamVU2PNn3bdKg5rTmz2dVc29zaPKL5meZXmo+3BFpGtVzS8kzLj62+1pGtO1o/av1yQGDA4gGrB5w3YNuAKwZ8OtAycN7A3W3KNm1bY9ujg9IH"
        "TRx036DuwU2D1w9+cPAPQwYNuWLIi0N+GZo7dM3QB4b+s72ovar9rPYv239sP9L+V0djx+aOZzr+GlYx7KJhVw7bOWz3sEeHPT3s9WEfD9s/PDi8cHjt8EHD"
        "Nw6/ePi1w28f/tDwZ4a/MXzvCHbEohHrRrw1UjUybWTmSNfITSP3jDw5yjMqPCp/VPmo5lHDRq0a9cBo5ej60RtG3zX6szHmMYvH3DHmt7H1Y+eOfWpcyrjC"
        "cbPG7Rj3wfjg+M7xu8f/OcEzYdmEFyf8NNE8sWniORPfnoQmtU66aNJ9k451lnbWdQ7sHN45oXN654LOlZ3rOy/svLTz3s5nOt/t/Kbzx84jnX92dnepu9K7"
        "zF3urlBXXld5V0PXoK6RXZO6ZnYt6lrdtaFrSx//7+16t+uHyUmTcydPm7xs8o2T35iSOWXqlNVTrphyaGrX1HVTr5p679SXp7499Yepp6YZp2VPK542ZNqq"
        "aTunHZpeMH309LXTb5x+1/THpr8w/eAMzQzzDN+M1hlzZ6yccfmMr2ayM2+eZZvVNOuN2YWzb519Yo5/Tt2cwXOmzdky58E5sbklcy+Y+/u8IfNumx+Yf8n8"
        "fy2YvuDzhbaFZy/8a9HARfcuTl48cvHji2NLOpfcuTR96aSlVyw9sKx92c5lf192dHn68qrlI5dfsPzZ5YdW5K4YveKcFU+u+GNl8cobVn608tdV5lVLVj23"
        "6rfVA1YvXH356utWv7aGrBmx5qm1bWtXr/372uPr2tbtXPfFWcazpp/16Fn7zk46O+fsWWffePYjZ3959h/n6M6pOmfeORvPueOct86JrY+uH71++/pXzjWf"
        "O/nc28/dc+5vG5wb2jacveGeDZ9uOLUxc2PWxmEbV258aOMXm5SbbJvyNw3eNHPT1k0PbPrpPPd5Jed1nrfmvCvOe+a8n89XnB85f/r5N57/y+aazdM279j8"
        "wgXogroLrrrgHxeaLhxy4aYLP77IcdG0i9Zc9MBFX25Rb6ncMnfLji17tnyy5cjWpK3+rYO3Ttu6Zuv9W1/d+tU2/bbCbVXbmrcN3TZm2+Rtc7ads+2abbds"
        "e3rbK9ve3fbptv3bDm37fdvJ7e7tzduHbR+3fcP23duf2f7h9pMXsxfngs9Y2D0Evwj7kxiYl6GxOq8u4NV5C/GlsVtxduzjR5mVp7YVMnT5Axkg9r2fvIls"
        "4COjsWwwWIZLS4sKM804U6XyscFQyOwtU6tUBibkVTMTHb5kLUYZ2U5ndjomWjVrZwNp1bWxybVV6d5TG+y4wr4x2ZZtJwWs282efs+eY/Ww27KytvncJBB7"
        "LxQCdwjiWVypzNOqIBfMUCuSIbaewB8UcaMUV2SKeKaIByTpQ8wJip/hPpMM14q4RYbrRNws4+txEdfL8D0irpXlkybi6TJ+9/Tit7/70mQ4I+I6Ga4X8QwZ"
        "Xwn5+mX4DhFnZPj1Iq6S8kvejOM8v33knyTDHxVxnwy/X8QDMnyViLs5eVCtrGJ0oJWFCCLULWywpLi0zBwUldEn11N1GjEZM4sKS8tKM+GbSoU5ZSUPVjW6"
        "HESrT44rqAfUNxXjuPqmaYzp5jSPGabIJrMiXadjY0/yKvxKVYGnzJiRbDPyuivRaFd+itpsTzdbCVFkOGwqFUO+5RVbrM8vYn2ssnayi7hNVv/dIm7n69/9"
        "L1iVAh8a4t4lXK8s5mrrLcw0GVU+b5k5JH40iB/ZuHT42tewbBqer/Xb8PNuj8cduzBYUoSr3fAv9o2nogTrOfT7cq27ILaxYlKaD499KBk7XI3JjmwLacg0"
        "uJ0ut/9YltvlcmfF/orSr2WX5kauh5p7Yp8EorDM1d3Nc8ppgkPoyYe4eP4AqMYWqEEmckP0BC2HNtQVlxZBi1Fu1SXcxReCRispDvp8JfEP14Si0dDvg+eV"
        "DaxrG75p2Z7bq8vLq2+/srK8vPLKaIi4Q9HsERV149IztOMHdM1dnpebm7s8Ozsrm19DQEwulOlHORAlQ1NpmT5WZYKSOJUpATWiQjwzB7g2HM3Mzk6zZ5oc"
        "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"
        "amnt7up01nWt6OpsO9FV193euaKldU1vm7OuyXxS1rUVZtTy2tSG1vbu1jWrlne0rXM1LOvqbWltbevs1SX0OxpbW5AgHt1dLb06UoNOpE7/btKhqxxNVA2O"
        "JoqkS6upqNDU1evaadBUNGgqGnTtNPg1NX5XU0RxEFUnVW9VSLWzSRNsZqGTrPA7m8wK0OGtAjc7plDJUqeEiTZf+XyuKVG5+cqNqUtbuvWPutSpkXHg5xfT"
        "pjumhVoeBdIF9Fk06hpqqNXv65zTdIGnmQV0TOtt71jWljo9ukCV1bpSaxwzqeEcM8OVWlFZb8xEcc3UQ0F17pU6V79P+9c5ZplJzLIl4a/SoXTv81up1Ovf"
        "tbKpc4Vjtq1jN+qmatQZNeoma9RJNFZrMht00+t2qrSaWHeBhqak2Su7unWrNeriNlmp6VCNuhKbytNnr1yDbty9ZlVHy5penUeTc7a97at07CpzkGBUpM7u"
        "6WjpWRnq9SBJp+xv0uVrcMwxK2aOrWKqNBUVutRVmooKK4cmx1xbotWa+Orq1LlRjeir0BVVrZOq1klUa/9AkzEPXcwxz5Z9tR7NFbpaqnWhq5sc821drUJn"
        "22Q9q5Pmh+u0SWfQrDNusupYJ9bUlD6/f51i/My312lNnXO+2U2T5itG4phPnVW/rHUcRdWQelSY7JSjlrW3dbf1tPc4jlrR3bK2LfXo6FFTq5u12e84moKY"
        "ZNdXam9d+5W6qpprHYsoG9eiqPEZ8GVOozfHTy/r6GrtmDWzMXVaGHe02Flys+YENfqp+Z+Va32V7vy6cHV6cNRZLFrHqwvoZ73uhRW6J1nvdbp1lfp9pbNF"
        "12iLZsktYZbc0hZmyb4qXZTyQGqrjSW3hqh2LAv1EoRq1LF0xuXNmoBqR5vJg9tsoSs0GfW6Ghp0rAZd3Aadd0OVLnaVqy2a92rK6y3Ka5xtEbxXJ1lR5WyL"
        "4L1WQQPmM6CZUlOzY4XJi1f048WVrhXRvLhCx6oyVoZ5si5KRXPqyn68ucrRbmfMuvS+5pR26iDz5szQJGt216DLV17vbNd0tWsW3R7q9eiWNaknRJe3KaCZ"
        "ck3aiSu629o6O1o6l7W3OjpM3tJh59sNRkeYb9foNtOFq7Q4b6Wj0xxZnS2ru3p6u7tWr2xzdNp5t57oQjzcSslicAHZhuHaZefduqkbdWaNuskbdRKNNZp+"
        "3V5W5VZaXUR3oYbmpC4b79ZFbrJS06EadUdrqkjvisG7m51dEbxbx66yWrk+tasf79Yp+5t1+Rod3Wb9dtt5t6aiQpe6yuoiVg7Njh4779bEV9ek9vTj3bqi"
        "qnVS1TqJ6oDRq3h2r51n6+FeoasjoAdDtS50dbNjTbg3VjTqJU6Fzr7JetYkrbHxcF2AZl2AJquudaJNzelrYvBwZB3BwxFL8/A1xMPX2Hl4wHGS2dNOsvHw"
        "k0I8/CSTh6/vx8N18zZXOdbbebiei5p1K1RaPD3gONnk4SdH8/BK94q2bhyfL1va0VPW2tLRm9lu8vQTwny8rKenvCK1hfw1TpVJeJrm77Yf9TX2HxX2H5X2"
        "H1WhH4rx04/MljCp9uSr7D8a7T/sedUF7D/qw8ljnqAfGS1W1dre+SKSqNAUUrXaX1Tak9M/9Nyif5jNTD/MWYZQd3jC0UlTByDc0aEevtSO0Gvg1K8JT9M8"
        "i36kKMYV8lbcyxamIWB/U69TojFs4u3hBnUuN3OlPuI3V1l4Vuin5W8OKX+5fgZ0OL0+8Ot5xB/w6/DWs0rH0+HLrXR1PHOewrNWPwM6nMn3/OamBv76qdey"
        "fnNo42n91uErmvTT5Et+n85Xz1h+ny6nz6JHh/fp8vp0eX26XD5dTp8un88qn5W+zl/zZ7/PKqcVzvpt1YOVjy5vuU6/XOdXrvMpt9Kzyqfzs9qp2nrq9Gv0"
        "7xqdfsBqF51eQIcL6PIGdLp1un70ptVvbn7Lq6z6qNPx9abXX6fj1+n49Tp+vY6vN9P+ep1/vY6v94hVVn3qPaC/XqfToNNp0O3UoNtHL4H8Dbp+9LrA36Dr"
        "p0HXY6OO36jLoXm6X++B/I26HI2ajkadf6POv0nHb9Lxm3T8Jh2/Scdv0vGbdPwmHb/ZGg86frOO36zjNet4zTpesxmvSo+3Kj3OqnQ/r7L6da311OF1P6zy"
        "Nbn1uKNxXD93qlv3p8jfgdrI33V1Md83TJ0f8R6/zXwrNV2Vul0qNX2Vun2qLH6g3+u5xh+w/HX7Ver6qNS/9b7QX2Wlq+tZL8L8lbreKnV7V1n8QLd7pa7P"
        "Kl0/lZa/9VuHr9TtU6nHj1/n69f56k2532/Ro8P7dXn9urx6SefX23K/X5fPb5XPSl/n79fl8VvltMJZv616sPLR5dW7Xb9eOfmrdD5VVnpW+XR+VRYf0OWv"
        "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"
        "gOMASwAtgKWAVsAyQBtgOWAFQM0NVwBuZaWgshRUloLKUlBZCipLQSXMCwBSAWkAlF1TGQCVPlDpA5U+UOkDlT5Q6QOVuKcEKh2g0gEqHaDSASodoNIBKh2g"
        "0gEqHaDSASodoNIBKmEaFnAE4EjManPwnAuYB5gPWAA4CrAQcAxgMeBYwHGAJYAWwFJAK2AZoA2wHLACsBJwBeBW5gCVDlDpAJWQlAckA3BfDFQ6QKUDVDpA"
        "pYMo+P96zLHK/+/nsLWYw9YBTsZKSI0bL6jxghovqPGCGi+o8YIaL6jxghovqPGCGi+o8YIaL6jxghovqPGCGi+o8YIaL6jxghovqPGCGi+o8YIaL6jxghov"
        "qPGCGi+o8YIaL6jxghovqPGCGi+o8YIaL6jxghovqPGCGi+o8YIaL6jxghovqPGCGi+o8dKMvJJNAlXjQNU4UDUO42Ycxs04jJtxGDfjvjMP9Nh4oOe/yAOL"
        "o3hgJHdQVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBl"
        "AFQGQGUAVAZAZQBUBkBlAFQGQGUAVAZAZQBUBkBlAFQGQGVAU6nachqonAYqp8Wk8v/3tUlAr03yQGUeqMwDlcNB5XBQORxUQk8w1su58jLckDBkR/BvCDsJ"
        "YSch7CTcpJ3ARuPs4WB+O+AOwJ2AuwB3A+4B3MsOxh2l0bijNBo7jtEqBaS4jA2RK7FTTLIwpOpEqk6k6ozw9cDXA1/cxVU6YfArFb9SiXur23tu1L0bde9G"
        "3btR927UvRt170bdu1H3btS9G3XvRt27Ufdu1L0bde9G3btR927UvRt170bdu1H3btS9G3XvRt27Ufdu1L0bde9G3btR927UvRt170bdu1H3btS9G3XvRt27"
        "Ufdu1L0bde9G3btR927UvRt170bdu1H3btS9G3Xvxt5mAu703YaZ8HZWjLoby5/HjcAtgL8B/g54AfAPwIvMiXtn4/hWwEuAlwGvAF4FvAZ4HYCdDn8T8BYb"
        "h/ouQ32Xob7LsJ+05YA+TfVPfGQeboNw8UnwAfhOwN5MyrHBZ+Whwb2yPrgFfj9XbY892DLswZaxJNQNw6/p+NUAmifhjl4tvc+lPZqYfJHaqx/6VfNyhD6C"
        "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"
        "pUOd1qI+M80dNU+WBTRrqhnY1PXHGft/wZ3trw=="
    ),
    "Poppins-SemiBold.ttf": (
        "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"
        "soBcSh5D3mgWOgH9eTq1U+AimC9YKXhG8LJgp+AnoUAoF+YL24Trhb+LSkVtotWiHaILon/EInGNeJv4hI2TTZXNKpvTtiLbPNvFttttfx7kO6hu0PJB2wfd"
        "HRw4uG3wpsGH7Ozt8u1W2x2y6x4SOKRzyLYhv9t72RfZP2N/c2jC0I6hXUOXD31q6Mahbw7dNfTA0GMOXg7NDssd9jgccrjrmODY5Piy4ynHS463HbudbJxC"
        "nPKdljs95XTCeZCzwrnOeZ3zGRc7lziXLJflLntc7rr6uha4Vrlud/3HTeGmdktxy3erdGtym+P2stsht7vuIncvdz/3EHele5x7mnuee4l7lXuDu979joeX"
        "h8IjwWOdxzGPnzzoYfuH/TScGO40XD983/CbngrPLs/tXiIvpdd8rz1ed0aEjZg0YueIS94O3pXeK72P+zj56HwW+xz0dfLN913s+5jvIYmDJEkyR3JAKpUu"
        "l96Whcj0sv1+Dn51fsv99vkd9Sf88/w7/ff435UL5A5yL3mgvEQ+R75HfijAISA/oCNga8DNwKhAfeD6wK2BPwf5BuUFLQ56LOi6IkOxSfFTsFdwQ/DdkM2h"
        "ytDVod1hDWEHw53CF0fYRLRF3I3siDwTlR/1ZrRT9BPR65QJykOqBNU+dZh6lyZMs0er1W6N0cVs0Ul1q2Olsbvi0uKOxq9MGJ7QlbA8oTtxUuKcxOuJd5Na"
        "k6Yn3Ukmkhcn701xSClIWZVyPFWZuiNNm7Y07WZ6WvrzGcMzGjK2ZNzNrMrckvlnVknWjmyn7Mrs/Tl5Oetzfs9Nyt2S5523Mu9o3rmR8pGLR/6an5W/Lv/C"
        "KOWojlG7CkQFdQVbC+4UEoUFhe8XSYuWF50pziteWyIqySl5puT2aN3olaOvlGpLnyi9U1Za9ma5R3lX+ZkKaYW+Yk+lS2Vp5cuVN8ckjNlcJa96otqjemn1"
        "7zVja1bWnK4NrJ1fe7BOUTe2bl29U31r/faxbmOrxm4aZzOuZNymBu+GlY2CRn3j4SZlU2fT3vHy8c3jDzQHNs9qPtp8usWvpbllW6tX6/oJdhM6JpzRl+tv"
        "TkyYuLPNpq25bXu7V3tr+7lJaZMOTS6fvLUDdbR1XJoya8qdqaum/jytfNrGabenV04/OEM9Y09nSeebM6Uzp888Nks5a9vsotlH52jnTJ+ze86fc4vmrp17"
        "vCusq7Nrzzzvec3zdsy3m+81v2P+wfnHF2gXLF1wZ6FgYdXC44viFm1djBbbL+5afH1JwpK1S52WvvmQ00NdD91cVrds98Pqh/cu91v+2PLbK2pW7F3pt3LL"
        "Ix6PjH1k5yqHVeWrXn7U5tHlj/7+WOlj5x5Pe/zUExFPLHzizydLntyz2mP1/NUn1ijWjF3z/lMJT516uvLpN58Z9IzbM1OfOfVsyrM71tqv7Xpu0HOtzx1+"
        "Xvr8Uy+IXpj+wrl1cet2v5jz4o71Geu3bvDdMGfDsY0ZGze+hF5a+dIzL915mXi57uVdr3i9sviVK5taNx3YdOzVpFe3v/rn5obN215zeq3qta+3SLc0bDnw"
        "Ono95fX1r9/eWrn15a2/v6F+Y9ubIW/uf0v31rK3Tm8L3PbUtgtvl7y9a3vC9ie2335H986yd27vKNnx5rt+705/99edGTvX7+x+r/m94+8r33/zA6cPFn+w"
        "5YPTH1zaRewK2/XYrud3Hftw+IfyD6s+fPnDbR+e2e22W7q7Zvfm3ac+sv+o4KNVHx3b47cnZI92z5w9Oz+2+7jp4/Uf/743Z+/UvWv37t378yeDPon4pPyT"
        "+Z9s+eT4PmJfyL7yfUv37dh34VOHT5M+nfTp+k+PfkrvD9tfs3/O/sf27/3M7rOiz9Z9tvWzQ59dOTDogO+BsAPqA3kHqg4sO/DMgb0Huj/3+Dzn86Wfr/38"
        "0kHvg4qD6oMZBysPth5c/4XoC98vyr9Y+sWWL/Z+cfyQzSHpoYhDeYeaDk0/9MShzYdOH6K/VH9Z9+XGL3d8eeLL64cHHfY7rDtccHjs4Y7Diw8/dfjlw9sP"
        "XznifSTrSNeRbUeOHnU5qj1aenTO0dVHNx49cfTuV35fVX712Febv7rytehrxddxX1d+PfXr5V+v+/rC1ze/ifqmCv6b9c2Wby4c8z2Wdazq2I5jp7+N+Lbm"
        "285vl3372Lenv71y3P544PGC40uPrz7+/vHjx88d7/7O7jvtd0XfdX33/olBJ5JO5J0oP9FwYtKJOSeWndh64vaJ7pM2J11O+p4MOak9mXay4OSck8tOrj65"
        "/uTWk++f3H/y3Cn5qahTCadyTpWeGntq2akTpy6cunnqn+9F3zt97/39nO93fX/g+2Pfn/v+1+//PI1O258efrrmdOvp6acXnl51eu3pTaeP/+D2g/SHsB90"
        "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"
    ),
}


if __name__ == "__main__":
    main()
