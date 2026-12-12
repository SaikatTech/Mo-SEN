#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PUZZLE MUZZLE  -  THINK. MOVE. SOLVE.
Myra Academy LiDAR Interactive Floor Game  (single-file edition)

Run:        python main.py
Windowed:   python main.py --windowed
Self-test:  python main.py --selftest
Requires:   pip install pygame numpy

Controls on the floor:  HOVER on a piece for 1.5 s to pick it up, then HOVER on the matching
spot on the puzzle for 1.5 s to place it. To deselect, move away and then HOVER for 1.5 s on
the spot you picked it from.
Simulator: mouse cursor = foot (hover).

Input is handled through a modular LiDAR adapter. By default a keyboard/mouse
SIMULATOR is used.  Real hardware is NOT supported until the manufacturer's
protocol is implemented in `HardwareLidarAdapter`.
"""
from __future__ import annotations
import os, sys, json, math, random, time, argparse
from dataclasses import dataclass
import numpy as np
import pygame
from pygame import Rect, Surface, Vector2

# ============================================================ CONSTANTS
LW, LH = 1600, 1000                      # logical resolution (16:10)
IMG_W, IMG_H = 1000, 500                 # source puzzle image size (2:1)
IMG_ASPECT = IMG_W / IMG_H
BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
ASSETS = os.path.join(BASE, "assets")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
PROGRESS_PATH = os.path.join(DATA_DIR, "progress.json")
LIBRARY_PATH = os.path.join(DATA_DIR, "puzzle_library.json")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

SAFE = pygame.Rect(24, 6, LW - 48, LH - 12)   # every text is kept inside this rectangle
VIEW = pygame.Rect(0, 0, LW, LH)             # where the 1600x1000 canvas sits on the real display


def mpos(p=None):
    """Mouse position (or a given window position) converted to logical 1600x1000 coordinates."""
    x, y = pygame.mouse.get_pos() if p is None else p
    return ((x - VIEW.x) * LW / max(1, VIEW.w), (y - VIEW.y) * LH / max(1, VIEW.h))


NAVY = (14, 16, 48); PURPLE = (58, 30, 118); PANEL = (24, 28, 76)
CYAN = (40, 220, 255); ORANGE = (255, 150, 40); YELLOW = (255, 214, 60)
VIOLET = (150, 90, 255); GREEN = (60, 220, 120); RED = (255, 80, 90)
PINK = (255, 110, 170); WHITE = (255, 255, 255); GREY = (120, 125, 160)
RAINBOW = [CYAN, ORANGE, YELLOW, VIOLET, GREEN, PINK]
PCOL = [CYAN, ORANGE]                    # player colours

DEFAULT_CFG = {
    "config_version": 2,
    "single_levels": [
        {"level": 1, "pieces": 5, "difficulty": "Very Easy", "time": 90},
        {"level": 2, "pieces": 10, "difficulty": "Easy", "time": 120},
        {"level": 3, "pieces": 15, "difficulty": "Medium", "time": 150}],
    "levels": [
        {"level": 1, "pieces": 4, "difficulty": "Very Easy", "time": 90},
        {"level": 2, "pieces": 6, "difficulty": "Very Easy", "time": 90},
        {"level": 3, "pieces": 8, "difficulty": "Easy", "time": 100}],
    "placement_hold": 0.6, "drop_hold": 2.0,
    "calibration_hold": 2.0, "menu_dwell": 2.0, "tie_threshold": 0.25,
    "duo_unlock_on_any_finish": True}
DEFAULT_SETTINGS = {"sensitivity": 65, "stability": 60, "sound_volume": 80,
                    "music_volume": 35, "sound_on": True, "fullscreen": True,
                    "debug": False, "vsync": True}


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
    except Exception as e:
        print("[warn] could not save", path, e)


CFG = dict(DEFAULT_CFG)
_user_cfg = load_json(CONFIG_PATH, None)
if isinstance(_user_cfg, dict) and int(_user_cfg.get("config_version", 1)) >= DEFAULT_CFG["config_version"]:
    CFG.update(_user_cfg)
else:                                       # missing or older config -> write the new defaults (old one is kept as .bak)
    if isinstance(_user_cfg, dict): save_json(CONFIG_PATH + ".bak", _user_cfg)
    save_json(CONFIG_PATH, DEFAULT_CFG)


def _parse_levels(rows):
    return [(int(l["level"]), int(l["pieces"]), str(l["difficulty"]), float(l["time"]),
             bool(l.get("guides", True)), float(l.get("snap", 1.0))) for l in rows]


LEVELS = _parse_levels(CFG["levels"])[:3]             # Duo table (3 levels only)
SINGLE_LEVELS = _parse_levels(CFG["single_levels"])[:3]   # Single-player table (3 levels only)
TIME_CHOICES = (60, 120, 180)             # time limit options in seconds: 1, 2, 3 minutes
PICK_HOLD = PLACE_HOLD = 1.5             # seconds of hovering to pick up / place / deselect
DROP_HOLD = float(CFG["drop_hold"]); CALIB_HOLD = float(CFG["calibration_hold"])
MENU_DWELL = float(CFG["menu_dwell"]); TIE_THRESHOLD = float(CFG["tie_threshold"])

SET = dict(DEFAULT_SETTINGS)
SET.update(load_json(SETTINGS_PATH, {}))


def save_settings():
    save_json(SETTINGS_PATH, SET)


PROG = {"unlocked": 1}
PROG.update(load_json(PROGRESS_PATH, {}))
PROG.setdefault("unlocked_single", PROG["unlocked"])
PROG["unlocked"] = max(1, min(len(LEVELS), int(PROG.get("unlocked", 1))))
PROG["unlocked_single"] = max(1, min(len(SINGLE_LEVELS), int(PROG.get("unlocked_single", 1))))


def lvls(mode): return SINGLE_LEVELS if mode == "single" else LEVELS
def ukey(mode): return "unlocked_single" if mode == "single" else "unlocked"
def unlocked(mode): return PROG[ukey(mode)]


def save_progress():
    save_json(PROGRESS_PATH, PROG)


# ============================================================ UTILS
def clamp(v, a, b): return a if v < a else b if v > b else v
def lerp(a, b, t): return a + (b - a) * t
def ease_out(t): return 1 - (1 - clamp(t, 0, 1)) ** 3
def ease_back(t):
    t = clamp(t, 0, 1); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2
def fmt_time(s):
    s = max(0, s); return "%02d:%02d" % (int(s) // 60, int(s) % 60)
def sens(): return clamp(SET["sensitivity"] / 100.0, 0, 1)
def stab(): return clamp(SET["stability"] / 100.0, 0, 1)


_GR = {}
def vgrad(w, h, c1, c2):
    k = (w, h, c1, c2)
    s = _GR.get(k)
    if s is None:
        t = np.linspace(0, 1, h)[None, :, None]
        a = np.array(c1, float)[None, None, :] * (1 - t) + np.array(c2, float)[None, None, :] * t
        s = pygame.surfarray.make_surface(np.repeat(a, w, axis=0).astype(np.uint8))
        if len(_GR) > 80: _GR.clear()
        _GR[k] = s
    return s


_RAD = {}
def radial(r, color):
    k = (r, color)
    s = _RAD.get(k)
    if s is None:
        yy, xx = np.mgrid[-r:r, -r:r]
        d = np.sqrt(xx * xx + yy * yy) / r
        a = (np.clip(1 - d, 0, 1) ** 2 * 255).astype(np.uint8)
        s = Surface((2 * r, 2 * r), pygame.SRCALPHA); s.fill((*color, 0))
        pa = pygame.surfarray.pixels_alpha(s); pa[:] = a.T; del pa
        if len(_RAD) > 60: _RAD.clear()
        _RAD[k] = s
    return s


def glow(surf, c, r, color, alpha=255):
    s = radial(int(r), color)
    if alpha < 255:
        s = s.copy(); s.set_alpha(alpha)
    surf.blit(s, (c[0] - r, c[1] - r))


_PAN = {}
def panel(w, h, c1, c2, rad=24, border=None, bw=4):
    k = (w, h, c1, c2, rad, border, bw)
    s = _PAN.get(k)
    if s is None:
        s = Surface((w, h), pygame.SRCALPHA)
        s.blit(vgrad(w, h, c1, c2), (0, 0))
        m = Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, w, h), border_radius=rad)
        s.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        if border: pygame.draw.rect(s, border, (0, 0, w, h), bw, border_radius=rad)
        if len(_PAN) > 120: _PAN.clear()
        _PAN[k] = s
    return s


def rrect(surf, rect, color, rad=20, width=0, alpha=None):
    if alpha is None:
        pygame.draw.rect(surf, color, rect, width, border_radius=rad)
    else:
        s = Surface((rect.w, rect.h), pygame.SRCALPHA)
        pygame.draw.rect(s, (*color[:3], alpha), (0, 0, rect.w, rect.h), width, border_radius=rad)
        surf.blit(s, rect.topleft)


def draw_ring(surf, c, r, th, frac, color):
    frac = clamp(frac, 0, 1)
    if frac <= 0: return
    n = max(4, int(70 * frac)); pts_o, pts_i = [], []
    for i in range(n + 1):
        a = -math.pi / 2 + 2 * math.pi * frac * i / n
        pts_o.append((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r))
        pts_i.append((c[0] + math.cos(a) * (r - th), c[1] + math.sin(a) * (r - th)))
    pygame.draw.polygon(surf, color, pts_o + pts_i[::-1])


def draw_star(surf, c, r, color, ol=None):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5; rr = r if i % 2 == 0 else r * 0.45
        pts.append((c[0] + math.cos(a) * rr, c[1] + math.sin(a) * rr))
    pygame.draw.polygon(surf, color, pts)
    if ol: pygame.draw.polygon(surf, ol, pts, 3)


def draw_foot(surf, cx, cy, s, color, left=True, ol=None):
    """Simple footprint icon (sole + toes)."""
    d = 1 if left else -1
    sole = Rect(0, 0, int(46 * s), int(84 * s)); sole.center = (cx, cy + int(12 * s))
    toes = [(14, -40, 10), (4, -47, 8), (-5, -46, 7), (-13, -41, 6), (-20, -33, 5)]
    if ol:
        pygame.draw.ellipse(surf, ol, sole.inflate(int(8 * s), int(8 * s)))
        for dx, dy, rr in toes: pygame.draw.circle(surf, ol, (cx + d * dx * s, cy + dy * s), rr * s + 3)
    pygame.draw.ellipse(surf, color, sole)
    for dx, dy, rr in toes: pygame.draw.circle(surf, color, (cx + d * dx * s, cy + dy * s), max(2, rr * s))


# ============================================================ FONTS / TEXT
class Fonts:
    SPEC = {"title": ("LilitaOne-Regular.ttf", ["lilitaone", "arialblack", "impact"], False),
            "btn": ("Nunito-ExtraBold.ttf", ["nunito", "segoeui", "verdana"], True),
            "timer": ("Bungee-Regular.ttf", ["bungee", "impact", "arialblack"], False),
            "info": ("Poppins-SemiBold.ttf", ["poppins", "segoeui", "arial"], True),
            "name": ("Nunito-Bold.ttf", ["nunito", "segoeui", "verdana"], True),
            "reward": ("Fredoka-Bold.ttf", ["fredoka", "comicsansms", "verdana"], True)}

    def __init__(self): self.cache = {}

    def get(self, role, size):
        key = (role, int(size)); f = self.cache.get(key)
        if f is None:
            fname, names, bold = self.SPEC[role]; path = os.path.join(ASSETS, "fonts", fname)
            try: f = pygame.font.Font(path, int(size)) if os.path.exists(path) else None
            except Exception: f = None
            if f is None: f = pygame.font.SysFont(",".join(names) + ",arial,dejavusans", int(size), bold=bold)
            self.cache[key] = f
        return f


FONTS = None
_TXT = {}
def render(s, role, size, color):
    k = (s, role, size, color); im = _TXT.get(k)
    if im is None:
        if len(_TXT) > 900: _TXT.clear()
        im = FONTS.get(role, size).render(s, True, color); _TXT[k] = im
    return im


def fit_size(s, role, size, maxw, minsize=12):
    size = int(size)
    while size > minsize and FONTS.get(role, size).size(s)[0] > maxw: size -= 2
    return size


def text(surf, s, role, size, color, pos, anchor="center", maxw=None, shadow=True, outline=None, ow=3):
    size = fit_size(s, role, size, min(maxw, SAFE.w) if maxw else SAFE.w)
    im = render(s, role, size, color); r = im.get_rect(**{anchor: pos}); r.clamp_ip(SAFE)
    if outline:
        oi = render(s, role, size, outline)
        for dx in range(-ow, ow + 1, max(1, ow // 2 + 1) if ow > 1 else 1):
            for dy in range(-ow, ow + 1, max(1, ow // 2 + 1) if ow > 1 else 1):
                if dx or dy: surf.blit(oi, r.move(dx, dy))
    elif shadow:
        surf.blit(render(s, role, size, (0, 0, 0)), r.move(3, 3))
    surf.blit(im, r); return r


def wrap(s, role, size, maxw):
    lines, cur = [], ""
    for w in s.split():
        t = (cur + " " + w).strip()
        if FONTS.get(role, size).size(t)[0] <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines


# ============================================================ AUDIO
class Audio:
    SR = 22050
    DEFS = {"menu": [(523, .08), (659, .08), (784, .14)], "select": [(880, .07), (1175, .09)],
            "calib": [(523, .1), (659, .1), (784, .1), (1047, .3)], "count": [(660, .15)],
            "go": [(990, .4)], "pickup": [(600, .05), (900, .1)], "move": [(500, .04)],
            "correct": [(784, .08), (1047, .08), (1319, .22)], "wrong": [(330, .12), (262, .18)],
            "warn": [(880, .05)], "complete": [(523, .1), (659, .1), (784, .1), (1047, .1), (1319, .35)],
            "victory": [(523, .12), (659, .12), (784, .12), (1047, .2), (784, .1), (1047, .1), (1319, .5)],
            "defeat": [(392, .22), (349, .22), (330, .4)], "draw": [(440, .22), (440, .22), (392, .3)]}

    def __init__(self):
        self.ok = False; self.sounds = {}; self.music = None; self.mchan = None
        try:
            pygame.mixer.init(frequency=self.SR, size=-16, channels=2, buffer=512)
            self.ok = True
        except Exception as e:
            print("[audio] disabled:", e); return
        for name, notes in self.DEFS.items():
            snd = self.load_file(name) or self.synth(notes, 0.3 if name != "wrong" else 0.2)
            if snd: self.sounds[name] = snd
        self.tracks = {}; self.cur = None                       # background music: calm "menu" loop + upbeat "play" loop
        for key in ("menu", "play"):                            # drop assets/sounds/music_menu.wav / music_play.wav (or music.wav) to override
            snd = self.load_file("music_" + key) or self.load_file("music") or self.make_music(key)
            if snd: self.tracks[key] = snd
        try: self.mchan = pygame.mixer.Channel(0)
        except Exception: self.mchan = None
        self.apply_volume(); self.set_track("menu")

    def set_track(self, key):
        s = self.tracks.get(key) if self.ok else None
        if s is None or key == self.cur or self.mchan is None: return
        self.cur = key
        try: self.mchan.play(s, loops=-1, fade_ms=600)
        except Exception: pass
        self.apply_volume()

    def load_file(self, name):
        for ext in (".wav", ".ogg", ".mp3"):
            p = os.path.join(ASSETS, "sounds", name + ext)
            if os.path.exists(p):
                try: return pygame.mixer.Sound(p)
                except Exception as e: print("[audio] bad file", p, e)
        return None

    def synth(self, notes, vol):
        try:
            parts = []
            for f, d in notes:
                n = int(self.SR * d); t = np.arange(n) / self.SR
                env = np.minimum(1, t / 0.005) * np.exp(-3.0 * t / d)
                w = (np.sin(2 * math.pi * f * t) + 0.3 * np.sin(4 * math.pi * f * t)) * env
                parts.append(w)
            w = np.concatenate(parts) * vol * 32767 / 1.3
            a = np.ascontiguousarray(np.column_stack([w, w]).astype(np.int16))
            return pygame.sndarray.make_sound(a)
        except Exception as e:
            print("[audio] synth failed:", e); return None

    def make_music(self, kind="play"):
        """Procedurally composed loop (C major, I-V-vi-IV feel). 'menu' = calm bells + pad, 'play' = upbeat with bass and light drums."""
        try:
            SR = self.SR; play = kind == "play"; rng = random.Random(7 if play else 11); nrng = np.random.default_rng(3)
            bpm = 124 if play else 92; beat = 60.0 / bpm; bars = 16; total = int(SR * beat * 4 * bars)
            L = np.zeros(total); R = np.zeros(total)
            hz = lambda m: 440.0 * 2 ** ((m - 69) / 12.0)

            def put(start, w, pan=.5, g=1.0):
                i = int(start * SR) % total; n = len(w); lw = w * g * 2 * (1 - pan); rw = w * g * 2 * pan
                k = min(n, total - i); L[i:i + k] += lw[:k]; R[i:i + k] += rw[:k]
                if k < n: L[:n - k] += lw[k:]; R[:n - k] += rw[k:]          # wrap the tail -> perfectly seamless loop

            def tone(f, dur, timbre):
                n = max(8, int(SR * dur)); t = np.arange(n) / SR; tp = 2 * math.pi * f * t
                if timbre == "lead": w = np.sin(tp) + .3 * np.sin(2 * tp) + .12 * np.sin(3 * tp); env = np.minimum(1, t / .012) * np.exp(-3.0 * t)
                elif timbre == "bell": w = np.sin(tp) + .35 * np.sin(2.76 * tp) * np.exp(-9 * t); env = np.minimum(1, t / .005) * np.exp(-3.6 * t)
                elif timbre == "bass": w = np.sin(tp) + .35 * np.sin(2 * tp); env = np.minimum(1, t / .01) * np.exp(-2.2 * t)
                else: w = np.sin(tp) + np.sin(tp * 1.004) + .2 * np.sin(2 * tp); env = np.minimum(1, t / .2) * np.minimum(1, (dur - t) / .3)
                return w * env * np.minimum(1, np.maximum(0, (dur - t) / .02))

            def kick():
                t = np.arange(int(.18 * SR)) / SR; ph = 2 * math.pi * np.cumsum(45 + 95 * np.exp(-t * 28)) / SR; return np.sin(ph) * np.exp(-t * 16)
            def snare():
                t = np.arange(int(.12 * SR)) / SR; return (nrng.standard_normal(len(t)) * .6 + np.sin(2 * math.pi * 190 * t) * .4) * np.exp(-t * 24)
            def hat():
                t = np.arange(int(.035 * SR)) / SR; return np.diff(nrng.standard_normal(len(t) + 1)) * np.exp(-t * 110)

            C = {"C": [60, 64, 67], "G": [59, 62, 67], "Am": [57, 60, 64], "F": [57, 60, 65]}
            ROOT = {"C": 36, "G": 31, "Am": 33, "F": 29}
            prog = ["C", "G", "Am", "F", "C", "G", "F", "G", "Am", "F", "C", "G", "F", "C", "G", "C"]
            scale = [72, 74, 76, 79, 81, 84]                       # C major pentatonic: always sounds friendly
            idx = 2
            for b, ch in enumerate(prog):
                t0 = b * 4 * beat; notes = C[ch]; last = b == bars - 1
                for j, m in enumerate(notes): put(t0, tone(hz(m), 4 * beat * .98, "pad"), .3 + .2 * j, .09 if play else .13)
                if play:
                    for q, off in enumerate((0, 0, 7, 0)): put(t0 + q * beat, tone(hz(ROOT[ch] + 12 + off), beat * .85, "bass"), .5, .30)
                    for q in range(4):
                        if q in (0, 2): put(t0 + q * beat, kick(), .5, .55)
                        else: put(t0 + q * beat, snare(), .5, .16)
                    for e in range(8): put(t0 + e * beat / 2, hat(), .58, .10 if e % 2 else .06)
                else:
                    for q in (0, 2): put(t0 + q * beat, tone(hz(ROOT[ch] + 12), beat * 1.9, "bass"), .5, .26)
                    for e, k in enumerate((0, 1, 2, 1, 0, 1, 2, 1)): put(t0 + e * beat / 2, tone(hz(notes[k] + 12), beat * 1.2, "bell"), .62, .10)
                steps = 8 if play else 4; sd = 4 * beat / steps
                if last: put(t0, tone(hz(72), 3.6 * beat, "lead"), .45, .22); continue
                pcs = {m % 12 for m in notes}
                for s in range(steps):
                    if s == 0:
                        cand = [i for i, m in enumerate(scale) if m % 12 in pcs] or [idx]; idx = min(cand, key=lambda i: abs(i - idx))
                    else:
                        if rng.random() < .22: continue                                  # a rest now and then
                        idx = max(0, min(len(scale) - 1, idx + rng.choice((-2, -1, -1, 0, 1, 1, 2))))
                    put(t0 + s * sd, tone(hz(scale[idx]), sd * .95 if play else sd * 1.3, "lead"), .45, .20)
            peak = max(np.abs(L).max(), np.abs(R).max(), 1e-6); k = .72 * 32767 / peak
            return pygame.sndarray.make_sound(np.ascontiguousarray(np.column_stack([L * k, R * k]).astype(np.int16)))
        except Exception as e:
            print("[audio] music synth failed:", e); return None

    def apply_volume(self):
        if not self.ok: return
        for s in self.sounds.values(): s.set_volume(SET["sound_volume"] / 100 if SET["sound_on"] else 0)
        if self.mchan: self.mchan.set_volume(SET["music_volume"] / 100 * 0.5 if SET["sound_on"] else 0)

    def play(self, name):
        if self.ok and SET["sound_on"]:
            s = self.sounds.get(name)
            if s:
                try: s.play()
                except Exception: pass


AUDIO = None


# ============================================================ PROCEDURAL ART
class Pen:
    S = 2; OL = (40, 30, 80)
    def __init__(self, c1, c2):
        self.s = Surface((IMG_W * self.S, IMG_H * self.S)); self.s.blit(vgrad(IMG_W * self.S, IMG_H * self.S, c1, c2), (0, 0))
    def P(self, pts): return [(x * self.S, y * self.S) for x, y in pts]
    def circ(self, col, x, y, r, ol=True, wd=5):
        S = self.S; pygame.draw.circle(self.s, col, (x * S, y * S), r * S)
        if ol: pygame.draw.circle(self.s, self.OL, (x * S, y * S), r * S, min(wd * S, int(r * S)))
    def ell(self, col, x, y, w, h, ol=True, wd=5):
        S = self.S; r = Rect(0, 0, int(w * S), int(h * S)); r.center = (x * S, y * S)
        pygame.draw.ellipse(self.s, col, r)
        if ol: pygame.draw.ellipse(self.s, self.OL, r, max(1, min(wd * S, r.w // 2, r.h // 2)))
    def poly(self, col, pts, ol=True, wd=5):
        pygame.draw.polygon(self.s, col, self.P(pts))
        if ol: pygame.draw.polygon(self.s, self.OL, self.P(pts), wd * self.S)
    def rect(self, col, x, y, w, h, rad=0, ol=True, wd=5):
        S = self.S; r = Rect(x * S, y * S, w * S, h * S)
        pygame.draw.rect(self.s, col, r, border_radius=rad * S)
        if ol: pygame.draw.rect(self.s, self.OL, r, wd * S, border_radius=rad * S)
    def line(self, col, a, b, wd=6): pygame.draw.line(self.s, col, (a[0] * self.S, a[1] * self.S), (b[0] * self.S, b[1] * self.S), wd * self.S)
    def arc(self, col, cx, cy, rx, ry, a0, a1, wd=6):
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 24), cy + ry * math.sin(a0 + (a1 - a0) * i / 24)) for i in range(25)]
        pygame.draw.lines(self.s, col, False, self.P(pts), wd * self.S)
    def eye(self, x, y, r=26):
        self.circ(WHITE, x, y, r); self.circ((30, 30, 60), x + 3, y + 3, r * 0.5, ol=False); self.circ(WHITE, x + 8, y - 3, r * 0.17, ol=False)
    def smile(self, x, y, w, h=40): self.arc(self.OL, x, y, w, h, 0.15 * math.pi, 0.85 * math.pi, 7)
    def out(self): return pygame.transform.smoothscale(self.s, (IMG_W, IMG_H))


def art_lion():
    p = Pen((255, 226, 140), (255, 190, 110))
    for i in range(14):
        a = i * math.tau / 14; p.circ((205, 95, 28), 500 + math.cos(a) * 200, 258 + math.sin(a) * 200, 62)
    p.circ((235, 130, 40), 500, 258, 195)
    for x in (385, 615): p.circ((255, 205, 90), x, 130, 46); p.circ((255, 150, 130), x, 135, 22, ol=False)
    p.circ((255, 205, 90), 500, 268, 142)
    p.ell((255, 238, 190), 500, 320, 120, 80); p.eye(440, 235); p.eye(560, 235)
    p.poly((120, 60, 50), [(470, 285), (530, 285), (500, 320)]); p.line(p.OL, (500, 320), (500, 345), 6); p.smile(500, 330, 36, 26)
    p.circ((255, 140, 140), 395, 300, 22, ol=False); p.circ((255, 140, 140), 605, 300, 22, ol=False)
    return p.out()


def art_sun():
    p = Pen((100, 195, 255), (205, 240, 255))
    for i in range(16):
        a = i * math.tau / 16
        p.poly((255, 185, 40), [(500 + math.cos(a - .12) * 150, 190 + math.sin(a - .12) * 150), (500 + math.cos(a) * 235, 190 + math.sin(a) * 235), (500 + math.cos(a + .12) * 150, 190 + math.sin(a + .12) * 150)], wd=4)
    p.circ((255, 220, 50), 500, 190, 140); p.eye(450, 165, 22); p.eye(550, 165, 22); p.smile(500, 205, 52, 42)
    p.circ((255, 150, 120), 425, 215, 18, ol=False); p.circ((255, 150, 120), 575, 215, 18, ol=False)
    p.ell(WHITE, 130, 90, 200, 70); p.ell(WHITE, 860, 120, 220, 70)
    p.ell((90, 200, 90), 250, 540, 800, 330); p.ell((60, 170, 85), 800, 560, 900, 340)
    for i, (x, y, c) in enumerate([(120, 400, RED), (230, 440, YELLOW), (340, 410, PINK), (700, 420, WHITE), (840, 400, RED), (920, 450, YELLOW)]):
        p.circ(c, x, y, 20); p.circ((255, 200, 40), x, y, 7, ol=False)
    return p.out()


def art_rainbow():
    p = Pen((120, 205, 255), (215, 245, 255))
    cols = [(255, 70, 70), (255, 150, 50), (255, 225, 60), (90, 210, 100), (60, 170, 255), (130, 90, 230)]
    for i, c in enumerate(cols): p.circ(c, 500, 430, 340 - i * 34, ol=False)
    p.circ((215, 245, 255), 500, 430, 340 - 6 * 34, ol=False)
    for x, y in ((130, 330), (870, 330)):
        for dx, dy, r in ((-50, 10, 50), (0, -15, 65), (55, 10, 50)): p.circ(WHITE, x + dx, y + dy, r, wd=4)
    p.ell((90, 200, 90), 200, 560, 900, 320); p.ell((60, 170, 85), 800, 570, 1000, 330)
    p.circ(YELLOW, 880, 70, 50)
    return p.out()


def art_fish():
    p = Pen((60, 175, 240), (20, 80, 170))
    p.ell((240, 210, 140), 500, 520, 1200, 200)
    for x in (110, 880):
        for i in range(3): p.arc((40, 170, 90), x + i * 26, 430, 30, 70, math.pi, math.tau, 12)
    p.poly((255, 100, 40), [(690, 250), (850, 120), (850, 380)]); p.poly((255, 100, 40), [(420, 130), (520, 55), (590, 145)])
    p.ell((255, 150, 40), 480, 250, 450, 270); p.ell((255, 205, 120), 470, 305, 330, 120, ol=False)
    for x in (520, 590): p.arc((255, 245, 200), x, 250, 20, 90, -1.2, 1.2, 14)
    p.eye(360, 215, 40); p.smile(380, 290, 50, 36)
    for x, y, r in ((200, 120, 22), (160, 190, 14), (250, 70, 12), (790, 70, 18)): p.circ((190, 235, 255), x, y, r, wd=3)
    return p.out()


def art_rocket():
    p = Pen((18, 14, 58), (70, 34, 120)); rnd = random.Random(7)
    for _ in range(60): p.circ(WHITE, rnd.randint(10, 990), rnd.randint(10, 470), rnd.randint(2, 4), ol=False)
    p.circ((255, 130, 60), 150, 380, 120); p.ell((255, 215, 120), 150, 390, 340, 60, wd=4)
    p.circ((120, 200, 255), 860, 110, 55)
    p.poly((255, 90, 60), [(465, 380), (500, 495), (535, 380)]); p.poly(YELLOW, [(485, 385), (500, 450), (515, 385)], ol=False)
    p.poly((235, 60, 70), [(425, 290), (330, 420), (430, 380)]); p.poly((235, 60, 70), [(575, 290), (670, 420), (570, 380)])
    p.ell((240, 245, 255), 500, 235, 170, 330); p.poly((235, 60, 70), [(428, 150), (500, 25), (572, 150)])
    p.circ(CYAN, 500, 215, 48); p.circ((190, 240, 255), 485, 200, 14, ol=False)
    p.rect((235, 60, 70), 440, 330, 120, 22, 8, wd=4)
    return p.out()


def art_house():
    p = Pen((120, 200, 255), (215, 242, 255))
    p.circ(YELLOW, 880, 90, 60); p.ell(WHITE, 190, 90, 200, 64); p.rect((100, 200, 90), -10, 360, 1020, 160, ol=False)
    p.rect((200, 70, 60), 590, 80, 50, 90); p.rect((255, 215, 120), 320, 200, 360, 200)
    p.poly((210, 60, 60), [(285, 210), (500, 65), (715, 210)]); p.rect((140, 80, 40), 465, 290, 72, 110, 8)
    for x in (355, 575): p.rect((190, 235, 255), x, 245, 72, 72, 6); p.line(p.OL, (x + 36, 245), (x + 36, 317), 5); p.line(p.OL, (x, 281), (x + 72, 281), 5)
    p.poly((235, 210, 150), [(465, 400), (537, 400), (600, 500), (400, 500)], ol=False)
    p.rect((130, 80, 40), 805, 270, 34, 130); p.circ((60, 170, 70), 822, 225, 85)
    for x in (150, 230, 880, 940): p.circ(RED if x % 20 else PINK, x, 430, 16)
    return p.out()


def art_balloons():
    p = Pen((255, 238, 205), (255, 205, 225))
    xs = [(180, 200, RED), (340, 150, YELLOW), (500, 190, CYAN), (660, 150, VIOLET), (820, 200, GREEN)]
    for x, y, c in xs: p.line((90, 90, 110), (x, y + 80), (500, 495), 3)
    for x, y, c in xs:
        p.ell(c, x, y, 150, 185); p.ell((255, 255, 255), x - 32, y - 40, 28, 44, ol=False)
        p.poly(c, [(x - 14, y + 90), (x + 14, y + 90), (x, y + 108)], wd=3)
    return p.out()


def art_train():
    p = Pen((120, 200, 255), (215, 242, 255))
    p.rect((100, 200, 90), -10, 340, 1020, 170, ol=False); p.rect((120, 85, 50), -10, 420, 1020, 24, ol=False)
    for x in (150, 280): p.circ(WHITE, x, 80 + x // 8, 40, wd=3)
    p.rect((255, 150, 40), 640, 215, 200, 140, 14); p.rect((190, 235, 255), 680, 245, 60, 50, 6); p.rect((190, 235, 255), 760, 245, 60, 50, 6)
    p.rect((40, 120, 230), 250, 215, 270, 150, 18); p.rect((235, 60, 70), 470, 140, 150, 225, 16); p.rect((190, 235, 255), 500, 175, 80, 70, 8)
    p.rect((50, 50, 70), 290, 120, 60, 100, 6); p.rect((50, 50, 70), 275, 100, 90, 28, 8)
    p.circ(WHITE, 330, 70, 36, wd=3); p.circ(WHITE, 380, 35, 28, wd=3)
    p.poly((255, 205, 60), [(230, 330), (250, 330), (190, 395), (170, 395)], wd=3)
    for x, r in ((300, 46), (410, 46), (540, 54), (700, 40), (790, 40)): p.circ((50, 50, 70), x, 395, r); p.circ(YELLOW, x, 395, r * 0.4, ol=False)
    p.line(p.OL, (520, 340), (640, 340), 8)
    return p.out()


def art_icecream():
    p = Pen((255, 205, 232), (205, 230, 255))
    p.poly((240, 180, 100), [(380, 260), (620, 260), (500, 495)])
    for i in range(1, 4):
        p.line((190, 130, 60), (380 + i * 30, 270 + i * 20), (620 - i * 30, 270 + i * 20), 5)
        p.line((190, 130, 60), (380 + i * 60, 260), (500, 485), 4)
    p.ell((150, 230, 200), 500, 255, 300, 130)
    for x in (390, 450, 520, 590): p.circ((150, 230, 200), x, 310, 24)
    p.circ((255, 130, 170), 500, 170, 118)
    rnd = random.Random(2)
    for _ in range(16): p.rect(rnd.choice(RAINBOW), rnd.randint(430, 560), rnd.randint(110, 230), 22, 9, 4, ol=False)
    p.circ(RED, 500, 45, 30); p.line((60, 120, 40), (500, 15), (535, -10), 6)
    return p.out()


def art_cake():
    p = Pen((255, 232, 170), (255, 200, 205))
    p.ell((200, 200, 220), 500, 440, 700, 90); p.rect((255, 165, 200), 270, 290, 460, 140, 28)
    p.rect((255, 230, 120), 340, 190, 320, 110, 24)
    for i in range(7): p.circ(WHITE, 292 + i * 69, 292, 36, wd=4)
    for i in range(5): p.circ(WHITE, 360 + i * 70, 194, 32, wd=4)
    for x, c in ((420, RED), (500, CYAN), (580, VIOLET)):
        p.rect(c, x - 12, 100, 24, 80, 4, wd=4); p.ell(YELLOW, x, 80, 28, 44, wd=4)
    for x in (320, 410, 500, 590, 680): p.circ(RED, x, 360, 16, wd=3)
    return p.out()


def art_panda():
    p = Pen((175, 232, 175), (100, 190, 120))
    for x in (90, 880):
        p.rect((90, 190, 90), x, -10, 36, 520)
        for y in (80, 220, 360): p.rect((60, 150, 70), x - 6, y, 48, 14, 6, wd=3)
    for x in (340, 660): p.circ((30, 30, 40), x, 105, 70)
    p.ell(WHITE, 500, 270, 420, 360)
    for x, a in ((405, 1), (595, -1)): p.ell((30, 30, 40), x, 255, 110, 140, wd=3)
    for x in (410, 590): p.circ(WHITE, x, 245, 24, ol=False); p.circ((30, 30, 60), x + 2, 247, 12, ol=False)
    p.ell((30, 30, 40), 500, 330, 80, 52, wd=3); p.line(p.OL, (500, 355), (500, 385), 6); p.smile(500, 385, 36, 24)
    p.circ((255, 170, 180), 340, 345, 24, ol=False); p.circ((255, 170, 180), 660, 345, 24, ol=False)
    return p.out()


def art_turtle():
    p = Pen((70, 205, 235), (20, 120, 190))
    p.ell((240, 210, 140), 500, 530, 1200, 200)
    p.ell((130, 210, 80), 690, 345, 170, 70); p.ell((130, 210, 80), 310, 345, 170, 70); p.ell((130, 210, 80), 230, 255, 120, 60)
    p.circ((150, 215, 90), 770, 235, 78); p.eye(795, 215, 18); p.smile(785, 250, 34, 22)
    p.ell((80, 170, 70), 500, 250, 420, 300); p.circ((50, 130, 60), 500, 250, 70)
    for x, y in ((420, 195), (580, 195), (420, 305), (580, 305)): p.circ((50, 130, 60), x, y, 44)
    for x, y, r in ((130, 100, 20), (170, 160, 12), (860, 90, 16), (900, 150, 10)): p.circ((200, 240, 255), x, y, r, wd=3)
    return p.out()


ART = {"Happy Lion": ("Animals", art_lion), "Smiling Sun": ("Nature", art_sun), "Rainbow Landscape": ("Nature", art_rainbow),
       "Happy Fish": ("Underwater", art_fish), "Space Rocket": ("Space", art_rocket), "My Little House": ("Everyday", art_house),
       "Colourful Balloons": ("Everyday", art_balloons), "Toy Train": ("Vehicles", art_train), "Colourful Ice Cream": ("Food", art_icecream),
       "Birthday Cake": ("Everyday", art_cake), "Friendly Panda": ("Animals", art_panda), "Sea Turtle": ("Underwater", art_turtle)}


def cover(img, w, h):
    iw, ih = img.get_size(); s = max(w / iw, h / ih)
    sc = pygame.transform.smoothscale(img, (max(w, int(iw * s + .5)), max(h, int(ih * s + .5))))
    out = Surface((w, h)); out.blit(sc, ((w - sc.get_width()) // 2, (h - sc.get_height()) // 2)); return out


class Library:
    def __init__(self):
        lib = load_json(LIBRARY_PATH, None)
        if not isinstance(lib, list) or not lib:
            lib = [{"name": n, "theme": t, "builtin": n} for n, (t, _) in ART.items()]
            lib.append({"name": "EXAMPLE (add your own: file in assets/puzzle_images)", "theme": "Custom", "file": "example.png", "enabled": False})
            save_json(LIBRARY_PATH, lib)
        self.entries = [e for e in lib if isinstance(e, dict) and e.get("enabled", True)]
        self.cache = {}; self.last = None

    def image(self, e):
        n = e.get("name")
        if n in self.cache: return self.cache[n]
        img = None
        try:
            if e.get("file"):
                p = os.path.join(ASSETS, "puzzle_images", e["file"])
                if os.path.exists(p): img = cover(pygame.image.load(p).convert(), IMG_W, IMG_H)
            if img is None and e.get("builtin") in ART: img = ART[e["builtin"]][1]().convert()
        except Exception as ex:
            print("[library] failed", n, ex)
        self.cache[n] = img; return img

    def choose(self, k):
        valid = [e for e in self.entries if self.image(e) is not None]
        if not valid:                      # never crash: guaranteed builtin fallback
            valid = [{"name": "Happy Lion", "builtin": "Happy Lion"}]
        pool = [e for e in valid if e["name"] != self.last] or valid
        random.shuffle(pool); pick = pool[:k]
        while len(pick) < k: pick.append(random.choice(valid))
        if k == 2 and pick[0]["name"] == pick[1]["name"] and len(valid) > 1:
            pick[1] = random.choice([e for e in valid if e["name"] != pick[0]["name"]])
        self.last = pick[0]["name"]
        return [(e["name"], self.image(e) or ART["Happy Lion"][1]().convert()) for e in pick]


LIB = None


# ============================================================ JIGSAW GENERATION
def chaikin(pts, it=2):
    for _ in range(it):
        out = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            out += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
        out.append(pts[-1]); pts = out
    return pts


TAB = chaikin([(0, 0), (.34, 0), (.37, .02), (.41, .06), (.405, .11), (.37, .16), (.385, .21), (.44, .245), (.5, .255),
               (.56, .245), (.615, .21), (.63, .16), (.595, .11), (.59, .06), (.63, .02), (.66, 0), (1, 0)], 2)


def edge_pts(p0, p1, sign, vertical):
    L = abs(p1[1] - p0[1]) if vertical else abs(p1[0] - p0[0]); out = []
    for t, h in TAB:
        if vertical: out.append((p0[0] + h * L * sign, p0[1] + t * (p1[1] - p0[1])))
        else: out.append((p0[0] + t * (p1[0] - p0[0]), p0[1] + h * L * sign))
    return out


def piece_outline(x0, y0, cw, ch, top, right, bottom, left):
    """Closed jigsaw outline. Each side: None (flat) or +/-1 (shared-edge sign)."""
    x1, y1 = x0 + cw, y0 + ch
    t = [(x0, y0), (x1, y0)] if top is None else edge_pts((x0, y0), (x1, y0), top, False)
    r = [(x1, y0), (x1, y1)] if right is None else edge_pts((x1, y0), (x1, y1), right, True)
    b = [(x1, y1), (x0, y1)] if bottom is None else edge_pts((x0, y1), (x1, y1), bottom, False)[::-1]
    l = [(x0, y1), (x0, y0)] if left is None else edge_pts((x0, y0), (x0, y1), left, True)[::-1]
    return t + r[1:] + b[1:] + l[1:-1]


def grid_for(n, aspect=IMG_ASPECT):
    best = None
    for rows in range(1, n + 1):
        if n % rows: continue
        cols = n // rows; sc = abs(math.log(aspect * rows / cols))
        if best is None or sc <= best[0] + 1e-9: best = (sc, cols, rows)
    return best[1], best[2]


class Piece:
    def __init__(self, idx, r, c, surf, outline_pts, cw, ch, padx, pady):
        self.id = idx; self.r = r; self.c = c; self.surf = surf; self.cw = cw; self.ch = ch
        self.padx = padx; self.pady = pady; self.W, self.H = surf.get_size()
        self.outline = outline_pts; self.placed = False; self.carried = False
        self.pos = Vector2(); self.dest = Vector2(); self.home = Vector2(); self.target = Vector2()
        self.t_green = 0.0; self.t_red = 0.0; self._big = None; self._bigo = None; self._sil = {}

    def topleft(self, p=None):
        p = self.pos if p is None else p
        return (int(round(p.x - self.cw / 2 - self.padx)), int(round(p.y - self.ch / 2 - self.pady)))

    def big(self, k=1.12):
        if self._big is None:
            self._big = pygame.transform.smoothscale(self.surf, (int(self.W * k), int(self.H * k)))
            self._bigo = [((x - self.W / 2) * k, (y - self.H / 2) * k) for x, y in self.outline[::3]]
        return self._big

    def silhouette(self, color):
        s = self._sil.get(color)
        if s is None:
            s = pygame.mask.from_surface(self.surf, 10).to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0)); self._sil[color] = s
        return s


class Puzzle:
    pass


def generate_puzzle(img, cols, rows, cw, ch, outline=True):
    BW, BH = cols * cw, rows * ch
    padx = math.ceil(0.27 * ch) + 2; pady = math.ceil(0.27 * cw) + 2
    scaled = pygame.transform.smoothscale(img, (BW, BH))
    padded = Surface((BW + 2 * padx, BH + 2 * pady), pygame.SRCALPHA); padded.blit(scaled, (padx, pady))
    hs = [[random.choice((-1, 1)) for _ in range(cols)] for _ in range(rows - 1)]
    vs = [[random.choice((-1, 1)) for _ in range(cols - 1)] for _ in range(rows)]
    pz = Puzzle(); pz.cols, pz.rows, pz.cw, pz.ch, pz.padx, pz.pady, pz.BW, pz.BH = cols, rows, cw, ch, padx, pady, BW, BH
    pz.image = scaled; pz.pieces = []; pz.polys = []
    W, H = cw + 2 * padx, ch + 2 * pady
    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cw, r * ch
            pts = piece_outline(x0, y0, cw, ch, hs[r - 1][c] if r > 0 else None, vs[r][c] if c < cols - 1 else None,
                                hs[r][c] if r < rows - 1 else None, vs[r][c - 1] if c > 0 else None)
            pz.polys.append(pts)
            loc = [(int(round(x - x0 + padx)), int(round(y - y0 + pady))) for x, y in pts]
            surf = padded.subsurface(Rect(x0, y0, W, H)).copy()
            m = Surface((W, H), pygame.SRCALPHA)
            pygame.draw.polygon(m, (255, 255, 255, 255), loc); pygame.draw.lines(m, (255, 255, 255, 255), True, loc, 2)
            surf.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            if outline: pygame.draw.lines(surf, (34, 30, 80), True, loc, 2)
            op = pygame.mask.from_surface(surf, 10).outline()
            pz.pieces.append(Piece(len(pz.pieces), r, c, surf, op, cw, ch, padx, pady))
    g = Surface((BW, BH), pygame.SRCALPHA)
    for pts in pz.polys:
        pygame.draw.lines(g, (255, 255, 255, 85), True, [(int(x), int(y)) for x, y in pts], 2)
    pz.guides = g
    return pz


class Layout:
    pass


def compute_layout(area, n):
    cols, rows = grid_for(n); LABEL, GAP, SG = 26, 10, 8
    bw = min(area.w - 20, 720)
    while bw >= 160:
        cw = int(bw // cols); bh0 = int(bw / IMG_ASPECT); ch = int(bh0 // rows); BW, BH = cw * cols, ch * rows
        padx = math.ceil(0.27 * ch) + 2; pady = math.ceil(0.27 * cw) + 2
        sw, sh = cw + 2 * padx + SG, ch + 2 * pady + SG
        pzh = area.h - 2 * (BH + LABEL) - 2 * GAP
        cf, rf = int(area.w // sw), int(pzh // sh)
        if cf > 0 and rf > 0 and cf * rf >= n: break
        bw -= 4
    L = Layout(); L.cols, L.rows, L.cw, L.ch, L.padx, L.pady, L.BW, L.BH, L.n = cols, rows, cw, ch, padx, pady, BW, BH, n
    L.area = Rect(area); L.label = LABEL
    L.ref_rect = Rect(area.centerx - BW // 2, area.y + LABEL, BW, BH)
    L.ref_label_y = area.y + LABEL // 2 - 4
    L.board_label_y = L.ref_rect.bottom + GAP + LABEL // 2 - 4
    L.board_rect = Rect(L.ref_rect.x, L.ref_rect.bottom + GAP + LABEL, BW, BH)
    py = L.board_rect.bottom + GAP
    L.pieces_rect = Rect(area.x, py, area.w, area.bottom - py)
    L.pieces_label_y = py - 2
    rows_used = math.ceil(n / cf); per = math.ceil(n / rows_used); L.slots = []
    sy = L.pieces_rect.h / rows_used; left = n
    for rr in range(rows_used):
        cnt = min(per, left); left -= cnt; sx = L.pieces_rect.w / per
        x0 = L.pieces_rect.x + (L.pieces_rect.w - cnt * sx) / 2
        for k in range(cnt): L.slots.append(Vector2(x0 + (k + .5) * sx, L.pieces_rect.y + (rr + .5) * sy))
    L.grid = []
    stx, sty = max(sw // 2, 20), max(sh // 2, 20)
    y = L.pieces_rect.y + sh / 2
    while y <= L.pieces_rect.bottom - sh / 2 + 1:
        x = L.pieces_rect.x + sw / 2
        while x <= L.pieces_rect.right - sw / 2 + 1: L.grid.append(Vector2(x, y)); x += stx
        y += sty
    L.sw, L.sh = sw, sh
    return L


# ============================================================ LIDAR INPUT
@dataclass
class Detection:                        # raw adapter output (normalised 0..1)
    tid: int
    x: float
    y: float
    conf: float
    t: float
    tap: bool = False                   # True for one poll when the foot touches down (tap)


@dataclass
class InputFrame:                       # normalised per-player input structure
    player: int = 0
    tracking_id: int = -1
    x: float = 0.5
    y: float = 0.5
    confidence: float = 0.0
    detected: bool = False
    timestamp: float = 0.0
    calibrated: bool = False
    lost: bool = False
    tap: bool = False                   # foot touched down this frame (TAP) at (tx, ty)
    tx: float = 0.5
    ty: float = 0.5


class LidarAdapter:
    """Base class. Implement poll() to return a list of Detection (0..1 coords)."""
    name = "BASE"; simulated = False
    def poll(self, dt): return []
    def handle_event(self, e): pass
    def set_mode(self, duo): pass


class HardwareLidarAdapter(LidarAdapter):
    """PLACEHOLDER: connect the manufacturer's SDK / network stream / serial port here.
    Real hardware is NOT supported until the device protocol is integrated and tested."""
    name = "HARDWARE (not integrated)"
    def poll(self, dt):
        return []


class SimulatedLidar(LidarAdapter):
    """Keyboard + mouse simulator producing the same Detection structure as real hardware.
    Mouse: the cursor IS the foot (hover = move). LEFT click = TAP (select). RIGHT button held = decoy 'other foot' (id 99).
           In Duo the half of the screen the cursor is in decides which foot it drives.
    Keys:  WASD move foot A (arrows too in Single), arrows move foot B (Duo). SPACE puts foot A down/up (down = tap),
           ENTER the same for foot B. F1/F2 tracking loss A/B, F6/F7 swap tracking-id A/B, F8/F9 cycle confidence A/B."""
    name = "SIMULATOR"; simulated = True

    def __init__(self):
        self.feet = {0: dict(x=.5, y=.5, on=False, mouse=False, tid=101, lost=False, conf=.95, tap=False),
                     1: dict(x=.75, y=.5, on=False, mouse=False, tid=202, lost=False, conf=.95, tap=False)}
        self.duo = False; self.mouse_on = False; self.last_mouse = None

    def set_mode(self, duo):
        self.duo = duo; self.feet[0].update(x=.25 if duo else .5, on=False, lost=False)
        self.feet[1].update(x=.75, on=False, lost=False)

    def handle_event(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            mx, my = mpos(e.pos)
            if 0 <= mx < LW and 0 <= my < LH:
                ft = self.feet[1 if (self.duo and mx >= LW / 2) else 0]
                ft["tap"] = True; ft["x"], ft["y"] = mx / LW, my / LH; self.mouse_on = True
            return
        if e.type != pygame.KEYDOWN: return
        k = e.key; f = self.feet
        if k == pygame.K_SPACE: f[0]["on"] = not f[0]["on"]; f[0]["tap"] = f[0]["on"]
        elif k == pygame.K_RETURN:
            ft = f[1] if self.duo else f[0]; ft["on"] = not ft["on"]; ft["tap"] = ft["on"]
        elif k == pygame.K_F1: f[0]["lost"] = not f[0]["lost"]
        elif k == pygame.K_F2: f[1]["lost"] = not f[1]["lost"]
        elif k == pygame.K_F6: f[0]["tid"] += 1
        elif k == pygame.K_F7: f[1]["tid"] += 1
        elif k == pygame.K_F8: f[0]["conf"] = {.95: .5, .5: .2}.get(f[0]["conf"], .95)
        elif k == pygame.K_F9: f[1]["conf"] = {.95: .5, .5: .2}.get(f[1]["conf"], .95)

    def poll(self, dt):
        keys = pygame.key.get_pressed(); sp = 0.55 * dt; f = self.feet; kmoved = [False]
        def mv(foot, l, r, u, d):
            dx = keys[r] - keys[l]; dy = keys[d] - keys[u]
            if dx or dy: kmoved[0] = True
            foot["x"] = clamp(foot["x"] + dx * sp, 0, 1); foot["y"] = clamp(foot["y"] + dy * sp, 0, 1)
        mv(f[0], pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)
        mv(f[1] if self.duo else f[0], pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN)
        mx, my = mpos()
        if self.last_mouse is not None and (mx, my) != self.last_mouse: self.mouse_on = True   # moving the mouse = hovering
        self.last_mouse = (mx, my)
        if kmoved[0]: self.mouse_on = False                                                      # keyboard takes over
        inside = 0 <= mx < LW and 0 <= my < LH
        for ft in f.values(): ft["mouse"] = False
        if self.mouse_on and inside:
            ft = f[1 if (self.duo and mx >= LW / 2) else 0]; ft["mouse"] = True
            ft["x"], ft["y"] = mx / LW, my / LH
        out = []; now = time.perf_counter()
        for pid, ft in f.items():
            tap = ft["tap"]; ft["tap"] = False
            if (ft["on"] or ft["mouse"]) and not ft["lost"]:
                out.append(Detection(ft["tid"], ft["x"], ft["y"], ft["conf"], now, tap))
        if pygame.mouse.get_pressed()[2] and inside: out.append(Detection(99, mx / LW, my / LH, .9, now))
        return out


TAP_GAP = 0.3                           # foot off the floor for longer than this, then back down = a new tap


class FootTracker:
    """Tracks ONE calibrated foot (by tracking id) for one player. Never silently switches feet."""
    def __init__(self, pid, zone): self.pid = pid; self.zone = zone; self.reset()

    def reset(self):
        self.tid = None; self.calibrated = False; self.lost = False; self.last_seen = 0.0
        self.pos = (.5, .5); self.conf = 0.0; self.recal = False; self.cand = None; self.cand_t = 0.0
        self.cand_pos = (0, 0); self.detected = False; self.recal_done = False
        self.absent_t = 0.0; self.tap = False; self.tap_pos = (.5, .5)

    def calibrate(self, tid, now):
        self.tid = tid; self.calibrated = True; self.lost = False; self.last_seen = now; self.recal = False

    def request_recal(self): self.recal = True; self.cand = None; self.cand_t = 0.0

    def in_zone(self, d): return self.zone[0] <= d.x < self.zone[1]

    def update(self, dets, now, dt):
        minc = lerp(.65, .15, sens()); grace = lerp(.12, .9, stab()); det = None; self.tap = False
        if self.calibrated:
            for d in dets:
                if d.tid == self.tid and d.conf >= minc: det = d
            if det:
                self.last_seen = now; self.lost = False
                self.pos = (clamp(det.x, self.zone[0] + .004, min(self.zone[1], 1.0) - .004), clamp(det.y, 0, 1)); self.conf = det.conf
                if det.tap or self.absent_t > TAP_GAP: self.tap = True; self.tap_pos = self.pos     # foot touched down = TAP
                self.absent_t = 0.0
            else:
                self.absent_t += dt
                if now - self.last_seen > grace: self.lost = True
        self.detected = det is not None and not self.recal
        if self.recal:                      # explicit recalibration: any foot, stable for CALIB_HOLD
            c = [d for d in dets if self.in_zone(d) and d.conf >= minc]
            cur = next((d for d in c if d.tid == self.cand), None)
            if cur is None or math.hypot(cur.x - self.cand_pos[0], cur.y - self.cand_pos[1]) > .05: self.cand = None
            if self.cand is None and c: self.cand = c[0].tid; self.cand_pos = (c[0].x, c[0].y); self.cand_t = 0.0
            elif self.cand is not None:
                self.cand_t += dt
                if self.cand_t >= CALIB_HOLD: self.calibrate(self.cand, now); self.recal_done = True
        return InputFrame(self.pid, self.tid if self.tid is not None else -1, self.pos[0], self.pos[1], self.conf,
                          self.detected, now, self.calibrated, self.lost or self.recal, self.tap, self.tap_pos[0], self.tap_pos[1])


class InputManager:
    def __init__(self, adapter):
        self.adapter = adapter; self.duo = None; self.trackers = {}; self.frames = {}; self.raw = []
        self.set_mode(False)

    def set_mode(self, duo):
        if duo == self.duo: return
        self.duo = duo; self.adapter.set_mode(duo)
        self.trackers = {0: FootTracker(0, (0.0, 0.5 if duo else 1.0001))}
        if duo: self.trackers[1] = FootTracker(1, (0.5, 1.0001))
        self.frames = {}

    def reset_calibration(self):
        for t in self.trackers.values(): t.reset()

    def update(self, dt):
        now = time.perf_counter(); self.raw = self.adapter.poll(dt)
        for pid, tr in self.trackers.items(): self.frames[pid] = tr.update(self.raw, now, dt)

    def ready(self): return all(t.calibrated and not t.lost and t.detected for t in self.trackers.values())


# ============================================================ EFFECTS / BACKGROUND
class Particles:
    def __init__(self): self.p = []
    def burst(self, x, y, col, n=18, speed=260, life=.8, size=6, grav=320):
        for _ in range(n):
            a = random.uniform(0, math.tau); v = random.uniform(.3, 1) * speed
            if len(self.p) < 500: self.p.append([x, y, math.cos(a) * v, math.sin(a) * v - 60, life * random.uniform(.6, 1), life, size * random.uniform(.6, 1.2), col, grav])
    def confetti(self, n=3):
        for _ in range(n):
            if len(self.p) < 500: self.p.append([random.uniform(0, LW), -10, random.uniform(-60, 60), random.uniform(120, 260), 4, 4, random.uniform(6, 11), random.choice(RAINBOW), 40])
    def update(self, dt):
        for q in self.p:
            q[0] += q[2] * dt; q[1] += q[3] * dt; q[3] += q[8] * dt; q[4] -= dt
        self.p = [q for q in self.p if q[4] > 0]
    def draw(self, surf):
        for q in self.p:
            r = max(1, int(q[6] * min(1, q[4] / q[5] * 1.6)))
            pygame.draw.circle(surf, q[7], (int(q[0]), int(q[1])), r)


def make_deco_piece(size, color, rng):
    cw, ch = size, int(size * .8); pad = int(.3 * size)
    pts = piece_outline(pad, pad, cw, ch, rng.choice((-1, 1)), rng.choice((-1, 1)), rng.choice((-1, 1)), rng.choice((-1, 1)))
    pts = [(int(x), int(y)) for x, y in pts]
    s = Surface((cw + 2 * pad, ch + 2 * pad), pygame.SRCALPHA)
    pygame.draw.polygon(s, (*color, 255), pts)
    pygame.draw.polygon(s, tuple(min(255, c + 70) for c in color), pts, 4)
    return s


class Background:
    def __init__(self):
        self.base = vgrad(LW, LH, (12, 14, 46), (56, 28, 112)); self.t = 0; self.deco = []; rng = random.Random(3)
        for i in range(14):
            self.deco.append(dict(s=make_deco_piece(rng.randint(60, 110), RAINBOW[i % 6], rng), x=rng.uniform(0, LW), y=rng.uniform(0, LH),
                                  vx=rng.uniform(-25, 25), vy=rng.uniform(-25, 25), r=rng.uniform(0, 360), vr=rng.uniform(-25, 25)))
    def update(self, dt):
        self.t += dt
        for d in self.deco:
            d["x"] = (d["x"] + d["vx"] * dt) % LW; d["y"] = (d["y"] + d["vy"] * dt) % LH; d["r"] += d["vr"] * dt
    def draw(self, surf, deco=14):
        surf.blit(self.base, (0, 0))
        for i, c in enumerate((VIOLET, CYAN, PINK)):
            glow(surf, (LW * (.2 + .3 * i) + math.sin(self.t * .3 + i) * 120, LH * (.3 + .2 * i) + math.cos(self.t * .25 + i) * 80), 420, c, 70)
        for d in self.deco[:deco]:
            im = pygame.transform.rotate(d["s"], d["r"]); im.set_alpha(80)
            surf.blit(im, im.get_rect(center=(d["x"], d["y"])))


# ============================================================ UI COMPONENTS
class Button:
    def __init__(self, rect, label, cb, color=CYAN, role="btn", size=48, dwell=None, enabled=True, icon=None, tcolor=NAVY):
        self.rect = Rect(rect); self.label = label; self.cb = cb; self.color = color; self.role = role; self.size = size
        self.dwell = dwell or MENU_DWELL; self.enabled = enabled; self.icon = icon; self.prog = 0.0; self.hot = False
        self.selected = False; self.tcolor = tcolor; self.ldx = 0

    def update(self, dt, pointers, clicks):
        self.hot = self.enabled and any(self.rect.collidepoint(p) for p in pointers); fire = False
        if self.enabled and any(self.rect.collidepoint(c) for c in clicks): fire = True
        if self.hot:
            self.prog += dt / self.dwell
            if self.prog >= 1: fire = True
        else: self.prog = max(0, self.prog - dt * 2.5)
        if fire:
            self.prog = 0; AUDIO.play("select"); self.cb()

    def draw(self, surf, t=0):
        r = self.rect; col = self.color if self.enabled else (70, 74, 110)
        lite = tuple(min(255, c + 60) for c in col)
        grow = 1.03 if self.hot else 1.0
        rr = r.inflate(int(r.w * (grow - 1)), int(r.h * (grow - 1)))
        rrect(surf, rr.move(0, 8), (0, 0, 0), 26, alpha=90)
        surf.blit(panel(rr.w, rr.h, lite, col, min(26, rr.h // 2), WHITE if (self.hot or self.selected) else None, 5), rr.topleft)
        if self.prog > 0:
            clip = surf.get_clip(); surf.set_clip(Rect(rr.x + 6, rr.y + 6, int((rr.w - 12) * self.prog), rr.h - 12))
            rrect(surf, rr.inflate(-12, -12), WHITE, min(22, rr.h // 2), alpha=90); surf.set_clip(clip)
        tc = self.tcolor if self.enabled else (150, 155, 190)
        if self.icon: self.icon(surf, rr, tc)
        if self.label:
            text(surf, self.label, self.role, self.size, tc, (rr.centerx + self.ldx, rr.centery), maxw=rr.w - 30 - 2 * abs(self.ldx), shadow=False)


def icon_gear(surf, rr, col):
    c = rr.center; R = rr.w * .3
    for i in range(8):
        a = i * math.tau / 8; pygame.draw.circle(surf, col, (c[0] + math.cos(a) * R, c[1] + math.sin(a) * R), int(R * .28))
    pygame.draw.circle(surf, col, c, int(R)); pygame.draw.circle(surf, (40, 200, 240), c, int(R * .45))


def icon_pause(surf, rr, col):
    for dx in (-8, 8): pygame.draw.rect(surf, col, (rr.centerx + dx - 5, rr.centery - 14, 10, 28), border_radius=3)


def icon_lock(surf, rr, col):
    c = rr.center; pygame.draw.rect(surf, col, (c[0] - 16, c[1] - 4, 32, 26), border_radius=5)
    pygame.draw.arc(surf, col, (c[0] - 11, c[1] - 24, 22, 28), 0, math.pi, 5)


# ============================================================ PLAYER SESSION (gameplay + interaction state machine)
STILL_R = 38; COOL_DIST = 80


class PlayerSession:
    def __init__(self, pid, name, color, layout, image_name, image, particles, guides=True, snap=1.0):
        self.pid, self.name, self.color, self.L, self.image_name, self.fx = pid, name, color, layout, image_name, particles
        self.guides = guides
        self.pz = generate_puzzle(image, layout.cols, layout.rows, layout.cw, layout.ch)
        self.pieces = self.pz.pieces; self.n = len(self.pieces); order = list(range(self.n)); random.shuffle(order)
        for p in self.pieces:
            p.target = Vector2(layout.board_rect.x + p.c * layout.cw + layout.cw / 2, layout.board_rect.y + p.r * layout.ch + layout.ch / 2)
            p.home = Vector2(layout.slots[order[p.id]]); p.pos = Vector2(p.home); p.dest = Vector2(p.home)
        self.state = "IDLE"; self.hover = None; self.carried = None; self.hold_t = self.target_t = self.still_t = self.cool_t = self.lost_t = 0.0
        self.foot = Vector2(LW / 2, LH / 2); self.foot_init = False; self.anchor = Vector2(); self.cool_origin = Vector2()
        self.placed_count = 0; self.done = False; self.complete_time = None; self.frozen = False; self.active = False
        self.status = "WAITING"; self.rings = []; self.done_fx = 0.0; self.snap_r = max(.55 * min(layout.cw, layout.ch) * snap, 30 if snap >= 1 else 24)
        self.lost = False
        self.block = None; self.origin_armed = False

    # -------- helpers
    def rect_of(self, p, c): return Rect(int(c.x - p.W / 2), int(c.y - p.H / 2), p.W, p.H)

    def spot_free(self, p, c):
        r = self.rect_of(p, c)
        if not self.L.pieces_rect.contains(r): return False
        for o in self.pieces:
            if o is p or o.placed: continue
            if r.colliderect(self.rect_of(o, o.dest)): return False
        return True

    def find_spot(self, p, prefer):
        z = self.L.pieces_rect
        pr = Vector2(clamp(prefer.x, z.x + p.W / 2, z.right - p.W / 2), clamp(prefer.y, z.y + p.H / 2, z.bottom - p.H / 2))
        if self.spot_free(p, pr): return pr
        if self.spot_free(p, p.home) and prefer is p.home: return Vector2(p.home)
        for g in sorted(self.L.grid, key=lambda g: g.distance_squared_to(pr)):
            if self.spot_free(p, g): return Vector2(g)
        return Vector2(p.home)

    def piece_at(self, f, tol):
        best = None; bd = 1e9
        for p in self.pieces:
            if p.placed or p.carried or p.pos.distance_squared_to(p.dest) > 64: continue
            r = Rect(p.pos.x - p.cw / 2 - tol, p.pos.y - p.ch / 2 - tol, p.cw + 2 * tol, p.ch + 2 * tol)
            if r.collidepoint(f.x, f.y):
                d = p.pos.distance_squared_to(f)
                if d < bd: best, bd = p, d
        return best

    # -------- update
    def update(self, dt, fr, now):
        for p in self.pieces:
            if not p.carried:
                d = p.dest - p.pos
                if d.length_squared() > .25: p.pos += d * min(1, dt * (14 if p.placed else 11))
                else: p.pos.update(p.dest)
            p.t_green = max(0, p.t_green - dt); p.t_red = max(0, p.t_red - dt)
        self.rings = [[x, y, t + dt, c] for x, y, t, c in self.rings if t + dt < .7]
        if self.done: self.done_fx += dt
        if self.frozen: return
        L = self.L
        self.active = fr.detected and not fr.lost and fr.calibrated; self.lost = fr.calibrated and fr.lost or (not fr.calibrated)
        if fr.calibrated and (fr.detected or not fr.lost):
            tgt = Vector2(fr.x * LW, fr.y * LH)
            if not self.foot_init: self.foot.update(tgt); self.foot_init = True
            else: self.foot += (tgt - self.foot) * (1 - math.exp(-dt * lerp(30, 8, stab())))
        if not self.active:
            self.hold_t = self.target_t = self.still_t = 0
            if self.state in ("HOVERING", "PICKUP_HOLD", "COOLDOWN", "PLACED", "RETURNED"): self.state = "IDLE"; self.hover = None
            if self.state in ("TARGET_HOLD", "ORIGIN_HOLD"): self.state = "CARRYING"
            self.status = "TRACKING LOST!" if fr.calibrated else "NOT CALIBRATED"
            if self.carried:
                self.lost_t += dt
                if self.lost_t > 5: self.release(self.carried, self.find_spot(self.carried, self.carried.home))
            return
        self.lost_t = 0; f = self.foot; tol = 4 + 16 * sens()
        if self.state in ("PLACED", "RETURNED"):
            self.cool_t += dt; self.status = "GREAT!" if self.state == "PLACED" else "HOVER ON A PIECE TO PICK IT"
            if self.cool_t > .3: self.state = "IDLE"
        elif self.state in ("IDLE", "HOVERING"):                       # HOVER on a piece to select it
            k = self.block                                             # a released piece can be re-picked only after the foot leaves it
            if k is not None and not (abs(f.x - k.dest.x) <= k.cw / 2 + tol + 12 and abs(f.y - k.dest.y) <= k.ch / 2 + tol + 12): self.block = None
            p = self.piece_at(f, tol + (12 if self.hover else 0))
            if p is self.block: p = None
            if p is not self.hover: self.hold_t = 0
            self.hover = p; self.state = "HOVERING" if p else "IDLE"
            self.status = "HOLD TO PICK UP" if p else "HOVER ON A PIECE TO PICK IT"
            if p is not None:
                self.hold_t += dt
                if self.hold_t >= PICK_HOLD: self.pick(p)
        elif self.state in ("CARRYING", "TARGET_HOLD", "ORIGIN_HOLD"):                # HOVER to the matching spot to place it
            c = self.carried; c.pos += (f - c.pos) * (1 - math.exp(-dt * 18))
            if f.distance_to(c.target) < self.snap_r + 12 * sens():
                if self.state != "TARGET_HOLD": self.state = "TARGET_HOLD"; self.target_t = 0
                self.target_t += dt; self.still_t = 0; self.status = "HOVER HERE TO PLACE"
                if self.target_t >= PLACE_HOLD: self.place(c, now - (self.target_t - PLACE_HOLD))
                return
            on_origin = f.distance_to(c.dest) < self.snap_r + 12 * sens()
            if not on_origin: self.origin_armed = True                 # must leave the origin once before it can deselect
            if on_origin:
                self.target_t = self.target_t if self.state == "ORIGIN_HOLD" else 0
                self.still_t = 0; self.anchor.update(f)
                if self.origin_armed:
                    self.state = "ORIGIN_HOLD"; self.target_t += dt; self.status = "HOLD TO DESELECT"
                    if self.target_t >= PICK_HOLD: self.release(c, Vector2(c.dest))
                else: self.state = "CARRYING"; self.status = "HOVER TO THE MATCHING SPOT"
            else:
                self.state = "CARRYING"; self.target_t = 0; self.status = "HOVER TO THE MATCHING SPOT"
                if f.distance_to(self.anchor) > STILL_R: self.anchor.update(f); self.still_t = 0
                else:
                    self.still_t += dt
                    if self.still_t > .5: self.status = "HOLD STILL TO DROP"
                    if self.still_t >= DROP_HOLD: self.drop()

    def pick(self, p):
        p.carried = True; self.carried = p; self.state = "CARRYING"; self.hover = None; self.hold_t = 0
        self.anchor.update(self.foot); self.still_t = self.target_t = 0
        self.origin_armed = False
        AUDIO.play("pickup"); self.fx.burst(p.pos.x, p.pos.y, self.color, 14, 200, .5, 5, 100); self.rings.append([p.pos.x, p.pos.y, 0, self.color])

    def place(self, c, ts):
        c.placed = True; c.carried = False; c.dest = Vector2(c.target); self.carried = None; c.t_green = 1.0
        self.placed_count += 1; self.state = "PLACED"; self.cool_t = 0; self.cool_origin = Vector2(self.foot)
        AUDIO.play("correct"); self.fx.burst(c.target.x, c.target.y, (120, 255, 160), 26, 280, .9, 6, 200)
        self.fx.burst(c.target.x, c.target.y, YELLOW, 10, 200, .7, 5, 100); self.rings.append([c.target.x, c.target.y, 0, GREEN])
        if self.placed_count == self.n: self.done = True; self.complete_time = ts; AUDIO.play("complete")

    def drop(self):
        c = self.carried; f = self.foot
        if self.L.board_rect.inflate(24, 24).collidepoint(f.x, f.y):
            c.t_red = .9; AUDIO.play("wrong"); spot = self.find_spot(c, c.home)
        elif self.L.pieces_rect.collidepoint(f.x, f.y): spot = self.find_spot(c, Vector2(f))
        else: spot = self.find_spot(c, c.home)
        self.release(c, spot)

    def release(self, c, spot):
        c.dest = spot; c.carried = False; self.carried = None; self.block = c; self.state = "RETURNED"; self.cool_t = 0
        self.cool_origin = Vector2(self.foot); self.still_t = 0; AUDIO.play("move")

    # -------- drawing
    def snapshot(self):
        s = Surface((self.L.BW, self.L.BH)); s.fill((22, 26, 70))
        if self.guides: s.blit(self.pz.guides, (0, 0))
        br = self.L.board_rect
        for p in self.pieces:
            if p.placed: tl = p.topleft(p.target); s.blit(p.surf, (tl[0] - br.x, tl[1] - br.y))
        if self.done: s.blit(self.pz.image, (0, 0))
        return s

    def draw_outline(self, surf, p, col, w=4):
        tl = p.topleft(); pts = [(tl[0] + x, tl[1] + y) for x, y in p.outline[::2]]
        if len(pts) > 2: pygame.draw.lines(surf, col, True, pts, w)

    def draw(self, surf, t, labels=True):
        L = self.L
        if labels:
            for s, y in (("REFERENCE", L.ref_label_y), ("YOUR PUZZLE", L.board_label_y)):
                text(surf, s, "info", 18, (190, 200, 255), (L.area.centerx, y), shadow=False, maxw=L.area.w)
        # reference
        rr = L.ref_rect.inflate(16, 16); rrect(surf, rr, (255, 255, 255), 14, alpha=40); surf.blit(self.pz.image, L.ref_rect)
        pygame.draw.rect(surf, self.color, rr, 4, border_radius=14)
        # board
        br = L.board_rect; fr = br.inflate(16, 16); rrect(surf, fr, (16, 18, 54), 14, alpha=230)
        if self.guides: surf.blit(self.pz.guides, br)
        carried = self.carried
        if carried is not None and self.state == "TARGET_HOLD":
            tl = carried.topleft(carried.target); surf.blit(carried.silhouette((80, 255, 140, 120)), tl)
            surf.blit(carried.silhouette((255, 255, 255, 60)), tl)
        for p in self.pieces:
            if p.placed:
                surf.blit(p.surf, p.topleft())
                if p.t_green > 0:
                    sil = p.silhouette((90, 255, 150, 255)).copy(); sil.set_alpha(int(150 * p.t_green)); surf.blit(sil, p.topleft())
                    self.draw_outline(surf, p, (120, 255, 170), 4)
        if self.done:
            im = self.pz.image.copy(); im.set_alpha(int(255 * clamp(self.done_fx * 1.5, 0, 1))); surf.blit(im, br)
            pygame.draw.rect(surf, (120, 255, 170), fr, 5, border_radius=14)
        else: pygame.draw.rect(surf, (90, 100, 190), fr, 3, border_radius=14)
        # pieces zone
        z = L.pieces_rect; rrect(surf, z, (255, 255, 255), 18, alpha=18)
        for p in self.pieces:
            if p.placed or p is carried: continue
            surf.blit(p.surf, p.topleft())
            if p.t_red > 0:
                self.draw_outline(surf, p, (255, 70, 80), 5)
            if p is self.hover and not self.frozen:
                self.draw_outline(surf, p, CYAN, 5)
                pygame.draw.circle(surf, (255, 230, 90), p.pos, int(max(p.cw, p.ch) * .5 + 14 + 4 * math.sin(t * 8)), 3)
                draw_ring(surf, p.pos, max(p.cw, p.ch) * .5 + 18, 8, self.hold_t / PICK_HOLD, CYAN)
        if carried is not None:
            b = carried.big(); glow(surf, carried.pos, int(max(carried.W, carried.H) * .8), self.color, 120)
            surf.blit(b, b.get_rect(center=(carried.pos.x, carried.pos.y)))
            pts = [(carried.pos.x + x, carried.pos.y + y) for x, y in carried._bigo]
            if len(pts) > 2: pygame.draw.lines(surf, (255, 255, 255), True, pts, 4)
            if self.state == "TARGET_HOLD":
                draw_ring(surf, carried.target, self.snap_r + 6, 9, self.target_t / PLACE_HOLD, GREEN)
                pygame.draw.circle(surf, GREEN, carried.target, int(self.snap_r + 6), 2)
            elif self.state == "ORIGIN_HOLD":
                draw_ring(surf, carried.dest, self.snap_r + 6, 9, self.target_t / PICK_HOLD, ORANGE)
            elif self.still_t > .5:
                draw_ring(surf, carried.pos, max(carried.cw, carried.ch) * .5 + 18, 8, self.still_t / DROP_HOLD, ORANGE)
        for x, y, tt, c in self.rings:
            pygame.draw.circle(surf, c, (int(x), int(y)), int(20 + 90 * ease_out(tt / .7)), 3)
        # foot cursor
        if self.foot_init and not self.frozen:
            fx, fy = int(self.foot.x), int(self.foot.y)
            if self.active:
                glow(surf, (fx, fy), 46, self.color, 150); pygame.draw.circle(surf, self.color, (fx, fy), 18, 4)
                pygame.draw.circle(surf, WHITE, (fx, fy), 6)
            else:
                pygame.draw.circle(surf, RED, (fx, fy), 20, 3)


# ============================================================ SCREENS
G = None; INPUT = None; BG = None


class UIValidator:
    """Checks that registered UI rects stay on screen (safe margin) and do not overlap."""
    @staticmethod
    def check(name, rects, margin=6):
        bounds = Rect(margin, margin, LW - 2 * margin, LH - 2 * margin); warns = []
        for i, r in enumerate(rects):
            if not bounds.contains(r): warns.append("%s: rect %d %s outside safe area" % (name, i, tuple(r)))
            for j in range(i + 1, len(rects)):
                if r.colliderect(rects[j]): warns.append("%s: rects %d and %d overlap" % (name, i, j))
        for w in warns: print("[UI]", w)
        return warns


class Screen:
    name = "screen"
    def __init__(self): self.buttons = []; self.t = 0.0
    def enter(self): UIValidator.check(self.name, [b.rect for b in self.buttons])
    def event(self, e): pass
    def update(self, dt):
        self.t += dt
        if self.t > .4:
            ptr = G.pointers()
            for b in list(self.buttons):
                b.update(dt, ptr, G.clicks)
    def draw_buttons(self, surf):
        for b in self.buttons: b.draw(surf, self.t)
    def draw(self, surf): pass


def wavy_title(surf, s, size, center, t):
    size = fit_size(s, "title", size, 1400); font = FONTS.get("title", size)
    widths = [font.size(ch)[0] for ch in s]; x = center[0] - sum(widths) / 2
    for i, ch in enumerate(s):
        if ch != " ":
            y = center[1] + math.sin(t * 2.5 + i * .5) * 10; col = RAINBOW[i % 6]
            surf.blit(render(ch, "title", size, (10, 10, 40)), render(ch, "title", size, col).get_rect(center=(x + widths[i] / 2 + 6, y + 8)))
            text(surf, ch, "title", size, col, (x + widths[i] / 2, y), shadow=False, outline=(20, 14, 60), ow=5)
        x += widths[i]


class MenuScreen(Screen):
    name = "menu"
    def __init__(self):
        super().__init__()
        def ic(n):
            def f(surf, rr, col):
                for k in range(n): draw_foot(surf, rr.x + 70 + k * 56, rr.centery, 1.0, col, left=(k % 2 == 0))
            return f
        b1 = Button(Rect(230, 520, 560, 190), "SINGLE PLAYER", lambda: G.pick_mode("single"), CYAN, size=54, icon=ic(1)); b1.ldx = 40
        b2 = Button(Rect(810, 520, 560, 190), "DUO PLAYER", lambda: G.pick_mode("duo"), ORANGE, size=54, icon=ic(2)); b2.ldx = 50
        self.buttons = [b1, b2, Button(Rect(1480, 30, 90, 90), "", G.to_settings, VIOLET, icon=icon_gear),
                        Button(Rect(40, 900, 200, 70), "EXIT", G.quit, (200, 80, 110), size=34)]
    def enter(self): AUDIO.play("menu"); super().enter()
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE: G.quit()
    def draw(self, surf):
        BG.draw(surf)
        wavy_title(surf, "PUZZLE MUZZLE", 190, (LW // 2, 270), self.t)
        text(surf, "THINK. MOVE. SOLVE.", "reward", 62, YELLOW, (LW // 2, 410), maxw=900, outline=(20, 14, 60), ow=3)
        self.draw_buttons(surf)
        text(surf, "MYRA ACADEMY  -  INTERACTIVE FLOOR", "info", 22, (170, 180, 240), (LW // 2, 940), shadow=False, maxw=900)


def level_label(mode, lv): L = lvls(mode)[lv - 1]; return "LEVEL %d  -  %d PIECES  -  %s  -  %d MIN" % (L[0], L[1], L[2].upper(), G.time_limit // 60)


class IntroScreen(Screen):
    name = "intro"
    def __init__(self, mode):
        super().__init__(); self.mode = mode; self.sel = min(G.level, unlocked(mode)); self.sel = max(1, self.sel)
        self.piece = make_deco_piece(70, ORANGE, random.Random(5)); self.rebuild()
    def rebuild(self):
        self.buttons = []
        for i, lv in enumerate(lvls(self.mode)):
            nl = len(lvls(self.mode))
            if nl <= 5: r = Rect(1200 - (nl * 112 - 12) // 2 + i * 112, 320, 100, 110)        # one tidy row
            else: r = Rect(940 + (i % 4) * 140, 290 + (i // 4) * 140, 120, 120)
            unl = lv[0] <= unlocked(self.mode)
            def ic(lv=lv, unlocked=unl):
                def f(surf, rr, col):
                    if not unlocked: icon_lock(surf, rr.move(0, -4), col)
                    text(surf, "%d pcs" % lv[1], "info", 20, col, (rr.centerx, rr.bottom - 16), shadow=False)
                return f
            b = Button(r, "" if not unl else str(lv[0]), (lambda n=lv[0]: self.choose(n)), CYAN if unl else GREY, size=54, enabled=unl, icon=ic(), dwell=1.2)
            b.selected = lv[0] == self.sel; b.ldx = 0; self.buttons.append(b)
        for i, secs in enumerate(TIME_CHOICES):
            b = Button(Rect(988 + i * 148, 470, 128, 80), "%d MIN" % (secs // 60), (lambda v=secs: self.choose_time(v)), CYAN, size=32, dwell=1.2)
            b.selected = secs == G.time_limit; self.buttons.append(b)
        self.buttons += [Button(Rect(540, 790, 520, 150), "START", self.go, GREEN, size=72), Button(Rect(40, 900, 200, 70), "BACK", G.to_menu, VIOLET, size=34)]
    def choose(self, n): self.sel = n; G.level = n; AUDIO.play("menu"); self.rebuild()
    def choose_time(self, secs): G.time_limit = secs; AUDIO.play("menu"); self.rebuild()
    def go(self): G.level = self.sel; G.start_round()
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE: G.to_menu()
    def draw(self, surf):
        BG.draw(surf, 8)
        text(surf, "READY TO SOLVE?", "reward", 110, WHITE, (LW // 2, 90), maxw=1300, outline=(20, 14, 60), ow=4)
        text(surf, "SINGLE PLAYER" if self.mode == "single" else "DUO PLAYER", "btn", 36, CYAN if self.mode == "single" else ORANGE, (LW // 2, 170), shadow=False)
        P = Rect(100, 210, 780, 500); rrect(surf, P, (10, 12, 40), 28, alpha=170); pygame.draw.rect(surf, VIOLET, P, 4, border_radius=28)
        T = self.t % 9.0; A = Vector2(260, 520); B = Vector2(680, 330); fr = Rect(0, 0, 210, 140); fr.center = (int(B.x), int(B.y))
        rrect(surf, fr, (255, 255, 255), 12, 3, alpha=110)
        ring = 0; pick = 0; carry = False; placed = T >= 7.0
        if T < 2.5:
            step = 0; fp = Vector2(160, 640).lerp(A, ease_out(T / 1.0)); pick = clamp((T - 1.0) / PICK_HOLD, 0, 1)
        elif T < 5.5: step = 1; fp = A.lerp(B, ease_out((T - 2.5) / 2.5)); carry = True
        else: step = 2; fp = Vector2(B); carry = T < 7.0; ring = clamp((T - 5.5) / PLACE_HOLD, 0, 1) if T < 7.0 else 0
        pp = fp if carry else (B if placed else A)
        if 7.0 < T < 7.15: G.fx.burst(B.x, B.y, (120, 255, 160), 20, 250, .8, 6, 200)
        im = self.piece; surf.blit(im, im.get_rect(center=(int(pp.x), int(pp.y))))
        if placed: pygame.draw.rect(surf, GREEN, fr, 4, border_radius=12)
        if pick > 0: draw_ring(surf, (int(fp.x), int(fp.y)), 62, 10, pick, CYAN)
        if ring > 0: draw_ring(surf, (int(fp.x), int(fp.y)), 62, 10, ring, GREEN)
        draw_foot(surf, int(fp.x), int(fp.y), 1.1, CYAN, True, (10, 10, 40))
        for i, (lab, cx) in enumerate((("1  PICK", 270), ("2  MOVE", 490), ("3  PLACE", 710))):
            on = i == step; r = Rect(0, 0, 200, 56); r.center = (cx, 665)
            rrect(surf, r, YELLOW if on else (50, 54, 110), 28); text(surf, lab, "btn", 28, NAVY if on else (190, 195, 240), r.center, shadow=False, maxw=180)
        Q = Rect(900, 210, 600, 500); rrect(surf, Q, (10, 12, 40), 28, alpha=170); pygame.draw.rect(surf, ORANGE, Q, 4, border_radius=28)
        text(surf, "CHOOSE LEVEL", "btn", 40, WHITE, (Q.centerx, 255), shadow=False)
        self.draw_buttons(surf)
        text(surf, level_label(self.mode, self.sel), "info", 22, YELLOW, (Q.centerx, 590), maxw=560, shadow=False)
        text(surf, "Finish a level to unlock the next one", "info", 20, (170, 180, 240), (Q.centerx, 640), maxw=560, shadow=False)


class SettingsScreen(Screen):
    name = "settings"
    def __init__(self):
        super().__init__(); self.rows = []; y = 120
        def slider(label, key, step=5):
            nonlocal y
            self.rows.append((label, key, y))
            def chg(d): SET[key] = int(clamp(SET[key] + d, 0, 100)); save_settings(); AUDIO.apply_volume()
            self.buttons += [Button(Rect(1000, y, 80, 62), "-", lambda: chg(-step), VIOLET, size=44, dwell=.9), Button(Rect(1240, y, 80, 62), "+", lambda: chg(step), VIOLET, size=44, dwell=.9)]
            y += 78
        def toggle(label, key, cb=None):
            nonlocal y
            self.rows.append((label, key, y))
            def f():
                SET[key] = not SET[key]; save_settings(); AUDIO.apply_volume()
                if cb: cb()
            self.buttons.append(Button(Rect(1000, y, 320, 62), "", f, VIOLET, size=34, dwell=.9)); self.buttons[-1].tog = key; y += 78
        slider("Interaction sensitivity", "sensitivity"); slider("Foot tracking stability", "stability")
        slider("Sound volume", "sound_volume"); slider("Music volume", "music_volume")
        toggle("Sound", "sound_on"); toggle("Fullscreen", "fullscreen", lambda: G.make_display()); toggle("Debug mode", "debug")
        self.buttons.append(Button(Rect(1000, y, 320, 62), "RESET", self.reset_cal, ORANGE, size=34, dwell=1.2)); self.cal_y = y; self.msg = ""
        self.buttons.append(Button(Rect(40, 900, 200, 70), "BACK", G.to_menu, GREEN, size=34))
    def reset_cal(self): INPUT.reset_calibration(); self.msg = "Calibration cleared"
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE: G.to_menu()
    def draw(self, surf):
        BG.draw(surf, 4); text(surf, "SETTINGS", "title", 90, WHITE, (LW // 2, 60), outline=(20, 14, 60), ow=4)
        for label, key, y in self.rows:
            text(surf, label, "info", 32, WHITE, (260, y + 31), "midleft", maxw=650, shadow=False)
            if isinstance(SET[key], bool): v = "ON" if SET[key] else "OFF"
            else: v = "%d%%" % SET[key]
            if not isinstance(SET[key], bool): text(surf, v, "timer", 36, YELLOW, (1160, y + 31), maxw=130, shadow=False)
        text(surf, "Calibration reset", "info", 32, WHITE, (260, self.cal_y + 31), "midleft", shadow=False)
        text(surf, self.msg, "info", 24, GREEN, (1400, self.cal_y + 31), "midleft", maxw=180, shadow=False)
        text(surf, "Sensitivity changes detection tolerance - not movement speed.", "info", 22, (170, 180, 240), (LW // 2, 860), maxw=1300, shadow=False)
        for b in self.buttons:
            if hasattr(b, "tog"): b.label = "ON" if SET[b.tog] else "OFF"
        self.draw_buttons(surf)


class CalibScreen(Screen):
    name = "calibration"
    def __init__(self, nxt):
        super().__init__(); self.nxt = nxt; self.duo = G.mode == "duo"; self.buttons = [Button(Rect(40, 900, 200, 70), "BACK", G.to_menu, VIOLET, size=34)]
        self.areas = [((400, 560), 170), ((1200, 560), 170)] if self.duo else [((800, 560), 200)]
        n = len(self.areas); self.prog = [0.0] * n; self.cand = [None] * n; self.done = [False] * n; self.done_t = 0.0
    def enter(self):
        INPUT.reset_calibration(); super().enter()
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE: G.to_menu()
    def update(self, dt):
        super().update(dt); minc = lerp(.65, .15, sens()); now = time.perf_counter()
        for i, (c, r) in enumerate(self.areas):
            tr = INPUT.trackers[i]
            if self.done[i]: continue
            ins = [d for d in INPUT.raw if tr.in_zone(d) and d.conf >= minc and math.hypot(d.x * LW - c[0], d.y * LH - c[1]) < r]
            cur = next((d for d in ins if d.tid == self.cand[i]), None)
            if cur is None: self.cand[i] = None; self.prog[i] = 0
            if self.cand[i] is None and ins:
                self.cand[i] = min(ins, key=lambda d: math.hypot(d.x * LW - c[0], d.y * LH - c[1])).tid; self.prog[i] = 0
            elif self.cand[i] is not None:
                self.prog[i] += dt
                if self.prog[i] >= CALIB_HOLD:
                    tr.calibrate(self.cand[i], now); self.done[i] = True; AUDIO.play("calib"); G.fx.burst(c[0], c[1], GREEN, 40, 400, 1.2, 8, 200)
        if all(self.done):
            self.done_t += dt
            if self.done_t > 1.0: self.nxt()
    def draw(self, surf):
        BG.draw(surf, 6); text(surf, "CALIBRATION", "title", 90, WHITE, (LW // 2, 80), outline=(20, 14, 60), ow=4)
        text(surf, "STAND ON THE GLOWING CIRCLE WITH ONE FOOT", "info", 30, YELLOW, (LW // 2, 160), maxw=1400, shadow=False)
        text(surf, "Hold still for %d seconds" % CALIB_HOLD, "info", 26, (190, 200, 255), (LW // 2, 205), shadow=False)
        for i, (c, r) in enumerate(self.areas):
            col = PCOL[i] if self.duo else CYAN; d = self.done[i]; name = ("PLAYER A" if i == 0 else "PLAYER B") if self.duo else "PLAYER"
            glow(surf, c, r + 70, GREEN if d else col, 150 + int(60 * math.sin(self.t * 3)))
            pygame.draw.circle(surf, (14, 18, 60), c, r); pygame.draw.circle(surf, GREEN if d else col, c, r, 8)
            text(surf, name, "name", 46, GREEN if d else col, (c[0], c[1] - r - 50), shadow=False, maxw=400)
            if d:
                pygame.draw.lines(surf, GREEN, False, [(c[0] - 60, c[1]), (c[0] - 15, c[1] + 50), (c[0] + 70, c[1] - 50)], 22)
                text(surf, "CALIBRATED!", "reward", 48, GREEN, (c[0], c[1] + r + 50), maxw=400)
            else:
                draw_foot(surf, c[0], c[1], 2.0 + .1 * math.sin(self.t * 4), (*col,), True, (10, 10, 40))
                draw_ring(surf, c, r + 14, 14, self.prog[i] / CALIB_HOLD, YELLOW)
                text(surf, "PLACE ONE FOOT HERE", "info", 28, WHITE, (c[0], c[1] + r + 50), maxw=420, shadow=False)
        if G.adapter.simulated:
            text(surf, "SIMULATOR: move the mouse onto the circle and hold still  |  or WASD + SPACE" + ("  |  Player B: arrows + ENTER" if self.duo else ""), "info", 22, (170, 180, 240), (LW // 2, 930), maxw=1100, shadow=False)
        self.draw_buttons(surf)


class PlayScreen(Screen):
    name = "play"
    def __init__(self, mode, level):
        super().__init__(); self.mode = mode; self.duo = mode == "duo"; self.level = level; info = lvls(mode)[level - 1]
        self.n, self.diff, self.limit = info[1], info[2], G.time_limit; self.fx = G.fx; guides, snap = info[4], info[5]
        picks = LIB.choose(2 if self.duo else 1)
        areas = [Rect(24, 118, 764, 872), Rect(812, 118, 764, 872)] if self.duo else [Rect(40, 118, 1520, 872)]
        names = ["PLAYER A", "PLAYER B"] if self.duo else ["PLAYER"]
        self.sessions = [PlayerSession(i, names[i], PCOL[i], compute_layout(a, self.n), picks[i][0], picks[i][1], self.fx, guides, snap) for i, a in enumerate(areas)]
        for s in self.sessions: s.frozen = True
        self.phase = "countdown"; self.cd = 0.0; self.round_t = 0.0; self.paused = False; self.first_finish = None
        self.end_t = 0.0; self.warned = -1; self.result = None; self.last_cd = -1
        self.pause_btn = Button(Rect(1510, 6, 70, 50), "", self.pause, VIOLET, icon=icon_pause)
        self.pbuttons = [Button(Rect(560, 430, 480, 110), "RESUME", self.resume, GREEN, size=52), Button(Rect(560, 570, 480, 110), "MAIN MENU", G.to_menu, ORANGE, size=52)]
        self.buttons = [self.pause_btn]
    def enter(self): UIValidator.check("play", [self.pause_btn.rect])
    def pause(self):
        if self.phase == "play": self.paused = True
    def resume(self): self.paused = False
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE:
            if self.phase == "play": self.paused = not self.paused
    def update(self, dt):
        self.t += dt; self.fx.update(dt); fr = INPUT.frames; ptr = G.pointers()
        if self.phase == "countdown":
            self.cd += dt; k = int(self.cd)
            if k != self.last_cd and k <= 3: self.last_cd = k; AUDIO.play("count" if k < 3 else "go")
            for s in self.sessions: s.update(dt, fr[s.pid], 0)
            if self.cd >= 3.8:
                self.phase = "play"
                for s in self.sessions: s.frozen = False
        elif self.phase == "play":
            if self.paused:
                for b in self.pbuttons: b.update(dt, ptr, G.clicks)
                return
            self.round_t += dt
            for s in self.sessions: s.update(dt, fr[s.pid], self.round_t)
            if self.t > .6: self.pause_btn.update(dt, ptr, G.clicks)
            rem = self.limit - self.round_t
            if 0 < rem <= 10 and int(rem) != self.warned: self.warned = int(rem); AUDIO.play("warn")
            self.decide()
        else:
            self.end_t += dt
            for s in self.sessions: s.update(dt, fr[s.pid], self.round_t)
            if self.result and self.result["outcome"] in ("win", "draw"): self.fx.confetti(2)
            if self.end_t > 2.6: G.goto(ResultScreen(self.result))
    def decide(self):
        S = self.sessions
        if not self.duo:
            if S[0].done: self.finish("win", 0)
            elif self.round_t >= self.limit: self.finish("timeup", None)
            return
        done = [s for s in S if s.done]
        if done:
            if self.first_finish is None: self.first_finish = min(s.complete_time for s in done)
            if len(done) == 2 or self.round_t >= self.first_finish + TIE_THRESHOLD or self.round_t >= self.limit:
                if len(done) == 2 and abs(done[0].complete_time - done[1].complete_time) <= TIE_THRESHOLD: self.finish("draw", None)
                else: self.finish("win", min(done, key=lambda s: s.complete_time).pid)
        elif self.round_t >= self.limit: self.finish("timeup", None)
    def finish(self, outcome, winner):
        self.phase = "ending"
        for s in self.sessions: s.frozen = True
        AUDIO.play({"win": "victory" if not self.duo else "victory", "timeup": "defeat", "draw": "draw"}[outcome])
        any_done = any(s.done for s in self.sessions)
        if any_done and (not self.duo or CFG.get("duo_unlock_on_any_finish", True)):
            k = ukey(self.mode); PROG[k] = max(PROG[k], min(len(lvls(self.mode)), self.level + 1)); save_progress()
        info = [dict(name=s.name, color=s.color, snap=s.snapshot(), placed=s.placed_count, total=s.n, time=s.complete_time, done=s.done, image=s.image_name) for s in self.sessions]
        if outcome == "win" and winner is not None and winner >= 0 and self.duo: pass
        self.result = dict(mode=self.mode, level=self.level, outcome=outcome, winner=winner, players=info, limit=self.limit)
        if outcome == "win":
            for s in self.sessions:
                if s.done: self.fx.burst(s.L.board_rect.centerx, s.L.board_rect.centery, YELLOW, 60, 500, 1.6, 9, 200)
    def header(self, surf, s):
        a = s.L.area; hr = Rect(a.x, 68, a.w, 44)
        rrect(surf, hr, (10, 12, 40), 22, alpha=190); pygame.draw.rect(surf, s.color, hr, 3, border_radius=22)
        text(surf, s.name, "name", 28, s.color, (a.x + 20, hr.centery), "midleft", maxw=170, shadow=False)
        bw = min(520, a.w - 470); bar = Rect(a.x + 200, hr.y + 10, bw, 24)
        rrect(surf, bar, (40, 44, 100), 12); w = int(bar.w * s.placed_count / max(1, s.n))
        if w > 0: rrect(surf, Rect(bar.x, bar.y, max(w, 24), bar.h), GREEN if s.placed_count < s.n else YELLOW, 12)
        text(surf, "%d / %d" % (s.placed_count, s.n), "name", 20, WHITE, bar.center, shadow=False)
        lostc = s.status in ("TRACKING LOST!", "NOT CALIBRATED")
        col = RED if lostc and int(self.t * 3) % 2 == 0 else (WHITE if not lostc else (255, 170, 170))
        text(surf, s.status if not s.done else "COMPLETE!", "info", 20, col, (hr.right - 16, hr.centery), "midright", maxw=a.w - bw - 250, shadow=False)
        if lostc and not s.frozen: pygame.draw.rect(surf, RED, a.inflate(6, 6), 4, border_radius=14)
    def draw(self, surf):
        BG.draw(surf, 4)
        rrect(surf, Rect(0, 0, LW, 64), (6, 8, 30), 0, alpha=190)
        text(surf, "LEVEL %d  -  %s" % (self.level, self.diff.upper()), "name", 28, WHITE, (30, 32), "midleft", maxw=420, shadow=False)
        rem = max(0, self.limit - self.round_t)
        if self.phase == "ending" and self.result:
            o = self.result["outcome"]; msg = {"win": "COMPLETE!", "timeup": "TIME'S UP!", "draw": "IT'S A DRAW!"}[o]
            text(surf, msg, "timer", 44, YELLOW, (LW // 2, 32), maxw=600, shadow=False)
        else:
            tc = RED if rem <= 10 and int(self.t * 3) % 2 == 0 else (WHITE if rem > 10 else (255, 170, 170))
            text(surf, fmt_time(rem if self.phase != "countdown" else self.limit), "timer", 48, tc, (LW // 2, 32), shadow=False)
        if self.duo: text(surf, "DUO  -  %d PIECES EACH" % self.n, "name", 28, ORANGE, (1470, 32), "midright", maxw=330, shadow=False)
        else: text(surf, "PIECES %d / %d" % (self.sessions[0].placed_count, self.n), "name", 28, CYAN, (1470, 32), "midright", maxw=330, shadow=False)
        self.pause_btn.draw(surf)
        for s in self.sessions: self.header(surf, s); s.draw(surf, self.t)
        if self.duo:
            for y in range(70, 990, 40): pygame.draw.circle(surf, RAINBOW[(y // 40) % 6], (LW // 2, y), 7)
            pygame.draw.line(surf, (255, 255, 255), (LW // 2, 66), (LW // 2, 990), 3)
        self.fx.draw(surf)
        if self.phase == "countdown":
            k = int(self.cd); fr = self.cd - k
            if k <= 3:
                lab = str(3 - k) if k < 3 else "GO!"; sc = ease_back(fr * 3)
                text(surf, lab, "reward", int(380 * (0.6 + .4 * sc)) if k < 3 else int(300 * (.6 + .4 * sc)), YELLOW if k < 3 else GREEN, (LW // 2, 540), outline=(20, 14, 60), ow=6)
        if self.paused:
            ov = Surface((LW, LH), pygame.SRCALPHA); ov.fill((5, 6, 30, 190)); surf.blit(ov, (0, 0))
            text(surf, "PAUSED", "title", 130, WHITE, (LW // 2, 300), outline=(20, 14, 60), ow=5)
            for b in self.pbuttons: b.draw(surf)


class ResultScreen(Screen):
    name = "result"
    def __init__(self, data):
        super().__init__(); self.d = data; o = data["outcome"]; self.duo = data["mode"] == "duo"
        win_any = any(p["done"] for p in data["players"]); lv = data["level"]
        bw = 400; items = []
        if win_any and lv < len(lvls(data["mode"])): items.append(("NEXT LEVEL", lambda: G.start_round(data["mode"], lv + 1), GREEN))
        items += [("REPLAY", lambda: G.start_round(data["mode"], lv), CYAN), ("MAIN MENU", G.to_menu, ORANGE)]
        x0 = (LW - len(items) * bw - (len(items) - 1) * 40) // 2
        self.buttons = [Button(Rect(x0 + i * (bw + 40), 840, bw, 110), t, cb, c, size=44) for i, (t, cb, c) in enumerate(items)]
        self.fx = G.fx; self.fx.p.clear()
        if o in ("win", "draw"): AUDIO.play("victory" if o == "win" else "draw")
    def event(self, e):
        if e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE: G.to_menu()
    def update(self, dt):
        super().update(dt); self.fx.update(dt)
        o = self.d["outcome"]
        if o == "win" or o == "draw": self.fx.confetti(2)
        elif int(self.t * 4) != int((self.t - dt) * 4) and len(self.fx.p) < 60:
            self.fx.p.append([random.uniform(100, LW - 100), LH, random.uniform(-20, 20), -random.uniform(80, 160), 3, 3, 8, YELLOW, -10])
    def snap(self, surf, snap, maxw, maxh, cx, y, col):
        sc = min(maxw / snap.get_width(), maxh / snap.get_height()); im = pygame.transform.smoothscale(snap, (int(snap.get_width() * sc), int(snap.get_height() * sc)))
        r = im.get_rect(midtop=(cx, y)); rrect(surf, r.inflate(24, 24), (255, 255, 255), 16, alpha=50); surf.blit(im, r); pygame.draw.rect(surf, col, r.inflate(24, 24), 5, border_radius=16); return r
    def draw(self, surf):
        BG.draw(surf, 8); d = self.d; o = d["outcome"]; P = d["players"]
        if not self.duo:
            p = P[0]
            if o == "win":
                k = ease_back(self.t * 1.5); text(surf, "WWCD", "reward", int(230 * (.5 + .5 * k)), YELLOW, (LW // 2, 130), outline=(150, 60, 10), ow=6)
                text(surf, "PUZZLE COMPLETED!", "reward", 66, WHITE, (LW // 2, 275), maxw=1300, outline=(20, 14, 60), ow=3)
                r = self.snap(surf, p["snap"], 700, 350, LW // 2, 330, GREEN)
                text(surf, "TIME  %s     PIECES  %d / %d" % (fmt_time(p["time"]), p["placed"], p["total"]), "timer", 34, WHITE, (LW // 2, 718), maxw=1200, shadow=False)
                frac = 1 - p["time"] / d["limit"]; stars = 3 if frac > .5 else 2 if frac > .2 else 1
                for i in range(3): draw_star(surf, (LW // 2 + (i - 1) * 80, 775), 30, YELLOW if i < stars else (70, 74, 120), (20, 14, 60))
            else:
                text(surf, "BETTER LUCK NEXT TIME!", "reward", 110 + int(6 * math.sin(self.t * 3)), ORANGE, (LW // 2, 130), maxw=1450, outline=(20, 14, 60), ow=4)
                text(surf, "TIME'S UP  -  KEEP TRYING, YOU CAN DO IT!", "info", 32, WHITE, (LW // 2, 230), maxw=1300, shadow=False)
                self.snap(surf, p["snap"], 700, 350, LW // 2, 290, ORANGE)
                text(surf, "PIECES  %d / %d" % (p["placed"], p["total"]), "timer", 36, WHITE, (LW // 2, 700), shadow=False)
        else:
            for i, p in enumerate(P):
                cx = 400 + 800 * i; won = d["winner"] == i and o == "win"
                text(surf, p["name"], "name", 44, p["color"], (cx, 70), shadow=False)
                if o == "draw": lab, big = "IT'S A DRAW!", 84; col = CYAN
                elif o == "timeup": lab, big = "TIME'S UP!", 96; col = ORANGE
                elif won: lab, big = "WWCD", 170; col = YELLOW
                else: lab, big = "BETTER LUCK NEXT TIME!", 62; col = (255, 170, 120)
                text(surf, lab, "reward", big, col, (cx, 175), maxw=740, outline=(20, 14, 60), ow=4)
                self.snap(surf, p["snap"], 720, 360, cx, 275, GREEN if p["done"] else p["color"])
                t = "PLACED %d / %d" % (p["placed"], p["total"]) + ("   %s" % ("%.1f s" % p["time"]) if p["done"] else "")
                text(surf, t, "timer", 28, WHITE, (cx, 690), maxw=740, shadow=False)
                if won:
                    for k in range(3): draw_star(surf, (cx + (k - 1) * 70, 760), 26, YELLOW, (20, 14, 60))
            pygame.draw.line(surf, (255, 255, 255), (LW // 2, 60), (LW // 2, 800), 3)
        self.fx.draw(surf); self.draw_buttons(surf)


# ============================================================ GAME
RESIZE_EVENTS = {pygame.VIDEORESIZE, getattr(pygame, "WINDOWSIZECHANGED", pygame.VIDEORESIZE)}


def enable_dpi_awareness():
    """Windows: without this, display scaling (125%/150%) makes the window bigger than the visible screen."""
    if sys.platform != "win32": return
    try:
        import ctypes
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass

class Game:
    def __init__(self, args):
        global G, FONTS, AUDIO, LIB, INPUT, BG
        G = self; self.args = args; enable_dpi_awareness(); pygame.init(); pygame.display.set_caption("PUZZLE MUZZLE - Myra Academy")
        if not args.windowed: SET["fullscreen"] = True                 # always start in full screen
        self.make_display(); self.canvas = Surface((LW, LH)).convert(); FONTS = Fonts(); AUDIO = Audio(); LIB = Library()
        self.adapter = SimulatedLidar()
        if args.hardware:
            print("[input] Hardware adapter is a placeholder - no protocol integrated. Using SIMULATOR.")
        INPUT = InputManager(self.adapter); BG = Background(); self.fx = Particles()
        self.mode = "single"; self.level = 1; self.time_limit = 120; self.running = True; self.clicks = []; self.fps = 0.0; self.errors = 0
        if args.debug: SET["debug"] = True
        self.screen = None; self.goto(MenuScreen())

    def make_display(self):
        """Full screen at the monitor's real size. The 1600x1000 game canvas is scaled to fit it (letterboxed),
        so nothing can ever fall outside the visible screen, whatever the resolution or Windows display scaling."""
        fs = SET["fullscreen"] and not self.args.windowed
        try: dw, dh = pygame.display.get_desktop_sizes()[0]
        except Exception: dw, dh = LW, LH
        if dw < 200 or dh < 200: dw, dh = LW, LH
        try:
            if fs: self.win = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                sc = min(.92 * dw / LW, .88 * dh / LH, 1.0)
                self.win = pygame.display.set_mode((int(LW * sc), int(LH * sc)), pygame.RESIZABLE)
        except Exception as e:
            print("[display] could not open display (%s); trying a plain window" % e)
            self.win = pygame.display.set_mode((min(LW, dw), min(LH, dh)))
        self.update_cursor()
        self.update_view()
        print("[display] desktop:", (dw, dh), "window:", self.win.get_size(), "canvas:", (LW, LH), "view:", tuple(VIEW))

    def update_cursor(self):
        """Mouse arrow: visible on menus whenever the keyboard/mouse simulator is the input (it is hidden on the real
        floor system, and while a puzzle is being played because the game draws its own foot marker there)."""
        try:
            show = bool(self.args.windowed or SET["debug"]) or (self.adapter.simulated and not isinstance(self.screen, PlayScreen))
            pygame.mouse.set_visible(show)
        except Exception: pass

    def update_view(self):
        self.win = pygame.display.get_surface(); ww, wh = self.win.get_size()
        sc = min(ww / LW, wh / LH); vw, vh = max(1, int(LW * sc)), max(1, int(LH * sc))
        VIEW.update((ww - vw) // 2, (wh - vh) // 2, vw, vh)
        self.scaled = None if (vw, vh) == (LW, LH) else Surface((vw, vh), 0, 32)
        self.win.fill((0, 0, 0))

    def present(self):
        if self.scaled is None: self.win.blit(self.canvas, VIEW.topleft)
        else:
            try: pygame.transform.smoothscale(self.canvas, VIEW.size, self.scaled)
            except Exception: self.scaled = pygame.transform.scale(self.canvas, VIEW.size)
            if VIEW.size != self.win.get_size(): self.win.fill((0, 0, 0))
            self.win.blit(self.scaled, VIEW.topleft)
        pygame.display.flip()

    def goto(self, scr):
        self.screen = scr; scr.enter(); self.update_cursor()
        if AUDIO: AUDIO.set_track("play" if isinstance(scr, PlayScreen) else "menu")
    def to_menu(self): self.goto(MenuScreen())
    def to_settings(self): self.goto(SettingsScreen())
    def quit(self): self.running = False
    def pick_mode(self, m):
        self.mode = m; INPUT.set_mode(m == "duo"); self.goto(IntroScreen(m))

    def start_round(self, mode=None, level=None):
        if mode: self.mode = mode
        if level: self.level = level
        self.level = max(1, min(self.level, unlocked(self.mode), len(lvls(self.mode))))
        INPUT.set_mode(self.mode == "duo")
        go = lambda: self.goto(PlayScreen(self.mode, self.level))
        if INPUT.ready(): go()                         # calibrated feet still tracked -> skip calibration
        else: self.goto(CalibScreen(go))

    def pointers(self):
        pts = [(d.x * LW, d.y * LH) for d in INPUT.raw]
        if self.adapter.simulated:
            try:
                if pygame.mouse.get_focused(): pts.append(mpos())
            except Exception: pass
        return pts

    def debug_overlay(self, surf):
        lines = ["FPS %.0f   screen: %s   input: %s%s" % (self.fps, self.screen.name, self.adapter.name, "  << SIMULATED INPUT >>" if self.adapter.simulated else ""),
                 "sens %d%%  stab %d%%  raw feet: %d" % (SET["sensitivity"], SET["stability"], len(INPUT.raw))]
        for pid, f in INPUT.frames.items():
            lines.append("P%d id=%d xy=(%.2f,%.2f) conf=%.2f det=%s cal=%s lost=%s" % (pid, f.tracking_id, f.x, f.y, f.confidence, f.detected, f.calibrated, f.lost))
        if isinstance(self.screen, PlayScreen):
            for s in self.screen.sessions: lines.append("%s %s hold=%.1f tgt=%.1f still=%.1f placed=%d/%d img=%s" % (s.name, s.state, s.hold_t, s.target_t, s.still_t, s.placed_count, s.n, s.image_name))
        y = 70
        for l in lines:
            im = render(l, "info", 18, (120, 255, 160)); surf.blit(Surface((im.get_width() + 8, 22)), (6, y)); surf.fill((0, 0, 0), Rect(6, y, im.get_width() + 8, 22)); surf.blit(im, (10, y + 1)); y += 24
        for d in INPUT.raw: pygame.draw.circle(surf, (255, 255, 0), (int(d.x * LW), int(d.y * LH)), 14, 2); text(surf, str(d.tid), "info", 16, YELLOW, (d.x * LW + 20, d.y * LH - 18), "topleft", shadow=False)

    def run(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(clock.tick(0 if SET["vsync"] else 240) / 1000.0, 0.05); self.fps = clock.get_fps(); self.clicks = []
            for e in pygame.event.get():
                if e.type == pygame.QUIT: self.running = False
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1: self.clicks.append(mpos(e.pos))
                elif e.type in RESIZE_EVENTS: self.update_view()
                elif e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_F3: SET["debug"] = not SET["debug"]; save_settings()
                    elif e.key == pygame.K_F11: SET["fullscreen"] = not SET["fullscreen"]; save_settings(); self.make_display()
                self.adapter.handle_event(e); self.screen.event(e)
            try:
                INPUT.update(dt); BG.update(dt); self.screen.update(dt); self.screen.draw(self.canvas)
                if SET["debug"]: self.debug_overlay(self.canvas)
            except Exception:
                import traceback; traceback.print_exc(); self.errors += 1
                if self.errors > 20: break
                self.to_menu()
            self.present()
        save_settings(); pygame.quit()


# ============================================================ SELF-TEST
def selftest():
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy"); os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    global FONTS, AUDIO, LIB, save_progress, save_settings
    fails = []
    def check(c, msg):
        print(("  ok   " if c else "  FAIL ") + msg)
        if not c: fails.append(msg)
    ns = argparse.Namespace(windowed=True, hardware=False, debug=False)
    save_progress = lambda: None; save_settings = lambda: None
    g = Game(ns); old_unlocked = (PROG["unlocked"], PROG["unlocked_single"]); PROG["unlocked"] = len(LEVELS); PROG["unlocked_single"] = len(SINGLE_LEVELS)
    check([l[1] for l in SINGLE_LEVELS] == [5, 10, 15] and len(LEVELS) == 3, "3 levels only; single-player uses 5 / 10 / 15 pieces")
    check(TIME_CHOICES == (60, 120, 180), "time choices are 1 / 2 / 3 minutes")
    print("== puzzle generation / layout, every level, every image, single + duo areas")
    for name, (_, fn) in ART.items():
        im = fn(); check(im.get_size() == (IMG_W, IMG_H), "art %s is %dx%d" % (name, IMG_W, IMG_H))
    for n in sorted({l[1] for l in LEVELS + SINGLE_LEVELS}):
        for area in (Rect(40, 118, 1520, 872), Rect(24, 118, 764, 872)):
            L = compute_layout(area, n); img = ART["Happy Lion"][1]().convert()
            pz = generate_puzzle(img, L.cols, L.rows, L.cw, L.ch, outline=False)
            canvas = Surface((L.BW, L.BH), pygame.SRCALPHA)
            for p in pz.pieces: canvas.blit(p.surf, (p.c * L.cw - L.padx, p.r * L.ch - L.pady))
            a = pygame.surfarray.array_alpha(canvas); rgb = pygame.surfarray.array3d(canvas); ref = pygame.surfarray.array3d(pz.image)
            ok_cov = bool((a > 0).all()); ok_img = bool((rgb == ref).all())
            rects = [Rect(int(s.x - (L.cw + 2 * L.padx) / 2), int(s.y - (L.ch + 2 * L.pady) / 2), L.cw + 2 * L.padx, L.ch + 2 * L.pady) for s in L.slots]
            inside = all(L.pieces_rect.contains(r) for r in rects); ov = any(rects[i].colliderect(rects[j]) for i in range(len(rects)) for j in range(i + 1, len(rects)))
            zones = L.area.contains(L.ref_rect) and L.area.contains(L.board_rect) and L.area.contains(L.pieces_rect) and not L.ref_rect.colliderect(L.board_rect) and not L.board_rect.colliderect(L.pieces_rect)
            check(len(pz.pieces) == n and len({p.id for p in pz.pieces}) == n and len(L.slots) == n and ok_cov and ok_img and inside and not ov and zones and L.ref_rect.size == L.board_rect.size,
                  "level pieces=%2d %dx%d area %dpx: board %dx%d  count/ids/coverage/exact image/slots/no overlap/zones" % (n, L.cols, L.rows, area.w, L.BW, L.BH))
    print("== end-to-end bot (real input pipeline)")
    sim = g.adapter; frames = [0]
    def step(n=1, dt=1 / 30.0):
        for _ in range(n):
            g.clicks = []; INPUT.update(dt); BG.update(dt); g.screen.update(dt); g.screen.draw(g.canvas); frames[0] += 1
    def foot(i, x, y, on=True): sim.feet[i].update(x=x / LW, y=y / LH, on=on)
    def tap(i): sim.feet[i]["tap"] = True
    def pick(S, i, p, secs=3):
        foot(i, p.pos.x, p.pos.y); return until(lambda: S.carried is p, secs)
    def until(cond, maxs=8.0):
        t = 0
        while not cond() and t < maxs: step(); t += 1 / 30.0
        return cond()
    for sc in (MenuScreen(), SettingsScreen(), IntroScreen("single"), IntroScreen("duo")):
        g.goto(sc); step(3); check(not UIValidator.check(sc.name, [b.rect for b in sc.buttons]), "UI buttons valid on %s screen" % sc.name)
    for lv in (1, 2, 3):
        g.level = lv; g.pick_mode("single"); sim.feet[0].update(on=False); step(2); g.start_round("single", lv)
        check(isinstance(g.screen, CalibScreen), "L%d calibration screen shown" % lv)
        foot(0, 800, 560); decoy_ok = True
        check(until(lambda: isinstance(g.screen, PlayScreen), 6), "L%d calibration (2 s hold) -> play" % lv)
        ps = g.screen; S = ps.sessions[0]
        check(until(lambda: ps.phase == "play", 6), "L%d countdown finished" % lv)
        if lv == 1:      # decoy foot must be ignored
            orig = sim.poll; p0 = S.pieces[0]
            sim.poll = lambda dt: orig(dt) + [Detection(99, p0.pos.x / LW, p0.pos.y / LH, .9, time.perf_counter(), True)]
            foot(0, 800, 560); step(int(30 * 3)); sim.poll = orig
            check(S.carried is None, "other (decoy) foot ignored")
            p1, p2 = S.pieces[0], S.pieces[1]; foot(0, p1.pos.x, p1.pos.y); step(int(30 * 1.0))
            tap(0); step(2); check(S.carried is None and S.hover is p1, "no pick before 1.5 s, a tap does nothing")
            check(until(lambda: S.carried is p1, 2), "hovering 1.5 s picks the piece up")
            step(int(30 * 3)); check(S.carried is p1, "staying on the origin right after picking keeps it selected")
            foot(0, 1500, 300); step(15); foot(0, p1.dest.x, p1.dest.y)
            check(until(lambda: S.carried is None, 3) and not p1.placed, "hovering 1.5 s on the origin deselects it")
            step(int(30 * 3)); check(S.carried is None, "deselected piece is not re-picked while the foot stays on it")
            foot(0, 1500, 300); step(15); check(pick(S, 0, p1), "it can be picked again after moving away")
            foot(0, p2.target.x, p2.target.y); step(int(30 * 3.0))
            check(not p1.placed and S.carried is None and p1.t_red >= 0 and S.placed_count == 0, "wrong placement -> returned, not locked")
            until(lambda: S.state == "IDLE", 3)
            foot(0, 1500, 300); step(15); sim.feet[0]["lost"] = True; step(30)
            check(S.status == "TRACKING LOST!", "tracking loss warning"); sim.feet[0]["lost"] = False; step(10)
            sim.feet[0]["tid"] += 1; step(30); check(S.status == "TRACKING LOST!", "different foot NOT silently adopted")
            sim.feet[0]["tid"] -= 1; step(10)
            check(until(lambda: S.active, 2), "original foot reacquired")
        for p in sorted(S.pieces, key=lambda q: q.id):
            if p.placed: continue
            pick(S, 0, p); t0 = ps.round_t; foot(0, p.target.x, p.target.y); until(lambda: p.placed, 4); until(lambda: S.state == "IDLE", 3)
            foot(0, 1500, 300); step(20)
        check(S.placed_count == S.n and S.done, "L%d all %d pieces placed" % (lv, S.n))
        check(until(lambda: isinstance(g.screen, ResultScreen), 6) and g.screen.d["outcome"] == "win", "L%d victory result (WWCD)" % lv)
        step(30); sim.feet[0].update(on=False)
    print("== time setter")
    for secs in TIME_CHOICES:
        g.pick_mode("single"); g.screen.choose_time(secs); foot(0, 800, 560); g.start_round("single", 1)
        until(lambda: isinstance(g.screen, PlayScreen), 6); check(g.screen.limit == secs, "%d min choice sets the round timer" % (secs // 60))
    g.time_limit = 120
    print("== timeout")
    g.pick_mode("single"); foot(0, 800, 560); g.start_round("single", 1)
    until(lambda: isinstance(g.screen, PlayScreen), 6); g.screen.limit = 1.0; until(lambda: isinstance(g.screen, ResultScreen), 12)
    check(isinstance(g.screen, ResultScreen) and g.screen.d["outcome"] == "timeup", "single timeout -> BETTER LUCK NEXT TIME")
    print("== duo")
    for scenario in ("A wins", "draw", "timeup"):
        g.pick_mode("duo"); sim.feet[0].update(on=False); sim.feet[1].update(on=False); step(2)
        g.start_round("duo", 2); foot(0, 400, 560); foot(1, 1200, 560)
        check(until(lambda: isinstance(g.screen, PlayScreen), 6), "duo independent calibration (%s)" % scenario)
        ps = g.screen; A, B = ps.sessions; until(lambda: ps.phase == "play", 6)
        if scenario == "A wins":
            check(A.n == B.n and A.image_name != B.image_name, "duo: equal piece counts, different images (%s vs %s)" % (A.image_name, B.image_name))
            foot(0, 400, 985); foot(1, 1200, 985)
            for p in A.pieces:
                foot(0, p.pos.x, p.pos.y); until(lambda: A.carried is p, 4); foot(0, p.target.x, p.target.y); until(lambda: p.placed, 4); until(lambda: A.state == "IDLE", 3); foot(0, 400, 985); step(15)
            check(until(lambda: isinstance(g.screen, ResultScreen), 8) and g.screen.d["outcome"] == "win" and g.screen.d["winner"] == 0, "duo winner detected: Player A")
            check(B.frozen, "duo: loser interaction stopped")
        elif scenario == "draw":
            def solve(S, i, cx):
                for p in S.pieces:
                    foot(i, p.pos.x, p.pos.y); until(lambda: S.carried is p, 4)
            # both pick all pieces in lock-step so completion timestamps are within tie threshold
            for pa, pb in zip(A.pieces, B.pieces):
                foot(0, pa.pos.x, pa.pos.y); foot(1, pb.pos.x, pb.pos.y); until(lambda: A.carried is pa and B.carried is pb, 4)
                foot(0, pa.target.x, pa.target.y); foot(1, pb.target.x, pb.target.y); until(lambda: pa.placed and pb.placed, 4)
                until(lambda: A.state == "IDLE" and B.state == "IDLE", 3); foot(0, 400, 985); foot(1, 1200, 985); step(15)
            check(until(lambda: isinstance(g.screen, ResultScreen), 8) and g.screen.d["outcome"] == "draw", "duo tie -> IT'S A DRAW")
        else:
            ps.limit = 1.0; check(until(lambda: isinstance(g.screen, ResultScreen), 10) and g.screen.d["outcome"] == "timeup", "duo no completion -> TIME'S UP")
        step(10); g.screen.draw(g.canvas)
    for lv in range(1, len(SINGLE_LEVELS) + 1):                       # repeated rounds: no crash / leak
        g.pick_mode("single"); g.start_round("single", lv)
        if isinstance(g.screen, CalibScreen): foot(0, 800, 560); until(lambda: isinstance(g.screen, PlayScreen), 6)
        step(10); g.screen.draw(g.canvas)
    PROG["unlocked"], PROG["unlocked_single"] = old_unlocked
    print("\nSELFTEST %s (%d frames rendered, %d failures)" % ("PASSED" if not fails else "FAILED", frames[0], len(fails)))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description="PUZZLE MUZZLE - Myra Academy LiDAR floor game")
    ap.add_argument("--windowed", action="store_true", help="run in a window instead of fullscreen")
    ap.add_argument("--debug", action="store_true", help="start with debug overlay")
    ap.add_argument("--hardware", action="store_true", help="select hardware adapter (placeholder, falls back to simulator)")
    ap.add_argument("--selftest", action="store_true", help="run headless automated tests")
    args = ap.parse_args()
    if args.selftest: sys.exit(selftest())
    Game(args).run()


if __name__ == "__main__":
    main()
