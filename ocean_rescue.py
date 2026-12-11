#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
 OCEAN RESCUE  -  SAVE OUR BLUE PLANET!
 A LiDAR Interactive Floor Game for Myra Academy
--------------------------------------------------------------------------------
 Technology  : Python 3 + Pygame (one self-contained file, no image/audio files)
 Interaction : TOUCH & POINT  (point-and-hold; children never walk on targets)
 Players     : 1-4  (Solo / Duo / Team)
 Audience    : Classes 1-9, difficulty adapts to class and to performance
 Rendering   : 1920x1200 (16:10) virtual canvas, letterboxed into any window
--------------------------------------------------------------------------------
 SETUP
     python -m pip install pygame
     python ocean_rescue.py
     python ocean_rescue.py --fullscreen          # full screen
     python ocean_rescue.py --size 1920x1200      # exact projector size
     python ocean_rescue.py --lidar-port 5005     # accept LiDAR over TCP
     python ocean_rescue.py --help

 CONTROLS
     MOUSE     : move to aim, hold LEFT BUTTON to select (point-and-hold)
     KEYBOARD  : ARROW KEYS move the pointer, SPACE = hold / select
                 TAB = next button, ENTER = confirm, ESC = pause / back
                 M = mute, F = fullscreen, F1 = FPS overlay
     Player 1 = mouse (hold left button)
     Player 2 = ARROW KEYS + SPACE
     Player 3 = I/J/K/L + U
     Player 4 = numpad 8/4/5/6 + 0   (or T/F/G/H + R on laptops)

 WHAT IS IN THE GAME
     Welcome screen with the Ocean Guardian, player setup (name, class 1-9,
     mode, 3/5/7 minute game), animated tutorial, LiDAR calibration.
     Mission 1  Dive into the Ocean        - recognise creatures, learn facts
     Mission 2  Save the Sea Creatures     - find and free the named animal
     Mission 3  Clean the Ocean            - collect floating waste
     Mission 4  Plastic Hunt               - plastic only, leave the animals
     Bonus      Night Ocean Swarm          - glowing creatures in the dark
     Mission 5  Avoid Ocean Dangers        - waste vs. jellyfish/urchins/eels
     Mission 6  Marine Animal Quiz         - picture and clue questions
     Mission 7  Protect the Coral Reef     - restore healthy coral pieces
     Final      Five timed rounds, then the ocean is saved
     Results    score, rescues, waste, accuracy, real reaction time, combos,
                ocean health, badges, PLAY AGAIN / MAIN MENU / EXIT

 SCORING      rescue +20, waste +10, answer +15, coral +25, mission +50,
              combo +5, wrong target -5, hazard -10, never below zero.
 BADGES       OCEAN BEGINNER, SEA PROTECTOR, OCEAN HERO, OCEAN GUARDIAN.
 SAVED DATA   data/player_results/<date>_<name>.json  (local only, no upload).

 LiDAR INTEGRATION
     Any tracking program can drive the game from its own thread:

         from ocean_rescue import inject_pointer_position, inject_pointer_release
         inject_pointer_position(0.51, 0.42, active=True, player_id=0,
                                 normalized=True)   # 0..1 sensor coordinates
         inject_pointer_release(player_id=0)

     Pixels in the 1920x1080 canvas can be sent instead with normalized=False.
     Calls are queued and applied on the game thread, so Pygame objects are
     never touched from another thread.  Calibrate the four corners on the
     LIDAR SETUP screen to map the sensor area onto the projected floor.

     With --lidar-port, a plain-text TCP stream is accepted instead:

         0,0.51,0.42,1        player 0 at (0.51, 0.42), pointer down
         0,0.00,0.00,0        player 0 released

     A LiDAR sensor reports a POSITION - it cannot feel a finger press.  The
     game turns "the pointer rests on a target" into a deliberate hold, which
     is what makes pointing work as touch on a floor projection.

 HARDWARE STATUS
     The interaction engine, adapter and calibration maths are complete and
     tested with simulated input.  No physical LiDAR sensor was available
     while this file was written, so real-sensor behaviour is untested here.
================================================================================
"""

from __future__ import annotations

import array
import json
import math
import os
import queue
import random
import sys
import threading
import time
from datetime import datetime

import pygame


# ==============================================================================
# 1. CONFIGURATION  (every tunable value lives here)
# ==============================================================================

VW, VH = 1920, 1200          # virtual canvas (16:10) - the game draws at this size
FPS = 60
TITLE = "OCEAN RESCUE - SAVE OUR BLUE PLANET!"
VERSION = "1.1.0"

# --- interaction -----------------------------------------------------------
HOLD_DURATION = 0.50         # seconds the pointer must stay on a target
HOLD_MIN, HOLD_MAX = 0.30, 1.00
COOLDOWN = 0.35              # seconds after activation before re-select
POINTER_SMOOTH = 0.30        # 0 = no smoothing, 1 = very smooth (jitter filter)
POINTER_LOST_TIMEOUT = 1.20  # seconds before a silent pointer is "lost"
KEY_POINTER_SPEED = 950.0    # pixels/second for keyboard pointer
HIT_PAD = 14                 # extra pixels added to every hitbox

# --- layout ----------------------------------------------------------------
HUD_H = 112
SAFE = 64
MIN_HIT_RADIUS = 64          # generous hitboxes for floor projection

# --- game modes ------------------------------------------------------------
GAME_MODES = {
    "quick":     {"name": "QUICK RESCUE",    "seconds": 180, "desc": "3 minutes"},
    "adventure": {"name": "OCEAN ADVENTURE", "seconds": 300, "desc": "5 minutes"},
    "guardian":  {"name": "OCEAN GUARDIAN",  "seconds": 420, "desc": "7 minutes"},
}

PLAYER_COLORS = [
    (255, 214, 74),    # P1  golden
    (108, 232, 255),   # P2  cyan
    (255, 132, 200),   # P3  pink
    (140, 250, 150),   # P4  sea green
]
PLAYER_NAMES = ["Player 1", "Player 2", "Player 3", "Player 4"]

# --- palette ---------------------------------------------------------------
C = {
    "deep":      (3, 16, 44),
    "navy":      (6, 32, 78),
    "blue":      (9, 62, 128),
    "mid":       (13, 98, 160),
    "turq":      (34, 176, 190),
    "aqua":      (92, 220, 236),
    "cyan":      (128, 242, 255),
    "coral":     (255, 126, 92),
    "coral_d":   (214, 84, 78),
    "seagreen":  (54, 196, 142),
    "gold":      (255, 206, 74),
    "gold_d":    (226, 158, 30),
    "white":     (255, 255, 255),
    "sand":      (232, 210, 160),
    "sand_d":    (196, 172, 126),
    "panel":     (8, 44, 84),
    "panel_lt":  (16, 70, 118),
    "danger":    (255, 96, 120),
    "ok":        (110, 240, 170),
    "grey":      (150, 176, 196),
    "ink":       (6, 20, 40),
}

SCREEN_RECT = pygame.Rect(0, 0, VW, VH)
CENTRE = (VW // 2, VH // 2)

# --- scoring (spec section 14) ---------------------------------------------
SCORE = {
    "rescue": 20,
    "waste": 10,
    "answer": 15,
    "coral": 25,
    "mission": 50,
    "no_mistake": 30,
    "combo": 5,
    "wrong": -5,
    "hazard": -10,
}

BADGE_DEFS = [
    ("OCEAN BEGINNER",  "Complete the first mission"),
    ("SEA PROTECTOR",   "Rescue 10 marine animals"),
    ("OCEAN HERO",      "Collect 20 pieces of pollution"),
    ("OCEAN GUARDIAN",  "Complete the final mission"),
]


# ==============================================================================
# 2. SMALL UTILITIES
# ==============================================================================

def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return (int(lerp(c1[0], c2[0], t)),
            int(lerp(c1[1], c2[1], t)),
            int(lerp(c1[2], c2[2], t)))


def ease_out(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def shade(color, factor):
    """factor < 1 darkens, > 1 lightens (clamped)."""
    return (int(clamp(color[0] * factor, 0, 255)),
            int(clamp(color[1] * factor, 0, 255)),
            int(clamp(color[2] * factor, 0, 255)))


def dist2(ax, ay, bx, by):
    dx, dy = ax - bx, ay - by
    return dx * dx + dy * dy


_FONT_CACHE = {}
_FONT_STACK = "verdana,dejavusans,arial,freesans,liberationsans,helvetica"


def get_font(size, bold=False):
    key = (int(size), bool(bold))
    font = _FONT_CACHE.get(key)
    if font is None:
        try:
            font = pygame.font.SysFont(_FONT_STACK, int(size), bold=bold)
        except Exception:
            font = None
        if font is None:
            font = pygame.font.Font(None, int(size))
        _FONT_CACHE[key] = font
    return font


_TEXT_CACHE = {}


def _text_images(text, size, color, bold, alpha, shadow, shadow_color):
    """Cached (main, shadow) surfaces - font rendering is expensive."""
    key = (text, int(size), tuple(color), bool(bold), int(alpha), bool(shadow),
           tuple(shadow_color))
    entry = _TEXT_CACHE.get(key)
    if entry is not None:
        return entry
    font = get_font(size, bold)
    img = font.render(text, True, color)
    if alpha < 255:
        img = img.copy()
        img.set_alpha(alpha)
    sh = None
    if shadow:
        sh = font.render(text, True, shadow_color)
        sh.set_alpha(165 if alpha >= 255 else max(0, alpha // 2))
    if len(_TEXT_CACHE) > 900:
        _TEXT_CACHE.clear()
    _TEXT_CACHE[key] = (img, sh)
    return img, sh


def draw_text(surface, text, size, color, pos, anchor="topleft", bold=False,
              shadow=True, alpha=255, shadow_color=(0, 0, 0)):
    """Render one line of text. Returns the rect it occupies."""
    img, sh = _text_images(str(text), size, color, bold, alpha, shadow,
                           shadow_color)
    rect = img.get_rect(**{anchor: pos})
    if sh is not None:
        off = max(2, int(size * 0.035))
        surface.blit(sh, rect.move(off, off + 1))
    surface.blit(img, rect)
    return rect


def wrap_text(text, size, max_width, bold=False):
    font = get_font(size, bold)
    words = str(text).split()
    lines, line = [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if font.size(trial)[0] <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def draw_paragraph(surface, text, size, color, center_x, top_y, max_width,
                   line_gap=8, bold=False, alpha=255):
    lines = wrap_text(text, size, max_width, bold)
    line_h = get_font(size, bold).get_height()
    y = top_y
    for line in lines:
        draw_text(surface, line, size, color, (center_x, y), anchor="midtop",
                  bold=bold, alpha=alpha)
        y += line_h + line_gap
    return y


def round_rect(surface, rect, color, radius=24, width=0):
    pygame.draw.rect(surface, color, rect, width, border_radius=radius)


def draw_panel(surface, rect, fill=C["panel"], alpha=210, radius=30,
               border=None, border_w=3, glow_color=None):
    """Rounded translucent panel with optional glow and border."""
    if glow_color is not None:
        blit_glow(surface, rect.center, max(rect.w, rect.h) // 2 + 30,
                  glow_color, 70)
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    round_rect(panel, panel.get_rect(), (*fill, alpha), radius)
    surface.blit(panel, rect.topleft)
    if border is not None:
        round_rect(surface, rect, border, radius, border_w)


_GLOW_CACHE = {}


def glow_surface(radius, color, strength=120):
    """
    Cached radial glow sprite.

    The colour is pre-multiplied by the falloff (additive blending ignores the
    alpha channel), so the sprite is a soft light, never a hard disc.
    """
    radius = max(8, int(radius))
    q = max(2, radius // 4)
    key = (q, tuple(color), int(strength))
    surf = _GLOW_CACHE.get(key)
    if surf is not None:
        return surf
    r = q * 4
    surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    steps = 18
    for i in range(steps, 0, -1):
        frac = i / steps
        rad = int(r * frac)
        k = ((1.0 - frac) ** 1.8) * (strength / 120.0)
        if rad <= 0 or k <= 0.002:
            continue
        col = (min(255, int(color[0] * k)), min(255, int(color[1] * k)),
               min(255, int(color[2] * k)), 255)
        pygame.draw.circle(surf, col, (r, r), rad)
    if len(_GLOW_CACHE) > 400:
        _GLOW_CACHE.clear()
    _GLOW_CACHE[key] = surf
    return surf


_SHADOW_CACHE = {}


def blit_shadow(surface, center, radius, alpha=80, color=(2, 14, 36)):
    """Soft dark ellipse under an object so it pops off a bright floor."""
    radius = max(8, int(radius))
    q = max(2, radius // 4)
    key = (q, int(alpha), color)
    surf = _SHADOW_CACHE.get(key)
    if surf is None:
        r = q * 4
        surf = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        steps = 12
        for i in range(steps, 0, -1):
            frac = i / steps
            rad = int(r * frac)
            a = int(alpha * (1.0 - frac) ** 1.3)
            if rad > 0 and a > 0:
                pygame.draw.circle(surf, (*color, a), (r, r), rad)
        if len(_SHADOW_CACHE) > 200:
            _SHADOW_CACHE.clear()
        _SHADOW_CACHE[key] = surf
    surface.blit(surf, (int(center[0] - surf.get_width() / 2),
                        int(center[1] - surf.get_height() / 2)))


def blit_glow(surface, center, radius, color, strength=120, additive=True):
    g = glow_surface(radius, color, strength)
    flags = pygame.BLEND_RGBA_ADD if additive else 0
    surface.blit(g, (int(center[0] - g.get_width() / 2),
                     int(center[1] - g.get_height() / 2)), special_flags=flags)


def draw_progress_ring(surface, center, radius, frac, color, width=10,
                       back=(255, 255, 255, 55)):
    frac = clamp(frac, 0.0, 1.0)
    pygame.draw.circle(surface, back, center, int(radius), width)
    if frac <= 0.001:
        return
    steps = max(2, int(48 * frac))
    pts = []
    for i in range(steps + 1):
        ang = -math.pi / 2 + (2 * math.pi * frac) * (i / steps)
        pts.append((center[0] + math.cos(ang) * radius,
                    center[1] + math.sin(ang) * radius))
    if len(pts) > 1:
        pygame.draw.lines(surface, color, False, pts, width)
        pygame.draw.circle(surface, color, (int(pts[-1][0]), int(pts[-1][1])),
                           width // 2 + 1)


def vertical_gradient(size, top, bottom):
    w, h = size
    surf = pygame.Surface((1, h))
    for y in range(h):
        surf.set_at((0, y), lerp_color(top, bottom, y / max(1, h - 1)))
    return pygame.transform.smoothscale(surf, (w, h))


def draw_star(surface, center, radius, color, points=5, inner=0.45, rot=0.0):
    pts = []
    for i in range(points * 2):
        ang = rot - math.pi / 2 + i * math.pi / points
        r = radius if i % 2 == 0 else radius * inner
        pts.append((center[0] + math.cos(ang) * r,
                    center[1] + math.sin(ang) * r))
    if len(pts) >= 3:
        pygame.draw.polygon(surface, color, pts)


# ==============================================================================
# 3. DISPLAY  (fixed 1920x1080 canvas, scaled with letterboxing)
# ==============================================================================

class Display:
    """Owns the window and the virtual canvas. Mouse coords are mapped back."""

    def __init__(self, size=(1280, 800), fullscreen=False):
        self.fullscreen = fullscreen
        self.window_size = size
        self._make_window()
        self.canvas = pygame.Surface((VW, VH)).convert()
        self.scale = 1.0
        self.offset = (0, 0)
        self._recalc()

    def _make_window(self):
        flags = pygame.RESIZABLE
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(self.window_size, flags)

    def _recalc(self):
        w, h = self.screen.get_size()
        self.scale = min(w / VW, h / VH)
        self.offset = ((w - VW * self.scale) / 2.0,
                       (h - VH * self.scale) / 2.0)

    def resize(self, size):
        if self.fullscreen:
            return
        self.window_size = size
        self.screen = pygame.display.set_mode(size, pygame.RESIZABLE)
        self._recalc()

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self._make_window()
        self._recalc()

    def to_virtual(self, pos):
        """Window pixel -> virtual canvas pixel."""
        return ((pos[0] - self.offset[0]) / max(1e-6, self.scale),
                (pos[1] - self.offset[1]) / max(1e-6, self.scale))

    def present(self):
        self.screen.fill((0, 0, 0))
        w = int(VW * self.scale)
        h = int(VH * self.scale)
        if (w, h) != (VW, VH):
            frame = pygame.transform.smoothscale(self.canvas, (w, h))
        else:
            frame = self.canvas
        self.screen.blit(frame, (int(self.offset[0]), int(self.offset[1])))
        pygame.display.flip()


# ==============================================================================
# 4. SOUND  (fully procedural - no audio files needed, never blocks)
# ==============================================================================

def _render_notes(notes, total, wave="sine", vol=0.5, attack=0.006, release=0.09):
    """Build a pygame Sound from a list of (start, duration, frequency)."""
    sr = 44100
    n = int(sr * total)
    buf = [0.0] * n
    for start, dur, freq in notes:
        s0 = int(start * sr)
        ns = max(1, int(dur * sr))
        for i in range(ns):
            idx = s0 + i
            if idx >= n:
                break
            t = i / sr
            if t < attack:
                env = t / attack
            elif t > dur - release:
                env = max(0.0, (dur - t) / release)
            else:
                env = 1.0
            ph = 2.0 * math.pi * freq * t
            if wave == "sine":
                v = math.sin(ph)
            elif wave == "tri":
                v = 2.0 * abs(2.0 * ((freq * t) % 1.0) - 1.0) - 1.0
            elif wave == "soft":
                v = math.sin(ph) + 0.25 * math.sin(2 * ph) + 0.1 * math.sin(3 * ph)
            else:
                v = math.sin(ph)
            buf[idx] += v * env
    peak = max(1e-6, max(abs(v) for v in buf))
    scale = 30000.0 * vol / max(1.0, peak)
    out = array.array("h")
    for v in buf:
        iv = int(v * scale)
        out.append(32000 if iv > 32000 else (-32000 if iv < -32000 else iv))
    return pygame.mixer.Sound(buffer=out.tobytes())


class SoundManager:
    """Procedural sound effects with graceful fallback if audio is missing."""

    def __init__(self, muted=False, volume=0.55):
        self.enabled = False
        self.muted = muted
        self.volume = volume
        self.sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=1,
                                  buffer=512)
            pygame.mixer.set_num_channels(16)
            self.enabled = True
        except Exception:
            self.enabled = False
        if self.enabled:
            self._build()

    def _build(self):
        recipes = {
            "hover":    ([(0.00, 0.05, 900)], "sine", 0.20),
            "select":   ([(0.00, 0.08, 660), (0.06, 0.14, 990)], "sine", 0.42),
            "collect":  ([(0.00, 0.07, 560), (0.05, 0.12, 840)], "sine", 0.38),
            "rescue":   ([(0.00, 0.12, 523), (0.10, 0.12, 659),
                          (0.20, 0.22, 784)], "soft", 0.45),
            "correct":  ([(0.00, 0.10, 659), (0.09, 0.18, 988)], "sine", 0.42),
            "wrong":    ([(0.00, 0.18, 300)], "tri", 0.30),
            "warn":     ([(0.00, 0.20, 240)], "tri", 0.26),
            "combo":    ([(0.00, 0.08, 784), (0.07, 0.08, 988),
                          (0.14, 0.20, 1319)], "sine", 0.42),
            "countdown": ([(0.00, 0.10, 440)], "sine", 0.30),
            "mission":  ([(0.00, 0.14, 392), (0.12, 0.14, 523),
                          (0.24, 0.30, 659)], "soft", 0.42),
            "start":    ([(0.00, 0.18, 392), (0.16, 0.35, 784)], "soft", 0.45),
            "badge":    ([(0.00, 0.10, 1047), (0.09, 0.10, 1319),
                          (0.18, 0.28, 1568)], "sine", 0.40),
            "bubble":   ([(0.00, 0.07, 1200)], "sine", 0.16),
            "victory":  ([(0.00, 0.14, 523), (0.13, 0.14, 659), (0.26, 0.14, 784),
                          (0.39, 0.16, 1047), (0.54, 0.40, 784),
                          (0.54, 0.40, 1047)], "soft", 0.46),
            "splash":   ([(0.00, 0.10, 700), (0.05, 0.14, 420)], "sine", 0.22),
        }
        for name, (notes, wave, vol) in recipes.items():
            try:
                self.sounds[name] = _render_notes(notes, notes[-1][0] + notes[-1][1] + 0.02,
                                                  wave=wave, vol=vol)
            except Exception:
                pass
        try:
            self.sounds["ambience"] = _render_notes(
                [(0.0, 3.2, 110), (0.0, 3.2, 165), (0.0, 3.2, 220)],
                3.3, wave="sine", vol=0.10, attack=0.6, release=1.2)
        except Exception:
            pass

    # -- public API ---------------------------------------------------------
    def play(self, name, volume=1.0):
        if not self.enabled or self.muted:
            return
        snd = self.sounds.get(name)
        if snd is None:
            return
        try:
            snd.set_volume(clamp(self.volume * volume, 0.0, 1.0))
            snd.play()
        except Exception:
            pass

    def start_ambience(self):
        if not self.enabled or self.muted:
            return
        snd = self.sounds.get("ambience")
        if snd is None:
            return
        try:
            snd.set_volume(self.volume * 0.35)
            snd.play(loops=-1)
        except Exception:
            pass

    def stop_ambience(self):
        snd = self.sounds.get("ambience")
        if snd is not None:
            try:
                snd.stop()
            except Exception:
                pass

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted:
            self.stop_ambience()
        else:
            self.start_ambience()
        return self.muted

    def set_volume(self, v):
        self.volume = clamp(v, 0.0, 1.0)


# ==============================================================================
# 5. CREATURE / OBJECT ART  (100% procedural vector art - no image files)
# ==============================================================================

# --- offsetting draw proxy -------------------------------------------------
class _OffsetDraw:
    """Wraps pygame.draw so art can be drawn around a local (0,0) origin."""
    ox = 0.0
    oy = 0.0

    def _p(self, pt):
        return (pt[0] + self.ox, pt[1] + self.oy)

    def _ps(self, pts):
        return [(x + self.ox, y + self.oy) for x, y in pts]

    def _r(self, rect):
        r = pygame.Rect(rect)
        r.move_ip(int(self.ox), int(self.oy))
        return r

    def circle(self, surf, color, center, radius, width=0):
        return pygame.draw.circle(surf, color, self._p(center), int(radius), width)

    def ellipse(self, surf, color, rect, width=0):
        return pygame.draw.ellipse(surf, color, self._r(rect), width)

    def rect(self, surf, color, rect, width=0, border_radius=0, **kw):
        return pygame.draw.rect(surf, color, self._r(rect), width,
                                border_radius=border_radius, **kw)

    def line(self, surf, color, start, end, width=1):
        return pygame.draw.line(surf, color, self._p(start), self._p(end), width)

    def lines(self, surf, color, closed, pts, width=1):
        return pygame.draw.lines(surf, color, closed, self._ps(pts), width)

    def polygon(self, surf, color, pts, width=0):
        return pygame.draw.polygon(surf, color, self._ps(pts), width)

    def arc(self, surf, color, rect, start, stop, width=1):
        return pygame.draw.arc(surf, color, self._r(rect), start, stop, width)


_D = _OffsetDraw()


def draw_clownfish(surf, s, t):
    wob = math.sin(t * 7.0) * 0.10
    body = pygame.Rect(0, 0, int(1.75 * s), int(1.02 * s))
    body.center = (0, 0)
    # tail
    _D.polygon(surf, (232, 108, 34), [
        (-0.72 * s, 0), (-1.28 * s, -0.44 * s + wob * s),
        (-1.10 * s, 0), (-1.28 * s, 0.44 * s + wob * s)])
    # fins
    _D.polygon(surf, (255, 150, 60), [
        (-0.15 * s, -0.42 * s), (0.12 * s, -0.40 * s), (0.0, -0.78 * s)])
    _D.polygon(surf, (255, 150, 60), [
        (-0.20 * s, 0.40 * s), (0.10 * s, 0.38 * s), (-0.06 * s, 0.72 * s)])
    # body
    _D.ellipse(surf, (255, 140, 50), body)
    # white stripes clipped to the body
    prev = surf.get_clip()
    surf.set_clip(_D._r(body))
    for dx, w in ((-0.34, 0.20), (0.02, 0.24), (0.40, 0.16)):
        r = pygame.Rect(0, 0, int(w * s), int(1.10 * s))
        r.center = (int(dx * s), 0)
        _D.ellipse(surf, (255, 252, 245), r)
    surf.set_clip(prev)
    _D.ellipse(surf, (214, 96, 26), body, 3)
    # eye
    _D.circle(surf, (255, 255, 255), (int(0.56 * s), int(-0.12 * s)),
                       max(2, int(0.16 * s)))
    _D.circle(surf, (18, 22, 34), (int(0.60 * s), int(-0.12 * s)),
                       max(1, int(0.09 * s)))


def draw_turtle(surf, s, t):
    bob = math.sin(t * 1.6) * 0.04
    # flippers
    for sx, sy, ang in ((0.62, -0.55, -30), (0.62, 0.55, 30),
                        (-0.55, -0.5, 30), (-0.55, 0.5, -30)):
        flap = math.sin(t * 2.2 + sx) * 0.12
        w, h = int(0.55 * s), int(0.26 * s)
        r = pygame.Rect(0, 0, w, h)
        r.center = (int((sx + flap) * s), int((sy + bob) * s))
        _D.ellipse(surf, (86, 150, 108), r)
    # shell
    shell = pygame.Rect(0, 0, int(1.55 * s), int(1.30 * s))
    shell.center = (0, int(bob * s))
    _D.ellipse(surf, (58, 122, 92), shell)
    _D.ellipse(surf, (36, 88, 66), shell, 4)
    # shell plates
    prev = surf.get_clip()
    surf.set_clip(_D._r(shell))
    for i in range(3):
        r = pygame.Rect(0, 0, int(0.46 * s), int(0.40 * s))
        r.center = (int((-0.34 + i * 0.34) * s), int(bob * s))
        _D.ellipse(surf, (78, 152, 112), r, 3)
    surf.set_clip(prev)
    # head
    head = (int(0.92 * s), int((0.02 + bob) * s))
    _D.circle(surf, (108, 176, 128), head, int(0.32 * s))
    _D.circle(surf, (20, 30, 24), (int(1.02 * s), int(-0.05 * s)),
                       max(2, int(0.07 * s)))
    # little tail
    _D.polygon(surf, (86, 150, 108), [
        (-0.78 * s, 0), (-1.02 * s, -0.12 * s), (-1.02 * s, 0.12 * s)])


def draw_dolphin(surf, s, t):
    bend = math.sin(t * 3.0) * 0.06
    body = [(1.25 * s, 0.02 * s), (0.72 * s, -0.34 * s), (0.10 * s, -0.40 * s),
            (-0.55 * s, -0.18 * s), (-0.95 * s, -0.30 * s),
            (-1.18 * s, 0.0), (-0.95 * s, 0.22 * s),
            (-0.40 * s, 0.30 * s), (0.30 * s, 0.34 * s), (0.90 * s, 0.22 * s)]
    body = [(x, y + bend * s * (1 - i / 10.0)) for i, (x, y) in enumerate(body)]
    _D.polygon(surf, (86, 156, 202), body)
    _D.polygon(surf, (150, 206, 238), [
        (0.30 * s, 0.10 * s), (0.80 * s, 0.16 * s), (0.30 * s, 0.32 * s)])
    # dorsal fin
    _D.polygon(surf, (86, 152, 196), [
        (-0.15 * s, -0.38 * s), (0.18 * s, -0.34 * s), (-0.05 * s, -0.78 * s)])
    # tail fluke
    _D.polygon(surf, (86, 152, 196), [
        (-1.10 * s, 0.0), (-1.42 * s, -0.40 * s), (-1.26 * s, 0.02 * s),
        (-1.42 * s, 0.38 * s)])
    # beak
    _D.polygon(surf, (128, 190, 222), [
        (1.10 * s, -0.06 * s), (1.52 * s, 0.04 * s), (1.10 * s, 0.12 * s)])
    _D.circle(surf, (16, 26, 40), (int(0.92 * s), int(-0.06 * s)),
                       max(2, int(0.07 * s)))


def draw_whale(surf, s, t):
    body = pygame.Rect(0, 0, int(2.5 * s), int(1.35 * s))
    body.center = (0, 0)
    _D.ellipse(surf, (52, 100, 162), body)
    belly = pygame.Rect(0, 0, int(2.1 * s), int(0.55 * s))
    belly.center = (int(0.12 * s), int(0.34 * s))
    _D.ellipse(surf, (168, 200, 226), belly)
    # tail
    _D.polygon(surf, (52, 100, 156), [
        (-1.15 * s, 0.0), (-1.62 * s, -0.52 * s), (-1.42 * s, 0.02 * s),
        (-1.62 * s, 0.52 * s)])
    # pectoral fin
    _D.polygon(surf, (58, 106, 162), [
        (0.30 * s, 0.30 * s), (0.62 * s, 0.62 * s), (0.05 * s, 0.52 * s)])
    # dorsal ridge
    _D.polygon(surf, (58, 106, 162), [
        (-0.45 * s, -0.52 * s), (-0.18 * s, -0.56 * s), (-0.30 * s, -0.80 * s)])
    # grooves
    for i in range(3):
        _D.line(surf, (120, 156, 196),
                         (0.30 * s, (0.30 + i * 0.12) * s),
                         (0.95 * s, (0.20 + i * 0.12) * s), 2)
    _D.circle(surf, (12, 20, 34), (int(0.88 * s), int(-0.16 * s)),
                       max(2, int(0.08 * s)))
    _D.circle(surf, (255, 255, 255), (int(0.92 * s), int(-0.19 * s)),
                       max(1, int(0.03 * s)))


def draw_seahorse(surf, s, t):
    sway = math.sin(t * 1.8) * 0.05
    # head + snout
    _D.circle(surf, (250, 190, 70), (int(0.30 * s), int(-0.62 * s)),
                       int(0.30 * s))
    _D.polygon(surf, (250, 190, 70), [
        (0.48 * s, -0.72 * s), (0.92 * s, -0.60 * s), (0.48 * s, -0.48 * s)])
    # body
    pts = [(0.34 * s, -0.34 * s), (0.30 * s, 0.10 * s), (0.10 * s, 0.46 * s),
           (-0.14 * s, 0.62 * s), (-0.10 * s, 0.26 * s), (0.04 * s, -0.14 * s)]
    pts = [(x + sway * s, y) for x, y in pts]
    _D.polygon(surf, (244, 176, 58), pts)
    # curled tail
    for i in range(14):
        a = i / 14.0 * math.pi * 1.6
        r = 0.26 * s * (1 - i / 20.0)
        px = -0.14 * s - math.sin(a) * r + sway * s
        py = 0.62 * s + (1 - math.cos(a)) * r * 0.9
        _D.circle(surf, (232, 160, 48), (int(px), int(py)),
                           max(2, int(0.09 * s)))
    # dorsal fin
    _D.polygon(surf, (255, 214, 130), [
        (-0.10 * s, -0.10 * s), (-0.34 * s, 0.10 * s), (-0.08 * s, 0.26 * s)])
    # eye
    _D.circle(surf, (40, 30, 12), (int(0.38 * s), int(-0.66 * s)),
                       max(2, int(0.07 * s)))


def draw_octopus(surf, s, t):
    # eight arms
    for i in range(8):
        side = -1 if i < 4 else 1
        k = i % 4
        base_x = (-0.30 + k * 0.20) * s
        for j in range(9):
            f = j / 8.0
            wave = math.sin(t * 2.2 + i * 0.8 + f * 2.4) * 0.14 * s * f
            px = base_x + side * f * 0.42 * s + wave
            py = 0.28 * s + f * (0.70 + k * 0.06) * s
            _D.circle(surf, (206, 96, 150), (int(px), int(py)),
                               max(3, int(0.14 * s * (1 - f * 0.6))))
    # head
    head = pygame.Rect(0, 0, int(1.10 * s), int(1.00 * s))
    head.center = (0, int(-0.14 * s))
    _D.ellipse(surf, (232, 118, 172), head)
    _D.ellipse(surf, (196, 82, 138), head, 3)
    # eyes
    for sx in (-0.24, 0.24):
        _D.circle(surf, (255, 255, 255),
                           (int(sx * s), int(-0.20 * s)), max(3, int(0.15 * s)))
        _D.circle(surf, (30, 20, 40),
                           (int((sx + 0.04) * s), int(-0.20 * s)),
                           max(2, int(0.08 * s)))
    # spots
    for sx, sy in ((-0.34, 0.10), (0.30, 0.06), (0.0, 0.24)):
        _D.circle(surf, (250, 168, 204),
                           (int(sx * s), int(sy * s)), max(2, int(0.07 * s)))


def draw_starfish(surf, s, t):
    rot = t * 0.25
    pts = []
    for i in range(10):
        ang = rot - math.pi / 2 + i * math.pi / 5
        r = s * (0.95 if i % 2 == 0 else 0.40)
        pts.append((math.cos(ang) * r, math.sin(ang) * r))
    _D.polygon(surf, (255, 142, 96), pts)
    _D.polygon(surf, (222, 100, 62), pts, 3)
    for i in range(5):
        ang = rot - math.pi / 2 + i * math.pi * 2 / 5
        _D.circle(surf, (255, 196, 150),
                           (int(math.cos(ang) * s * 0.55),
                            int(math.sin(ang) * s * 0.55)), max(2, int(0.08 * s)))


def draw_jellyfish(surf, s, t, color=(196, 150, 255)):
    pulse = 1.0 + math.sin(t * 2.4) * 0.08
    dome = pygame.Rect(0, 0, int(1.15 * s * pulse), int(0.95 * s * pulse))
    dome.center = (0, int(-0.12 * s))
    _D.ellipse(surf, (*color, 190), dome)
    _D.ellipse(surf, shade(color, 0.8), dome, 3)
    _D.arc(surf, (255, 255, 255), dome, 0.2, math.pi - 0.2, 3)
    # tentacles
    for i in range(6):
        bx = (-0.42 + i * 0.17) * s
        pts = []
        for j in range(10):
            f = j / 9.0
            pts.append((bx + math.sin(t * 3.0 + i + f * 3.0) * 0.12 * s * f,
                        0.30 * s + f * 0.85 * s))
        if len(pts) > 1:
            _D.lines(surf, (*shade(color, 1.05), 200), False, pts, 4)


def draw_seal(surf, s, t):
    flap = math.sin(t * 2.6) * 0.10
    body = pygame.Rect(0, 0, int(1.75 * s), int(0.95 * s))
    body.center = (0, 0)
    _D.ellipse(surf, (128, 146, 168), body)
    # head
    _D.circle(surf, (142, 160, 182), (int(0.80 * s), int(-0.10 * s)),
                       int(0.36 * s))
    # snout
    _D.ellipse(surf, (168, 184, 204),
                        pygame.Rect(int(0.90 * s), int(-0.14 * s),
                                    int(0.30 * s), int(0.22 * s)))
    _D.circle(surf, (30, 36, 48), (int(1.20 * s), int(-0.06 * s)),
                       max(2, int(0.05 * s)))
    # flippers
    _D.polygon(surf, (112, 130, 152), [
        (0.30 * s, 0.30 * s), (0.52 * s, (0.62 + flap) * s), (0.06 * s, 0.42 * s)])
    _D.polygon(surf, (112, 130, 152), [
        (-0.30 * s, 0.28 * s), (-0.52 * s, (0.58 - flap) * s), (-0.05 * s, 0.40 * s)])
    # tail
    _D.polygon(surf, (112, 130, 152), [
        (-0.80 * s, 0), (-1.16 * s, -0.30 * s), (-1.16 * s, 0.30 * s)])
    _D.circle(surf, (24, 30, 40), (int(0.88 * s), int(-0.20 * s)),
                       max(2, int(0.07 * s)))


def draw_stingray(surf, s, t):
    flap = math.sin(t * 2.0) * 0.18
    body = [(1.10 * s, 0.0), (0.30 * s, (-0.62 - flap) * s),
            (-0.60 * s, (-0.30 - flap * 0.4) * s), (-1.05 * s, 0.0),
            (-0.60 * s, (0.30 + flap * 0.4) * s),
            (0.30 * s, (0.62 + flap) * s)]
    _D.polygon(surf, (96, 116, 156), body)
    _D.polygon(surf, (128, 148, 186), [
        (0.80 * s, 0.0), (0.10 * s, -0.30 * s), (-0.30 * s, 0.0),
        (0.10 * s, 0.30 * s)])
    # tail
    pts = [(-1.0 * s, 0)]
    for i in range(6):
        f = i / 5.0
        pts.append((-1.0 * s - f * 0.9 * s, math.sin(t * 3 + f * 4) * 0.12 * s))
    _D.lines(surf, (80, 96, 132), False, pts, 4)
    for sx in (0.42, 0.30):
        _D.circle(surf, (20, 26, 38), (int(sx * s), int(-0.14 * s)),
                           max(2, int(0.06 * s)))


CREATURE_DRAW = {
    "clownfish": draw_clownfish,
    "turtle": draw_turtle,
    "dolphin": draw_dolphin,
    "whale": draw_whale,
    "seahorse": draw_seahorse,
    "octopus": draw_octopus,
    "starfish": draw_starfish,
    "jellyfish": draw_jellyfish,
    "seal": draw_seal,
    "stingray": draw_stingray,
}


def draw_creature(surface, kind, cx, cy, size, t, flip=1, alpha=255, scale=1.0):
    """Draw a marine creature centred on (cx, cy). `size` is its radius."""
    fn = CREATURE_DRAW.get(kind, draw_clownfish)
    s = max(6.0, size * scale)
    pad = int(s * 3.6) + 10
    tmp = pygame.Surface((pad, pad), pygame.SRCALPHA)
    _D.ox = _D.oy = pad / 2.0
    try:
        fn(tmp, s, t)
    finally:
        _D.ox = _D.oy = 0.0
    if flip < 0:
        tmp = pygame.transform.flip(tmp, True, False)
    if alpha < 255:
        tmp.set_alpha(alpha)
    surface.blit(tmp, (int(cx - pad / 2), int(cy - pad / 2)))


# --- pollution -------------------------------------------------------------

def draw_bottle(surf, s, t):
    body = pygame.Rect(0, 0, int(0.52 * s), int(1.10 * s))
    body.center = (0, int(0.10 * s))
    _D.rect(surf, (170, 222, 236, 235), body, border_radius=int(0.14 * s))
    _D.rect(surf, (110, 178, 200), body, 3, border_radius=int(0.14 * s))
    neck = pygame.Rect(0, 0, int(0.24 * s), int(0.26 * s))
    neck.midbottom = (0, int(-0.45 * s))
    _D.rect(surf, (170, 222, 236, 235), neck, border_radius=4)
    _D.rect(surf, (110, 178, 200), neck, 3, border_radius=4)
    cap = pygame.Rect(0, 0, int(0.30 * s), int(0.14 * s))
    cap.midbottom = (0, int(-0.72 * s))
    _D.rect(surf, (60, 120, 200), cap, border_radius=4)
    _D.rect(surf, (232, 248, 252),
                     pygame.Rect(int(-0.16 * s), int(-0.30 * s),
                                 int(0.12 * s), int(0.70 * s)),
                     border_radius=4)


def draw_bag(surf, s, t):
    wob = math.sin(t * 3) * 0.05 * s
    pts = [(-0.50 * s, -0.60 * s), (0.50 * s, -0.60 * s),
           (0.62 * s + wob, 0.0), (0.44 * s, 0.70 * s),
           (-0.44 * s, 0.70 * s), (-0.62 * s + wob, 0.0)]
    _D.polygon(surf, (238, 246, 250, 220), pts)
    _D.polygon(surf, (170, 190, 205), pts, 3)
    for i in range(3):
        _D.line(surf, (196, 214, 226),
                         (-0.34 * s, (-0.30 + i * 0.26) * s),
                         (0.34 * s, (-0.34 + i * 0.26) * s), 3)


def draw_can(surf, s, t):
    body = pygame.Rect(0, 0, int(0.52 * s), int(0.90 * s))
    body.center = (0, 0)
    _D.rect(surf, (214, 74, 74), body, border_radius=int(0.10 * s))
    _D.rect(surf, (240, 240, 245),
                     pygame.Rect(body.x, int(body.centery - 0.10 * s),
                                 body.w, int(0.22 * s)))
    top = pygame.Rect(0, 0, body.w, int(0.20 * s))
    top.center = (0, int(-0.45 * s))
    _D.ellipse(surf, (188, 196, 206), top)
    _D.ellipse(surf, (120, 130, 142), top, 2)
    _D.rect(surf, (150, 160, 172), body, 3,
                     border_radius=int(0.10 * s))


def draw_net(surf, s, t):
    wob = math.sin(t * 2.0) * 0.04 * s
    for i in range(5):
        x = (-0.6 + i * 0.3) * s + wob
        _D.line(surf, (226, 226, 214, 220),
                         (x, -0.65 * s), (x + 0.08 * s, 0.65 * s), 3)
    for i in range(5):
        y = (-0.55 + i * 0.28) * s
        _D.line(surf, (226, 226, 214, 220),
                         (-0.62 * s, y + wob), (0.62 * s, y - wob), 3)
    for x, y in ((-0.66, -0.68), (0.66, -0.68)):
        _D.circle(surf, (255, 178, 72), (int(x * s), int(y * s)),
                           max(3, int(0.10 * s)))


def draw_straw(surf, s, t):
    ang = math.sin(t * 1.6) * 0.15
    x1, y1 = -0.45 * s, 0.55 * s
    x2, y2 = 0.30 * s, -0.55 * s
    _D.line(surf, (250, 250, 250), (x1, y1), (x2, y2), max(6, int(0.14 * s)))
    _D.line(surf, (230, 96, 120),
                     (x1 + 0.02 * s, y1), (x2, y2 + ang * s), max(3, int(0.05 * s)))


def draw_tyre(surf, s, t):
    _D.circle(surf, (44, 48, 56), (0, 0), int(0.66 * s))
    _D.circle(surf, (16, 90, 110), (0, 0), int(0.34 * s))
    _D.circle(surf, (70, 76, 86), (0, 0), int(0.66 * s), 4)
    for i in range(8):
        a = i * math.pi / 4 + t * 0.4
        _D.circle(surf, (58, 62, 72),
                           (int(math.cos(a) * 0.50 * s),
                            int(math.sin(a) * 0.50 * s)), max(2, int(0.07 * s)))


def draw_debris(surf, s, t):
    rot = t * 0.8
    pts = []
    for i in range(6):
        a = rot + i * math.pi / 3
        r = s * (0.62 if i % 2 == 0 else 0.40)
        pts.append((math.cos(a) * r, math.sin(a) * r))
    _D.polygon(surf, (196, 186, 158), pts)
    _D.polygon(surf, (150, 140, 116), pts, 3)


POLLUTION_DRAW = {
    "bottle": draw_bottle,
    "bag": draw_bag,
    "can": draw_can,
    "net": draw_net,
    "straw": draw_straw,
    "tyre": draw_tyre,
    "debris": draw_debris,
}

POLLUTION_NAMES = {
    "bottle": "Plastic Bottle",
    "bag": "Plastic Bag",
    "can": "Aluminium Can",
    "net": "Fishing Net",
    "straw": "Plastic Straw",
    "tyre": "Old Tyre",
    "debris": "Floating Waste",
}

PLASTIC_KINDS = {"bottle", "bag", "straw", "net"}


def draw_pollution(surface, kind, cx, cy, size, t, alpha=255, scale=1.0):
    fn = POLLUTION_DRAW.get(kind, draw_debris)
    s = max(6.0, size * scale)
    pad = int(s * 2.6) + 10
    tmp = pygame.Surface((pad, pad), pygame.SRCALPHA)
    _D.ox = _D.oy = pad / 2.0
    try:
        fn(tmp, s, t)
    finally:
        _D.ox = _D.oy = 0.0
    if alpha < 255:
        tmp.set_alpha(alpha)
    surface.blit(tmp, (int(cx - pad / 2), int(cy - pad / 2)))


# --- hazards ---------------------------------------------------------------

def draw_urchin(surf, s, t):
    for i in range(16):
        a = i * math.pi / 8 + t * 0.3
        r0, r1 = 0.42 * s, 0.98 * s
        _D.line(surf, (52, 40, 78),
                         (math.cos(a) * r0, math.sin(a) * r0),
                         (math.cos(a) * r1, math.sin(a) * r1), 4)
    _D.circle(surf, (86, 60, 128), (0, 0), int(0.44 * s))
    _D.circle(surf, (128, 96, 176), (0, 0), int(0.28 * s))


def draw_eel(surf, s, t):
    pts = []
    for i in range(16):
        f = i / 15.0
        pts.append(((-1.1 + 2.2 * f) * s,
                    math.sin(t * 4.0 + f * 6.0) * 0.28 * s))
    _D.lines(surf, (86, 120, 70), False, pts, max(6, int(0.30 * s)))
    _D.lines(surf, (140, 190, 96), False, pts, max(3, int(0.16 * s)))
    hx, hy = pts[-1]
    _D.circle(surf, (120, 170, 90), (int(hx), int(hy)),
                       max(4, int(0.24 * s)))
    _D.circle(surf, (250, 240, 120), (int(hx + 0.06 * s), int(hy - 0.06 * s)),
                       max(2, int(0.07 * s)))
    for i in range(3):
        a = t * 6 + i * 2.1
        _D.line(surf, (250, 244, 150),
                         (hx + math.cos(a) * 0.3 * s, hy + math.sin(a) * 0.3 * s),
                         (hx + math.cos(a) * 0.55 * s, hy + math.sin(a) * 0.55 * s), 3)


def draw_rock(surf, s, t):
    pts = [(-0.80 * s, 0.55 * s), (-0.55 * s, -0.30 * s), (-0.10 * s, -0.62 * s),
           (0.45 * s, -0.40 * s), (0.78 * s, 0.20 * s), (0.50 * s, 0.62 * s)]
    _D.polygon(surf, (72, 86, 100), pts)
    _D.polygon(surf, (100, 116, 132), pts, 4)
    _D.circle(surf, (58, 70, 84), (int(-0.20 * s), int(0.10 * s)),
                       max(3, int(0.16 * s)))


def draw_danger_zone(surf, s, t):
    pulse = 1.0 + math.sin(t * 2.0) * 0.06
    for i in range(3):
        r = int((0.55 + i * 0.14) * s * pulse)
        _D.circle(surf, (170, 90, 160, 60 - i * 12), (0, 0), r)
    _D.circle(surf, (150, 80, 150, 90), (0, 0), int(0.50 * s * pulse))
    for i in range(5):
        a = t + i * 1.25
        _D.circle(surf, (210, 150, 220, 120),
                           (int(math.cos(a) * 0.42 * s),
                            int(math.sin(a) * 0.42 * s)), max(3, int(0.09 * s)))


HAZARD_DRAW = {
    "jellyfish": lambda s_, sz, t: draw_jellyfish(s_, sz, t, color=(255, 128, 168)),
    "urchin": draw_urchin,
    "eel": draw_eel,
    "rock": draw_rock,
    "zone": draw_danger_zone,
}

HAZARD_NAMES = {
    "jellyfish": "Jellyfish",
    "urchin": "Sea Urchin",
    "eel": "Electric Eel",
    "rock": "Sharp Rocks",
    "zone": "Polluted Water",
}

HAZARD_WHY = {
    "jellyfish": "Jellyfish sting. Look, but do not touch!",
    "urchin": "Sea urchins have sharp spines. Keep your distance!",
    "eel": "Electric eels make a strong spark. Give them space!",
    "rock": "Sharp rocks can hurt. Swim around them!",
    "zone": "That water is dirty. Clean it from a distance!",
}


def draw_hazard(surface, kind, cx, cy, size, t, alpha=255, scale=1.0):
    fn = HAZARD_DRAW.get(kind, draw_rock)
    s = max(6.0, size * scale)
    pad = int(s * 3.2) + 10
    tmp = pygame.Surface((pad, pad), pygame.SRCALPHA)
    _D.ox = _D.oy = pad / 2.0
    try:
        fn(tmp, s, t)
    finally:
        _D.ox = _D.oy = 0.0
    if alpha < 255:
        tmp.set_alpha(alpha)
    surface.blit(tmp, (int(cx - pad / 2), int(cy - pad / 2)))


# --- coral -----------------------------------------------------------------

def draw_coral(surface, x, y, size, color, health=1.0, t=0.0, seed=0):
    """Recursive branching coral. health 0 = grey skeleton, 1 = alive."""
    rnd = random.Random(seed)
    col = lerp_color((132, 126, 120), color, clamp(health, 0, 1))
    sway = math.sin(t * 0.8 + seed) * 0.06 * size

    def branch(bx, by, ang, length, width, depth):
        if depth <= 0 or length < 4:
            return
        ex = bx + math.cos(ang) * length + sway * (4 - depth)
        ey = by + math.sin(ang) * length
        _D.line(surface, col, (bx, by), (ex, ey), max(2, int(width)))
        for _ in range(2):
            branch(ex, ey, ang + rnd.uniform(-0.6, 0.6) - 0.08,
                   length * rnd.uniform(0.55, 0.78), width * 0.68, depth - 1)

    base_w = max(6, int(size * 0.16))
    _D.line(surface, col, (x, y), (x, y - size * 0.35), base_w)
    for i in range(3):
        branch(x, y - size * 0.30, -math.pi / 2 + (i - 1) * 0.45,
               size * 0.42, base_w * 0.8, 3)
    if health > 0.5:
        for i in range(4):
            px = x + math.cos(i * 1.7 + seed) * size * 0.35
            py = y - size * 0.55 + math.sin(i * 2.1 + seed) * size * 0.2
            _D.circle(surface, shade(col, 1.15), (int(px), int(py)),
                               max(2, int(size * 0.05)))


def draw_seaweed(surface, x, y, height, color, t, phase=0.0):
    pts = []
    for i in range(9):
        f = i / 8.0
        pts.append((x + math.sin(t * 1.2 + phase + f * 2.4) * height * 0.10 * f,
                    y - f * height))
    if len(pts) > 1:
        pygame.draw.lines(surface, color, False, pts, max(4, int(height * 0.09)))


# ==============================================================================
# 6. GAME DATA  (animals, facts, quiz questions, missions)
# ==============================================================================

ANIMALS = {
    "clownfish": {
        "name": "Clownfish",
        "fact": "Clownfish live among sea anemone tentacles. The anemone keeps them safe and they keep it clean.",
        "size": 52, "speed": 120, "pattern": "group", "depth": "mid",
    },
    "turtle": {
        "name": "Sea Turtle",
        "fact": "Sea turtles use their flippers to swim. Some travel thousands of kilometres across the ocean.",
        "size": 76, "speed": 62, "pattern": "slow", "depth": "mid",
    },
    "dolphin": {
        "name": "Dolphin",
        "fact": "Dolphins are intelligent mammals. They breathe air and talk using clicks and whistles.",
        "size": 82, "speed": 165, "pattern": "fast", "depth": "mid",
    },
    "whale": {
        "name": "Blue Whale",
        "fact": "The blue whale is the largest animal that has ever lived - bigger than any dinosaur.",
        "size": 130, "speed": 46, "pattern": "slow", "depth": "mid",
    },
    "seahorse": {
        "name": "Seahorse",
        "fact": "A seahorse is a fish that swims standing upright. The father carries the eggs.",
        "size": 50, "speed": 46, "pattern": "vertical", "depth": "low",
    },
    "octopus": {
        "name": "Octopus",
        "fact": "An octopus has eight arms and three hearts, and it can change colour to hide.",
        "size": 66, "speed": 52, "pattern": "drift", "depth": "low",
    },
    "starfish": {
        "name": "Starfish",
        "fact": "A starfish has five arms and can grow a new arm if one breaks off.",
        "size": 56, "speed": 14, "pattern": "static", "depth": "floor",
    },
    "jellyfish": {
        "name": "Jellyfish",
        "fact": "Jellyfish have no bones and no brain. They drift wherever the currents take them.",
        "size": 58, "speed": 42, "pattern": "vertical", "depth": "mid",
    },
    "seal": {
        "name": "Seal",
        "fact": "Seals are mammals that live in the sea but must come to the surface to breathe.",
        "size": 74, "speed": 96, "pattern": "fast", "depth": "mid",
    },
    "stingray": {
        "name": "Stingray",
        "fact": "Stingrays glide along the sandy sea floor and are close relatives of sharks.",
        "size": 72, "speed": 78, "pattern": "glide", "depth": "low",
    },
}

ANIMAL_ORDER = list(ANIMALS.keys())

QUIZ_QUESTIONS = [
    {"q": "Which animal is a mammal?", "answer": "dolphin",
     "pool": ["dolphin", "clownfish", "octopus", "starfish"],
     "why": "Dolphins breathe air and feed their babies milk."},
    {"q": "I have eight arms. Who am I?", "answer": "octopus",
     "pool": ["octopus", "starfish", "seahorse", "turtle"],
     "why": "The octopus has eight arms and three hearts."},
    {"q": "I have a hard shell and swim with flippers.", "answer": "turtle",
     "pool": ["turtle", "jellyfish", "dolphin", "clownfish"],
     "why": "Sea turtles are reptiles with a bony shell."},
    {"q": "I am the largest animal on Earth.", "answer": "whale",
     "pool": ["whale", "dolphin", "stingray", "seal"],
     "why": "A blue whale can grow longer than 30 metres."},
    {"q": "I look like a small horse and live in the sea.", "answer": "seahorse",
     "pool": ["seahorse", "clownfish", "starfish", "octopus"],
     "why": "The seahorse is a fish that swims upright."},
    {"q": "I have five arms and can regrow one.", "answer": "starfish",
     "pool": ["starfish", "seahorse", "seal", "turtle"],
     "why": "Starfish can regrow a lost arm."},
    {"q": "Which of these animals is NOT a fish?", "answer": "dolphin",
     "pool": ["dolphin", "clownfish", "seahorse", "stingray"],
     "why": "A dolphin is a mammal - it breathes air."},
    {"q": "Which animal must come to the surface to breathe?", "answer": "whale",
     "pool": ["whale", "clownfish", "octopus", "starfish"],
     "why": "Whales are mammals and breathe through a blowhole."},
    {"q": "Which creature has no bones and no brain?", "answer": "jellyfish",
     "pool": ["jellyfish", "turtle", "seal", "dolphin"],
     "why": "A jellyfish is mostly water and drifts with the current."},
    {"q": "Which animal glides over the sandy sea floor?", "answer": "stingray",
     "pool": ["stingray", "dolphin", "clownfish", "seahorse"],
     "why": "Stingrays are flat fish that glide above the sand."},
    {"q": "Which animal keeps its eggs safe in a sea anemone?", "answer": "clownfish",
     "pool": ["clownfish", "whale", "starfish", "seal"],
     "why": "Clownfish live safely among anemone tentacles."},
    {"q": "Which of these is a mammal that lives in the sea?", "answer": "seal",
     "pool": ["seal", "turtle", "octopus", "starfish"],
     "why": "Seals are mammals: warm blooded and air breathing."},
    {"q": "Coral reefs are made by living creatures. What are they?",
     "answer": "animals", "pool": ["animals", "plants", "rocks", "sponges"],
     "why": "Corals are tiny animals called polyps living in colonies."},
    {"q": "Why is plastic dangerous for sea turtles?",
     "answer": "they mistake it for food",
     "pool": ["they mistake it for food", "it makes water cold",
              "it is too heavy", "it hides the sun"],
     "why": "Plastic bags look like jellyfish, a turtle's food."},
]

MISSION_BLUEPRINTS = [
    {"key": "dive", "type": "explore", "title": "MISSION 1 - DIVE INTO THE OCEAN",
     "instruction": "Point at a sea creature and hold to learn about it!",
     "goal": 3, "duration": 55, "spawn": "animals", "count": 6},
    {"key": "rescue", "type": "rescue", "title": "MISSION 2 - SAVE THE SEA CREATURES",
     "instruction": "Find the creature the Ocean Guardian asks for!",
     "goal": 3, "duration": 55, "spawn": "rescue", "count": 5},
    {"key": "clean", "type": "clean", "title": "MISSION 3 - CLEAN THE OCEAN",
     "instruction": "Collect the floating waste. Hold until the ring fills!",
     "goal": 6, "duration": 50, "spawn": "waste", "count": 7},
    {"key": "plastic", "type": "plastic", "title": "MISSION 4 - PLASTIC HUNT",
     "instruction": "Collect only PLASTIC. Leave the sea animals alone!",
     "goal": 5, "duration": 50, "spawn": "mixed", "count": 8},
    {"key": "bonus", "type": "swarm", "title": "BONUS ROUND - NIGHT OCEAN SWARM",
     "instruction": "The ocean is dark! Find the glowing clownfish!",
     "goal": 3, "duration": 45, "spawn": "swarm", "count": 9},
    {"key": "hazard", "type": "hazard", "title": "MISSION 5 - AVOID OCEAN DANGERS",
     "instruction": "Collect the waste - but do not touch the hazards!",
     "goal": 5, "duration": 50, "spawn": "hazard", "count": 8},
    {"key": "quiz", "type": "quiz", "title": "MISSION 6 - MARINE ANIMAL QUIZ",
     "instruction": "Answer the question by pointing at the right picture!",
     "goal": 3, "duration": 60, "spawn": "quiz", "count": 4},
    {"key": "coral", "type": "coral", "title": "MISSION 7 - PROTECT THE CORAL REEF",
     "instruction": "Restore the healthy coral pieces before pollution arrives!",
     "goal": 4, "duration": 55, "spawn": "coral", "count": 5},
]

FIRST_FINAL_INDEX = len(MISSION_BLUEPRINTS)

FINAL_ROUNDS = [
    {"key": "final1", "type": "rescue", "title": "FINAL MISSION - ROUND 1 OF 5",
     "instruction": "Rescue three sea creatures!", "goal": 3, "duration": 20,
     "spawn": "rescue", "count": 5},
    {"key": "final2", "type": "clean", "title": "FINAL MISSION - ROUND 2 OF 5",
     "instruction": "Collect five pieces of pollution!", "goal": 5, "duration": 20,
     "spawn": "waste", "count": 7},
    {"key": "final3", "type": "hazard", "title": "FINAL MISSION - ROUND 3 OF 5",
     "instruction": "Collect the waste and avoid every hazard!", "goal": 4,
     "duration": 18, "spawn": "hazard", "count": 8},
    {"key": "final4", "type": "quiz", "title": "FINAL MISSION - ROUND 4 OF 5",
     "instruction": "Identify three marine animals!", "goal": 3, "duration": 22,
     "spawn": "quiz", "count": 4},
    {"key": "final5", "type": "coral", "title": "FINAL MISSION - ROUND 5 OF 5",
     "instruction": "Restore the coral reef - the whole ocean is watching!",
     "goal": 4, "duration": 25, "spawn": "coral", "count": 5},
]


# ==============================================================================
# 7. PARTICLES AND FLOATING TEXT
# ==============================================================================

class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "color", "size",
                 "gravity", "kind", "drag")

    def __init__(self, x, y, vx, vy, life, color, size, gravity=0.0,
                 kind="dot", drag=0.98):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = self.max_life = life
        self.color = color
        self.size = size
        self.gravity = gravity
        self.kind = kind
        self.drag = drag


class FloatingText:
    __slots__ = ("text", "x", "y", "color", "life", "max_life", "size")

    def __init__(self, text, x, y, color, life=1.3, size=44):
        self.text, self.x, self.y = text, x, y
        self.color = color
        self.life = self.max_life = life
        self.size = size


class ParticleSystem:
    """One shared particle pool for the whole game (cheap, capped, culled)."""

    MAX = 420

    def __init__(self):
        self.particles = []
        self.texts = []

    # -- emitters -----------------------------------------------------------
    def burst(self, x, y, color, count=16, speed=(60, 260), life=(0.5, 1.1),
              size=(3, 8), gravity=90.0, kind="dot"):
        for _ in range(count):
            if len(self.particles) >= self.MAX:
                break
            ang = random.uniform(0, math.tau)
            sp = random.uniform(*speed)
            self.particles.append(Particle(
                x, y, math.cos(ang) * sp, math.sin(ang) * sp,
                random.uniform(*life), color, random.uniform(*size),
                gravity, kind))

    def ring(self, x, y, color, count=18, radius=60, speed=180, life=0.6):
        for i in range(count):
            ang = i / count * math.tau
            if len(self.particles) >= self.MAX:
                break
            self.particles.append(Particle(
                x + math.cos(ang) * radius * 0.3,
                y + math.sin(ang) * radius * 0.3,
                math.cos(ang) * speed, math.sin(ang) * speed,
                life, color, random.uniform(4, 9), 0.0, "spark", 0.93))

    def bubbles(self, x, y, count=6, color=(200, 240, 255)):
        for _ in range(count):
            if len(self.particles) >= self.MAX:
                break
            self.particles.append(Particle(
                x + random.uniform(-14, 14), y,
                random.uniform(-16, 16), random.uniform(-90, -40),
                random.uniform(0.8, 1.6), color, random.uniform(4, 10),
                -30.0, "bubble", 0.99))

    def confetti(self, color_list, count=90):
        for _ in range(count):
            if len(self.particles) >= self.MAX:
                break
            self.particles.append(Particle(
                random.uniform(0, VW), random.uniform(-80, VH * 0.4),
                random.uniform(-70, 70), random.uniform(70, 240),
                random.uniform(2.2, 4.0), random.choice(color_list),
                random.uniform(5, 11), 60.0, "confetti", 1.0))

    def text(self, txt, x, y, color=(255, 240, 160), size=44, life=1.3):
        self.texts.append(FloatingText(txt, x, y, color, life, size))
        if len(self.texts) > 24:
            self.texts.pop(0)

    # -- simulation ---------------------------------------------------------
    def update(self, dt):
        alive = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vy += p.gravity * dt
            p.vx *= p.drag
            p.vy *= p.drag
            p.x += p.vx * dt
            p.y += p.vy * dt
            alive.append(p)
        self.particles = alive
        for t in self.texts:
            t.life -= dt
            t.y -= 70 * dt
        self.texts = [t for t in self.texts if t.life > 0]

    def draw(self, surface):
        for p in self.particles:
            a = clamp(p.life / p.max_life, 0.0, 1.0)
            size = max(1, int(p.size * (0.4 + a * 0.6)))
            col = (*p.color, int(255 * a))
            if p.kind == "bubble":
                pygame.draw.circle(surface, col, (int(p.x), int(p.y)), size, 2)
            elif p.kind == "confetti":
                pygame.draw.rect(surface, col,
                                 pygame.Rect(int(p.x), int(p.y), size * 2, size))
            else:
                pygame.draw.circle(surface, col, (int(p.x), int(p.y)), size)

    def draw_texts(self, surface):
        for t in self.texts:
            a = clamp(t.life / t.max_life, 0.0, 1.0)
            draw_text(surface, t.text, t.size, t.color,
                      (int(t.x), int(t.y)), anchor="center", bold=True,
                      alpha=int(255 * min(1.0, a * 1.6)))


# ==============================================================================
# 8. OCEAN ENVIRONMENT  (living animated underwater world)
# ==============================================================================

class OceanEnvironment:
    """Background ocean: gradient, light rays, bubbles, fish schools, reef."""

    def __init__(self, w=VW, h=VH):
        self.w, self.h = w, h
        self.t = 0.0
        self.night = False
        self._bg = self._build_background()
        self._rays = self._build_rays()
        self.bubbles = [self._new_bubble(True) for _ in range(46)]
        self.schools = self._build_schools()
        self.plankton = [{"x": random.uniform(0, w), "y": random.uniform(0, h),
                          "r": random.uniform(1, 3),
                          "vx": random.uniform(-14, 14),
                          "vy": random.uniform(-10, 10),
                          "a": random.uniform(40, 130)} for _ in range(70)]
        self.corals = self._build_corals()
        self.weeds = self._build_weeds()
        self._coral_cache = {}
        self.seabed = self._build_seabed()

    # -- construction -------------------------------------------------------
    def _build_background(self):
        surf = vertical_gradient((self.w, self.h), (24, 122, 172), (4, 18, 46))
        # sun glow near the top
        glow = glow_surface(300, (150, 230, 255), 42)
        surf.blit(glow, (self.w // 2 - 300, -170), special_flags=pygame.BLEND_RGBA_ADD)
        # distant hills / reefs silhouettes
        for i, (y_off, col) in enumerate(((0.80, (12, 66, 100)),
                                          (0.88, (9, 50, 82)),
                                          (0.95, (7, 38, 66)))):
            pts = [(0, self.h)]
            for x in range(0, self.w + 60, 60):
                pts.append((x, self.h * y_off +
                            math.sin(x * 0.004 + i * 2) * 46 -
                            math.sin(x * 0.011 + i) * 22))
            pts.append((self.w, self.h))
            pygame.draw.polygon(surf, col, pts)
        return surf

    def _build_rays(self):
        surf = pygame.Surface((self.w + 500, self.h), pygame.SRCALPHA)
        for i in range(7):
            x0 = 140 + i * 290
            width = random.randint(50, 100)
            lean = random.randint(-120, 120)
            pts = [(x0, -40), (x0 + width, -40),
                   (x0 + width + lean, self.h * 0.92),
                   (x0 + lean, self.h * 0.92)]
            pygame.draw.polygon(surf, (170, 222, 248, 12), pts)
            pts2 = [(x0 + width * 0.3, -40), (x0 + width * 0.7, -40),
                    (x0 + width * 0.7 + lean, self.h * 0.9),
                    (x0 + width * 0.3 + lean, self.h * 0.9)]
            pygame.draw.polygon(surf, (205, 240, 255, 9), pts2)
        return surf

    def _build_seabed(self):
        surf = pygame.Surface((self.w, int(self.h * 0.22)), pygame.SRCALPHA)
        hh = surf.get_height()
        pts = [(0, hh)]
        for x in range(0, self.w + 40, 40):
            pts.append((x, 26 + math.sin(x * 0.008) * 14 + math.sin(x * 0.021) * 7))
        pts.append((self.w, hh))
        pygame.draw.polygon(surf, (*C["sand"], 255), pts)
        pygame.draw.lines(surf, C["sand_d"], False,
                          [(p[0], p[1] + 6) for p in pts[1:-1]], 5)
        rnd = random.Random(7)
        for _ in range(260):
            x = rnd.uniform(0, self.w)
            y = rnd.uniform(30, hh - 6)
            pygame.draw.circle(surf, shade(C["sand"], rnd.uniform(0.85, 1.05)),
                               (int(x), int(y)), rnd.randint(1, 3))
        return surf

    def _build_corals(self):
        rnd = random.Random(11)
        corals = []
        for i in range(16):
            x = 60 + i * (self.w - 120) / 15 + rnd.uniform(-30, 30)
            corals.append({
                "x": x,
                "y": self.h - rnd.uniform(14, 44),
                "size": rnd.uniform(70, 150),
                "color": rnd.choice([(255, 126, 92), (255, 160, 90),
                                     (226, 96, 140), (255, 196, 100),
                                     (168, 120, 226)]),
                "health": 1.0,
                "seed": rnd.randint(0, 999),
            })
        return corals

    def _build_weeds(self):
        rnd = random.Random(23)
        weeds = []
        for i in range(22):
            weeds.append({
                "x": rnd.uniform(30, self.w - 30),
                "y": self.h - rnd.uniform(6, 30),
                "h": rnd.uniform(90, 230),
                "color": rnd.choice([(34, 130, 96), (44, 158, 110),
                                     (28, 110, 88)]),
                "phase": rnd.uniform(0, 6.28),
            })
        return weeds

    def _build_schools(self):
        rnd = random.Random(5)
        schools = []
        for s in range(4):
            count = rnd.randint(6, 11)
            members = []
            base_y = rnd.uniform(160, self.h * 0.62)
            speed = rnd.choice([-1, 1]) * rnd.uniform(45, 110)
            for i in range(count):
                members.append({
                    "dx": rnd.uniform(-90, 90), "dy": rnd.uniform(-46, 46),
                    "phase": rnd.uniform(0, 6.28), "size": rnd.uniform(7, 13),
                })
            schools.append({
                "x": rnd.uniform(0, self.w), "y": base_y, "speed": speed,
                "members": members, "depth": rnd.uniform(0.55, 1.0),
                "color": rnd.choice([(120, 200, 220), (150, 220, 200),
                                     (200, 220, 160), (160, 190, 240)]),
            })
        return schools

    def _new_bubble(self, anywhere=False):
        return {
            "x": random.uniform(0, self.w),
            "y": random.uniform(0, self.h) if anywhere else self.h + 20,
            "r": random.uniform(3, 12),
            "v": random.uniform(28, 90),
            "phase": random.uniform(0, 6.28),
            "a": random.uniform(60, 170),
        }

    # -- public -------------------------------------------------------------
    def set_night(self, on):
        self.night = bool(on)

    def update(self, dt):
        self.t += dt
        for b in self.bubbles:
            b["y"] -= b["v"] * dt
            b["x"] += math.sin(self.t * 1.6 + b["phase"]) * 16 * dt
            if b["y"] < -30:
                b.update(self._new_bubble())
        for s in self.schools:
            s["x"] += s["speed"] * dt
            if s["speed"] > 0 and s["x"] > self.w + 260:
                s["x"] = -260
            elif s["speed"] < 0 and s["x"] < -260:
                s["x"] = self.w + 260
        for p in self.plankton:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            if p["x"] < -10:
                p["x"] = self.w + 10
            elif p["x"] > self.w + 10:
                p["x"] = -10
            if p["y"] < -10:
                p["y"] = self.h + 10
            elif p["y"] > self.h + 10:
                p["y"] = -10

    # -- drawing ------------------------------------------------------------
    def draw_background(self, surface):
        surface.blit(self._bg, (0, 0))
        # light rays sliding slowly
        off = int(math.sin(self.t * 0.18) * 120)
        ray_alpha = 20 if not self.night else 7
        self._rays.set_alpha(ray_alpha)
        surface.blit(self._rays, (off - 250, 0), special_flags=pygame.BLEND_RGBA_ADD)
        # plankton
        for p in self.plankton:
            a = p["a"] * (0.35 if self.night else 1.0)
            pygame.draw.circle(surface, (220, 245, 255, int(a)),
                               (int(p["x"]), int(p["y"])), int(p["r"]))

    def draw_seabed(self, surface):
        surface.blit(self.seabed, (0, self.h - self.seabed.get_height()))
        for w in self.weeds:
            draw_seaweed(surface, w["x"], w["y"], w["h"], w["color"], self.t,
                         w["phase"])
        for c in self.corals:
            key = (c["seed"], round(c["health"], 1))
            entry = self._coral_cache.get(key)
            if entry is None:
                size = int(c["size"])
                pad = int(size * 1.6) + 20
                surf = pygame.Surface((pad, pad), pygame.SRCALPHA)
                draw_coral(surf, pad // 2, pad - 8, c["size"], c["color"],
                           c["health"], 0.0, c["seed"])
                entry = (surf, pad // 2, pad - 8)
                self._coral_cache[key] = entry
            surf, ox, oy = entry
            sway = math.sin(self.t * 0.8 + c["seed"]) * 3.0
            surface.blit(surf, (int(c["x"] - ox + sway), int(c["y"] - oy)))

    def draw_fish_schools(self, surface):
        for s in self.schools:
            for m in s["members"]:
                x = s["x"] + m["dx"] + math.sin(self.t * 1.4 + m["phase"]) * 16
                y = s["y"] + m["dy"] + math.cos(self.t * 1.1 + m["phase"]) * 12
                col = shade(s["color"], s["depth"])
                flip = 1 if s["speed"] > 0 else -1
                sz = m["size"]
                body = pygame.Rect(0, 0, int(sz * 2.2), int(sz))
                body.center = (int(x), int(y))
                pygame.draw.ellipse(surface, col, body)
                tip = body.left if flip > 0 else body.right
                pygame.draw.polygon(surface, shade(col, 0.8), [
                    (tip, y), (tip - flip * sz * 0.8, y - sz * 0.6),
                    (tip - flip * sz * 0.8, y + sz * 0.6)])

    def draw_bubbles(self, surface):
        for b in self.bubbles:
            a = int(b["a"] * (0.8 if not self.night else 1.0))
            pygame.draw.circle(surface, (210, 245, 255, a),
                               (int(b["x"]), int(b["y"])), int(b["r"]), 2)
            pygame.draw.circle(surface, (255, 255, 255, min(255, a + 40)),
                               (int(b["x"] - b["r"] * 0.3),
                                int(b["y"] - b["r"] * 0.3)),
                               max(1, int(b["r"] * 0.28)))

    def draw_foreground(self, surface):
        self.draw_bubbles(surface)

    def draw_night_tint(self, surface):
        if not self.night:
            return
        tint = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        tint.fill((4, 8, 40, 118))
        surface.blit(tint, (0, 0))


# ==============================================================================
# 9. INTERACTIVE ENTITIES
# ==============================================================================

class InteractiveObject:
    """Anything the LiDAR/mouse pointer can point at and hold to select."""

    kind = "object"

    def __init__(self, x, y, radius, label="", selectable=True):
        self.x = float(x)
        self.y = float(y)
        self.radius = max(MIN_HIT_RADIUS, float(radius))
        self.label = label
        self.selectable = selectable
        self.progress = {}        # player_id -> seconds held
        self.hover = set()        # player ids currently pointing at it
        self.cooldown_left = 0.0
        self.hit_pad = HIT_PAD
        self.alive = True
        self.spawn_time = time.time()
        self.t = random.uniform(0, 6.0)
        self.scale = 1.0          # eased hover pop
        self.alpha = 255
        self.last_player = 0

    # -- geometry -----------------------------------------------------------
    def hit_test(self, px, py):
        r = self.radius + self.hit_pad
        return dist2(px, py, self.x, self.y) <= r * r

    def hit_fraction(self):
        return clamp(self.progress.get(self.last_player, 0.0) / HOLD_DURATION,
                     0.0, 1.0)

    # -- lifecycle ----------------------------------------------------------
    def update(self, dt):
        self.t += dt
        if self.cooldown_left > 0:
            self.cooldown_left = max(0.0, self.cooldown_left - dt)
        target_scale = 1.10 if self.hover else 1.0
        self.scale += (target_scale - self.scale) * min(1.0, dt * 9.0)

    def draw(self, surface):
        pass

    def draw_overlay(self, surface, players):
        """Highlight ring + hold progress for every pointer on this object."""
        if not self.hover and self.cooldown_left <= 0:
            return
        for pid in list(self.hover):
            col = players[pid].color if pid < len(players) else C["gold"]
            r = self.radius * self.scale + 12
            pulse = 1.0 + math.sin(self.t * 6.0) * 0.03
            pygame.draw.circle(surface, (*col, 70), (int(self.x), int(self.y)),
                               int(r * pulse), 3)
            frac = self.progress.get(pid, 0.0) / max(0.01, HOLD_DURATION)
            if frac > 0.01:
                draw_progress_ring(surface, (int(self.x), int(self.y)),
                                   r + 10, frac, col, 9)
                blit_glow(surface, (self.x, self.y), int(r * 1.4), col,
                          40 + int(60 * frac))


class MarineAnimal(InteractiveObject):
    """A swimming sea creature with its own movement pattern."""

    kind = "animal"

    def __init__(self, species, x, y, size=None, speed_mult=1.0, trapped=False):
        data = ANIMALS[species]
        super().__init__(x, y, (size or data["size"]), data["name"])
        self.species = species
        self.data = data
        self.base_size = float(size or data["size"])
        self.speed = data["speed"] * speed_mult
        self.pattern = data["pattern"]
        self.dir = random.choice([-1, 1])
        self.flip = self.dir
        self.base_y = float(y)
        self.base_x = float(x)
        self.phase = random.uniform(0, 6.28)
        self.state = "swim"          # swim | rescued | rescued_out
        self.trapped = trapped
        self.correct = True          # used by the quiz
        self.learned = False
        self.visited = False
        self.vx = 0.0
        self.vy = 0.0

    # -- movement -----------------------------------------------------------
    def update(self, dt):
        super().update(dt)
        if self.state in ("rescued", "rescued_out"):
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.alpha = max(0, self.alpha - 260 * dt)
            self.radius = max(20, self.radius - 12 * dt)
            if self.alpha <= 0 or not (-200 < self.x < VW + 200):
                self.alive = False
            return
        sp = self.speed * dt
        if self.pattern == "fast":
            self.x += self.dir * sp * 1.5
            self.y = self.base_y + math.sin(self.t * 2.2 + self.phase) * 34
        elif self.pattern == "slow":
            self.x += self.dir * sp
            self.y = self.base_y + math.sin(self.t * 0.7 + self.phase) * 20
        elif self.pattern == "group":
            self.x += self.dir * sp
            self.y = self.base_y + math.sin(self.t * 2.6 + self.phase) * 16
        elif self.pattern == "vertical":
            self.y += self.dir * sp * 0.8
            self.x = self.base_x + math.sin(self.t * 1.1 + self.phase) * 40
            if self.y < HUD_H + 90:
                self.dir = 1
            elif self.y > VH - 190:
                self.dir = -1
        elif self.pattern == "drift":
            self.x += math.cos(self.t * 0.6 + self.phase) * sp * 0.7
            self.y += math.sin(self.t * 0.9 + self.phase) * sp * 0.5
        elif self.pattern == "glide":
            self.x += self.dir * sp
            self.y = self.base_y + math.sin(self.t * 1.4 + self.phase) * 14
        else:  # static
            self.y = self.base_y + math.sin(self.t * 0.8 + self.phase) * 6
        # stay on the floor area
        if self.x < SAFE or self.x > VW - SAFE:
            self.dir *= -1
            self.flip = self.dir
            self.x = clamp(self.x, SAFE, VW - SAFE)
        self.y = clamp(self.y, HUD_H + 80, VH - 170)

    # -- drawing ------------------------------------------------------------
    def draw(self, surface):
        s = self.radius * self.scale
        blit_shadow(surface, (self.x, self.y + s * 0.30), s * 1.25, 70)
        draw_creature(surface, self.species, self.x, self.y, s, self.t,
                      flip=self.flip, alpha=self.alpha)
        if self.trapped and self.state == "swim":
            draw_net_overlay(surface, self.x, self.y, s, self.t)
        if self.hover:
            blit_glow(surface, (self.x, self.y), int(s * 1.5), (255, 255, 200), 40)

    def rescue(self, particles=None):
        """Play the swim-away rescue animation."""
        self.state = "rescued"
        self.selectable = False
        self.vx = self.dir * 420
        self.vy = -120 if random.random() < 0.5 else 90
        self.hover.clear()
        self.progress.clear()
        if particles is not None:
            particles.burst(self.x, self.y, (255, 240, 170), 18, (90, 320))
            particles.bubbles(self.x, self.y, 8)


def draw_net_overlay(surface, x, y, s, t):
    """A fishing net tangled around a trapped creature."""
    wob = math.sin(t * 2.0) * 0.03 * s
    net = pygame.Surface((int(s * 2.6), int(s * 2.6)), pygame.SRCALPHA)
    cx = cy = s * 1.3
    # a small rope net wrapped around the creature
    for i in range(4):
        ang = i * math.pi / 4 + 0.35
        pygame.draw.line(net, (226, 206, 158, 205),
                         (cx + math.cos(ang) * s * 0.45, cy + math.sin(ang) * s * 0.45),
                         (cx + math.cos(ang) * s * 0.95 + wob,
                          cy + math.sin(ang) * s * 0.95 - wob), 2)
    pygame.draw.ellipse(net, (226, 206, 158, 190),
                        pygame.Rect(int(cx - s * 0.80), int(cy - s * 0.62),
                                    int(s * 1.60), int(s * 1.24)), 2)
    pygame.draw.circle(net, (255, 178, 72, 230),
                       (int(cx - s * 0.86), int(cy - s * 0.10)), max(3, int(s * 0.10)))
    surface.blit(net, (int(x - s * 1.3), int(y - s * 1.3)))


class PollutionObject(InteractiveObject):
    kind = "waste"

    def __init__(self, waste_kind, x, y, size=64, speed_mult=1.0):
        super().__init__(x, y, size, POLLUTION_NAMES.get(waste_kind, "Waste"))
        self.waste_kind = waste_kind
        self.base_size = float(size)
        self.is_plastic = waste_kind in PLASTIC_KINDS
        self.vx = random.uniform(-26, 26) * speed_mult
        self.vy = random.uniform(-12, 12)
        self.spin = random.uniform(-0.5, 0.5)
        self.state = "float"
        self.bob = random.uniform(0, 6.28)

    def update(self, dt):
        super().update(dt)
        if self.state == "collected":
            self.y -= 320 * dt
            self.alpha = max(0, self.alpha - 420 * dt)
            self.radius = max(14, self.radius - 40 * dt)
            if self.alpha <= 0:
                self.alive = False
            return
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < SAFE or self.x > VW - SAFE:
            self.vx *= -1
            self.x = clamp(self.x, SAFE, VW - SAFE)
        if self.y < HUD_H + 90 or self.y > VH - 200:
            self.vy *= -1
            self.y = clamp(self.y, HUD_H + 90, VH - 200)

    def draw(self, surface):
        s = self.radius * self.scale
        bob = math.sin(self.t * 1.8 + self.bob) * 0.06 * s
        blit_shadow(surface, (self.x, self.y + bob + s * 0.25), s * 1.1, 55)
        draw_pollution(surface, self.waste_kind, self.x, self.y + bob, s, self.t,
                       alpha=self.alpha)
        if self.hover:
            blit_glow(surface, (self.x, self.y), int(s * 1.6), C["aqua"], 45)

    def collect(self, particles=None):
        self.state = "collected"
        self.selectable = False
        self.hover.clear()
        self.progress.clear()
        if particles is not None:
            particles.burst(self.x, self.y, (180, 250, 255), 16, (70, 280))
            particles.bubbles(self.x, self.y, 5)


class HazardObject(InteractiveObject):
    kind = "hazard"

    def __init__(self, hazard_kind, x, y, size=70, speed_mult=1.0):
        super().__init__(x, y, size, HAZARD_NAMES.get(hazard_kind, "Hazard"))
        self.hazard_kind = hazard_kind
        self.base_size = float(size)
        self.vx = random.uniform(-34, 34) * speed_mult
        self.vy = random.uniform(-16, 16) * speed_mult
        self.warned = 0.0

    def update(self, dt):
        super().update(dt)
        if self.warned > 0:
            self.warned = max(0.0, self.warned - dt)
        self.x += self.vx * dt
        self.y += self.vy * dt
        if self.x < SAFE or self.x > VW - SAFE:
            self.vx *= -1
            self.x = clamp(self.x, SAFE, VW - SAFE)
        if self.y < HUD_H + 90 or self.y > VH - 200:
            self.vy *= -1
            self.y = clamp(self.y, HUD_H + 90, VH - 200)

    def draw(self, surface):
        s = self.radius * self.scale
        # soft red danger halo so children can tell it apart from a target
        halo = pygame.Surface((int(s * 3), int(s * 3)), pygame.SRCALPHA)
        pygame.draw.circle(halo, (200, 60, 90, 55),
                           (int(s * 1.5), int(s * 1.5)), int(s * 1.25))
        surface.blit(halo, (int(self.x - s * 1.5), int(self.y - s * 1.5)))
        draw_hazard(surface, self.hazard_kind, self.x, self.y, s * 1.15, self.t)
        pulse = 0.5 + 0.5 * math.sin(self.t * 3.0)
        ring_r = int(s * 1.34 + pulse * 7)
        pygame.draw.circle(surface, (255, 120, 140, 120), (int(self.x), int(self.y)),
                           ring_r, 4)
        if self.hover:
            blit_glow(surface, (self.x, self.y), int(s * 1.7), (255, 120, 140), 60)


class CoralPiece(InteractiveObject):
    kind = "coral"

    def __init__(self, x, y, size=86, healthy=True, color=(255, 126, 92)):
        super().__init__(x, y, size, "Coral" if healthy else "Damaged Coral")
        self.healthy = healthy
        self.color = color
        self.restored = 0.0
        self.target_restore = 0.0
        self.seed = random.randint(0, 999)
        self.base_size = float(size)

    def update(self, dt):
        super().update(dt)
        if self.restored < self.target_restore:
            self.restored = min(self.target_restore, self.restored + dt * 1.4)

    def draw(self, surface):
        s = self.radius * self.scale
        draw_coral(surface, self.x, self.y + s * 0.55, s, self.color,
                   self.restored, self.t, self.seed)
        if self.hover and self.healthy and self.restored < 1.0:
            blit_glow(surface, (self.x, self.y), int(s * 1.4), (140, 255, 200), 55)
        if not self.healthy:
            pygame.draw.circle(surface, (180, 180, 180, 80),
                               (int(self.x), int(self.y + s * 0.1)),
                               int(s * 0.55), 3)


class Button(InteractiveObject):
    """Large child-friendly menu button (pointer hold or mouse click)."""

    kind = "button"

    def __init__(self, rect, label, action=None, color=None, sub="",
                 enabled=True, icon=None):
        rect = pygame.Rect(rect)
        super().__init__(rect.centerx, rect.centery, max(rect.w, rect.h) / 2,
                         label, selectable=enabled)
        self.rect = rect
        self.action = action
        self.color = color or C["aqua"]
        self.sub = sub
        self.enabled = enabled
        self.icon = icon
        self.highlight = False
        self.focus = False
        self.press_anim = 0.0
        self.hit_pad = 0

    def hit_test(self, px, py):
        return self.rect.collidepoint(px, py) and self.enabled

    def update(self, dt):
        super().update(dt)
        if self.press_anim > 0:
            self.press_anim = max(0.0, self.press_anim - dt * 2.4)
        target = 1.03 if (self.hover or self.focus) else 1.0
        self.scale += (target - self.scale) * min(1.0, dt * 10.0)

    def draw(self, surface):
        r = self.rect.copy()
        if abs(self.scale - 1.0) > 0.001:
            w = int(r.w * self.scale)
            h = int(r.h * self.scale)
            r = pygame.Rect(0, 0, w, h)
            r.center = self.rect.center
        base = self.color if self.enabled else (90, 100, 112)
        hovered = bool(self.hover) or self.focus
        top = shade(base, 0.62)
        bottom = shade(base, 0.34)
        if hovered:
            blit_glow(surface, r.center, int(max(r.w, r.h) * 0.72), base, 90)
        panel = pygame.Surface(r.size, pygame.SRCALPHA)
        for i in range(r.h):
            col = lerp_color(top, bottom, i / max(1, r.h - 1))
            pygame.draw.line(panel, (*col, 238), (0, i), (r.w, i))
        mask = pygame.Surface(r.size, pygame.SRCALPHA)
        round_rect(mask, mask.get_rect(), (255, 255, 255, 255), 26)
        panel.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(panel, r.topleft)
        border_col = C["gold"] if self.highlight else (
            shade(base, 1.2) if hovered else shade(base, 0.8))
        round_rect(surface, r, border_col, 26, 5 if self.highlight else 3)
        txt_col = (255, 255, 255) if self.enabled else (210, 214, 220)
        cy = r.centery - (14 if self.sub else 0)
        draw_text(surface, self.label, 40 if r.h >= 96 else 32, txt_col,
                  (r.centerx, cy), anchor="center", bold=True)
        if self.sub:
            draw_text(surface, self.sub, 24, (230, 245, 255),
                      (r.centerx, r.centery + 26), anchor="center")
        # hold progress
        if self.hover:
            for pid in self.hover:
                frac = self.progress.get(pid, 0.0) / max(0.01, HOLD_DURATION)
                if frac > 0.02:
                    bar = pygame.Rect(r.x + 18, r.bottom - 16, r.w - 36, 8)
                    pygame.draw.rect(surface, (255, 255, 255, 60), bar,
                                     border_radius=4)
                    fill = pygame.Rect(bar.x, bar.y, int(bar.w * clamp(frac, 0, 1)),
                                       bar.h)
                    pygame.draw.rect(surface, C["gold"], fill, border_radius=4)


class TextField:
    """Simple text entry box for the player's name (keyboard)."""

    def __init__(self, rect, label, value="", max_len=14):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.value = value
        self.max_len = max_len
        self.active = True
        self.caret = 0.0

    def handle_key(self, event):
        if not self.active:
            return False
        if event.key == pygame.K_BACKSPACE:
            self.value = self.value[:-1]
            return True
        if event.key in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE):
            return False
        ch = event.unicode
        if ch and ch.isprintable() and len(self.value) < self.max_len:
            self.value += ch
            return True
        return False

    def update(self, dt):
        self.caret = (self.caret + dt) % 1.0

    def draw(self, surface):
        draw_text(surface, self.label, 19, (190, 222, 242),
                  (self.rect.x, self.rect.y - 32), bold=True)
        round_rect(surface, self.rect, (6, 34, 66), 18)
        round_rect(surface, self.rect, C["aqua"] if self.active else C["grey"], 18, 3)
        txt = self.value or ""
        draw_text(surface, txt, 40, (255, 255, 255),
                  (self.rect.x + 22, self.rect.centery), anchor="midleft", bold=True)
        if self.active and self.caret < 0.55:
            w = get_font(40, True).size(txt)[0]
            x = self.rect.x + 24 + w
            pygame.draw.line(surface, C["gold"], (x, self.rect.centery - 20),
                             (x, self.rect.centery + 20), 3)


# ==============================================================================
# 10. POINTERS  (one per player, fed by LiDAR or by mouse/keyboard)
# ==============================================================================

class PlayerPointer:
    """A single tracked pointer belonging to one player."""

    def __init__(self, pid, color):
        self.id = pid
        self.color = color
        self.x = VW * (0.25 + 0.18 * pid)
        self.y = VH * 0.62
        self.tx, self.ty = self.x, self.y
        self.active = False
        self.holding = False
        self.source = "none"
        self.smooth_k = 30.0
        self.trail = []
        self.lidar_time = -99.0
        self.visible = True
        self.press_flash = 0.0

    # -- input --------------------------------------------------------------
    def set_target(self, x, y, active=True, source="lidar"):
        self.tx = clamp(x, -40, VW + 40)
        self.ty = clamp(y, -40, VH + 40)
        self.active = active
        self.source = source
        if source == "lidar":
            self.lidar_time = time.time()
            self.smooth_k = 14.0 + (1.0 - POINTER_SMOOTH) * 40.0
        elif source == "mouse":
            self.smooth_k = 70.0
        elif source == "key":
            self.smooth_k = 34.0

    def release(self):
        self.holding = False

    def update(self, dt):
        f = 1.0 - math.exp(-self.smooth_k * dt)
        self.x += (self.tx - self.x) * f
        self.y += (self.ty - self.y) * f
        self.trail.append((self.x, self.y))
        if len(self.trail) > 9:
            self.trail.pop(0)
        if self.press_flash > 0:
            self.press_flash = max(0.0, self.press_flash - dt * 3.0)

    # -- drawing ------------------------------------------------------------
    def draw(self, surface, holding_target=None):
        if not self.active and not self.trail:
            return
        alpha = 255 if self.active else 110
        col = self.color
        # trail
        for i, (tx, ty) in enumerate(self.trail[:-1]):
            a = int(alpha * (i / max(1, len(self.trail))) * 0.35)
            r = max(2, int(3 + i * 0.9))
            pygame.draw.circle(surface, (*col, a), (int(tx), int(ty)), r)
        # outer glow + ring
        blit_glow(surface, (self.x, self.y), 62, col, 62)
        pygame.draw.circle(surface, (255, 255, 255, alpha), (int(self.x), int(self.y)),
                           30, 3)
        pygame.draw.circle(surface, (*col, alpha), (int(self.x), int(self.y)), 22, 4)
        pygame.draw.circle(surface, (*col, alpha), (int(self.x), int(self.y)), 8)
        if self.holding:
            pygame.draw.circle(surface, (255, 255, 255), (int(self.x), int(self.y)),
                               46, 3)
        # player number tag
        draw_text(surface, f"P{self.id + 1}", 22, (255, 255, 255),
                  (int(self.x), int(self.y - 52)), anchor="center", bold=True)


SOLO_KEYS = {"up": pygame.K_UP, "down": pygame.K_DOWN, "left": pygame.K_LEFT,
             "right": pygame.K_RIGHT, "hold": pygame.K_SPACE}
MULTI_KEYS = {
    1: {"up": pygame.K_UP, "down": pygame.K_DOWN, "left": pygame.K_LEFT,
        "right": pygame.K_RIGHT, "hold": pygame.K_SPACE},
    2: {"up": pygame.K_i, "down": pygame.K_k, "left": pygame.K_j,
        "right": pygame.K_l, "hold": pygame.K_u},
    3: {"up": pygame.K_KP8, "down": pygame.K_KP5, "left": pygame.K_KP4,
        "right": pygame.K_KP6, "hold": pygame.K_KP0,
        "up2": pygame.K_t, "down2": pygame.K_g, "left2": pygame.K_f,
        "right2": pygame.K_h, "hold2": pygame.K_r},
}


class PointerManager:
    """Owns every pointer and blends LiDAR data with mouse/keyboard input."""

    def __init__(self, count=1):
        self.pointers = {}
        self.count = 1
        self.last_mouse = (-1, -1)
        self.mouse_seen = False
        self.set_count(count)

    def set_count(self, count):
        self.count = clamp(int(count), 1, 4)
        for pid in range(4):
            if pid not in self.pointers:
                self.pointers[pid] = PlayerPointer(pid, PLAYER_COLORS[pid])
            self.pointers[pid].visible = pid < self.count
        for pid in range(self.count, 4):
            self.pointers[pid].active = False
            self.pointers[pid].holding = False
            self.pointers[pid].trail.clear()

    def pointer(self, pid):
        return self.pointers.get(pid)

    def active_pointers(self):
        return [self.pointers[i] for i in range(self.count)]

    # -- per frame ----------------------------------------------------------
    def update(self, dt, mouse_pos):
        keys = pygame.key.get_pressed()
        for pid in range(self.count):
            p = self.pointers[pid]
            lidar_fresh = (time.time() - p.lidar_time) < 1.0
            if lidar_fresh:
                p.update(dt)
                continue
            if pid == 0:
                # mouse always drives player 1; arrow keys take over when used
                moved = (mouse_pos != self.last_mouse)
                if moved and self.mouse_seen:
                    p.set_target(mouse_pos[0], mouse_pos[1], True, "mouse")
                elif not self.mouse_seen:
                    p.set_target(mouse_pos[0], mouse_pos[1], True, "mouse")
                    self.mouse_seen = True
                keymap = SOLO_KEYS if self.count == 1 else MULTI_KEYS[1]
                dx, dy = self._axis(keys, keymap)
                if dx or dy:
                    p.tx = clamp(p.tx + dx * KEY_POINTER_SPEED * dt, 0, VW)
                    p.ty = clamp(p.ty + dy * KEY_POINTER_SPEED * dt, 0, VH)
                    p.set_target(p.tx, p.ty, True, "key")
                hold = pygame.mouse.get_pressed()[0] or self._pressed(keys, keymap["hold"])
                p.holding = bool(hold)
                p.active = True
            else:
                keymap = MULTI_KEYS.get(pid)
                if keymap is None:
                    continue
                dx, dy = self._axis(keys, keymap)
                if dx or dy:
                    p.tx = clamp(p.tx + dx * KEY_POINTER_SPEED * dt, 0, VW)
                    p.ty = clamp(p.ty + dy * KEY_POINTER_SPEED * dt, 0, VH)
                    p.set_target(p.tx, p.ty, True, "key")
                p.holding = bool(self._pressed(keys, keymap["hold"]) or
                                 self._pressed(keys, keymap.get("hold2")))
                if p.source == "none":
                    p.set_target(p.tx, p.ty, True, "key")
            self.last_mouse = mouse_pos
            p.update(dt)

    @staticmethod
    def _pressed(keys, code):
        """Safe read of a key state (pygame's wrapper has no .get())."""
        if code is None:
            return False
        try:
            return bool(keys[code])
        except Exception:
            return False

    @classmethod
    def _axis(cls, keys, keymap):
        dx = dy = 0
        if cls._pressed(keys, keymap["left"]) or cls._pressed(keys, keymap.get("left2")):
            dx -= 1
        if cls._pressed(keys, keymap["right"]) or cls._pressed(keys, keymap.get("right2")):
            dx += 1
        if cls._pressed(keys, keymap["up"]) or cls._pressed(keys, keymap.get("up2")):
            dy -= 1
        if cls._pressed(keys, keymap["down"]) or cls._pressed(keys, keymap.get("down2")):
            dy += 1
        return dx, dy

    def draw(self, surface):
        for pid in range(self.count):
            self.pointers[pid].draw(surface)


# ==============================================================================
# 11. LiDAR ADAPTER  (hardware independent, thread safe)
# ==============================================================================

class LiDARAdapter:
    """
    Bridge between a LiDAR tracking program and the game.

    The tracking program runs in its own process/thread and calls:

        adapter.inject_pointer_position(x, y, active=True, player_id=0)
        adapter.inject_pointer_release(player_id=0)

    Coordinates are queued and applied on the game thread, so Pygame objects
    are never touched from a foreign thread.

    Calibration: point at the four corners of the projection area, store the
    sensor coordinates with set_calibration(), and every incoming point is
    mapped onto the 1920x1080 canvas with an inverse bilinear transform.

    NOTE: a LiDAR sensor reports a *position*, never a finger press. The game
    turns "pointer rests on a target" into a hold-to-select gesture - it does
    not detect real physical contact.
    """

    def __init__(self, pointer_manager=None):
        self.pm = pointer_manager
        self._q = queue.Queue(maxsize=2048)
        self.calib = {"tl": (0.0, 0.0), "tr": (1.0, 0.0),
                      "bl": (0.0, 1.0), "br": (1.0, 1.0)}
        self.normalized_default = True
        self.connected = False
        self.packets = 0
        self.last_packet = 0.0
        self.last_raw = (0.5, 0.5)   # most recent raw sensor point (0..1)
        self.enabled = True

    # -- public injection API (safe from any thread) ------------------------
    def inject_pointer_position(self, x, y, active=True, player_id=0,
                                normalized=None):
        if not self.enabled:
            return False
        try:
            self._q.put_nowait(("pos", int(player_id), float(x), float(y),
                                bool(active), normalized))
            return True
        except Exception:
            return False

    def inject_pointer_release(self, player_id=0):
        try:
            self._q.put_nowait(("rel", int(player_id), 0.0, 0.0, False, None))
            return True
        except Exception:
            return False

    # -- calibration --------------------------------------------------------
    def set_calibration(self, tl, tr, bl, br):
        """
        Sensor coordinates of the four projection corners (0..1 space).

        A degenerate set of points (all captured in nearly the same place)
        would make the mapping divide by zero, so it is rejected and the
        identity mapping is kept.
        """
        pts = [(float(tl[0]), float(tl[1])), (float(tr[0]), float(tr[1])),
               (float(bl[0]), float(bl[1])), (float(br[0]), float(br[1]))]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        if (max(xs) - min(xs)) < 0.15 or (max(ys) - min(ys)) < 0.15:
            print("[Ocean Rescue] calibration rejected: the four points are "
                  "too close together. Point at the real corners.")
            return False
        self.calib = {"tl": pts[0], "tr": pts[1], "bl": pts[2], "br": pts[3]}
        return True

    def reset_calibration(self):
        self.set_calibration((0, 0), (1, 0), (0, 1), (1, 1))

    def _forward(self, u, v):
        tl, tr = self.calib["tl"], self.calib["tr"]
        bl, br = self.calib["bl"], self.calib["br"]
        x = (tl[0] * (1 - u) * (1 - v) + tr[0] * u * (1 - v) +
             bl[0] * (1 - u) * v + br[0] * u * v)
        y = (tl[1] * (1 - u) * (1 - v) + tr[1] * u * (1 - v) +
             bl[1] * (1 - u) * v + br[1] * u * v)
        return x, y

    def map_point(self, nx, ny):
        """Normalised sensor point (0..1) -> normalised canvas point (0..1)."""
        c = self.calib
        if (c["tl"] == (0.0, 0.0) and c["tr"] == (1.0, 0.0) and
                c["bl"] == (0.0, 1.0) and c["br"] == (1.0, 1.0)):
            return nx, ny          # identity: no calibration applied yet
        u, v = 0.5, 0.5
        eps = 1e-4
        for _ in range(10):
            fx, fy = self._forward(u, v)
            ex, ey = fx - nx, fy - ny
            if abs(ex) < 1e-6 and abs(ey) < 1e-6:
                break
            ax, ay = self._forward(u + eps, v)
            bx, by = self._forward(u, v + eps)
            j11, j21 = (ax - fx) / eps, (ay - fy) / eps
            j12, j22 = (bx - fx) / eps, (by - fy) / eps
            det = j11 * j22 - j12 * j21
            if abs(det) < 1e-9:
                break
            du = (ex * j22 - ey * j12) / det
            dv = (ey * j11 - ex * j21) / det
            u = clamp(u - du, -1.5, 2.5)
            v = clamp(v - dv, -1.5, 2.5)
        return u, v

    # -- applied on the game thread ----------------------------------------
    def poll(self):
        """Drain the queue and push positions into the PointerManager."""
        applied = 0
        while True:
            try:
                item = self._q.get_nowait()
            except Exception:
                break
            kind = item[0]
            pid = clamp(item[1], 0, 3)
            if kind == "rel":
                if self.pm is not None:
                    p = self.pm.pointer(pid)
                    if p is not None:
                        p.release()
                continue
            _, _, x, y, active, normalized = item
            norm = self.normalized_default if normalized is None else bool(normalized)
            if norm:
                self.last_raw = (x, y)
                u, v = self.map_point(x, y)
                px, py = u * VW, v * VH
            else:
                px, py = x, y
            if self.pm is not None:
                p = self.pm.pointer(pid)
                if p is not None:
                    p.set_target(px, py, active, "lidar")
                    p.holding = bool(active)
            self.connected = True
            self.packets += 1
            self.last_packet = time.time()
            applied += 1
        if self.connected and (time.time() - self.last_packet) > POINTER_LOST_TIMEOUT:
            self.connected = False
            if self.pm is not None:
                for pid in range(self.pm.count):
                    p = self.pm.pointer(pid)
                    if p is not None and p.source == "lidar":
                        p.holding = False
        return applied


# -- module level convenience API (spec: these two names must exist) --------
_LIDAR_ADAPTER = None


def set_lidar_adapter(adapter):
    """Register the adapter that the module-level inject functions use."""
    global _LIDAR_ADAPTER
    _LIDAR_ADAPTER = adapter


def get_lidar_adapter():
    return _LIDAR_ADAPTER


def inject_pointer_position(x, y, active=True, player_id=0, normalized=None):
    """Public API: push a pointer position from any thread / any program."""
    if _LIDAR_ADAPTER is None:
        return False
    return _LIDAR_ADAPTER.inject_pointer_position(x, y, active, player_id,
                                                  normalized)


def inject_pointer_release(player_id=0):
    """Public API: the tracked pointer left the floor / was lifted."""
    if _LIDAR_ADAPTER is None:
        return False
    return _LIDAR_ADAPTER.inject_pointer_release(player_id)


# ==============================================================================
# 12. INTERACTION ENGINE  (point and hold)
# ==============================================================================

class InteractionEngine:
    """
    Turns pointer positions into selections.

    Rules implemented here:
      * hovering only highlights - it never activates anything
      * the pointer must HOLD on the same target for `hold` seconds
      * leaving the target resets that pointer's progress
      * after activation the object gets a cooldown, so one hold can never
        score twice
      * several pointers (players) are handled independently
    """

    def __init__(self, hold=HOLD_DURATION, cooldown=COOLDOWN):
        self.hold = hold
        self.cooldown = cooldown
        self.activations = 0
        self._prev_hover = {}

    def update(self, dt, pointers, objects, on_activate, on_hover=None):
        dt = min(dt, 0.05)
        for obj in list(objects):
            obj.update(dt)
        candidates = [o for o in objects if o.alive and o.selectable]
        for p in pointers:
            if not p.active:
                for o in candidates:
                    o.hover.discard(p.id)
                    o.progress.pop(p.id, None)
                continue
            target = None
            for o in reversed(candidates):
                if o.cooldown_left <= 0 and o.hit_test(p.x, p.y):
                    target = o
                    break
            for o in candidates:
                if o is target:
                    o.hover.add(p.id)
                else:
                    o.hover.discard(p.id)
                    o.progress.pop(p.id, None)
            prev = self._prev_hover.get(p.id)
            if target is not None and target is not prev and on_hover is not None:
                on_hover(target, p)
            self._prev_hover[p.id] = target
            if target is None:
                continue
            target.last_player = p.id
            if not p.holding:
                target.progress.pop(p.id, None)
                continue
            cur = target.progress.get(p.id, 0.0) + dt
            if cur >= self.hold:
                target.progress.pop(p.id, None)
                target.hover.discard(p.id)
                target.cooldown_left = self.cooldown
                self.activations += 1
                p.press_flash = 1.0
                on_activate(target, p)
            else:
                target.progress[p.id] = cur

    def draw_overlays(self, surface, objects, players):
        for o in objects:
            if o.alive:
                o.draw_overlay(surface, players)


# ==============================================================================
# 13. PLAYER MODEL AND MULTIPLAYER RULES
# ==============================================================================

class PlayerProfile:
    """One child's identity and live statistics."""

    def __init__(self, pid, name, cls=1, color=None):
        self.id = pid
        self.name = (name or PLAYER_NAMES[pid]).strip()[:14] or PLAYER_NAMES[pid]
        self.cls = clamp(int(cls), 1, 9)
        self.color = color or PLAYER_COLORS[pid % 4]
        self.score = 0
        self.rescues = 0
        self.waste = 0
        self.correct = 0
        self.wrong = 0
        self.attempts = 0
        self.reactions = []
        self.combo = 0
        self.best_combo = 0
        self.badges = []
        self.mistakes_this_round = 0
        self.missions_done = 0
        self.explored = set()

    # -- statistics ---------------------------------------------------------
    def accuracy(self):
        return (self.correct / self.attempts * 100.0) if self.attempts else 0.0

    def avg_reaction_ms(self):
        return int(sum(self.reactions) / len(self.reactions)) if self.reactions else 0

    def add_reaction(self, ms):
        if 0 < ms < 20000:
            self.reactions.append(ms)

    def to_dict(self):
        return {
            "player": self.name, "class": self.cls, "score": self.score,
            "animals_rescued": self.rescues, "pollution_collected": self.waste,
            "correct_answers": self.correct, "wrong_selections": self.wrong,
            "attempts": self.attempts, "accuracy_percent": round(self.accuracy(), 1),
            "average_reaction_ms": self.avg_reaction_ms(),
            "best_combo": self.best_combo, "badges": list(self.badges),
        }


class PlayerManager:
    """Creates and keeps the players of the current session."""

    def __init__(self):
        self.players = []
        self.mode = "solo"

    def reset(self, mode, count):
        self.mode = mode
        self.players = []
        for i in range(count):
            self.players.append(PlayerProfile(i, PLAYER_NAMES[i], 1,
                                              PLAYER_COLORS[i]))
        return self.players

    def player(self, pid):
        for p in self.players:
            if p.id == pid:
                return p
        return self.players[0] if self.players else None

    def count(self):
        return len(self.players)


class MultiplayerManager:
    """
    Mode rules, per-player interaction zones and team objectives.

    Zones are only used when ZONES is enabled (the sensor cannot reliably tell
    players apart).  With independent tracking every pointer may reach every
    target, which is the fairest arrangement.
    """

    ZONES = False

    def __init__(self, player_manager):
        self.pm = player_manager
        self.team_goal_waste = 20
        self.team_goal_rescues = 5
        self.team_goal_coral = 4

    @property
    def mode(self):
        return self.pm.mode

    def zone_rect(self, pid):
        n = max(1, self.pm.count())
        w = VW / n
        return pygame.Rect(int(pid * w), 0, int(w), VH)

    def clamp_pointer(self, pointer):
        if not self.ZONES or self.pm.count() < 2:
            return
        z = self.zone_rect(pointer.id)
        pointer.tx = clamp(pointer.tx, z.left + 20, z.right - 20)
        pointer.ty = clamp(pointer.ty, HUD_H + 20, VH - 20)

    def team_totals(self):
        return {
            "score": sum(p.score for p in self.pm.players),
            "rescues": sum(p.rescues for p in self.pm.players),
            "waste": sum(p.waste for p in self.pm.players),
            "correct": sum(p.correct for p in self.pm.players),
            "attempts": sum(p.attempts for p in self.pm.players),
        }

    def leader(self):
        if not self.pm.players:
            return None
        return max(self.pm.players, key=lambda p: (p.score, p.correct))


# ==============================================================================
# 14. SCORE, COMBO AND OCEAN HEALTH
# ==============================================================================

class ScoreManager:
    """Awards points, runs the combo chain and the shared ocean-health meter."""

    def __init__(self, player_manager, particles=None, sound=None):
        self.pm = player_manager
        self.particles = particles
        self.sound = sound
        self.health = 50.0
        self.announce = None       # (text, color, life)
        self.history = []

    # -- helpers ------------------------------------------------------------
    def _popup(self, text, x, y, color, size=44):
        if self.particles is not None and x is not None:
            self.particles.text(text, x, y, color, size)

    def _say(self, text, color, life=1.6):
        self.announce = [text, color, life]

    def update(self, dt):
        if self.announce:
            self.announce[2] -= dt
            if self.announce[2] <= 0:
                self.announce = None

    # -- scoring ------------------------------------------------------------
    def add(self, player, points, x=None, y=None, label=None,
            color=(255, 240, 170)):
        before = player.score
        player.score = max(0, player.score + int(points))
        gained = player.score - before
        if label:
            txt = label if gained >= 0 else f"-{abs(points)}"
            self._popup(txt, x, y, color if gained >= 0 else C["danger"])
        return gained

    def correct_action(self, player, reaction_ms=None, points=0, x=None, y=None,
                       label=None, kind="answer"):
        """A correct rescue / collection / answer. Handles combo + health."""
        player.correct += 1
        player.attempts += 1
        player.mistakes_this_round = 0
        if reaction_ms:
            player.add_reaction(reaction_ms)
        player.combo += 1
        player.best_combo = max(player.best_combo, player.combo)
        total = points
        if player.combo >= 2:
            total += SCORE["combo"]
        self.add(player, total, x, y, label or f"+{total}")
        # combo announcements
        if player.combo == 3:
            self._say("COMBO x3", C["gold"])
            if self.sound:
                self.sound.play("combo")
        elif player.combo == 5:
            self._say("SUPER COMBO!", (255, 200, 90))
            if self.sound:
                self.sound.play("combo", 1.1)
        elif player.combo == 8:
            self._say("OCEAN MASTER!", (255, 240, 140))
            if self.sound:
                self.sound.play("badge")
        self.history.append((kind, True))
        return total

    def wrong_action(self, player, points=SCORE["wrong"], x=None, y=None,
                     reason="Try again!"):
        player.wrong += 1
        player.attempts += 1
        player.combo = 0
        player.mistakes_this_round += 1
        self.add(player, points, x, y, f"{points}")
        self._say(reason, (255, 190, 190), 1.4)
        self.history.append(("wrong", False))
        if self.sound:
            self.sound.play("wrong")

    def hazard_action(self, player, x=None, y=None, reason="Careful!"):
        player.combo = 0
        player.attempts += 1
        self.add(player, SCORE["hazard"], x, y, f"{SCORE['hazard']}",
                 color=C["danger"])
        self._say(reason, (255, 170, 190), 1.8)
        if self.particles is not None and x is not None:
            self.particles.burst(x, y, (255, 130, 150), 14, (60, 240))
        self.history.append(("hazard", False))
        if self.sound:
            self.sound.play("warn")

    def bump_health(self, amount):
        self.health = clamp(self.health + amount, 0.0, 100.0)

    # -- reporting ----------------------------------------------------------
    def team_score(self):
        return sum(p.score for p in self.pm.players)

    def total_correct(self):
        return sum(p.correct for p in self.pm.players)

    def total_attempts(self):
        return sum(p.attempts for p in self.pm.players)


# ==============================================================================
# 15. DIFFICULTY
# ==============================================================================

class DifficultyManager:
    """
    Difficulty comes from the child's class and then adapts to performance.

    Tier : classes : target speed / size / visibility
      0  :  1-2     : slow, big, long visible time
      4  :   9      : fast, small, short visible time
    """

    TIERS = [
        {"speed": 0.68, "size": 1.30, "visible": 5.0, "objects": 5, "hold": 0.75},
        {"speed": 0.82, "size": 1.18, "visible": 4.2, "objects": 6, "hold": 0.62},
        {"speed": 1.00, "size": 1.00, "visible": 3.4, "objects": 7, "hold": 0.52},
        {"speed": 1.16, "size": 0.94, "visible": 2.6, "objects": 8, "hold": 0.46},
        {"speed": 1.32, "size": 0.88, "visible": 2.0, "objects": 9, "hold": 0.40},
    ]

    def __init__(self, cls=1):
        self.cls = clamp(int(cls), 1, 9)
        self.tier = self.tier_for_class(self.cls)
        self.success_streak = 0
        self.fail_streak = 0
        self.results = []

    @staticmethod
    def tier_for_class(cls):
        if cls <= 2:
            return 0
        if cls <= 4:
            return 1
        if cls <= 6:
            return 2
        if cls <= 8:
            return 3
        return 4

    # -- live values --------------------------------------------------------
    @property
    def params(self):
        return self.TIERS[self.tier]

    @property
    def speed(self):
        return self.params["speed"]

    @property
    def size(self):
        return self.params["size"]

    @property
    def visibility(self):
        return self.params["visible"]

    @property
    def objects(self):
        return self.params["objects"]

    @property
    def hold(self):
        return self.params["hold"]

    @property
    def label(self):
        return ["Beginner", "Easy", "Medium", "Advanced", "Expert"][self.tier]

    # -- adaptation ---------------------------------------------------------
    def record(self, success):
        self.results.append(bool(success))
        if success:
            self.success_streak += 1
            self.fail_streak = 0
            if self.success_streak >= 4 and self.tier < 4:
                self.tier += 1
                self.success_streak = 0
        else:
            self.fail_streak += 1
            self.success_streak = 0
            if self.fail_streak >= 3 and self.tier > 0:
                self.tier -= 1
                self.fail_streak = 0
        return self.tier


# ==============================================================================
# 16. ACHIEVEMENTS
# ==============================================================================

class AchievementManager:
    def __init__(self, sound=None, particles=None):
        self.sound = sound
        self.particles = particles
        self.toasts = []   # [name, player, life]

    def unlock(self, player, name):
        if name in player.badges:
            return False
        player.badges.append(name)
        self.toasts.append([name, player, 3.2])
        if self.sound:
            self.sound.play("badge")
        if self.particles is not None:
            self.particles.ring(VW / 2, VH * 0.22, (255, 226, 120), 26, 90, 220, 0.9)
        return True

    def check(self, event, player=None):
        """event: 'mission1', 'final', or called with a player for the rest."""
        unlocked = []
        if event == "mission1":
            if player and self.unlock(player, "OCEAN BEGINNER"):
                unlocked.append("OCEAN BEGINNER")
        elif event == "final":
            if player and self.unlock(player, "OCEAN GUARDIAN"):
                unlocked.append("OCEAN GUARDIAN")
        if player:
            if player.rescues >= 10 and self.unlock(player, "SEA PROTECTOR"):
                unlocked.append("SEA PROTECTOR")
            if player.waste >= 20 and self.unlock(player, "OCEAN HERO"):
                unlocked.append("OCEAN HERO")
        return unlocked

    def update(self, dt):
        for t in self.toasts:
            t[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]

    def draw(self, surface):
        if not self.toasts:
            return
        name, player, life = self.toasts[0]
        a = clamp(life, 0.0, 1.0)
        y = 150 - (1 - ease_out(min(1.0, (3.2 - life) * 3))) * 60
        w, h = 720, 116
        rect = pygame.Rect(VW // 2 - w // 2, int(y), w, h)
        draw_panel(surface, rect, fill=(18, 60, 96), alpha=int(220 * a),
                   radius=28, border=C["gold"], border_w=4, glow_color=C["gold"])
        draw_star(surface, (rect.x + 70, rect.centery), 36, C["gold"], 5, 0.46,
                  self.toasts and time.time())
        draw_text(surface, "BADGE UNLOCKED!", 26, C["gold"],
                  (rect.x + 130, rect.y + 24), bold=True, alpha=int(255 * a))
        draw_text(surface, name, 44, (255, 255, 255),
                  (rect.x + 130, rect.y + 58), bold=True, alpha=int(255 * a))
        draw_text(surface, player.name, 24, (210, 240, 255),
                  (rect.right - 24, rect.centery), anchor="midright",
                  alpha=int(255 * a))


# ==============================================================================
# 17. QUIZ
# ==============================================================================

class QuizManager:
    """Marine-animal questions: picture questions and text-answer questions."""

    def __init__(self, cls=1):
        self.cls = clamp(int(cls), 1, 9)
        self.queue = []
        self.current = None
        self.asked = 0
        self.correct = 0
        self.pool = list(QUIZ_QUESTIONS)
        random.shuffle(self.pool)
        self.index = 0

    def next_question(self):
        if self.index >= len(self.pool):
            random.shuffle(self.pool)
            self.index = 0
        q = dict(self.pool[self.index])
        self.index += 1
        choices = list(q["pool"])
        random.shuffle(choices)
        q["choices"] = choices
        q["is_picture"] = all(c in ANIMALS for c in choices)
        self.current = q
        self.asked += 1
        return q

    def answer(self, choice):
        q = self.current
        if not q:
            return False, ""
        ok = (choice == q["answer"])
        if ok:
            self.correct += 1
        return ok, q.get("why", "")


# ==============================================================================
# 18. MISSIONS
# ==============================================================================

class MissionManager:
    """
    Holds the ordered mission list for one session and the mission clock.

    Every mission has its own time cap. Completing the goal advances at once;
    running out of time advances too, kindly, with no punishment.
    """

    def __init__(self, mode_key="adventure", difficulty=None):
        self.difficulty = difficulty or DifficultyManager(1)
        self.missions = []
        self.index = -1
        self.elapsed = 0.0
        self.done = False
        self.completed = 0
        self.goal = 0
        self.goal_progress = 0
        self.phase = "regular"        # regular | final
        self.build(mode_key)

    def build(self, mode_key):
        scale = {"quick": 0.85, "adventure": 1.0, "guardian": 1.15}.get(mode_key, 1.0)
        self.missions = []
        for b in MISSION_BLUEPRINTS:
            m = dict(b)
            m["duration"] = int(m["duration"] * scale)
            m["phase"] = "regular"
            self.missions.append(m)
        for b in FINAL_ROUNDS:
            m = dict(b)
            m["duration"] = int(m["duration"] * (0.9 if mode_key == "quick" else 1.0))
            m["phase"] = "final"
            self.missions.append(m)

    # -- flow ---------------------------------------------------------------
    @property
    def current(self):
        if 0 <= self.index < len(self.missions):
            return self.missions[self.index]
        return None

    def start(self):
        self.index = -1
        self.done = False
        return self.advance()

    def advance(self):
        self.index += 1
        self.elapsed = 0.0
        self.goal_progress = 0
        if self.index >= len(self.missions):
            self.done = True
            return None
        cur = self.missions[self.index]
        self.goal = int(cur.get("goal", 1))
        self.phase = cur.get("phase", "regular")
        return cur

    def add_progress(self, n=1):
        self.goal_progress += n
        return self.goal_progress >= self.goal

    def update(self, dt):
        if self.done:
            return None
        self.elapsed += dt
        cur = self.current
        if cur and self.elapsed >= cur["duration"]:
            return "timeout"
        return None

    def remaining(self):
        cur = self.current
        if not cur:
            return 0.0
        return max(0.0, cur["duration"] - self.elapsed)

    def progress_fraction(self):
        return clamp(self.goal_progress / max(1, self.goal), 0, 1)

    def total_missions(self):
        return len(self.missions)


# ==============================================================================
# 19. RESULTS AND LOCAL DATA
# ==============================================================================

class DataManager:
    """Saves reports as JSON next to the game. Never uploads anything."""

    def __init__(self, folder=None):
        base = os.path.dirname(os.path.abspath(__file__))
        self.folder = folder or os.path.join(base, "data", "player_results")

    def save(self, report):
        try:
            os.makedirs(self.folder, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe = "".join(ch for ch in report.get("players", [{}])[0].get("player", "player")
                           if ch.isalnum() or ch in " _-").strip() or "player"
            path = os.path.join(self.folder, f"{stamp}_{safe}.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2)
            return path
        except Exception as exc:
            print(f"[Ocean Rescue] could not save report: {exc}")
            return None


class ResultsManager:
    """Builds the child-friendly report shown at the end of a session."""

    def __init__(self, player_manager, score_manager, missions_done=0,
                 missions_total=0, mode="solo", game_mode="adventure",
                 elapsed=0.0, final_complete=False):
        self.pm = player_manager
        self.sm = score_manager
        self.missions_done = missions_done
        self.missions_total = missions_total
        self.mode = mode
        self.game_mode = game_mode
        self.elapsed = elapsed
        self.final_complete = final_complete

    def build(self):
        players = [p.to_dict() for p in self.pm.players]
        team = {
            "mode": self.mode,
            "game_mode": GAME_MODES.get(self.game_mode, {}).get("name", "OCEAN ADVENTURE"),
            "team_score": self.sm.team_score(),
            "missions_completed": self.missions_done,
            "missions_total": self.missions_total,
            "ocean_health": round(self.sm.health, 1),
            "final_mission_complete": self.final_complete,
            "played_seconds": int(self.elapsed),
            "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
        }
        if self.mode == "solo" and players:
            team["winner"] = players[0]["player"]
        elif players:
            best = max(players, key=lambda p: p["score"])
            team["winner"] = best["player"]
        report = {"game": TITLE, "version": VERSION, "session": team,
                  "players": players}
        return report

    def headline(self):
        if self.final_complete:
            return "CONGRATULATIONS! YOU SAVED THE OCEAN!"
        return "GREAT SWIMMING, OCEAN RESCUER!"


# ==============================================================================
# 20. SCREEN BASE + SHARED UI PIECES
# ==============================================================================

class GameSession:
    """Everything that describes one play-through."""

    def __init__(self):
        self.mode = "solo"
        self.count = 1
        self.game_mode = "adventure"
        self.names = ["Player 1", "Player 2", "Player 3", "Player 4"]
        self.classes = [1, 1, 1, 1]
        self.players = []
        self.difficulty = DifficultyManager(1)
        self.missions_done = 0
        self.final_complete = False
        self.elapsed = 0.0
        self.report = None

    def configure(self, mode, names, classes, game_mode):
        self.mode = mode
        self.count = {"solo": 1, "duo": 2, "team": len([c for c in classes])}.get(mode, 1)
        if mode == "team":
            self.count = clamp(len(names), 2, 4)
        self.names = list(names)[:self.count]
        self.classes = list(classes)[:self.count]
        self.game_mode = game_mode
        avg_cls = int(round(sum(self.classes) / max(1, len(self.classes))))
        self.difficulty = DifficultyManager(avg_cls)


def draw_guardian(surface, x, y, s, t, talking=False):
    """The friendly Ocean Guardian mascot (procedural cartoon)."""
    bob = math.sin(t * 1.4) * s * 0.035
    y = y + bob
    blit_glow(surface, (x, y), int(s * 1.9), (110, 225, 255), 70)
    # tail
    flap = math.sin(t * 2.0) * 0.2
    pygame.draw.polygon(surface, (36, 150, 190), [
        (x - s * 0.62, y + s * 0.30),
        (x - s * 1.10, y + s * (0.02 + flap)),
        (x - s * 1.10, y + s * (0.62 - flap)),
        (x - s * 0.60, y + s * 0.52)])
    # body
    body = pygame.Rect(0, 0, int(s * 1.35), int(s * 1.20))
    body.center = (int(x), int(y + s * 0.30))
    pygame.draw.ellipse(surface, (58, 178, 214), body)
    belly = pygame.Rect(0, 0, int(s * 0.95), int(s * 0.72))
    belly.center = (int(x + s * 0.05), int(y + s * 0.44))
    pygame.draw.ellipse(surface, (176, 236, 246), belly)
    # side fins
    wave = math.sin(t * 3.0) * 0.14
    pygame.draw.ellipse(surface, (44, 158, 196),
                        pygame.Rect(int(x - s * 0.92), int(y + s * (0.10 + wave)),
                                    int(s * 0.52), int(s * 0.30)))
    pygame.draw.ellipse(surface, (44, 158, 196),
                        pygame.Rect(int(x + s * 0.44), int(y + s * (0.24 - wave)),
                                    int(s * 0.52), int(s * 0.30)))
    # head
    head = pygame.Rect(0, 0, int(s * 1.02), int(s * 0.92))
    head.center = (int(x), int(y - s * 0.52))
    pygame.draw.ellipse(surface, (66, 190, 226), head)
    # eyes
    blink = 0.15 if (t % 4.2) > 4.0 else 1.0
    for sx in (-0.22, 0.22):
        eye = pygame.Rect(0, 0, int(s * 0.26), int(s * 0.30 * blink))
        eye.center = (int(x + sx * s), int(y - s * 0.56))
        pygame.draw.ellipse(surface, (255, 255, 255), eye)
        if blink > 0.4:
            pygame.draw.circle(surface, (20, 40, 60),
                               (int(x + sx * s + s * 0.02), int(y - s * 0.55)),
                               max(3, int(s * 0.075)))
            pygame.draw.circle(surface, (255, 255, 255),
                               (int(x + sx * s + s * 0.05), int(y - s * 0.58)),
                               max(1, int(s * 0.03)))
    # smile
    smile = pygame.Rect(0, 0, int(s * 0.36), int(s * 0.24))
    smile.center = (int(x), int(y - s * 0.30))
    if talking:
        pygame.draw.ellipse(surface, (26, 70, 96), smile)
    else:
        pygame.draw.arc(surface, (26, 70, 96), smile, 3.4, 6.0, max(3, int(s * 0.05)))
    # golden badge
    draw_star(surface, (int(x - s * 0.02), int(y + s * 0.30)), int(s * 0.16),
              C["gold"], 5, 0.45, t * 0.6)
    pygame.draw.circle(surface, (255, 255, 255, 90),
                       (int(x + s * 0.30), int(y - s * 0.72)), max(2, int(s * 0.05)))


def draw_dialogue(surface, rect, speaker, text, t, color=C["aqua"], alpha=235):
    draw_panel(surface, rect, fill=(6, 38, 74), alpha=alpha, radius=28,
               border=shade(color, 0.9), border_w=3)
    chip = pygame.Rect(rect.x + 24, rect.y - 22, 300, 44)
    draw_panel(surface, chip, fill=(10, 58, 104), alpha=245, radius=22,
               border=color, border_w=2)
    draw_text(surface, speaker, 24, color, chip.center, anchor="center", bold=True)
    draw_paragraph(surface, text, 34, (240, 252, 255), rect.centerx,
                   rect.y + 40, rect.w - 70, line_gap=10)


class Screen:
    """Base class for every screen: buttons, focus, transitions."""

    name = "screen"

    def __init__(self, game):
        self.game = game
        self.buttons = []
        self.focus = 0
        self.t = 0.0
        self.enter_time = 0.0

    # -- lifecycle ----------------------------------------------------------
    def on_enter(self, **kwargs):
        self.t = 0.0
        self.enter_time = time.time()

    def on_exit(self):
        pass

    def interactives(self):
        return self.buttons

    def players(self):
        return self.game.session.players or [PlayerProfile(0, "Player 1")]

    # -- update -------------------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.game.particles.update(dt)
        for b in self.buttons:
            if b.enabled and b.hover:
                b.focus = False

    # -- input --------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB:
                self.cycle_focus(-1 if event.mod & pygame.KMOD_SHIFT else 1)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                btn = self.focused_button()
                if btn is not None:
                    self.activate_button(btn)
                    return True
            if event.key in (pygame.K_DOWN, pygame.K_RIGHT) and \
                    self.game.settings.get("menu_keys", False):
                self.cycle_focus(1)
                return True
        return False

    def cycle_focus(self, step):
        usable = [i for i, b in enumerate(self.buttons) if b.enabled]
        if not usable:
            return
        try:
            cur = usable.index(self.focus)
        except ValueError:
            cur = -1
        self.focus = usable[(cur + step) % len(usable)]
        self.game.sound.play("hover", 0.5)

    def focused_button(self):
        if 0 <= self.focus < len(self.buttons):
            b = self.buttons[self.focus]
            return b if b.enabled else None
        return None

    def activate_button(self, btn):
        if not btn.enabled or btn.action is None:
            return
        self.game.sound.play("select")
        btn.press_anim = 1.0
        btn.action()

    def on_activate(self, obj, pointer):
        if isinstance(obj, Button):
            self.activate_button(obj)

    # -- drawing ------------------------------------------------------------
    def draw(self, surface):
        pass

    def draw_focus_ring(self, surface):
        btn = self.focused_button()
        if btn is not None:
            r = btn.rect.inflate(16, 16)
            round_rect(surface, r, (255, 255, 255), 32, 3)


# ==============================================================================
# 21. MAIN MENU
# ==============================================================================

class MainMenuScreen(Screen):
    name = "menu"

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        self.type_pos = 0.0
        self.build()

    def build(self):
        self.buttons = []
        self.buttons.append(Button((150, 852, 520, 126), "START MISSION",
                                   self.start, color=C["seagreen"],
                                   sub="Solo, Duo or Team"))
        self.buttons.append(Button((700, 852, 330, 126), "HOW TO PLAY",
                                   lambda: self.game.goto("tutorial"),
                                   color=C["aqua"]))
        self.buttons.append(Button((1060, 852, 330, 126), "LIDAR SETUP",
                                   lambda: self.game.goto("calibrate"),
                                   color=C["turq"]))
        self.buttons.append(Button((1430, 852, 330, 126),
                                   "SOUND: " + ("OFF" if self.game.sound.muted else "ON"),
                                   self.toggle_sound, color=C["coral"]))
        self.buttons.append(Button((1430, 990, 330, 84), "QUIT", self.game.quit,
                                   color=(120, 130, 150)))
        self.focus = 0

    def toggle_sound(self):
        self.game.toggle_mute()
        self.build()

    def start(self):
        self.game.goto("setup")

    def update(self, dt):
        super().update(dt)
        if self.type_pos < 200:
            self.type_pos += dt * 42
        for b in self.buttons:
            if b.hover:
                b.focus = False

    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_fish_schools(surface)
        env.draw_seabed(surface)

        # title
        bob = math.sin(self.t * 1.2) * 6
        blit_glow(surface, (760, 210 + bob), 380, (120, 220, 255), 80)
        draw_text(surface, "OCEAN RESCUE", 132, (255, 255, 255), (760, 210 + bob),
                  anchor="center", bold=True)
        draw_text(surface, "SAVE OUR BLUE PLANET!", 52, C["gold"], (760, 296 + bob),
                  anchor="center", bold=True)
        draw_text(surface, "LiDAR Interactive Floor Game  |  Classes 1-9",
                  26, (206, 236, 250), (760, 348 + bob), anchor="center")

        draw_guardian(surface, 1500, 380, 190, self.t, talking=True)

        welcome = ("Welcome, Ocean Rescuer! Our beautiful ocean needs your help. "
                   "Plastic waste is harming marine animals, and our coral reefs "
                   "need protection. Are you ready to save the underwater world?")
        shown = welcome[:int(self.type_pos)]
        draw_dialogue(surface, pygame.Rect(150, 530, 1180, 240),
                      "OCEAN GUARDIAN", shown, self.t, C["aqua"])

        for b in self.buttons:
            b.draw(surface)
        self.draw_focus_ring(surface)

        hint = ("POINT & HOLD:  mouse = move + left button   |   arrows + SPACE   |   "
                "TAB + ENTER for menus   |   ESC pause   |   M mute   |   F fullscreen")
        strip = pygame.Rect(0, VH - 52, VW, 52)
        shade_surf = pygame.Surface(strip.size, pygame.SRCALPHA)
        shade_surf.fill((3, 18, 40, 190))
        surface.blit(shade_surf, strip.topleft)
        draw_text(surface, hint, 22, (200, 228, 245), (VW // 2, VH - 34),
                  anchor="center")
        draw_text(surface, f"v{VERSION}", 20, (150, 180, 200), (24, VH - 26))
        env.draw_foreground(surface)
        self.game.particles.draw(surface)
        self.game.particles.draw_texts(surface)


# ==============================================================================
# 22. PLAYER / MODE SETUP
# ==============================================================================

class PlayerSetupScreen(Screen):
    name = "setup"

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        self.mode = "solo"
        self.game_mode = "adventure"
        self.names = ["", "", "", ""]
        self.classes = [1, 1, 1, 1]
        self.fields = []
        self.active_field = 0
        self.rebuild()

    # -- ui construction ----------------------------------------------------
    def player_count(self):
        return {"solo": 1, "duo": 2, "team": 3}.get(self.mode, 1)

    def rebuild(self):
        self.buttons = []
        self.fields = []
        for i in range(self.player_count()):
            self.fields.append(TextField((250, 340 + i * 124, 470, 76),
                                         f"PLAYER {i + 1} NAME",
                                         self.names[i]))
        # mode cards
        modes = [("SOLO MODE", "1 player", "solo", 100),
                 ("DUO MODE", "2 players compete", "duo", 680),
                 ("TEAM MODE", "2-4 players together", "team", 1260)]
        for label, sub, key, x in modes:
            btn = Button((x, 132, 540, 150), label,
                         lambda k=key: self.set_mode(k),
                         color=C["seagreen"] if key == self.mode else C["turq"],
                         sub=sub)
            btn.highlight = (key == self.mode)
            self.buttons.append(btn)
        # class steppers
        for i in range(self.player_count()):
            y = 340 + i * 124
            self.buttons.append(Button((760, y, 74, 74), "-",
                                       lambda idx=i: self.change_class(idx, -1),
                                       color=C["turq"]))
            self.buttons.append(Button((1046, y, 74, 74), "+",
                                       lambda idx=i: self.change_class(idx, 1),
                                       color=C["turq"]))
        # team add/remove
        if self.mode == "team":
            self.buttons.append(Button((1180, 340, 320, 76),
                                       "ADD PLAYER" if self.player_count() < 4
                                       else "4 PLAYERS MAX",
                                       self.add_player,
                                       color=C["seagreen"],
                                       enabled=self.player_count() < 4))
            self.buttons.append(Button((1180, 464, 320, 76), "REMOVE PLAYER",
                                       self.remove_player, color=C["coral"],
                                       enabled=self.player_count() > 2))
        # game modes
        gm = [("QUICK RESCUE", "3 minutes", "quick", 100),
              ("OCEAN ADVENTURE", "5 minutes", "adventure", 660),
              ("OCEAN GUARDIAN", "7 minutes", "guardian", 1220)]
        for label, sub, key, x in gm:
            btn = Button((x, 866, 520, 104), label,
                         lambda k=key: self.set_game_mode(k),
                         color=C["gold"] if key == self.game_mode else C["turq"],
                         sub=sub)
            btn.highlight = (key == self.game_mode)
            self.buttons.append(btn)
        self.buttons.append(Button((100, 996, 300, 96), "BACK",
                                   lambda: self.game.goto("menu"), color=C["grey"]))
        self.buttons.append(Button((1420, 996, 400, 96), "START GAME",
                                   self.start_game, color=C["seagreen"]))
        self.focus = 0
        if self.fields:
            self.active_field = clamp(self.active_field, 0, len(self.fields) - 1)

    # -- actions ------------------------------------------------------------
    def set_mode(self, mode):
        self.sync_fields()
        self.mode = mode
        self.rebuild()
        self.game.sound.play("select")

    def set_game_mode(self, key):
        self.game_mode = key
        self.rebuild()
        self.game.sound.play("select")

    def change_class(self, idx, delta):
        self.classes[idx] = clamp(self.classes[idx] + delta, 1, 9)
        self.game.sound.play("hover")

    def add_player(self):
        self.sync_fields()
        self.mode = "team"
        self.rebuild()

    def remove_player(self):
        self.sync_fields()
        if self.player_count() > 2:
            self.mode = "team"
            self.names[self.player_count() - 1] = ""
            self.rebuild()

    def sync_fields(self):
        for i, f in enumerate(self.fields):
            self.names[i] = f.value

    def start_game(self):
        self.sync_fields()
        names = []
        for i in range(self.player_count()):
            names.append(self.names[i].strip() or PLAYER_NAMES[i])
        self.game.start_session(self.mode, names, self.classes[:self.player_count()],
                                self.game_mode)

    # -- input --------------------------------------------------------------
    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.game.goto("menu")
                return True
            if event.key == pygame.K_TAB:
                if self.fields:
                    self.active_field = (self.active_field + 1) % len(self.fields)
                    self.sync_fields()
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.fields and self.fields[self.active_field].value == "":
                    pass
                self.start_game()
                return True
            if pygame.K_1 <= event.key <= pygame.K_9:
                self.classes[self.active_field] = event.key - pygame.K_0
                self.game.sound.play("hover")
                return True
            for i, f in enumerate(self.fields):
                if i == self.active_field and f.handle_key(event):
                    self.names[i] = f.value
                    return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mp = self.game.mouse_virtual()
            for i, f in enumerate(self.fields):
                if f.rect.inflate(10, 10).collidepoint(mp):
                    self.active_field = i
                    return True
        return super().handle_event(event)

    def update(self, dt):
        super().update(dt)
        for i, f in enumerate(self.fields):
            f.active = (i == self.active_field)
            f.update(dt)

    # -- drawing ------------------------------------------------------------
    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_fish_schools(surface)
        env.draw_seabed(surface)

        draw_text(surface, "PLAYER SETUP", 64, (255, 255, 255), (VW // 2, 60),
                  anchor="center", bold=True)
        draw_text(surface, "Choose a mode, then type each player's name",
                  28, (206, 236, 250), (VW // 2, 104), anchor="center")

        for b in self.buttons:
            b.draw(surface)

        for i, f in enumerate(self.fields):
            chip = pygame.Rect(150, f.rect.y + 4, 76, 68)
            round_rect(surface, chip, PLAYER_COLORS[i], 20)
            draw_text(surface, f"P{i + 1}", 30, (10, 30, 50), chip.center,
                      anchor="center", bold=True)
            f.draw(surface)
            draw_text(surface, f"CLASS {self.classes[i]}", 30, (255, 255, 255),
                      (902, f.rect.centery - 4), anchor="center", bold=True)
            tier_label = DifficultyManager(self.classes[i]).label
            draw_text(surface, tier_label, 19, (200, 232, 250),
                      (902, f.rect.centery + 24), anchor="center")

        strip = pygame.Surface((VW, 46), pygame.SRCALPHA)
        strip.fill((3, 18, 40, 185))
        surface.blit(strip, (0, VH - 46))
        draw_text(surface, "TAB = next name   |   type 1-9 = class   |   "
                           "ENTER = start   |   ESC = back", 22, (200, 228, 245),
                  (VW // 2, VH - 32), anchor="center")
        self.draw_focus_ring(surface)
        env.draw_foreground(surface)
        self.game.particles.draw(surface)


# ==============================================================================
# 23. TUTORIAL  (how to play, with an animated demonstration)
# ==============================================================================

class TutorialScreen(Screen):
    name = "tutorial"

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        self.demo_t = 0.0
        self.stage = 0
        self.buttons = [
            Button((620, 944, 320, 108), "SKIP", self.finish, color=C["grey"]),
            Button((980, 944, 400, 108), "LET'S DIVE!", self.finish,
                   color=C["seagreen"]),
        ]
        self.focus = 1

    def finish(self):
        if self.game.session.players:
            self.game.goto("play")
        else:
            self.game.goto("menu")

    def update(self, dt):
        super().update(dt)
        self.demo_t += dt
        cycle = 6.0
        f = self.demo_t % cycle
        self.stage = 0 if f < 1.6 else (1 if f < 3.4 else (2 if f < 4.6 else 3))

    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_fish_schools(surface)
        env.draw_seabed(surface)

        draw_text(surface, "HOW TO PLAY", 72, (255, 255, 255), (VW // 2, 70),
                  anchor="center", bold=True)
        draw_text(surface, "This is a POINT and HOLD game. You do not need to walk "
                           "on anything.", 30, (206, 236, 250),
                  (VW // 2, 128), anchor="center")

        steps = [
            ("1", "POINT at an object", "Move your hand (or mouse) so the glowing "
                                        "pointer touches a sea creature or some waste."),
            ("2", "HOLD until the ring fills", "Keep the pointer still for half a "
                                               "second. The circle around the object fills up."),
            ("3", "EARN points and badges", "The object reacts, you hear a happy "
                                            "sound, and your score grows!"),
        ]
        for i, (num, title, body) in enumerate(steps):
            x = 130 + i * 600
            active = (i == self.stage)
            rect = pygame.Rect(x, 210, 540, 200)
            draw_panel(surface, rect, fill=(10, 52, 96),
                       alpha=245 if active else 190, radius=26,
                       border=C["gold"] if active else C["turq"],
                       border_w=4 if active else 2)
            pygame.draw.circle(surface, C["gold"] if active else C["turq"],
                               (rect.x + 52, rect.y + 52), 30)
            draw_text(surface, num, 34, (10, 30, 50), (rect.x + 52, rect.y + 52),
                      anchor="center", bold=True)
            draw_text(surface, title, 32, (255, 255, 255), (rect.x + 96, rect.y + 36),
                      bold=True)
            draw_paragraph(surface, body, 24, (214, 240, 252), rect.centerx,
                           rect.y + 88, rect.w - 50, line_gap=6)

        # ---- animated demo ----
        stage_area = pygame.Rect(130, 480, 1660, 380)
        draw_panel(surface, stage_area, fill=(6, 34, 66), alpha=190, radius=30,
                   border=(80, 170, 210), border_w=2)
        fish_x, fish_y = stage_area.centerx - 120, stage_area.centery
        draw_creature(surface, "turtle", fish_x, fish_y, 96,
                      self.demo_t, flip=1)

        cycle = 6.0
        f = self.demo_t % cycle
        # pointer travels to the turtle, holds, then bursts
        if f < 1.6:
            k = ease_out(f / 1.6)
            px = lerp(stage_area.left + 240, fish_x + 10, k)
            py = lerp(stage_area.bottom - 90, fish_y + 10, k)
            frac = 0.0
        elif f < 3.4:
            px, py = fish_x + 10, fish_y + 10
            frac = (f - 1.6) / 1.8
        else:
            px, py = fish_x + 10, fish_y + 10
            frac = 0.0
        if frac > 0:
            draw_progress_ring(surface, (int(px), int(py)), 120, frac, C["gold"], 12)
            blit_glow(surface, (px, py), 150, C["gold"], 50 + int(70 * frac))
        if 3.4 <= f < 4.6:
            if int((f - 3.4) * 12) % 2 == 0:
                draw_text(surface, "RESCUED!  +20", 56, C["gold"],
                          (fish_x, fish_y - 130), anchor="center", bold=True)
            for i in range(10):
                ang = i / 10 * math.tau + f
                r = 90 + (f - 3.4) * 260
                pygame.draw.circle(surface, C["gold"],
                                   (int(fish_x + math.cos(ang) * r),
                                    int(fish_y + math.sin(ang) * r)), 5)
        pygame.draw.circle(surface, (255, 255, 255), (int(px), int(py)), 28, 3)
        pygame.draw.circle(surface, C["gold"], (int(px), int(py)), 20, 4)

        # legend
        legend = [("Rescue animals", C["seagreen"]), ("Collect plastic", C["aqua"]),
                  ("Avoid hazards", (255, 120, 140)), ("Answer questions", C["gold"]),
                  ("Earn badges", C["coral"])]
        lx = 300
        for text, col in legend:
            pygame.draw.circle(surface, col, (lx, 900), 14)
            draw_text(surface, text, 24, (225, 245, 255), (lx + 24, 900),
                      anchor="midleft")
            lx += 300

        for b in self.buttons:
            b.draw(surface)
        self.draw_focus_ring(surface)
        env.draw_foreground(surface)


# ==============================================================================
# 24. LiDAR CALIBRATION
# ==============================================================================

class CalibrationScreen(Screen):
    name = "calibrate"

    CORNERS = [("tl", "TOP LEFT", 150, 280), ("tr", "TOP RIGHT", VW - 150, 280),
               ("br", "BOTTOM RIGHT", VW - 150, VH - 250),
               ("bl", "BOTTOM LEFT", 150, VH - 250)]

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        self.step = 0
        self.points = []
        self.buttons = [
            Button((100, VH - 150, 280, 96), "RESET", self.reset, color=C["coral"]),
            Button((1500, VH - 150, 320, 96), "DONE", self.finish, color=C["seagreen"]),
        ]
        self.focus = 1

    def reset(self):
        self.step = 0
        self.points = []
        self.game.lidar.reset_calibration()

    def finish(self):
        if len(self.points) == 4:
            ok = self.game.lidar.set_calibration(*self.points)
            if ok:
                print("[Ocean Rescue] calibration saved:", self.points)
        self.game.goto("menu")

    def capture(self):
        adapter = self.game.lidar
        if getattr(adapter, "connected", False) and hasattr(adapter, "last_raw"):
            raw = adapter.last_raw
        else:
            p = self.game.pointer_mgr.pointer(0)
            raw = (p.x / VW, p.y / VH)
        self.points.append(raw)
        self.step += 1
        self.game.sound.play("select")

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.game.goto("menu")
                return True
            if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.step < 4:
                    self.capture()
                return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.step < 4:
                self.capture()
                return True
        return super().handle_event(event)

    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_seabed(surface)

        draw_text(surface, "LiDAR CALIBRATION", 64, (255, 255, 255), (VW // 2, 60),
                  anchor="center", bold=True)
        msg = ("Point at the highlighted corner, then press SPACE (or click).")
        draw_paragraph(surface, msg, 28, (206, 236, 250), VW // 2, 108, 1300)

        for i, (key, label, x, y) in enumerate(self.CORNERS):
            done = i < self.step
            active = i == self.step
            col = C["seagreen"] if done else (C["gold"] if active else C["grey"])
            r = 46 if not active else 54
            pygame.draw.circle(surface, (*col, 90), (x, y), r, 4)
            pygame.draw.circle(surface, col, (x, y), 12)
            if active:
                pulse = 1.0 + math.sin(self.t * 4) * 0.12
                pygame.draw.circle(surface, (*C["gold"], 120), (x, y),
                                   int(r * 1.6 * pulse), 3)
                draw_progress_ring(surface, (x, y), r * 2.0,
                                   (self.t % 1.6) / 1.6, C["gold"], 8)
            draw_text(surface, label, 22, (235, 248, 255), (x, y + r + 26),
                      anchor="center", bold=True)

        # live pointer + mapping test
        p = self.game.pointer_mgr.pointer(0)
        if p is not None:
            pygame.draw.circle(surface, (255, 255, 255), (int(p.x), int(p.y)), 26, 3)
            pygame.draw.circle(surface, C["aqua"], (int(p.x), int(p.y)), 18, 4)

        status = f"Step {min(self.step, 4)} / 4"
        draw_text(surface, status, 30, C["gold"], (VW // 2, VH - 160),
                  anchor="center", bold=True)
        if len(self.points) == 4:
            draw_text(surface, "Calibration complete - press DONE",
                      26, C["seagreen"], (VW // 2, VH - 122), anchor="center",
                      bold=True)
        draw_text(surface, "No sensor connected? Just press DONE - the game runs "
                           "on mouse and keyboard.", 22, (200, 228, 245),
                  (VW // 2, 190), anchor="center")
        for b in self.buttons:
            b.draw(surface)
        self.draw_focus_ring(surface)
# ==============================================================================
# 25. GAMEPLAY  (all seven missions + the five-round final mission)
# ==============================================================================

class GameplayScreen(Screen):
    name = "play"

    PLAY_RECT = pygame.Rect(SAFE + 30, HUD_H + 130, VW - 2 * SAFE - 60, VH - HUD_H - 330)

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        s = self.game.session
        self.difficulty = s.difficulty
        self.game.engine.hold = self.difficulty.hold
        self.mission_mgr = MissionManager(s.game_mode, self.difficulty)
        self.score = ScoreManager(self.game.player_mgr, self.game.particles,
                                  self.game.sound)
        s.score = self.score
        self.achievements = AchievementManager(self.game.sound, self.game.particles)
        self.quiz = QuizManager(int(round(sum(s.classes) / max(1, len(s.classes)))))
        self.objects = []
        self.mission_state = {}
        self.pause_buttons = []
        self.paused = False
        self.phase = "playing"          # playing | transition | victory | over
        self.transition = 0.0
        self.transition_text = ""
        self.victory_t = 0.0
        self.session_left = float(GAME_MODES[s.game_mode]["seconds"])
        self.session_limit = self.session_left
        self.fact_card = None
        self.fact_timer = 0.0
        self.banner_timer = 0.0
        self.banner_text = ""
        self.whale_x = -300.0
        self._hud_strip = None
        self.countdown_last = 6
        self.build_pause_buttons()
        self.start_mission(self.mission_mgr.start())
        self.game.sound.play("start")
        self.game.sound.start_ambience()

    def on_exit(self):
        self.game.engine.hold = HOLD_DURATION
        self.game.env.set_night(False)
        self.game.sound.stop_ambience()

    # ------------------------------------------------------------------ setup
    def build_pause_buttons(self):
        self.pause_buttons = [
            Button((VW // 2 - 260, 460, 520, 110), "RESUME", self.resume,
                   color=C["seagreen"]),
            Button((VW // 2 - 260, 590, 520, 110), "RESTART MISSION",
                   self.restart, color=C["gold"]),
            Button((VW // 2 - 260, 720, 520, 110),
                   "SOUND: " + ("OFF" if self.game.sound.muted else "ON"),
                   self.toggle_sound, color=C["coral"]),
            Button((VW // 2 - 260, 850, 520, 110), "MAIN MENU",
                   lambda: self.game.goto("menu"), color=C["grey"]),
        ]

    def start_mission(self, mission):
        self.objects = []
        self.mission_state = {}
        self.goal = int(mission["goal"])
        self.goal_progress = 0
        self.mission_type = mission["type"]
        self.mission_title = mission["title"]
        self.instruction = mission["instruction"]
        self.banner_timer = 2.6
        self.banner_text = mission["title"]
        self.score.announce = None
        self.fact_card = None
        self.fact_timer = 0.0
        self.mission_contributors = set()

        if self.mission_type == "rescue":
            target = random.choice(ANIMAL_ORDER)
            self.mission_state["target"] = target
            self.instruction = f"Rescue the {ANIMALS[target]['name']}!"
        elif self.mission_type == "quiz":
            self.ask_question()
        elif self.mission_type == "coral":
            self.instruction = ("Restore the healthy coral pieces. "
                                "Leave the grey damaged ones alone.")
        elif self.mission_type == "plastic":
            self.instruction = "Collect only PLASTIC. Leave animals and other waste!"
        elif self.mission_type == "swarm":
            target = random.choice(["clownfish", "seahorse", "turtle", "dolphin"])
            self.mission_state["target"] = target
            self.instruction = f"The ocean is dark! Find the glowing {ANIMALS[target]['name']}!"
            self.game.env.set_night(True)
        if self.mission_type != "swarm":
            self.game.env.set_night(False)
        self.populate()
        if mission.get("phase") == "final" and mission["key"] == "final1":
            self.banner_text = "FINAL OCEAN RESCUE!"
            self.banner_timer = 3.2
            self.game.sound.play("mission", 1.2)
        else:
            self.game.sound.play("mission")

    # -------------------------------------------------------------- spawning
    def free_position(self, min_dist=230):
        area = self.PLAY_RECT
        best = (area.centerx, area.centery)
        best_d = -1.0
        for _ in range(40):
            x = random.uniform(area.left, area.right)
            y = random.uniform(area.top, area.bottom)
            d = min([dist2(x, y, o.x, o.y) for o in self.objects if o.alive] or [9e9])
            if d > best_d:
                best, best_d = (x, y), d
            if d > min_dist * min_dist:
                return x, y
        return best

    def spawn_animal(self, species=None, trapped=False, fixed=None):
        sp = species or random.choice(ANIMAL_ORDER)
        x, y = fixed if fixed else self.free_position()
        size = ANIMALS[sp]["size"] * self.difficulty.size * 1.15
        animal = MarineAnimal(sp, x, y, size=size,
                              speed_mult=self.difficulty.speed, trapped=trapped)
        animal.spawn_time = time.time()
        self.objects.append(animal)
        return animal

    def spawn_waste(self, kind=None):
        kind = kind or random.choice(list(POLLUTION_DRAW.keys()))
        x, y = self.free_position()
        waste = PollutionObject(kind, x, y, 80 * self.difficulty.size,
                                self.difficulty.speed)
        self.objects.append(waste)
        return waste

    def spawn_hazard(self):
        kind = random.choice(["jellyfish", "urchin", "eel", "rock", "zone"])
        x, y = self.free_position()
        hz = HazardObject(kind, x, y, 86 * self.difficulty.size,
                          self.difficulty.speed)
        self.objects.append(hz)
        return hz

    def spawn_coral(self):
        healthy = random.random() < 0.55
        area = self.PLAY_RECT
        x = random.uniform(area.left + 80, area.right - 80)
        y = random.uniform(area.bottom - 170, area.bottom - 40)
        piece = CoralPiece(x, y, 92 * self.difficulty.size, healthy,
                           random.choice([(255, 126, 92), (255, 168, 96),
                                          (226, 96, 140), (255, 196, 100),
                                          (168, 120, 226)]))
        if not healthy:
            piece.restored = 0.0
        self.objects.append(piece)
        return piece

    def populate(self):
        want = min(self.difficulty.objects, self.mission_mgr.current["count"])
        mtype = self.mission_type
        if mtype == "explore":
            species = list(ANIMAL_ORDER)
            random.shuffle(species)
            for i in range(want):
                self.spawn_animal(species[i % len(species)])
        elif mtype == "rescue":
            target = self.mission_state["target"]
            self.spawn_animal(target, trapped=True)
            others = [s for s in ANIMAL_ORDER if s != target]
            random.shuffle(others)
            for i in range(want - 1):
                self.spawn_animal(others[i % len(others)],
                                  trapped=(random.random() < 0.35))
        elif mtype == "clean":
            for _ in range(want):
                self.spawn_waste()
        elif mtype == "plastic":
            plastics = list(PLASTIC_KINDS)
            others = [k for k in POLLUTION_DRAW if k not in PLASTIC_KINDS]
            for i in range(want):
                if i % 3 == 2:
                    self.spawn_waste(random.choice(others))
                else:
                    self.spawn_waste(random.choice(plastics))
            self.spawn_animal()
        elif mtype == "hazard":
            for i in range(want):
                if i >= want - 3:
                    self.spawn_hazard()
                else:
                    self.spawn_waste()
        elif mtype == "coral":
            for _ in range(want):
                self.spawn_coral()
        elif mtype == "swarm":
            target = self.mission_state.get("target", "clownfish")
            others = [a for a in ANIMAL_ORDER if a != target]
            random.shuffle(others)
            self.spawn_animal(target)
            for i in range(want - 1):
                self.spawn_animal(others[i % len(others)])

    def ask_question(self):
        q = self.quiz.next_question()
        self.mission_state["q"] = q
        self.instruction = q["q"]
        for o in list(self.objects):
            o.alive = False
        self.objects = []
        if q["is_picture"]:
            xs = [VW * 0.22, VW * 0.42, VW * 0.62, VW * 0.82]
            for kind, x in zip(q["choices"], xs):
                a = MarineAnimal(kind, x, VH * 0.55, size=ANIMALS[kind]["size"] * 1.5)
                a.pattern = "static"
                a.speed = 6
                a.base_y = VH * 0.55
                a.base_x = x
                a.correct = (kind == q["answer"])
                self.objects.append(a)
        else:
            slots = [(280, 430), (1020, 430), (280, 620), (1020, 620)]
            for choice, (x, y) in zip(q["choices"], slots):
                b = Button((x, y, 620, 150), choice, None,
                           color=C["seagreen"] if False else C["turq"])
                b.quiz_choice = True
                b.correct = (choice == q["answer"])
                b.hit_pad = 0
                self.objects.append(b)

    def refill(self):
        cur = self.mission_mgr.current
        if cur is None or self.mission_type == "quiz":
            return
        want = min(self.difficulty.objects, cur["count"])
        mtype = self.mission_type
        for _ in range(10):
            animals = [o for o in self.objects
                       if isinstance(o, MarineAnimal) and o.alive and o.selectable]
            waste = [o for o in self.objects
                     if isinstance(o, PollutionObject) and o.alive]
            hazards = [o for o in self.objects
                       if isinstance(o, HazardObject) and o.alive]
            corals = [o for o in self.objects
                      if isinstance(o, CoralPiece) and o.alive and o.selectable]
            if mtype == "explore" and len(animals) < want:
                self.spawn_animal()
            elif mtype == "rescue":
                target = self.mission_state.get("target")
                has_target = any(a.species == target for a in animals)
                if not has_target:
                    self.spawn_animal(target, trapped=True)
                elif len(animals) < want:
                    others = [s for s in ANIMAL_ORDER if s != target]
                    self.spawn_animal(random.choice(others),
                                      trapped=(random.random() < 0.3))
                else:
                    break
            elif mtype in ("clean", "plastic") and len(waste) < want:
                if mtype == "plastic" and random.random() < 0.6:
                    self.spawn_waste(random.choice(list(PLASTIC_KINDS)))
                else:
                    self.spawn_waste()
            elif mtype == "hazard":
                if len(waste) < want - 3:
                    self.spawn_waste()
                elif len(hazards) < 3:
                    self.spawn_hazard()
                else:
                    break
            elif mtype == "swarm":
                target = self.mission_state.get("target")
                has_target = any(a.species == target for a in animals)
                if not has_target:
                    self.spawn_animal(target)
                elif len(animals) < want:
                    self.spawn_animal(random.choice(
                        [a for a in ANIMAL_ORDER if a != target]))
                else:
                    break
            elif mtype == "coral" and len(corals) < want:
                self.spawn_coral()
            else:
                break

    def interactives(self):
        """Pause menu buttons take over the pointer while paused."""
        return self.pause_buttons if self.paused else self.objects

    # ------------------------------------------------------------- selection
    def reaction_of(self, obj):
        return int((time.time() - obj.spawn_time) * 1000)

    def on_activate(self, obj, pointer):
        if self.paused:
            if isinstance(obj, Button):
                self.activate_button(obj)
            return
        if self.phase != "playing":
            return
        player = self.game.player_mgr.player(pointer.id)
        if player is None:
            return
        reaction = self.reaction_of(obj)
        score_before = player.score
        self.game.sound.play("select", 0.7)

        if isinstance(obj, Button):
            if getattr(obj, "quiz_choice", False):
                self.handle_quiz_choice(obj, player, reaction)
            else:
                self.activate_button(obj)
            return
        if isinstance(obj, MarineAnimal):
            self.handle_animal(obj, player, reaction)
        elif isinstance(obj, PollutionObject):
            self.handle_waste(obj, player, reaction)
        elif isinstance(obj, HazardObject):
            self.handle_hazard(obj, player, reaction)
        elif isinstance(obj, CoralPiece):
            self.handle_coral(obj, player, reaction)
        if player.score > score_before:
            self.mission_contributors.add(player.id)
        self.refill()
        self.check_goal()

    def handle_animal(self, animal, player, reaction):
        mtype = self.mission_type
        if mtype == "quiz":
            self.handle_quiz_choice(animal, player, reaction)
            return
        if mtype == "explore":
            new_species = animal.species not in player.explored
            player.explored.add(animal.species)
            animal.visited = True
            animal.rescue(self.game.particles)
            self.score.correct_action(player, reaction, 5, animal.x, animal.y,
                                      "+5", kind="explore")
            self.fact_card = (ANIMALS[animal.species]["name"],
                              ANIMALS[animal.species]["fact"])
            self.fact_timer = 4.0
            self.game.particles.ring(animal.x, animal.y, C["aqua"], 14, 60, 150)
            self.game.sound.play("collect")
            if new_species:
                self.goal_progress += 1
            self.achievements.check("explore", player)
            return
        if mtype == "swarm":
            target = self.mission_state.get("target")
            if animal.species == target:
                animal.rescue(self.game.particles)
                self.score.correct_action(player, reaction, SCORE["answer"],
                                          animal.x, animal.y, "+15", kind="swarm")
                self.game.sound.play("correct")
                self.goal_progress += 1
            else:
                self.score.wrong_action(
                    player, SCORE["wrong"], animal.x, animal.y,
                    f"That is a {ANIMALS[animal.species]['name']}. "
                    f"Find the {ANIMALS[target]['name']}!")
            return
        if mtype == "rescue":
            target = self.mission_state.get("target")
            if animal.species == target:
                animal.rescue(self.game.particles)
                player.rescues += 1
                self.score.correct_action(player, reaction, SCORE["rescue"],
                                          animal.x, animal.y, "+20", kind="rescue")
                self.score.bump_health(4)
                self.game.sound.play("rescue")
                self.game.particles.text("RESCUED!", animal.x, animal.y - 90,
                                         C["gold"], 40)
                self.goal_progress += 1
                self.achievements.check("rescue", player)
            else:
                self.score.wrong_action(
                    player, SCORE["wrong"], animal.x, animal.y,
                    f"That is a {ANIMALS[animal.species]['name']}. "
                    f"Find the {ANIMALS[target]['name']}!")
            return
        # plastic mission: animals are never the target
        self.score.wrong_action(player, SCORE["wrong"], animal.x, animal.y,
                                "Leave the animals alone - collect plastic!")

    def handle_waste(self, waste, player, reaction):
        mtype = self.mission_type
        if mtype == "plastic" and not waste.is_plastic:
            self.score.wrong_action(player, SCORE["wrong"], waste.x, waste.y,
                                    "That is not plastic. Look for bottles and bags!")
            return
        waste.collect(self.game.particles)
        player.waste += 1
        self.score.correct_action(player, reaction, SCORE["waste"], waste.x,
                                  waste.y, "+10", kind="waste")
        self.score.bump_health(2)
        self.game.sound.play("collect")
        if waste.waste_kind == "net":
            self.game.particles.text("NET REMOVED!", waste.x, waste.y - 70,
                                     C["seagreen"], 32)
        self.goal_progress += 1
        self.achievements.check("waste", player)

    def handle_hazard(self, hazard, player, reaction):
        self.score.hazard_action(player, hazard.x, hazard.y,
                                 HAZARD_WHY.get(hazard.hazard_kind, "Careful!"))
        hazard.warned = 1.0

    def handle_coral(self, piece, player, reaction):
        if piece.healthy and piece.restored < 0.99:
            piece.target_restore = 1.0
            piece.selectable = False
            self.score.correct_action(player, reaction, SCORE["coral"], piece.x,
                                      piece.y, "+25", kind="coral")
            self.score.bump_health(6)
            self.game.sound.play("rescue")
            self.game.particles.burst(piece.x, piece.y - 40, C["coral"], 22,
                                      (70, 300))
            self.game.particles.bubbles(piece.x, piece.y, 8)
            self.goal_progress += 1
            self.achievements.check("coral", player)
        elif piece.healthy:
            self.score.wrong_action(player, 0, piece.x, piece.y,
                                    "This coral is already healthy - find a grey one!")
        else:
            self.score.wrong_action(player, SCORE["wrong"], piece.x, piece.y,
                                    "That coral is dead. Choose a bright, healthy one!")

    def handle_quiz_choice(self, choice, player, reaction):
        q = self.mission_state.get("q")
        if not q:
            return
        answer = getattr(choice, "label", "")
        if isinstance(choice, MarineAnimal):
            answer = choice.species
        ok = (answer == q["answer"])
        if ok:
            self.score.correct_action(player, reaction, SCORE["answer"],
                                      choice.x, choice.y, "+15", kind="answer")
            self.score.bump_health(3)
            self.game.sound.play("correct")
            self.goal_progress += 1
            self.banner_text = q.get("why", "Correct!")
            self.banner_timer = 2.2
        else:
            self.score.wrong_action(player, SCORE["wrong"], choice.x, choice.y,
                                    "Not quite - look again!")
        # clear the board and ask the next question shortly
        for o in self.objects:
            o.alive = False
        self.objects = []
        self.phase = "transition"
        self.transition = 1.4
        self.transition_text = ""
        self.mission_state["pending_quiz"] = True

    # --------------------------------------------------------------- mission
    def check_goal(self):
        if self.goal_progress >= self.goal and self.phase == "playing":
            self.complete_mission()

    def complete_mission(self):
        self.mission_state.pop("pending_quiz", None)
        contributors = self.mission_contributors or {
            p.id for p in self.game.player_mgr.players}
        for p in self.game.player_mgr.players:
            if p.id in contributors:
                self.score.add(p, SCORE["mission"])
                p.missions_done += 1
        self.game.session.missions_done += 1
        self.game.sound.play("mission")
        self.game.particles.confetti([C["gold"], C["aqua"], C["seagreen"],
                                      C["coral"]], 40)
        if self.mission_mgr.index == 0:
            self.achievements.check("mission1", self.game.player_mgr.players[0])
        self.phase = "transition"
        self.transition = 2.4
        self.transition_text = "MISSION COMPLETE!  +50"
        self.banner_timer = 0

    def start_final_phase(self):
        """Jump into the five-round final mission (used when time runs out)."""
        self.mission_mgr.index = FIRST_FINAL_INDEX - 1
        nxt = self.mission_mgr.advance()
        if nxt is None:
            self.finish(final_ok=False)
            return
        self.phase = "playing"
        self.transition = 0.0
        self.start_mission(nxt)

    def advance_mission(self):
        self.phase = "playing"
        nxt = self.mission_mgr.advance()
        if nxt is None:
            self.finish(final_ok=True)
        else:
            self.start_mission(nxt)

    def restart(self):
        self.paused = False
        self.game.goto("play")

    def resume(self):
        self.paused = False
        self.game.sound.play("select")

    def toggle_sound(self):
        self.game.toggle_mute()
        self.build_pause_buttons()

    def toggle_pause(self):
        self.paused = not self.paused
        self.game.sound.play("select" if self.paused else "hover")

    # ------------------------------------------------------------------ flow
    def finish(self, final_ok=False):
        self.phase = "over"
        s = self.game.session
        s.final_complete = final_ok
        s.elapsed = self.session_limit - self.session_left
        report = ResultsManager(
            self.game.player_mgr, self.score,
            missions_done=s.missions_done,
            missions_total=self.mission_mgr.total_missions(),
            mode=s.mode, game_mode=s.game_mode, elapsed=s.elapsed,
            final_complete=final_ok).build()
        s.report = report
        path = self.game.data.save(report)
        if path:
            report["saved_to"] = path
        self.game.goto("results")

    def start_victory(self):
        self.phase = "victory"
        self.victory_t = 9.0
        self.whale_x = -320.0
        self.game.particles.confetti([C["gold"], C["aqua"], C["seagreen"],
                                      C["coral"], (255, 255, 255)], 120)
        self.game.sound.play("victory")
        self.achievements.check("final", self.game.player_mgr.players[0])
        self.game.env.set_night(False)

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.t += dt
        self.game.particles.update(dt)
        self.score.update(dt)
        self.achievements.update(dt)

        if self.paused:
            return

        if self.phase == "victory":
            self.victory_t -= dt
            self.whale_x += 260 * dt
            if self.victory_t <= 0:
                self.finish(final_ok=True)
            return

        if self.phase == "transition":
            self.transition -= dt
            if self.transition <= 0:
                if self.mission_state.pop("pending_quiz", False):
                    self.phase = "playing"
                    self.ask_question()
                else:
                    self.advance_mission()
            return

        if self.phase != "playing":
            return

        # session clock - it only runs during the regular missions; the final
        # mission then plays on its own per-round clock
        if self.mission_mgr.index < FIRST_FINAL_INDEX:
            self.session_left -= dt
            whole = int(math.ceil(self.session_left))
            if 0 < whole <= 5 and whole != self.countdown_last:
                self.countdown_last = whole
                self.game.sound.play("countdown", 0.6)
            if self.session_left <= 0:
                self.session_left = 0
                self.start_final_phase()
                return

        # mission clock
        event = self.mission_mgr.update(dt)
        if event == "timeout":
            self.phase = "transition"
            self.transition = 1.8
            self.transition_text = "TIME UP - ON TO THE NEXT MISSION!"
            return

        if self.fact_timer > 0:
            self.fact_timer -= dt
            if self.fact_timer <= 0:
                self.fact_card = None
        if self.banner_timer > 0:
            self.banner_timer -= dt

        # remove dead objects occasionally
        if len(self.objects) > 40:
            self.objects = [o for o in self.objects if o.alive]

    # ------------------------------------------------------------------ draw
    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_fish_schools(surface)
        env.draw_seabed(surface)
        if env.night:
            env.draw_night_tint(surface)
            target = self.mission_state.get("target")
            for o in self.objects:
                if isinstance(o, MarineAnimal) and o.alive:
                    if target and o.species == target:
                        blit_glow(surface, (o.x, o.y), int(o.radius * 2.8),
                                  (255, 220, 120), 130)
                    else:
                        blit_glow(surface, (o.x, o.y), int(o.radius * 2.2),
                                  (120, 225, 255), 95)

        if self.phase == "victory":
            self.draw_victory(surface)
            return

        for o in self.objects:
            if o.alive:
                o.draw(surface)
        self.game.engine.draw_overlays(surface, self.objects,
                                       self.game.player_mgr.players)
        self.game.particles.draw(surface)
        self.game.particles.draw_texts(surface)
        env.draw_foreground(surface)

        self.draw_hud(surface)
        self.draw_instruction(surface)
        if self.fact_card:
            self.draw_fact_card(surface)
        if self.score.announce:
            text, color, life = self.score.announce
            a = clamp(life * 1.5, 0, 1)
            draw_text(surface, text, 54, color, (VW // 2, HUD_H + 150),
                      anchor="center", bold=True, alpha=int(255 * a))
        if self.banner_timer > 0 and not self.paused:
            self.draw_banner(surface)
        if self.phase == "transition":
            self.draw_transition(surface)
        if self.paused:
            self.draw_pause(surface)
        self.achievements.draw(surface)
        for pid in range(self.game.pointer_mgr.count):
            self.game.pointer_mgr.pointers[pid].draw(surface)

    def draw_hud(self, surface):
        if self._hud_strip is None:
            self._hud_strip = pygame.Surface((VW, HUD_H), pygame.SRCALPHA)
            self._hud_strip.fill((4, 26, 56, 220))
        surface.blit(self._hud_strip, (0, 0))
        pygame.draw.line(surface, (*C["aqua"], 120), (0, HUD_H), (VW, HUD_H), 2)

        players = self.game.player_mgr.players
        n = len(players)
        chip_w = 300 if n == 1 else (230 if n == 2 else 190)
        x = 26
        for p in players:
            rect = pygame.Rect(x, 14, chip_w, HUD_H - 28)
            draw_panel(surface, rect, fill=(10, 52, 94), alpha=210, radius=20,
                       border=p.color, border_w=3)
            draw_text(surface, p.name[:11], 22, p.color,
                      (rect.x + 16, rect.y + 10), bold=True)
            draw_text(surface, str(p.score), 40, (255, 255, 255),
                      (rect.x + 16, rect.y + 34), bold=True)
            if p.combo >= 2:
                draw_text(surface, f"x{p.combo}", 26, C["gold"],
                          (rect.right - 16, rect.y + 40), anchor="topright",
                          bold=True)
            x += chip_w + 12

        # mission title + progress
        cx = VW // 2 + 90
        draw_text(surface, self.mission_title, 28, (255, 255, 255),
                  (cx, 16), anchor="midtop", bold=True)
        dots = self.goal
        total_w = dots * 30
        dx = cx - total_w // 2
        for i in range(dots):
            filled = i < self.goal_progress
            col = C["gold"] if filled else (255, 255, 255, 70)
            pygame.draw.circle(surface, col, (dx + i * 30 + 12, 62), 9)
            if filled:
                pygame.draw.circle(surface, (255, 255, 255),
                                   (dx + i * 30 + 12, 62), 9, 2)
        draw_text(surface, f"{self.goal_progress}/{self.goal}", 22,
                  (210, 240, 255), (cx, 82), anchor="midtop")

        # timer (the final mission runs on its own round clock)
        if self.mission_mgr.index >= FIRST_FINAL_INDEX:
            round_left = int(math.ceil(self.mission_mgr.remaining()))
            draw_text(surface, f"FINAL {round_left}s", 34, C["gold"],
                      (VW - 30, 10), anchor="topright", bold=True)
        else:
            mins = int(self.session_left) // 60
            secs = int(self.session_left) % 60
            col = (255, 255, 255) if self.session_left > 30 else C["danger"]
            draw_text(surface, f"{mins:01d}:{secs:02d}", 44, col, (VW - 30, 12),
                      anchor="topright", bold=True)
        # ocean health
        bar = pygame.Rect(VW - 470, 70, 440, 24)
        pygame.draw.rect(surface, (8, 30, 60), bar, border_radius=12)
        fill = pygame.Rect(bar.x, bar.y, int(bar.w * self.score.health / 100.0),
                           bar.h)
        hcol = lerp_color((255, 120, 120), (110, 240, 170), self.score.health / 100)
        pygame.draw.rect(surface, hcol, fill, border_radius=12)
        pygame.draw.rect(surface, (200, 235, 250), bar, 2, border_radius=12)
        draw_text(surface, f"OCEAN HEALTH {int(self.score.health)}%", 20,
                  (235, 250, 255), (bar.x, bar.y - 24), bold=True)

    def draw_instruction(self, surface):
        if self.phase == "transition":
            return
        text = self.instruction
        rect = pygame.Rect(VW // 2 - 640, HUD_H + 16, 1280, 78)
        draw_panel(surface, rect, fill=(8, 44, 84), alpha=225, radius=22,
                   border=C["aqua"], border_w=2)
        draw_text(surface, text, 34, (240, 252, 255), rect.center,
                  anchor="center", bold=True)

    def draw_fact_card(self, surface):
        name, fact = self.fact_card
        rect = pygame.Rect(60, VH - 214, 820, 178)
        draw_panel(surface, rect, fill=(8, 46, 86), alpha=238, radius=24,
                   border=C["gold"], border_w=3, glow_color=C["gold"])
        draw_text(surface, name.upper(), 38, C["gold"], (rect.x + 28, rect.y + 18),
                  bold=True)
        draw_paragraph(surface, fact, 25, (235, 250, 255), rect.x + 28,
                       rect.y + 70, rect.w - 56, line_gap=5)

    def draw_banner(self, surface):
        a = clamp(self.banner_timer, 0, 1)
        draw_text(surface, self.banner_text, 58, C["gold"], (VW // 2, VH * 0.36),
                  anchor="center", bold=True, alpha=int(255 * min(1, a * 1.6)))
        draw_text(surface, "Get ready...", 30, (235, 250, 255),
                  (VW // 2, VH * 0.36 + 52), anchor="center",
                  alpha=int(200 * min(1, a * 1.6)))

    def draw_transition(self, surface):
        if not self.transition_text:
            return
        overlay = pygame.Surface((VW, VH), pygame.SRCALPHA)
        overlay.fill((3, 16, 40, 130))
        surface.blit(overlay, (0, 0))
        draw_text(surface, self.transition_text, 76, C["gold"], (VW // 2, VH // 2),
                  anchor="center", bold=True)

    def draw_pause(self, surface):
        overlay = pygame.Surface((VW, VH), pygame.SRCALPHA)
        overlay.fill((2, 12, 30, 190))
        surface.blit(overlay, (0, 0))
        draw_text(surface, "PAUSED", 84, (255, 255, 255), (VW // 2, 300),
                  anchor="center", bold=True)
        draw_text(surface, "Take a breath, Ocean Rescuer.", 30,
                  (200, 232, 250), (VW // 2, 370), anchor="center")
        for b in self.pause_buttons:
            b.draw(surface)
        draw_text(surface, "ESC = resume", 24, (200, 225, 240),
                  (VW // 2, 1000), anchor="center")

    def draw_victory(self, surface):
        env = self.game.env
        # clean, colourful reef
        for c in env.corals:
            c["health"] = min(1.0, c["health"] + 0.01)
        env.draw_seabed(surface)
        for i in range(6):
            x = (i * 337 + 120) % VW
            draw_creature(surface, ANIMAL_ORDER[i], x, VH * 0.62 + math.sin(self.t + i) * 30,
                          80, self.t, flip=1)
        draw_creature(surface, "whale", self.whale_x, VH * 0.42, 150, self.t, flip=1)
        self.game.particles.draw(surface)
        blit_glow(surface, (VW // 2, VH * 0.30), 620, (255, 226, 140), 80)
        draw_text(surface, "CONGRATULATIONS!", 104, (255, 255, 255),
                  (VW // 2, VH * 0.26), anchor="center", bold=True)
        draw_text(surface, "YOU SAVED THE OCEAN!", 72, C["gold"],
                  (VW // 2, VH * 0.36), anchor="center", bold=True)
        draw_text(surface, f"Team score: {self.score.team_score()}   |   "
                           f"Ocean health: {int(self.score.health)}%",
                  36, (240, 252, 255), (VW // 2, VH * 0.44), anchor="center")
        self.game.particles.draw_texts(surface)
        env.draw_foreground(surface)
# ==============================================================================
# 26. RESULTS SCREEN
# ==============================================================================

class ResultsScreen(Screen):
    name = "results"

    def on_enter(self, **kwargs):
        super().on_enter(**kwargs)
        self.report = self.game.session.report or {}
        self.buttons = [
            Button((140, 976, 460, 110), "PLAY AGAIN", self.play_again,
                   color=C["seagreen"]),
            Button((650, 976, 460, 110), "MAIN MENU",
                   lambda: self.game.goto("menu"), color=C["turq"]),
            Button((1160, 976, 460, 110), "EXIT", self.game.quit,
                   color=C["grey"]),
        ]
        self.focus = 0
        if self.game.sound.muted is False:
            self.game.sound.play("victory", 0.8)

    def play_again(self):
        s = self.game.session
        self.game.start_session(s.mode, s.names, s.classes, s.game_mode)

    # -- drawing ------------------------------------------------------------
    def draw(self, surface):
        env = self.game.env
        env.draw_background(surface)
        env.draw_fish_schools(surface)
        env.draw_seabed(surface)

        session = self.report.get("session", {})
        players = self.report.get("players", [])
        final_ok = session.get("final_mission_complete", False)

        title = ("CONGRATULATIONS! YOU SAVED THE OCEAN!" if final_ok
                 else "OCEAN RESCUE REPORT")
        draw_text(surface, title, 66 if final_ok else 62, (255, 255, 255),
                  (VW // 2, 44), anchor="midtop", bold=True)
        draw_text(surface, f"{session.get('game_mode', '')}   |   "
                           f"{session.get('mode', '').upper()} MODE   |   "
                           f"{session.get('date', '')}",
                  26, (200, 232, 250), (VW // 2, 116), anchor="midtop")

        # ---- per player cards ----
        n = max(1, len(players))
        card_w = min(560, int((VW - 240) / n) - 20)
        total_w = n * card_w + (n - 1) * 20
        x = (VW - total_w) // 2
        for i, pl in enumerate(players):
            rect = pygame.Rect(x, 236, card_w, 500)
            col = PLAYER_COLORS[i % 4]
            draw_panel(surface, rect, fill=(8, 44, 82), alpha=240, radius=26,
                       border=col, border_w=4)
            draw_text(surface, pl["player"][:14], 40, col,
                      (rect.x + 26, rect.y + 18), bold=True)
            draw_text(surface, f"Class {pl['class']}", 24, (200, 232, 250),
                      (rect.right - 26, rect.y + 28), anchor="topright")
            draw_text(surface, str(pl["score"]), 72, (255, 255, 255),
                      (rect.centerx, rect.y + 76), anchor="midtop", bold=True)
            draw_text(surface, "POINTS", 22, C["gold"],
                      (rect.centerx, rect.y + 152), anchor="midtop", bold=True)

            rows = [
                ("Animals rescued", pl["animals_rescued"]),
                ("Pollution collected", pl["pollution_collected"]),
                ("Correct answers", f"{pl['correct_answers']}/{pl['attempts']}"),
                ("Accuracy", f"{pl['accuracy_percent']}%"),
                ("Avg reaction", f"{pl['average_reaction_ms']} ms"),
                ("Best combo", pl["best_combo"]),
            ]
            y = rect.y + 186
            for label, value in rows:
                draw_text(surface, label, 23, (196, 224, 242),
                          (rect.x + 28, y))
                draw_text(surface, str(value), 25, (255, 255, 255),
                          (rect.right - 28, y), anchor="topright", bold=True)
                y += 36
            badges = pl.get("badges") or []
            draw_text(surface, "BADGES", 20, C["gold"], (rect.x + 28, y + 6),
                      bold=True)
            if badges:
                bx = rect.x + 28
                for b in badges[:2]:
                    bw = min(rect.w - 56, 240)
                    chip = pygame.Rect(bx, y + 32, bw, 44)
                    draw_panel(surface, chip, fill=(20, 66, 100), alpha=240,
                               radius=18, border=C["gold"], border_w=2)
                    draw_text(surface, b, 18, C["gold"], chip.center,
                              anchor="center", bold=True)
                    bx += bw + 10
                    if bx > rect.right - 200:
                        break
            else:
                draw_text(surface, "Keep swimming to earn badges!", 20,
                          (180, 208, 228), (rect.x + 28, y + 34))
            x += card_w + 20

        # ---- session summary ----
        summary = pygame.Rect((VW - 1180) // 2, 750, 1180, 190)
        draw_panel(surface, summary, fill=(6, 36, 70), alpha=235, radius=24,
                   border=C["aqua"], border_w=2)
        health = session.get("ocean_health", 0)
        draw_text(surface, "OCEAN HEALTH", 24, (200, 232, 250),
                  (summary.x + 30, summary.y + 22), bold=True)
        bar = pygame.Rect(summary.x + 30, summary.y + 56, 420, 30)
        pygame.draw.rect(surface, (8, 30, 60), bar, border_radius=14)
        hcol = lerp_color((255, 120, 120), (110, 240, 170), health / 100.0)
        pygame.draw.rect(surface, hcol,
                         pygame.Rect(bar.x, bar.y, int(bar.w * health / 100), bar.h),
                         border_radius=14)
        pygame.draw.rect(surface, (220, 245, 255), bar, 2, border_radius=14)
        draw_text(surface, f"{int(health)}%", 30, (255, 255, 255),
                  (bar.right + 18, bar.y - 2), bold=True)

        stats = [
            ("Missions", f"{session.get('missions_completed', 0)}/"
                         f"{session.get('missions_total', 0)}"),
            ("Team score", session.get("team_score", 0)),
            ("Winner", session.get("winner", "-")),
            ("Played", f"{int(session.get('played_seconds', 0))} s"),
        ]
        sx = summary.x + 566
        for label, value in stats:
            draw_text(surface, label, 21, (196, 224, 242), (sx, summary.y + 20))
            draw_text(surface, str(value), 30, (255, 255, 255), (sx, summary.y + 46),
                      bold=True)
            sx += 152

        # stars
        acc = players[0]["accuracy_percent"] if players else 0
        stars = 1 + (acc > 45) + (acc > 65) + (health > 70) + (1 if final_ok else 0)
        stars = clamp(stars, 1, 5)
        for i in range(5):
            draw_star(surface, (summary.centerx - 120 + i * 60, summary.y + 140),
                      26, C["gold"] if i < stars else (90, 110, 130), 5, 0.45,
                      self.t * 0.3)

        saved = self.report.get("saved_to")
        if saved:
            draw_text(surface, "Saved: " + os.path.basename(saved), 20,
                      (170, 205, 225), (VW - 28, 150), anchor="topright")

        for b in self.buttons:
            b.draw(surface)
        self.draw_focus_ring(surface)
        env.draw_foreground(surface)
        self.game.particles.draw(surface)


# ==============================================================================
# 27. OPTIONAL TCP BRIDGE FOR A REAL LiDAR TRACKING PROGRAM
# ==============================================================================

class LiDARTCPBridge:
    """
    OPTIONAL helper for real hardware.

    A tracking program can stream plain text lines to this bridge:

        "0,0.51,0.42,1"     -> player 0, x 0.51, y 0.42, active 1
        "0,0.00,0.00,0"     -> player 0 released

    x and y are normalised (0..1) sensor coordinates.  Every line is turned
    into inject_pointer_position(), so the game thread is never touched from
    the network thread.

    Start it with:   python ocean_rescue.py --lidar-port 5005
    """

    def __init__(self, port=5005, host="0.0.0.0"):
        self.port = int(port)
        self.host = host
        self.running = False
        self.thread = None
        self.clients = 0

    def start(self):
        try:
            import socket
        except Exception as exc:                     # pragma: no cover
            print(f"[LiDAR bridge] sockets unavailable: {exc}")
            return False
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind((self.host, self.port))
            self._socket.listen(2)
        except Exception as exc:
            print(f"[LiDAR bridge] cannot listen on port {self.port}: {exc}")
            return False
        self.running = True
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()
        print(f"[LiDAR bridge] listening on {self.host}:{self.port}")
        return True

    def _serve(self):
        while self.running:
            try:
                conn, addr = self._socket.accept()
            except Exception:
                break
            self.clients += 1
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        buffer = ""
        try:
            conn.settimeout(1.0)
            while self.running:
                try:
                    chunk = conn.recv(4096)
                except Exception:
                    continue
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", "ignore")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    self._parse(line)
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    @staticmethod
    def _parse(line):
        line = line.strip()
        if not line or line.startswith("#"):
            return
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            return
        try:
            pid = int(float(parts[0]))
            x = float(parts[1])
            y = float(parts[2])
            active = bool(int(float(parts[3]))) if len(parts) > 3 else True
        except Exception:
            return
        if active:
            inject_pointer_position(x, y, True, pid, normalized=True)
        else:
            inject_pointer_release(pid)

    def stop(self):
        self.running = False
        try:
            self._socket.close()
        except Exception:
            pass


# ==============================================================================
# 28. GAME MANAGER  (state machine + main loop)
# ==============================================================================

class GameManager:
    def __init__(self, fullscreen=False, size=(1280, 800)):
        try:
            pygame.mixer.pre_init(44100, -16, 1, 512)
        except Exception:
            pass
        pygame.init()
        pygame.display.set_caption(TITLE)
        try:
            pygame.display.set_icon(self._make_icon())
        except Exception:
            pass

        self.display = Display(size=size, fullscreen=fullscreen)
        self.clock = pygame.time.Clock()
        self.running = True
        self.state = None
        self.settings = {"muted": False, "menu_keys": False, "show_fps": False}

        self.sound = SoundManager()
        self.particles = ParticleSystem()
        self.env = OceanEnvironment()
        self.player_mgr = PlayerManager()
        self.session = GameSession()
        self.pointer_mgr = PointerManager(1)
        self.lidar = LiDARAdapter(self.pointer_mgr)
        set_lidar_adapter(self.lidar)
        self.multiplayer = MultiplayerManager(self.player_mgr)
        self.engine = InteractionEngine()
        self.data = DataManager()
        self.bridge = None
        self.fps_value = 0.0

        self.screens = {
            "menu": MainMenuScreen(self),
            "setup": PlayerSetupScreen(self),
            "tutorial": TutorialScreen(self),
            "calibrate": CalibrationScreen(self),
            "play": GameplayScreen(self),
            "results": ResultsScreen(self),
        }
        self.current = None
        self.goto("menu")

    @staticmethod
    def _make_icon():
        icon = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.circle(icon, (20, 120, 170), (32, 32), 30)
        pygame.draw.circle(icon, (110, 235, 255), (32, 32), 18)
        return icon

    # -- state machine ------------------------------------------------------
    def goto(self, name, **kwargs):
        if name not in self.screens:
            print(f"[Ocean Rescue] unknown screen: {name}")
            return
        if self.current is not None:
            try:
                self.current.on_exit()
            except Exception as exc:
                print(f"[Ocean Rescue] on_exit error: {exc}")
        self.state = name
        self.current = self.screens[name]
        self.current.on_enter(**kwargs)

    # -- session ------------------------------------------------------------
    def start_session(self, mode, names, classes, game_mode):
        counts = {"solo": 1, "duo": 2, "team": clamp(len(names), 2, 4)}
        count = counts.get(mode, 1)
        names = list(names)[:count]
        classes = list(classes)[:count]
        while len(names) < count:
            names.append(PLAYER_NAMES[len(names)])
        while len(classes) < count:
            classes.append(1)
        self.session.configure(mode, names, classes, game_mode)
        self.session.count = count
        self.player_mgr.reset(mode, count)
        for i, p in enumerate(self.player_mgr.players):
            p.name = names[i]
            p.cls = classes[i]
        self.session.players = self.player_mgr.players
        self.pointer_mgr.set_count(count)
        self.goto("tutorial")

    def toggle_mute(self):
        muted = self.sound.toggle_mute()
        self.settings["muted"] = muted
        return muted

    def mouse_virtual(self):
        return self.display.to_virtual(pygame.mouse.get_pos())

    def quit(self):
        self.running = False

    # -- events -------------------------------------------------------------
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                continue
            if event.type == pygame.VIDEORESIZE:
                self.display.resize((max(640, event.w), max(360, event.h)))
                continue
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_m:
                    self.toggle_mute()
                    continue
                if event.key == pygame.K_f:
                    self.display.toggle_fullscreen()
                    continue
                if event.key == pygame.K_F1:
                    self.settings["show_fps"] = not self.settings["show_fps"]
                    continue
                if event.key == pygame.K_ESCAPE and self.state == "play":
                    self.screens["play"].toggle_pause()
                    continue
            try:
                self.current.handle_event(event)
            except Exception as exc:
                print(f"[Ocean Rescue] event error: {exc}")

    def on_hover(self, obj, pointer):
        self.sound.play("hover", 0.35)

    # -- update -------------------------------------------------------------
    def update(self, dt):
        self.lidar.poll()
        self.pointer_mgr.update(dt, self.mouse_virtual())
        for i in range(self.pointer_mgr.count):
            self.multiplayer.clamp_pointer(self.pointer_mgr.pointers[i])
        self.env.update(dt)
        self.current.update(dt)
        pointers = self.pointer_mgr.active_pointers()
        self.engine.update(dt, pointers, self.current.interactives(),
                           self.current.on_activate, self.on_hover)

    # -- draw ---------------------------------------------------------------
    def draw(self):
        canvas = self.display.canvas
        try:
            self.current.draw(canvas)
        except Exception as exc:
            canvas.fill((6, 20, 44))
            draw_text(canvas, "Ocean Rescue hit a problem:", 40, (255, 200, 200),
                      (60, 60), bold=True)
            draw_text(canvas, str(exc)[:120], 28, (255, 220, 220), (60, 120))
            print(f"[Ocean Rescue] draw error: {exc}")
        if self.settings["show_fps"]:
            draw_text(canvas, f"{self.clock.get_fps():.0f} FPS  |  "
                              f"particles {len(self.particles.particles)}  |  "
                              f"lidar {'on' if self.lidar.connected else 'sim'}",
                      22, (200, 255, 200), (VW - 20, HUD_H + 8), anchor="topright")
        self.display.present()

    # -- main loop ----------------------------------------------------------
    def run(self):
        self.sound.start_ambience()
        frames = 0
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)
            self.handle_events()
            self.update(dt)
            self.draw()
            frames += 1
        self.sound.stop_ambience()
        pygame.quit()


# ==============================================================================
# 29. ENTRY POINT
# ==============================================================================

def _parse_args(argv):
    opts = {"fullscreen": False, "size": (1280, 800), "lidar_port": None}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("--fullscreen", "-f"):
            opts["fullscreen"] = True
        elif a in ("--size", "-s") and i + 1 < len(argv):
            try:
                w, h = argv[i + 1].lower().split("x")
                opts["size"] = (int(w), int(h))
            except Exception:
                print("Use --size 1280x800")
            i += 1
        elif a == "--lidar-port" and i + 1 < len(argv):
            try:
                opts["lidar_port"] = int(argv[i + 1])
            except Exception:
                print("Use --lidar-port 5005")
            i += 1
        elif a in ("--help", "-h"):
            print(__doc__)
            print("Options: --fullscreen  --size 1920x1080  --lidar-port 5005")
            sys.exit(0)
        i += 1
    return opts


def main():
    opts = _parse_args(sys.argv)
    print(f"OCEAN RESCUE v{VERSION} - starting")
    try:
        game = GameManager(fullscreen=opts["fullscreen"], size=opts["size"])
    except Exception as exc:
        print("Could not start the game:", exc)
        print("Check that pygame is installed:  pip install pygame")
        raise
    if opts["lidar_port"]:
        game.bridge = LiDARTCPBridge(opts["lidar_port"])
        game.bridge.start()
    print("Controls: mouse move + hold LEFT button | arrows + SPACE | "
          "TAB/ENTER menus | ESC pause | M mute | F fullscreen")
    try:
        game.run()
    except KeyboardInterrupt:
        pygame.quit()
        print("Stopped.")


if __name__ == "__main__":
    main()
