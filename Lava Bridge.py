#!/usr/bin/env python3
"""
LAVA BRIDGE  -  projector / interactive-floor edition  (Python + pygame)

Install :  pip install pygame
Run     :  python Lava_Bridge.py --fullscreen
           python Lava_Bridge.py --vertical      (path runs bottom -> top)
           python Lava_Bridge.py --skip-intro
           python Lava_Bridge.py --no-music
Keep the "fonts" folder next to this file (Fredoka, Nunito, Bungee, Poppins).

The game
--------
* A green START strip, then a bridge of stone slabs floating on lava:
  4 slabs per step, only ONE is safe.  Safe slabs always touch the previous
  safe slab (same lane or the next lane over).
* The safe path is shown for a few seconds - memorise it.
* Then walk it:  safe slab -> glows GREEN (+10),  wrong slab / time out -> LAVA.
* Step on the LAST slab and the level is complete.
* Multiplayer: players go one by one; every level gets faster.
  From level 4 the path appears step by step.

Input  (floor tracker / lidar / touch / mouse - no keyboard play)
-----------------------------------------------------------------
Every tracked dot is a "foot".  Dots that are close together (two feet of the
same person) are MERGED into ONE position (FOOT_MERGE below).
  * mouse pointer ........ always one dot (testing)
  * touch screen ......... every finger is a dot (multitouch)
  * right-click .......... drops / removes an extra test foot,  middle-click clears
  * lidar / camera ....... call  game.tracker.set_points([(x, y), ...])  in screen
                           pixels every frame (or edit Tracker.get_points()).
Operator keys: ENTER start (menu), F11 fullscreen, ESC menu/quit, M music on/off.
"""
import array
import json
import math
import os
import random
import sys
import threading
from datetime import datetime

import pygame

# =============================== SETTINGS ===============================
COLS = 4
DEFAULT_STEPS = 7
MIN_STEPS, MAX_STEPS = 4, 12
POINTS_PER_BOX = 10

START_PREVIEW, PREVIEW_STEP, MIN_PREVIEW = 10, 1, 3     # seconds
START_PLAY, PLAY_STEP, MIN_PLAY = 60, 5, 15             # seconds
REVEAL_FROM_LEVEL = 4
INTRO_SECONDS = 5
STAND_TIME = 0.35           # seconds a foot must stay on a slab
FOOT_MERGE = 0.9            # dots closer than this many slab-sizes count as ONE foot
MAX_PLAYERS = 6
RESULTS_SECONDS = 12
FILM_LENGTH = 9.0
FILM_SHIFT = 4.0

STRIP_FRAC = 0.6
SQUARE_TILES = False
HORIZONTAL = True
FULLSCREEN = False
MUSIC = True
ASPECT = (16, 10)
WINDOW_SIZE = (1280, 800)
BASE = os.path.dirname(os.path.abspath(__file__))
SCORE_FILE = os.path.join(BASE, "lava_bridge_scores.json")
FONT_DIR = os.path.join(BASE, "fonts")

# font roles  ->  file
FONT_FILES = {
    "title": "Fredoka-Bold.ttf",        # main game title
    "menu": "Nunito-ExtraBold.ttf",     # menu buttons
    "score": "Bungee-Regular.ttf",      # scoreboard
    "instr": "Poppins-SemiBold.ttf",    # instructions
    "name": "Nunito-Bold.ttf",          # player names
    "reward": "Fredoka-Bold.ttf",       # rewards & celebrations
}

# palette
STONE = (36, 31, 44)
STONE_HI = (58, 52, 76)
STONE_RIM = (120, 52, 28)
GOLD = (255, 214, 90)
GREEN = (46, 210, 118)
GREEN_DK = (24, 150, 88)
EMBER = (255, 120, 30)
CREAM = (255, 238, 214)
DARK = (14, 5, 6)
PLAYER_COLORS = [(255, 100, 96), (96, 180, 255), (255, 214, 80),
                 (196, 130, 255), (84, 232, 170), (255, 156, 66)]


def level_params(level):
    return (max(MIN_PREVIEW, START_PREVIEW - (level - 1) * PREVIEW_STEP),
            max(MIN_PLAY, START_PLAY - (level - 1) * PLAY_STEP))


def make_path(rows):
    lane = random.randrange(COLS)
    path = [lane]
    while len(path) < rows:
        opts = [o for o in (lane - 1, lane, lane + 1) if 0 <= o < COLS]
        lane = random.choices(opts, [1 if o == lane else 2 for o in opts])[0]
        path.append(lane)
    return path


def lerp(a, b, t):
    return a + (b - a) * t


def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out_cubic(x):
    return 1 - (1 - clamp01(x)) ** 3


def ease_in_out(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def mix(c1, c2, t):
    t = clamp01(t)
    return tuple(int(lerp(c1[i], c2[i], t)) for i in range(3))


def merge_points(pts, radius):
    """Single-linkage clustering: dots closer than `radius` become ONE point
    (two feet of one person -> one position).  Returns [(x, y, n_dots), ...]"""
    groups = [[p] for p in pts]
    r2 = radius * radius
    merged = True
    while merged and len(groups) > 1:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if any((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 <= r2
                       for a in groups[i] for b in groups[j]):
                    groups[i] += groups[j]
                    del groups[j]
                    merged = True
                    break
            if merged:
                break
    return [(sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g), len(g)) for g in groups]


# ============================= FLOOR TRACKER =============================
class Tracker:
    """Collects every tracked dot in SCREEN PIXELS (multitouch)."""

    def __init__(self):
        self.fingers = {}       # touch screen
        self.test_feet = []     # right-click test feet
        self.external = None    # lidar / camera: set_points([...])

    def set_points(self, pts):
        self.external = list(pts) if pts is not None else None

    def handle_event(self, e, size):
        sw, sh = size
        if e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            self.fingers[e.finger_id] = (e.x * sw, e.y * sh)
        elif e.type == pygame.FINGERUP:
            self.fingers.pop(e.finger_id, None)
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if e.button == 3:
                for p in self.test_feet:
                    if (p[0] - e.pos[0]) ** 2 + (p[1] - e.pos[1]) ** 2 < 30 ** 2:
                        self.test_feet.remove(p)
                        return
                self.test_feet.append(e.pos)
            elif e.button == 2:
                self.test_feet.clear()

    def get_points(self):
        pts = list(self.fingers.values()) + list(self.test_feet)
        if self.external:
            pts += self.external
        if pygame.mouse.get_focused():
            pts.append(pygame.mouse.get_pos())
        return pts


# ================================ SOUND ==================================
TAU = math.tau


def _bell(freq, ms, vol=0.3, decay=4.0, sr=22050, bright=1.0):
    """Glassy struck-bell: inharmonic partials with their own decays."""
    n = int(sr * ms / 1000)
    out = [0.0] * n
    for mult, amp, dm in ((1.0, 1.0, 1.0), (2.01, 0.42 * bright, 1.7),
                          (2.76, 0.28 * bright, 2.4), (4.15, 0.10 * bright, 3.6)):
        w = TAU * freq * mult / sr
        r = math.exp(-decay * dm / sr)
        e = vol * amp
        for i in range(n):
            out[i] += e * math.sin(w * i) * min(1.0, i / 40.0)
            e *= r
    return out


def _noise(ms, vol, lp=0.2, decay=8.0, hp=False, sr=22050):
    n = int(sr * ms / 1000)
    out = [0.0] * n
    y = 0.0
    e = vol
    r = math.exp(-decay / sr)
    for i in range(n):
        x = random.uniform(-1, 1)
        y += (x - y) * lp
        out[i] = (x - y if hp else y) * e
        e *= r
    return out


def _sweep(f0, f1, ms, vol, decay=6.0, sr=22050):
    n = int(sr * ms / 1000)
    out = [0.0] * n
    ph = 0.0
    e = vol
    r = math.exp(-decay / sr)
    for i in range(n):
        ph += TAU * (f0 + (f1 - f0) * i / n) / sr
        out[i] = math.sin(ph) * e * min(1.0, i / 30.0)
        e *= r
    return out


def _place(dst, src, at_ms, sr=22050):
    o = int(sr * at_ms / 1000)
    for i, v in enumerate(src):
        if o + i < len(dst):
            dst[o + i] += v


class Sfx:
    SR = 22050

    def __init__(self):
        self.sounds = {}
        self.music = None
        self.music_ch = None
        self.muted = not MUSIC
        self.ok = False
        try:
            pygame.mixer.quit()     # pygame.init() opens a default 44.1k stereo mixer - reopen as 22.05k mono
            pygame.mixer.init(self.SR, -16, 1, 512, None, 0)
            pygame.mixer.set_num_channels(20)
            pygame.mixer.set_reserved(1)
            self.music_ch = pygame.mixer.Channel(0)
            self.ok = True
            self._build_sfx()
            if MUSIC:
                threading.Thread(target=self._build_music, daemon=True).start()
        except Exception:
            self.sounds = {}

    def _snd(self, buf, gain=1.0):
        arr = array.array("h", (int(max(-1.0, min(1.0, v * gain)) * 32767) for v in buf))
        return pygame.mixer.Sound(buffer=arr.tobytes())

    def _build_sfx(self):
        L = lambda ms: [0.0] * int(self.SR * ms / 1000)
        # soft stone thud + two chimes
        b = L(900)
        _place(b, _sweep(130, 52, 160, 0.55, 22), 0)
        _place(b, _noise(60, 0.25, 0.12, 60), 0)
        _place(b, _bell(880, 800, 0.20, 5), 25)
        _place(b, _bell(1318, 800, 0.14, 5), 105)
        self.sounds["step"] = self._snd(b)
        self.sounds["tick"] = self._snd(_bell(1568, 140, 0.16, 18, bright=0.4))
        b = L(1500)
        for k, f in enumerate((523.25, 659.25, 783.99, 1046.5)):
            _place(b, _bell(f, 1100, 0.20, 3.2), k * 95)
        _place(b, _noise(500, 0.05, 0.05, 6, hp=True), 0)
        self.sounds["go"] = self._snd(b)
        b = L(2600)
        for k, f in enumerate((523.25, 659.25, 783.99, 1046.5, 1318.5, 1568.0)):
            _place(b, _bell(f, 1500, 0.17, 2.6), k * 110)
        for f in (1046.5, 1318.5, 1568.0):
            _place(b, _bell(f, 1700, 0.10, 2.2), 700)
        rnd = random.Random(3)
        for k in range(8):
            _place(b, _bell(rnd.choice((2093, 2349, 2637, 3136)), 500, 0.05, 7), 800 + k * 120)
        self.sounds["win"] = self._snd(b)
        # lava: rumble + sizzle + bubbles
        b = L(1900)
        _place(b, _noise(1900, 0.9, 0.03, 1.8), 0)
        _place(b, _sweep(190, 45, 1500, 0.35, 2.0), 0)
        _place(b, _noise(1100, 0.22, 0.2, 3.0, hp=True), 0)
        rnd = random.Random(11)
        for k in range(9):
            f = rnd.uniform(260, 620)
            _place(b, _sweep(f, f * 0.6, 90, 0.2, 14), 150 + k * 150 + rnd.randint(0, 80))
        self.sounds["lava"] = self._snd(b, 0.8)
        self.sounds["bubble"] = self._snd(_sweep(420, 230, 90, 0.18, 16))
        b = L(1500)
        _place(b, _sweep(150, 28, 1300, 0.9, 3.0), 0)
        _place(b, _noise(900, 0.5, 0.05, 4.0), 0)
        self.sounds["boom"] = self._snd(b, 0.9)
        self.sounds["move"] = self._snd(_bell(988, 160, 0.12, 14, bright=0.4))
        b = L(1100)
        _place(b, _bell(660, 900, 0.16, 4), 0)
        _place(b, _bell(990, 900, 0.14, 4), 60)
        self.sounds["select"] = self._snd(b)
        self.sounds["ready"] = self._snd(_bell(587.33, 900, 0.14, 3.5))

    def _build_music(self):
        """Slow, warm ambient loop (Am - F - C - G), generated at start-up (~3 s)."""
        try:
            MR = 11025
            loop = 32.0
            n = int(MR * loop)
            out = [0.0] * n
            chords = [
                (110.00, (164.81, 220.00, 261.63, 329.63)),      # Am
                (87.31, (174.61, 220.00, 261.63, 329.63)),       # F
                (130.81, (196.00, 261.63, 329.63, 392.00)),      # C
                (98.00, (146.83, 246.94, 293.66, 392.00)),       # G
            ]
            span = int(12 * MR)
            env = [math.sin(math.pi * i / span) ** 2 for i in range(span)]
            for ci, (bass, notes) in enumerate(chords):
                i0 = int((ci * 8.0 - 2.0) * MR)
                for f, det, amp in [(bass, 0.0, 0.30)] + [(f, d, 0.075) for f in notes for d in (-0.4, 0.4)]:
                    w = TAU * (f + det) / MR
                    for i in range(span):
                        v = env[i] * amp * math.sin(w * i)
                        out[(i0 + i) % n] += v
                    if f == bass:
                        w2 = w * 2
                        for i in range(span):
                            out[(i0 + i) % n] += env[i] * 0.07 * math.sin(w2 * i)
                # bell melody on chord tones
            rnd = random.Random(7)
            for ci, (bass, notes) in enumerate(chords):
                for k in range(4):
                    if rnd.random() < 0.8:
                        f = rnd.choice(notes) * rnd.choice((2, 2, 4))
                        at = ci * 8.0 + k * 2.0 + rnd.choice((0.0, 0.5, 1.0))
                        b = _bell(f, 3800, 0.06, 1.5, MR, bright=0.5)
                        o = int(at * MR)
                        for i, v in enumerate(b):
                            out[(o + i) % n] += v
            # tremolo + echo
            for i in range(n):
                out[i] *= 1.0 + 0.10 * math.sin(TAU * 0.125 * i / MR)
            d1, d2 = int(0.72 * MR), int(1.44 * MR)
            out = [out[i] + 0.30 * out[(i - d1) % n] + 0.14 * out[(i - d2) % n] for i in range(n)]
            peak = max(abs(v) for v in out) or 1.0
            k = 0.85 / peak
            up = []
            for i in range(n):
                a, b2 = out[i], out[(i + 1) % n]
                up.append(a * k)
                up.append((a + b2) * 0.5 * k)
            arr = array.array("h", (int(v * 32767) for v in up))
            self.music = pygame.mixer.Sound(buffer=arr.tobytes())
        except Exception:
            self.music = None

    def update(self):
        if self.ok and self.music and not self.muted and not self.music_ch.get_busy():
            self.music_ch.set_volume(0.34)
            self.music_ch.play(self.music, loops=-1, fade_ms=4000)

    def toggle_music(self):
        self.muted = not self.muted
        if self.ok and self.music_ch:
            if self.muted:
                self.music_ch.fadeout(600)
            else:
                self.update()

    def play(self, name):
        s = self.sounds.get(name)
        if s:
            s.play()


# ================================= GAME ==================================
class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("LAVA BRIDGE")
        self.sfx = Sfx()
        self.tracker = Tracker()
        self.fullscreen = FULLSCREEN
        self.canvas = None
        self.view = pygame.Rect(0, 0, *WINDOW_SIZE)
        self.apply_display()
        self.clock = pygame.time.Clock()
        self._fonts = {}
        self._tcache = {}
        self._glows = {}
        self._lava = None
        self._lava_size = None
        self._overlay_cache = {}

        self.cfg = {"players": 1, "steps": DEFAULT_STEPS, "lives": 1}
        self.menu_idx = 0
        self.menu_rects = []
        self.state = "film"
        self.state_t = 0.0
        self.t = 0.0
        self.shake = 0.0
        self.flash = 0.0
        self.particles = []
        self.floaters = []
        self.ripples = []
        self.embers = []
        self._ember_init = False
        self.film_hits = set()
        self.last_tick = None
        self.next_bubble = 0.0
        self.scores = self.load_scores()

        self.rows = DEFAULT_STEPS
        self.players = []
        self.order = []
        self.cur = 0
        self.level = 1
        self.path = []
        self.next_row = 0
        self.cleared = {}
        self.dwell_cell = None
        self.dwell = 0.0
        self.preview_t, self.play_t = level_params(1)
        self.lava_origin = (0, 0)
        self.timeout = False
        self.frozen_pos = (0, 0)
        self.turn_start_score = 0
        self.pos = None
        self.last_pos = None
        self.raw_pts = []
        self.w = self.h = 1
        self.hud_h = 1
        self.along = self.across = self.strip = 1.0
        self.len_total = 1.0
        self.bw = self.bh = 1.0
        self.ox = self.oy = 0.0

    # ----------------------------- helpers -----------------------------
    def apply_display(self):
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(WINDOW_SIZE, pygame.RESIZABLE)
        pygame.mouse.set_visible(not self.fullscreen)
        self.canvas = None

    def font(self, role, size):
        key = (role, int(size))
        if key not in self._fonts:
            path = os.path.join(FONT_DIR, FONT_FILES[role])
            try:
                f = pygame.font.Font(path, int(size))
            except Exception:
                f = pygame.font.SysFont("arial,helvetica,dejavusans", int(size), bold=True)
            self._fonts[key] = f
        return self._fonts[key]

    def render_text(self, s, role, size, color, spacing=0.0, outline=True):
        key = (s, role, int(size), color, int(spacing), outline)
        img = self._tcache.get(key)
        if img is not None:
            return img
        if len(self._tcache) > 500:
            self._tcache.clear()
        f = self.font(role, size)
        if spacing:
            parts = [f.render(ch, True, color) for ch in s]
            tw = int(sum(p.get_width() for p in parts) + spacing * (len(s) - 1))
            base = pygame.Surface((max(1, tw), parts[0].get_height()), pygame.SRCALPHA)
            x = 0.0
            for p in parts:
                base.blit(p, (int(x), 0))
                x += p.get_width() + spacing
        else:
            base = f.render(s, True, color)
        if outline:
            o = max(1, int(size * (0.055 if size < 60 else 0.032)))
            pad = o + 2
            img = pygame.Surface((base.get_width() + 2 * pad, base.get_height() + 2 * pad + o), pygame.SRCALPHA)
            if spacing:
                blk = pygame.Surface(base.get_size(), pygame.SRCALPHA)
                x = 0.0
                for ch in s:
                    im = f.render(ch, True, DARK)
                    blk.blit(im, (int(x), 0))
                    x += im.get_width() + spacing
            else:
                blk = f.render(s, True, DARK)
            for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, o), (-o, o), (o, -o), (0, o + o // 2)):
                img.blit(blk, (pad + dx, pad + dy))
            img.blit(base, (pad, pad))
        else:
            img = base.convert_alpha()
        self._tcache[key] = img
        return img

    def put(self, c, s, role, size, color, pos, anchor="center", spacing=0.0, alpha=1.0,
            scale=1.0, outline=True, glow=None):
        img = self.render_text(s, role, size, color, spacing, outline)
        if scale != 1.0:
            img = pygame.transform.smoothscale(
                img, (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))))
        r = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        if glow:
            self.add_glow(c, r.center, max(r.w, r.h) * 0.55, glow, 0.6 * alpha)
        if alpha < 1.0:
            img = img.copy()
            img.set_alpha(int(255 * clamp01(alpha)))
        c.blit(img, r)
        return r

    def glow_surf(self, radius, color):
        rq = max(8, int(radius) // 8 * 8)
        key = (rq, color)
        g = self._glows.get(key)
        if g is None:
            g = pygame.Surface((rq * 2, rq * 2))
            steps = min(36, max(8, rq // 3))
            for i in range(steps):
                f = (i / steps) ** 2.2
                rr = int(rq * (1 - i / steps))
                pygame.draw.circle(g, tuple(int(ch * f) for ch in color), (rq, rq), rr)
            self._glows[key] = g
        return g

    def add_glow(self, c, center, radius, color, strength=1.0):
        g = self.glow_surf(radius, color)
        if strength < 0.99:
            g = g.copy()
            g.fill(tuple(int(255 * clamp01(strength)) for _ in range(3)), special_flags=pygame.BLEND_RGB_MULT)
        c.blit(g, g.get_rect(center=(int(center[0]), int(center[1]))), special_flags=pygame.BLEND_RGB_ADD)

    def dim(self, c, alpha):
        if alpha <= 0:
            return
        key = ("dim", c.get_size())
        s = self._overlay_cache.get(key)
        if s is None:
            s = pygame.Surface(c.get_size())
            s.fill((8, 2, 4))
            self._overlay_cache[key] = s
        s.set_alpha(int(alpha))
        c.blit(s, (0, 0))

    def vignette(self, c):
        key = ("vig", c.get_size())
        s = self._overlay_cache.get(key)
        if s is None:
            sm = pygame.Surface((48, 30), pygame.SRCALPHA)
            for y in range(30):
                for x in range(48):
                    d = math.hypot((x / 47 - 0.5) * 1.25, (y / 29 - 0.5))
                    sm.set_at((x, y), (6, 1, 3, int(210 * clamp01((d - 0.35) / 0.5))))
            s = pygame.transform.smoothscale(sm, c.get_size())
            self._overlay_cache[key] = s
        c.blit(s, (0, 0))

    def hud_bg(self, c):
        key = ("hud", c.get_size(), self.hud_h)
        s = self._overlay_cache.get(key)
        if s is None:
            hh = int(self.hud_h * 1.2)
            s = pygame.Surface((c.get_width(), hh), pygame.SRCALPHA)
            for y in range(hh):
                a = int(215 * (1 - y / hh) ** 1.3)
                pygame.draw.line(s, (8, 2, 4, a), (0, y), (c.get_width(), y))
            self._overlay_cache[key] = s
        c.blit(s, (0, 0))

    def pill(self, c, s, size, color, center, fill=(16, 8, 12)):
        img = self.font("instr", size).render(s, True, color)
        r = pygame.Rect(0, 0, img.get_width() + int(size * 1.6), int(size * 1.9))
        r.center = (int(center[0]), int(center[1]))
        bg = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(bg, (*fill, 215), bg.get_rect(), border_radius=r.h // 2)
        c.blit(bg, r)
        pygame.draw.rect(c, color, r, max(2, int(size) // 14), border_radius=r.h // 2)
        c.blit(img, img.get_rect(center=r.center))
        return r

    def ribbon(self, c, cy, height, fill, edge, progress=1.0):
        x = int((1 - ease_out_cubic(progress)) * -self.w)
        h = int(height)
        top = int(cy - h / 2)
        e = max(3, h // 44)
        s = pygame.Surface((self.w, h), pygame.SRCALPHA)
        s.fill((*fill, 232))
        c.blit(s, (x, top))
        pygame.draw.rect(c, edge, (x, top, self.w, e))
        pygame.draw.rect(c, edge, (x, top + h - e, self.w, e))

    def ring(self, c, center, radius, frac, width, color, track=(60, 34, 40)):
        pygame.draw.circle(c, track, (int(center[0]), int(center[1])), int(radius), int(width))
        n = int(90 * clamp01(frac))
        for i in range(n + 1):
            a = -math.pi / 2 + TAU * i / 90
            pygame.draw.circle(c, color, (int(center[0] + radius * math.cos(a)),
                                          int(center[1] + radius * math.sin(a))), max(2, int(width // 2)))

    def heart(self, c, cx, cy, r, color):
        pygame.draw.circle(c, color, (cx - r // 2, cy - r // 4), r // 2 + 1)
        pygame.draw.circle(c, color, (cx + r // 2, cy - r // 4), r // 2 + 1)
        pygame.draw.polygon(c, color, [(cx - r + 1, cy - r // 5), (cx + r - 1, cy - r // 5), (cx, cy + r)])

    def set_state(self, s):
        self.state = s
        self.state_t = 0.0
        self.last_tick = None
        if s == "film":
            self.film_hits = set()
        if s == "intro":
            self.sfx.play("ready")

    def load_scores(self):
        try:
            with open(SCORE_FILE, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return []

    def save_score(self, entry):
        self.scores.append(entry)
        self.scores = sorted(self.scores, key=lambda e: e["score"], reverse=True)[:5]
        try:
            with open(SCORE_FILE, "w", encoding="utf-8") as fh:
                json.dump(self.scores, fh, indent=2)
        except Exception:
            pass

    def countdown_tick(self, remaining):
        n = math.ceil(remaining)
        if n != self.last_tick:
            self.last_tick = n
            if 0 < n <= 3:
                self.sfx.play("tick")

    # ------------------------------- lava -------------------------------
    def _lava_layer(self, size, k, ph, ramp_scale):
        N = 128
        ramp = []
        for i in range(256):
            h = i / 255
            if h < 0.35:
                col = mix((28, 4, 6), (130, 22, 4), h / 0.35)
            elif h < 0.7:
                col = mix((130, 22, 4), (255, 100, 8), (h - 0.35) / 0.35)
            else:
                col = mix((255, 100, 8), (255, 226, 120), (h - 0.7) / 0.3)
            ramp.append(tuple(int(ch * ramp_scale) for ch in col))
        buf = bytearray()
        for y in range(N):
            v = y / N
            for x in range(N):
                u = x / N
                wu = u + 0.07 * math.sin(TAU * (2 * v + ph)) + 0.04 * math.sin(TAU * (3 * v + u + ph * 2))
                wv = v + 0.07 * math.sin(TAU * (2 * u + ph * 1.7)) + 0.04 * math.sin(TAU * (3 * u - v + ph))
                n = math.sin(TAU * k * wu) * math.sin(TAU * k * wv)
                crack = (1 - abs(n)) ** 4
                hh = 0.16 + 0.78 * crack + 0.10 * math.sin(TAU * (5 * u + 4 * v + ph))
                buf += bytes(ramp[int(255 * clamp01(hh))])
        img = pygame.image.frombuffer(bytes(buf), (N, N), "RGB")
        return pygame.transform.smoothscale(img, size).convert()

    def draw_lava(self, c, dim=0):
        size = c.get_size()
        if self._lava_size != size:
            self._lava = (self._lava_layer(size, 3, 0.13, 1.0), self._lava_layer(size, 4, 0.61, 0.4))
            self._lava_size = size
        a, b = self._lava
        w, h = size
        ox, oy = int(self.t * 13) % w, int(self.t * 8) % h
        for dx in (ox - w, ox):
            for dy in (oy - h, oy):
                c.blit(a, (dx, dy))
        bx, by = int(-self.t * 9) % w, int(self.t * 11) % h
        for dx in (bx - w, bx):
            for dy in (by - h, by):
                c.blit(b, (dx, dy), special_flags=pygame.BLEND_RGB_ADD)
        self.dim(c, dim)

    # ------------------------------ layout ------------------------------
    def compute_layout(self, w, h):
        self.w, self.h = w, h
        self.hud_h = int(h * 0.15)
        aw = w * 0.97
        ah = h - self.hud_h - h * 0.03
        n = self.rows + STRIP_FRAC
        if HORIZONTAL:
            along, across = aw / n, ah / COLS
        else:
            along, across = ah / n, aw / COLS
        if SQUARE_TILES:
            along = across = min(along, across)
        self.along, self.across = along, across
        self.strip = along * STRIP_FRAC
        self.len_total = along * n
        wid = across * COLS
        self.bw, self.bh = (self.len_total, wid) if HORIZONTAL else (wid, self.len_total)
        self.ox = (w - self.bw) / 2
        self.oy = self.hud_h + (ah - self.bh) / 2 + h * 0.01

    def uv_rect(self, u0, u1, v0, v1):
        if HORIZONTAL:
            x0, x1, y0, y1 = self.ox + u0, self.ox + u1, self.oy + v0, self.oy + v1
        else:
            x0, x1 = self.ox + v0, self.ox + v1
            y0, y1 = self.oy + self.bh - u1, self.oy + self.bh - u0
        x0, x1, y0, y1 = round(x0), round(x1), round(y0), round(y1)
        return pygame.Rect(x0, y0, x1 - x0, y1 - y0)

    def tile_rect(self, step, lane):
        if step < 0:
            u0, u1 = 0, self.strip
        else:
            u0 = self.strip + step * self.along
            u1 = u0 + self.along
        return self.uv_rect(u0, u1, lane * self.across, (lane + 1) * self.across)

    def cell_at(self, pos):
        if pos is None:
            return None
        x, y = pos[0] - self.ox, pos[1] - self.oy
        u, v = (x, y) if HORIZONTAL else (self.bh - y, x)
        if u < 0 or v < 0 or v >= self.across * COLS or u >= self.len_total:
            return None
        lane = int(v // self.across)
        step = -1 if u < self.strip else int((u - self.strip) // self.along)
        return (step, lane)

    # -------------------------- tracking (merge) --------------------------
    def refresh_tracking(self):
        pts = [(p[0] - self.view.x, p[1] - self.view.y) for p in self.tracker.get_points()]
        self.raw_pts = pts
        if not pts:
            self.pos = None
            return
        radius = max(30.0, FOOT_MERGE * min(self.along, self.across))
        clusters = merge_points(pts, radius)
        if len(clusters) == 1:
            best = clusters[0]
        else:       # several separate people/objects: follow the one nearest to the last position
            if self.last_pos:
                ref = self.last_pos
            else:
                ref = self.tile_rect(-1, 1).center if self.w > 1 else (0, 0)
            best = min(clusters, key=lambda q: (q[0] - ref[0]) ** 2 + (q[1] - ref[1]) ** 2)
        self.pos = (best[0], best[1])
        self.last_pos = self.pos

    def player_cell(self):
        return self.cell_at(self.pos)

    def avatar_pos(self):
        return self.frozen_pos if self.state == "lava" else self.pos

    # ----------------------------- game flow -----------------------------
    def new_game(self):
        self.sfx.play("select")
        n = self.cfg["players"]
        self.rows = self.cfg["steps"]
        self.players = [{"name": ("PLAYER" if n == 1 else f"P{i + 1}"),
                         "color": PLAYER_COLORS[i], "score": 0,
                         "lives": self.cfg["lives"], "alive": True} for i in range(n)]
        self.level = 1
        self.order = list(range(n))
        self.begin_turn()

    def begin_turn(self):
        self.cur = self.order.pop(0)
        self.preview_t, self.play_t = level_params(self.level)
        self.path = make_path(self.rows)
        self.next_row = 0
        self.cleared = {}
        self.dwell_cell, self.dwell = None, 0.0
        self.last_pos = None
        self.timeout = False
        self.turn_start_score = self.players[self.cur]["score"]
        self.set_state("intro")

    def end_turn(self, failed):
        p = self.players[self.cur]
        if failed:
            p["lives"] -= 1
            if p["lives"] <= 0:
                p["alive"] = False
        if self.order:
            self.begin_turn()
            return
        alive = [i for i, q in enumerate(self.players) if q["alive"]]
        multi = len(self.players) > 1
        if not alive or (multi and len(alive) <= 1):
            self.finish_game()
            return
        if multi or not failed:
            self.level += 1
        self.order = alive[:]
        self.begin_turn()

    def finish_game(self):
        best = max(self.players, key=lambda q: q["score"])
        self.save_score({"score": best["score"], "level": self.level,
                         "players": len(self.players),
                         "date": datetime.now().strftime("%Y-%m-%d %H:%M")})
        self.set_state("results")

    def commit(self, cell):
        row, lane = cell
        if lane == self.path[row]:
            self.cleared[row] = lane
            self.next_row += 1
            self.players[self.cur]["score"] += POINTS_PER_BOX
            self.sfx.play("step")
            r = self.tile_rect(row, lane)
            self.burst(r.centerx, r.centery, GOLD, 16)
            self.floaters.append({"x": r.centerx, "y": r.centery, "life": 1.0})
            self.ripples.append({"x": r.centerx, "y": r.centery, "t": 0.0, "color": GREEN})
            self.dwell_cell, self.dwell = None, 0.0
            if self.next_row >= self.rows:
                self.win()
        else:
            self.fail(cell)

    def fail(self, cell, timeout=False):
        self.lava_origin = cell
        self.timeout = timeout
        self.frozen_pos = self.avatar_pos() or (self.w // 2, self.h // 2)
        self.shake = 18
        self.flash = 1.0
        self.sfx.play("lava")
        self.set_state("lava")

    def win(self):
        self.sfx.play("win")
        for _ in range(7):
            self.burst(random.randint(int(self.w * 0.15), int(self.w * 0.85)),
                       random.randint(int(self.h * 0.25), int(self.h * 0.7)),
                       random.choice(PLAYER_COLORS + [GOLD]), 28, speed=380)
        self.set_state("win")

    def burst(self, x, y, color, n, speed=240):
        for _ in range(n):
            a = random.uniform(0, TAU)
            v = random.uniform(0.3, 1.0) * speed
            self.particles.append({"x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 80,
                                   "life": random.uniform(0.5, 1.2), "max": 1.2, "color": color,
                                   "size": random.randint(3, 7)})

    # ------------------------------- events -------------------------------
    def handle_event(self, e):
        if e.type == pygame.QUIT:
            pygame.quit()
            sys.exit()
        self.tracker.handle_event(e, self.screen.get_size())
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if self.state == "film":
                self.set_state("menu")
            elif self.state == "menu":
                self.menu_click(e.pos)
            elif self.state == "results":
                self.set_state("menu")
            return
        if e.type == pygame.MOUSEMOTION and self.state == "menu":
            p = (e.pos[0] - self.view.x, e.pos[1] - self.view.y)
            for i, r in enumerate(self.menu_rects):
                if r.collidepoint(p) and i != self.menu_idx:
                    self.menu_idx = i
                    self.sfx.play("move")
            return
        if e.type != pygame.KEYDOWN:
            return
        k = e.key
        if k == pygame.K_F11:
            self.fullscreen = not self.fullscreen
            self.apply_display()
            return
        if k == pygame.K_m:
            self.sfx.toggle_music()
            return
        if self.state == "film":
            self.set_state("menu")
            return
        if k == pygame.K_ESCAPE:
            if self.state == "menu":
                pygame.quit()
                sys.exit()
            self.set_state("menu")
            return
        if self.state == "menu":
            self.menu_key(k)
        elif self.state == "results":
            if k in (pygame.K_RETURN, pygame.K_SPACE):
                self.set_state("menu")
        elif self.state == "intro":
            if k in (pygame.K_SPACE, pygame.K_RETURN):
                self.set_state("preview")

    def menu_change(self, idx, d):
        c = self.cfg
        if idx == 0:
            c["players"] = max(1, min(MAX_PLAYERS, c["players"] + d))
        elif idx == 1:
            c["steps"] = max(MIN_STEPS, min(MAX_STEPS, c["steps"] + d))
        elif idx == 2:
            c["lives"] = max(1, min(3, c["lives"] + d))
        self.sfx.play("move")

    def menu_key(self, k):
        if k in (pygame.K_UP, pygame.K_w):
            self.menu_idx = (self.menu_idx - 1) % 4
            self.sfx.play("move")
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.menu_idx = (self.menu_idx + 1) % 4
            self.sfx.play("move")
        elif k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
            self.menu_change(self.menu_idx, -1 if k in (pygame.K_LEFT, pygame.K_a) else 1)
        elif k in (pygame.K_RETURN, pygame.K_SPACE):
            if self.menu_idx == 3:
                self.new_game()

    def menu_click(self, pos):
        p = (pos[0] - self.view.x, pos[1] - self.view.y)
        for i, r in enumerate(self.menu_rects):
            if r.collidepoint(p):
                self.menu_idx = i
                if i == 3:
                    self.new_game()
                else:
                    self.menu_change(i, -1 if p[0] < r.centerx else 1)
                return

    # ------------------------------- update -------------------------------
    def update(self, dt):
        self.t += dt
        self.state_t += dt
        self.shake = max(0.0, self.shake - dt * 30)
        self.flash = max(0.0, self.flash - dt * 1.6)
        self.sfx.update()
        self.refresh_tracking()
        for p in self.particles:
            p["life"] -= dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vy"] += 500 * dt
        self.particles = [p for p in self.particles if p["life"] > 0]
        for f in self.floaters:
            f["life"] -= dt
            f["y"] -= 80 * dt
        self.floaters = [f for f in self.floaters if f["life"] > 0]
        for r in self.ripples:
            r["t"] += dt
        self.ripples = [r for r in self.ripples if r["t"] < 0.9]
        self.update_embers(dt)

        s = self.state
        if s == "film":
            self.film_cues()
            if self.state_t > FILM_LENGTH:
                self.set_state("menu")
        elif s == "intro":
            rem = INTRO_SECONDS - self.state_t
            self.countdown_tick(rem)
            if rem <= 0:
                self.set_state("preview")
        elif s == "preview":
            rem = self.preview_t - self.state_t
            self.countdown_tick(rem)
            if rem <= 0:
                self.sfx.play("go")
                self.set_state("play")
        elif s == "play":
            self.update_play(dt)
        elif s == "lava":
            if self.state_t < 2.4:
                if random.random() < 0.7:
                    r = self.tile_rect(random.randrange(self.rows), random.randrange(COLS))
                    self.particles.append({"x": r.centerx + random.randint(-30, 30), "y": r.centery,
                                           "vx": random.uniform(-40, 40), "vy": random.uniform(-380, -150),
                                           "life": 0.9, "max": 1.1, "color": (255, random.randint(110, 220), 20),
                                           "size": random.randint(4, 8)})
                if self.t > self.next_bubble:
                    self.next_bubble = self.t + random.uniform(0.18, 0.4)
                    self.sfx.play("bubble")
            if self.state_t > 3.4:
                self.end_turn(True)
        elif s == "win":
            if self.state_t > 3.0:
                self.end_turn(False)
        elif s == "results":
            if self.state_t > RESULTS_SECONDS:
                self.set_state("menu")

    def update_play(self, dt):
        remaining = self.play_t - self.state_t
        self.countdown_tick(remaining)
        if remaining <= 0:
            self.fail((min(self.next_row, self.rows - 1), random.randrange(COLS)), timeout=True)
            return
        cell = self.player_cell()
        if cell == self.dwell_cell:
            self.dwell += dt
        else:
            self.dwell_cell, self.dwell = cell, 0.0
        if cell and cell[0] == self.next_row and self.dwell >= STAND_TIME:
            self.commit(cell)

    # ------------------------------- drawing -------------------------------
    def draw(self):
        sw, sh = self.screen.get_size()
        if sw * ASPECT[1] > sh * ASPECT[0]:
            h = sh
            w = h * ASPECT[0] // ASPECT[1]
        else:
            w = sw
            h = w * ASPECT[1] // ASPECT[0]
        self.view = pygame.Rect((sw - w) // 2, (sh - h) // 2, w, h)
        if self.canvas is None or self.canvas.get_size() != (w, h):
            self.canvas = pygame.Surface((w, h))
        c = self.canvas
        c.fill((0, 0, 0))

        if self.state == "film":
            self.draw_film(c)
        elif self.state == "menu":
            self.draw_lava(c, 170)
            self.draw_embers(c)
            self.vignette(c)
            self.draw_menu(c)
        elif self.state == "results":
            self.draw_lava(c, 190)
            self.draw_embers(c)
            self.vignette(c)
            self.draw_results(c)
        else:
            self.compute_layout(w, h)
            self.draw_lava(c, 60 if self.state != "lava" else 0)
            self.draw_board(c)
            self.draw_embers(c)
            self.draw_effects(c)
            self.draw_avatar(c)
            self.vignette(c)
            self.draw_hud(c)
            self.draw_overlay(c)
            if self.flash > 0:
                f = pygame.Surface((w, h))
                f.fill((255, 140, 60))
                f.set_alpha(int(150 * self.flash))
                c.blit(f, (0, 0))

        sx = sy = 0
        if self.shake > 0.5:
            sx, sy = random.uniform(-self.shake, self.shake), random.uniform(-self.shake, self.shake)
        self.screen.fill((0, 0, 0))
        self.screen.blit(c, (self.view.x + int(sx), self.view.y + int(sy)))
        pygame.display.flip()

    def revealed_steps(self):
        if self.level < REVEAL_FROM_LEVEL:
            return self.rows
        frac = min(1.0, self.state_t / (self.preview_t * 0.8))
        return min(self.rows, int(frac * self.rows) + 1)

    def flood(self, step, lane):
        d = math.hypot(step - self.lava_origin[0], lane - self.lava_origin[1])
        return clamp01((self.state_t * 6 - d) / 1.2)

    def lava_rgb(self, step, lane):
        wave = 0.5 + 0.5 * math.sin(self.t * 5 + step * 1.3 + lane * 0.9)
        return (255, int(70 + 130 * wave), 10)

    def draw_tile(self, c, r, fill, rim, gap, glow=None, glow_k=0.6):
        r2 = r.inflate(-2 * gap, -2 * gap)
        rad = max(4, int(min(r2.w, r2.h) * 0.12))
        if glow:
            self.add_glow(c, r2.center, max(r2.w, r2.h) * 0.75, glow, glow_k)
        pygame.draw.rect(c, DARK, r2.move(0, max(2, gap // 2)), border_radius=rad)
        pygame.draw.rect(c, fill, r2, border_radius=rad)
        hi = mix(fill, (255, 255, 255), 0.07)
        top = pygame.Rect(r2.x + 2, r2.y + 2, r2.w - 4, max(2, r2.h // 2 - 2))
        pygame.draw.rect(c, hi, top, border_top_left_radius=rad - 1, border_top_right_radius=rad - 1)
        pygame.draw.rect(c, rim, r2, max(2, gap // 2), border_radius=rad)
        return r2

    def draw_board(self, c):
        s = self.state
        gap = max(4, int(min(self.along, self.across) * 0.05))
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)
        revealed = self.revealed_steps() if s == "preview" else 0
        cur = self.player_cell() if s == "play" else None
        pts = []
        nums = []

        # start strip
        strip = self.uv_rect(0, self.strip, 0, self.across * COLS)
        fill, rim = GREEN_DK, GREEN
        if s == "win":
            fill = mix(fill, GREEN, clamp01(self.state_t * 4))
        if s == "lava":
            f = self.flood(-1, COLS / 2 - 0.5)
            fill = mix(fill, self.lava_rgb(-1, 1), f)
            rim = mix(rim, (255, 230, 90), f)
        r2 = strip.inflate(-2 * gap, -2 * gap)
        self.add_glow(c, r2.center, max(r2.w, r2.h) * 0.6, (20, 110, 60), 0.7)
        pygame.draw.rect(c, DARK, r2.move(0, gap // 2 + 1), border_radius=gap * 2)
        pygame.draw.rect(c, fill, r2, border_radius=gap * 2)
        pygame.draw.rect(c, rim, r2, max(2, gap // 2), border_radius=gap * 2)

        for step in range(self.rows):
            for lane in range(COLS):
                r = self.tile_rect(step, lane)
                fill, rim, num, glow = STONE, STONE_RIM, None, None
                if self.cleared.get(step) == lane:
                    fill, rim, glow = GREEN, (190, 255, 215), (30, 150, 80)
                elif s == "preview" and step < revealed and self.path[step] == lane:
                    fill, rim, num, glow = GOLD, (255, 250, 200), str(step + 1), (150, 100, 20)
                    pts.append(r.center)
                elif s == "play" and step == self.next_row:
                    fill, rim = STONE_HI, mix((170, 90, 40), GOLD, pulse)
                if s == "win":
                    fill = mix(fill, GREEN, clamp01(self.state_t * 4) * (0.7 + 0.3 * pulse))
                if s == "lava":
                    f = self.flood(step, lane)
                    if f > 0:
                        fill = mix(fill, self.lava_rgb(step, lane), f)
                        rim = mix(rim, (255, 235, 100), f)
                        glow = (200, 70, 10)
                r2 = self.draw_tile(c, r, fill, rim, gap, glow)
                if num:
                    nums.append((num, r2.center, min(r.w, r.h) * 0.42))

        if len(pts) >= 2:
            pygame.draw.lines(c, (120, 70, 14), False, pts, max(3, gap))
            for p in pts:
                pygame.draw.circle(c, (120, 70, 14), p, max(3, gap))
        for num, ctr, sz in nums:
            self.put(c, num, "score", sz, (70, 36, 6), ctr, outline=False)

        # next-step column: soft pulsing frame
        if s == "play" and self.next_row < self.rows:
            u0 = self.strip + self.next_row * self.along
            col_rect = self.uv_rect(u0, u0 + self.along, 0, self.across * COLS).inflate(-gap, -gap)
            pygame.draw.rect(c, mix((130, 70, 30), GOLD, pulse), col_rect, max(2, gap), border_radius=gap * 3)

        # foot progress on the slab
        if s == "play" and cur and cur[0] == self.next_row and self.dwell > 0:
            r = self.tile_rect(*cur).inflate(-2 * gap, -2 * gap)
            frac = min(1.0, self.dwell / STAND_TIME)
            inner = r.inflate(-int(r.w * (1 - frac)), -int(r.h * (1 - frac)))
            sf = pygame.Surface(inner.size, pygame.SRCALPHA)
            pygame.draw.rect(sf, (255, 240, 200, 150), sf.get_rect(), border_radius=max(3, inner.h // 8))
            c.blit(sf, inner)

        # after lava: reveal the safe path
        if s == "lava" and self.state_t > 1.8:
            for step in range(self.rows):
                r = self.tile_rect(step, self.path[step])
                pygame.draw.circle(c, CREAM, r.center, int(min(r.w, r.h) * 0.12))

    def draw_avatar(self, c):
        if self.state in ("intro", "preview"):
            return
        pos = self.avatar_pos()
        if not pos:
            return
        # raw dots (feet): faint rings, merged into one avatar
        if self.state == "play" and len(self.raw_pts) > 1:
            for p in self.raw_pts:
                pygame.draw.circle(c, (255, 255, 255), (int(p[0]), int(p[1])),
                                   max(4, int(min(self.along, self.across) * 0.06)), 2)
        color = self.players[self.cur]["color"]
        R = min(self.along, self.across) * 0.19
        if self.state == "lava":
            shrink = 1.0 - clamp01((self.state_t - 0.4) / 1.4)
            R *= shrink
            color = mix(color, (255, 120, 20), 1 - shrink)
        if R < 3:
            return
        pos = (int(pos[0]), int(pos[1]))
        self.add_glow(c, pos, R * 3.2, mix((0, 0, 0), color, 0.55), 0.9)
        pygame.draw.circle(c, DARK, (pos[0], pos[1] + int(R * 0.18)), int(R) + 4)
        pygame.draw.circle(c, color, pos, int(R))
        pygame.draw.circle(c, mix(color, (255, 255, 255), 0.55), (pos[0] - int(R * 0.25), pos[1] - int(R * 0.3)),
                           max(2, int(R * 0.34)))
        pygame.draw.circle(c, CREAM, pos, int(R), max(2, int(R // 7)))

    def draw_effects(self, c):
        for r in self.ripples:
            k = r["t"] / 0.9
            rad = int(min(self.along, self.across) * (0.2 + 0.7 * ease_out_cubic(k)))
            sz = rad * 2 + 10
            sf = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(sf, (*r["color"], int(230 * (1 - k))), (sz // 2, sz // 2), rad, max(2, int(6 * (1 - k))))
            c.blit(sf, (int(r["x"]) - sz // 2, int(r["y"]) - sz // 2))
        for p in self.particles:
            a = max(0.0, p["life"] / p["max"])
            x, y = int(p["x"]), int(p["y"])
            self.add_glow(c, (x, y), 14 + p["size"] * 2, mix((0, 0, 0), p["color"], 0.5 * a), 1.0)
            pygame.draw.circle(c, mix((40, 8, 4), p["color"], a + 0.2), (x, y), max(2, int(p["size"] * (0.4 + a))))
        for f in self.floaters:
            a = clamp01(f["life"] * 1.6)
            self.put(c, f"+{POINTS_PER_BOX}", "reward", self.across * 0.42, CREAM, (f["x"], f["y"]), alpha=a)

    def draw_hud(self, c):
        w, h = self.w, self.hud_h
        p = self.players[self.cur]
        s = self.state
        self.hud_bg(c)
        # player (left)
        self.add_glow(c, (int(w * 0.03), int(h * 0.36)), h * 0.5, mix((0, 0, 0), p["color"], 0.5), 0.8)
        pygame.draw.circle(c, p["color"], (int(w * 0.03), int(h * 0.36)), int(h * 0.15))
        pygame.draw.circle(c, CREAM, (int(w * 0.03), int(h * 0.36)), int(h * 0.15), 3)
        self.put(c, p["name"], "name", h * 0.4, p["color"], (int(w * 0.055), int(h * 0.34)), "midleft")
        r = self.put(c, f"LEVEL {self.level}", "instr", h * 0.17, (225, 215, 220),
                     (int(w * 0.055), int(h * 0.70)), "midleft", spacing=h * 0.03)
        for i in range(self.cfg["lives"]):
            col = (255, 70, 90) if i < p["lives"] else (80, 60, 70)
            self.heart(c, r.right + int(h * 0.3) + i * int(h * 0.3), int(h * 0.68), int(h * 0.1), col)

        # timer (centre)
        label, val, col, frac, scale = "", "", CREAM, 0.0, 1.0
        if s == "intro":
            rem = max(0.0, INTRO_SECONDS - self.state_t)
            label, val, col, frac = "GET READY", str(math.ceil(rem)), (225, 215, 225), rem / INTRO_SECONDS
        elif s == "preview":
            rem = max(0.0, self.preview_t - self.state_t)
            label, val, col, frac = "MEMORISE", str(math.ceil(rem)), (140, 230, 255), rem / self.preview_t
        elif s == "play":
            rem = max(0.0, self.play_t - self.state_t)
            frac = rem / self.play_t
            col = CREAM if frac > 0.25 else (255, 90, 70)
            label, val = "CROSS", str(math.ceil(rem))
            if rem <= 10:
                scale = 1.0 + 0.18 * (rem - math.floor(rem))
        elif s == "lava":
            label, col = ("OUT OF TIME" if self.timeout else "WRONG SLAB"), (255, 140, 80)
        elif s == "win":
            label, col = "WELL DONE", (110, 255, 160)
        if label:
            self.put(c, label, "instr", h * 0.15, col, (w // 2, int(h * 0.17)), spacing=h * 0.04)
        if val:
            self.put(c, val, "score", h * 0.5, col, (w // 2, int(h * 0.6)), scale=scale)

        # score (right)
        self.put(c, str(p["score"]), "score", h * 0.48, CREAM, (int(w * 0.97), int(h * 0.36)), "midright")
        self.put(c, "POINTS", "instr", h * 0.15, (225, 215, 220), (int(w * 0.97), int(h * 0.74)),
                 "midright", spacing=h * 0.03)

        # slim timer bar
        bar_h = max(4, int(h * 0.05))
        y = h - bar_h
        pygame.draw.rect(c, (40, 14, 18), (0, y, w, bar_h))
        if frac > 0:
            bc = (120, 220, 255) if s in ("preview", "intro") else (
                (70, 225, 120) if frac > 0.5 else (255, 190, 50) if frac > 0.25 else (255, 70, 60))
            pygame.draw.rect(c, bc, (0, y, int(w * frac), bar_h))
            self.add_glow(c, (int(w * frac), y + bar_h // 2), h * 0.25, mix((0, 0, 0), bc, 0.6), 0.8)

    def draw_overlay(self, c):
        s, t = self.state, self.state_t
        cx, cy = int(self.ox + self.bw / 2), int(self.oy + self.bh / 2)
        B = int(min(self.bh, self.bw) * 0.2)
        p = self.players[self.cur]

        if s == "intro":
            a = ease_out_cubic(t / 0.45)
            dy = int((1 - a) * B * 0.5)
            panel = pygame.Surface((int(self.bw), int(self.bh)), pygame.SRCALPHA)
            panel.fill((10, 3, 6, 224))
            c.blit(panel, (int(self.ox), int(self.oy)))
            self.put(c, f"LEVEL {self.level}", "instr", B * 0.42, GOLD, (cx, cy - int(B * 1.8) + dy),
                     spacing=B * 0.25, alpha=a)
            self.put(c, p["name"], "name", B * 1.2, p["color"], (cx, cy - int(B * 1.0) + dy),
                     spacing=B * 0.04, alpha=a)
            self.put(c, "Stand on the green strip", "instr", B * 0.36, CREAM, (cx, cy - int(B * 0.2) + dy), alpha=a)
            if a > 0.5:
                self.pill(c, f"Memorise  {self.preview_t}s", B * 0.3, (140, 230, 255),
                          (cx - int(B * 2.0), cy + int(B * 0.55)))
                self.pill(c, f"Cross  {self.play_t}s", B * 0.3, (110, 255, 160),
                          (cx + int(B * 2.0), cy + int(B * 0.55)))
            rem = max(0.0, INTRO_SECONDS - t)
            self.ring(c, (cx, cy + int(B * 1.55)), B * 0.5, rem / INTRO_SECONDS, max(5, int(B * 0.09)), GOLD)
            self.put(c, str(math.ceil(rem)), "score", B * 0.6, CREAM, (cx, cy + int(B * 1.55)))
            if self.level >= REVEAL_FROM_LEVEL:
                self.pill(c, "Reveal mode - the path appears step by step", B * 0.22, (255, 130, 120),
                          (cx, int(self.oy + self.bh - B * 0.3)))

        elif s == "play" and t < 1.1:
            sc = lerp(0.5, 1.2, ease_out_cubic(t / 0.5))
            al = 1.0 - clamp01((t - 0.55) / 0.5)
            self.put(c, "GO!", "reward", B * 2.0, (140, 255, 170), (cx, cy), spacing=B * 0.05,
                     alpha=al, scale=sc, glow=(30, 140, 70))

        elif s == "lava" and t > 0.5:
            pr = (t - 0.5) / 0.35
            self.ribbon(c, cy, B * 2.9, (30, 4, 2), (255, 150, 40), pr)
            if pr >= 0.6:
                a = clamp01((pr - 0.6) / 0.4)
                jit = int(max(0.0, 1 - (t - 0.9)) * B * 0.05)
                title = "TIME'S UP!" if self.timeout else "LAVA!"
                self.put(c, title, "reward", B * 1.55, CREAM,
                         (cx + random.randint(-jit, jit), cy - int(B * 0.55)), spacing=B * 0.06,
                         alpha=a, glow=(190, 60, 10))
                self.put(c, "You ran out of time" if self.timeout else "That was the wrong slab", "instr",
                         B * 0.34, (255, 200, 130), (cx, cy + int(B * 0.35)), alpha=a)
                left = p["lives"] - 1
                msg = f"{p['name']} is out" if left <= 0 else f"{left} {'life' if left == 1 else 'lives'} left"
                if a > 0.6:
                    self.pill(c, msg, B * 0.3, (255, 110, 100), (cx, cy + int(B * 1.0)), fill=(40, 6, 6))

        elif s == "win" and t > 0.3:
            pr = (t - 0.3) / 0.35
            self.ribbon(c, cy, B * 2.9, (4, 40, 20), (130, 255, 170), pr)
            if pr >= 0.6:
                a = clamp01((pr - 0.6) / 0.4)
                gained = p["score"] - self.turn_start_score
                shown = int(gained * ease_out_cubic((t - 0.8) / 0.8))
                self.put(c, "LEVEL CLEAR", "reward", B * 1.4, CREAM, (cx, cy - int(B * 0.6)),
                         spacing=B * 0.05, alpha=a, glow=(30, 150, 80))
                self.put(c, f"+{shown} POINTS", "reward", B * 0.75, GOLD, (cx, cy + int(B * 0.4)), alpha=a)
                if a > 0.6:
                    self.pill(c, f"Total  {p['score']}", B * 0.3, (200, 255, 215),
                              (cx, cy + int(B * 1.1)), fill=(0, 30, 12))

    def draw_menu(self, c):
        w, h = c.get_size()
        cx = w // 2
        pulse = 0.5 + 0.5 * math.sin(self.t * 2.2)
        self.put(c, "LAVA BRIDGE", "title", h * 0.17, mix((255, 150, 40), (255, 215, 110), pulse),
                 (cx, int(h * 0.2)), spacing=h * 0.006, glow=(170, 55, 8))
        self.put(c, "interactive floor game", "instr", h * 0.032, (230, 200, 185), (cx, int(h * 0.325)),
                 spacing=h * 0.008, outline=False, alpha=0.8)
        cfg = self.cfg
        n = cfg["players"]
        items = [("PLAYERS", f"{n}" + ("  solo" if n == 1 else "")),
                 ("STEPS TO CROSS", str(cfg["steps"])),
                 ("LIVES", str(cfg["lives"]))]
        y0, gap = int(h * 0.45), int(h * 0.105)
        self.menu_rects = []
        rw, rh = int(w * 0.42), int(h * 0.085)
        for i, (k, v) in enumerate(items):
            sel = i == self.menu_idx
            cy = y0 + i * gap
            r = pygame.Rect(0, 0, rw, rh)
            r.center = (cx, cy)
            self.menu_rects.append(r)
            if sel:
                bg = pygame.Surface(r.size, pygame.SRCALPHA)
                pygame.draw.rect(bg, (30, 8, 8, 170), bg.get_rect(), border_radius=rh // 2)
                c.blit(bg, r)
                pygame.draw.rect(c, mix((150, 60, 20), (255, 150, 50), pulse), r, 2, border_radius=rh // 2)
            col = CREAM if sel else (205, 175, 165)
            self.put(c, k, "menu", h * 0.04, col, (r.x + int(rh * 0.6), cy), "midleft")
            val = f"<  {v}  >" if sel else v
            self.put(c, val, "menu", h * 0.04, GOLD if sel else col, (r.right - int(rh * 0.6), cy), "midright")
        # start button
        sel = self.menu_idx == 3
        r = pygame.Rect(0, 0, int(w * 0.25), int(h * 0.09))
        r.center = (cx, y0 + 3 * gap + int(h * 0.025))
        self.menu_rects.append(r)
        k = 1.0 + (0.035 * pulse if sel else 0.0)
        r = r.inflate(int(r.w * (k - 1)), int(r.h * (k - 1)))
        self.add_glow(c, r.center, r.w * 0.6, (210, 70, 10) if sel else (90, 30, 6), 0.9 if sel else 0.6)
        btn = pygame.Surface(r.size, pygame.SRCALPHA)
        for x in range(r.w):
            col = mix((255, 90, 20), (255, 180, 40), x / r.w) if sel else mix((150, 60, 24), (190, 110, 30), x / r.w)
            pygame.draw.line(btn, col, (x, 0), (x, r.h))
        mask = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=r.h // 2)
        btn.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        c.blit(btn, r)
        self.put(c, "START", "menu", h * 0.05, (255, 250, 240) if sel else (235, 215, 200), r.center,
                 spacing=h * 0.008)
        if self.scores:
            top = self.scores[0]
            self.put(c, f"BEST  {top['score']}", "score", h * 0.03, (255, 205, 110), (cx, int(h * 0.93)),
                     outline=False, alpha=0.85)

    def draw_results(self, c):
        w, h = c.get_size()
        t = self.state_t
        multi = len(self.players) > 1
        ranking = sorted(self.players, key=lambda p: p["score"], reverse=True)
        top = ranking[0]
        if multi:
            self.put(c, "WINNER", "instr", h * 0.04, GOLD, (w // 2, int(h * 0.1)), spacing=h * 0.015)
            self.put(c, top["name"], "name", h * 0.16, top["color"], (w // 2, int(h * 0.23)),
                     glow=mix((0, 0, 0), top["color"], 0.4))
        else:
            self.put(c, "GAME OVER", "reward", h * 0.13, CREAM, (w // 2, int(h * 0.2)), glow=(170, 55, 8))
            self.put(c, f"{top['score']}", "score", h * 0.14, GOLD, (w // 2, int(h * 0.42)))
            self.put(c, "FINAL SCORE", "instr", h * 0.03, (225, 205, 195), (w // 2, int(h * 0.54)),
                     spacing=h * 0.012, outline=False)
        self.put(c, f"Reached level {self.level}", "instr", h * 0.032, (225, 205, 195),
                 (w // 2, int(h * (0.36 if multi else 0.64))), outline=False)
        if multi:
            medals = [(255, 214, 70), (205, 210, 222), (205, 127, 50)]
            for i, p in enumerate(ranking):
                a = ease_out_cubic((t - 0.15 * i) / 0.4)
                if a <= 0:
                    continue
                cw, ch = int(w * 0.46), int(h * 0.075)
                x = (w - cw) // 2 + int((1 - a) * w * 0.3)
                y = int(h * 0.46) + i * int(h * 0.088)
                bg = pygame.Surface((cw, ch), pygame.SRCALPHA)
                pygame.draw.rect(bg, (24, 6, 8, 190), bg.get_rect(), border_radius=ch // 2)
                c.blit(bg, (x, y))
                pygame.draw.rect(c, p["color"], (x, y, cw, ch), 3, border_radius=ch // 2)
                medal = medals[i] if i < 3 else (130, 110, 120)
                pygame.draw.circle(c, medal, (x + ch // 2, y + ch // 2), int(ch * 0.34))
                self.put(c, str(i + 1), "score", ch * 0.38, (30, 12, 8), (x + ch // 2, y + ch // 2), outline=False)
                self.put(c, p["name"], "name", ch * 0.5, p["color"], (x + int(ch * 1.05), y + ch // 2), "midleft")
                self.put(c, f"{p['score']}", "score", ch * 0.45, CREAM, (x + cw - int(ch * 0.6), y + ch // 2), "midright")

    # ======================== OPENING CINEMATIC ========================
    def update_embers(self, dt):
        while len(self.embers) < 70:
            y = random.uniform(0, 1.1) if not self._ember_init else 1.05
            self.embers.append([random.random(), y, random.uniform(0.04, 0.15),
                                random.randint(2, 4), random.uniform(0, 6.28)])
        self._ember_init = True
        for e in self.embers:
            e[1] -= e[2] * dt
            e[0] += math.sin(self.t * 1.3 + e[4]) * 0.02 * dt
        self.embers = [e for e in self.embers if e[1] > -0.05]

    def draw_embers(self, c, alpha=1.0):
        w, h = c.get_size()
        for x, y, v, size, ph in self.embers:
            tw = 0.5 + 0.5 * math.sin(self.t * 3 + ph)
            a = alpha * (0.35 + 0.65 * tw) * clamp01(1.3 - y * 0.8)
            px, py = int(x * w), int(y * h)
            self.add_glow(c, (px, py), 9 + size * 3, (255, 130, 40), 0.55 * a)
            pygame.draw.circle(c, mix((60, 10, 4), (255, 200 + int(40 * tw), 110), a), (px, py), max(1, size - 1))

    def film_cues(self):
        t = self.state_t + FILM_SHIFT
        cues = [(6.1 + 0.3 * k, "step", 0) for k in range(1, 6)]
        cues += [(7.95, "lava", 16), (8.6, "boom", 26)]
        for i, (ct, snd, shake) in enumerate(cues):
            if t >= ct and i not in self.film_hits:
                self.film_hits.add(i)
                self.sfx.play(snd)
                self.shake = max(self.shake, shake)

    def draw_film(self, c):
        w, h = c.get_size()
        tr = self.state_t
        t = tr + FILM_SHIFT
        cx, cy = w // 2, h // 2
        warm = clamp01((t - 7.8) / 1.5) * (1 - 0.35 * clamp01((t - 10.0) / 2.0))
        bg = (8, 4, 10)
        c.fill(bg)
        if warm > 0:
            self.draw_lava(c, int(255 * (1 - 0.85 * warm)))
        self.draw_embers(c, 0.4 + 0.6 * warm)
        if 4.9 <= t < 9.8:
            vis = clamp01((t - 4.9) / 0.6) * (1 - ease_in_out((t - 9.0) / 0.8))
            self.draw_film_board(c, t, vis, bg)
        if t >= 8.6:
            p = ease_out_cubic((t - 8.6) / 0.55)
            size = int(h * 0.19)
            scale = lerp(1.5, 1.0, p)
            self.put(c, "LAVA BRIDGE", "title", size, (255, 226, 150), (cx, cy - int(h * 0.05)),
                     spacing=size * 0.02, alpha=p, scale=scale, glow=(255, 100, 20))
            if t >= 9.2:
                lw = int(w * 0.4 * ease_out_cubic((t - 9.2) / 0.8))
                y = cy + int(h * 0.075)
                pygame.draw.line(c, (255, 140, 40), (cx - lw // 2, y), (cx + lw // 2, y), 3)
            if t >= 9.6:
                a = ease_in_out((t - 9.6) / 0.7)
                self.put(c, "interactive floor game", "instr", h * 0.034, (255, 215, 180),
                         (cx, cy + int(h * 0.14)), spacing=h * 0.01, alpha=a, outline=False)
            if t >= 10.8:
                blink = 0.55 + 0.45 * math.sin(t * 4)
                self.put(c, "press any key", "instr", h * 0.028, (255, 255, 255), (cx, int(h * 0.82)),
                         alpha=blink * 0.8, outline=False)
        if 8.6 <= t < 9.15:
            fl = pygame.Surface((w, h))
            fl.fill((255, 245, 225))
            fl.set_alpha(int(235 * (1 - (t - 8.6) / 0.55)))
            c.blit(fl, (0, 0))
        bars = int(h * 0.09 * ease_in_out((tr - 0.2) / 1.0))
        if bars > 0:
            pygame.draw.rect(c, (0, 0, 0), (0, 0, w, bars))
            pygame.draw.rect(c, (0, 0, 0), (0, h - bars, w, bars))
        fade = max(1 - clamp01(tr / 0.8), clamp01((tr - (FILM_LENGTH - 0.8)) / 0.8))
        if fade > 0:
            f = pygame.Surface((w, h))
            f.set_alpha(int(255 * fade))
            c.blit(f, (0, 0))

    def draw_film_board(self, c, t, vis, bg):
        if vis <= 0:
            return
        w, h = c.get_size()
        steps = 6
        T = min(w * 0.8 / (steps + STRIP_FRAC), h * 0.46 / COLS)
        sw = T * STRIP_FRAC
        x0 = w / 2 - (sw + steps * T) / 2
        y0 = h / 2 - T * COLS / 2 + h * 0.02
        cells = [(-1, 1), (0, 1), (1, 2), (2, 2), (3, 3), (4, 3), (5, 2)]
        hop0, hop, lava_t = 6.1, 0.3, 7.95
        gap = max(2, int(T / 26))

        def land(k):
            return hop0 + k * hop

        def centre(cell):
            s, lane = cell
            cx = x0 + sw / 2 if s < 0 else x0 + sw + s * T + T / 2
            return (cx, y0 + lane * T + T / 2)

        def lava_fx(fill, rim, step, lane):
            if t < lava_t:
                return fill, rim
            d = math.hypot(step - cells[6][0], lane - cells[6][1])
            f = clamp01(((t - lava_t) * 6 - d) / 1.2)
            if f > 0:
                wave = 0.5 + 0.5 * math.sin(t * 5 + step * 1.3 + lane * 0.9)
                fill = mix(fill, (255, int(70 + 130 * wave), 10), f)
                rim = mix(rim, (255, 235, 100), f)
            return fill, rim

        pstrip = ease_out_cubic((t - 5.0) / 0.5)
        if pstrip > 0:
            fill, rim = lava_fx(GREEN_DK, GREEN, -1, 1.5)
            r = pygame.Rect(round(x0), round(y0), round(sw), round(T * COLS)).inflate(-2 * gap, -2 * gap)
            pygame.draw.rect(c, mix(bg, fill, vis * pstrip), r, border_radius=gap * 2)
            pygame.draw.rect(c, mix(bg, rim, vis * pstrip), r, max(2, gap // 2), border_radius=gap * 2)

        for step in range(steps):
            for lane in range(COLS):
                p = ease_out_cubic((t - (5.1 + step * 0.08 + lane * 0.04)) / 0.5)
                if p <= 0:
                    continue
                fill, rim = STONE, STONE_RIM
                for k in range(1, 6):
                    if cells[k] == (step, lane) and t >= land(k):
                        fill, rim = GREEN, (190, 255, 215)
                if cells[6] == (step, lane) and land(6) <= t < lava_t + 0.3:
                    fill = (230, 40, 30)
                fill, rim = lava_fx(fill, rim, step, lane)
                left, right = round(x0 + sw + step * T), round(x0 + sw + (step + 1) * T)
                top, bottom = round(y0 + lane * T), round(y0 + (lane + 1) * T)
                r = pygame.Rect(left, top, right - left, bottom - top).inflate(-2 * gap, -2 * gap)
                rad = max(4, int(min(r.w, r.h) * 0.12))
                pygame.draw.rect(c, mix(bg, fill, vis * p), r, border_radius=rad)
                pygame.draw.rect(c, mix(bg, rim, vis * p), r, max(2, gap // 2), border_radius=rad)

        if t >= 5.8:
            k = int((t - hop0) // hop) if t >= hop0 else -1
            if k < 0:
                px, py = centre(cells[0])
            elif k >= 6:
                px, py = centre(cells[6])
            else:
                u = (t - hop0 - k * hop) / hop
                a, b = centre(cells[k]), centre(cells[k + 1])
                px = lerp(a[0], b[0], u)
                py = lerp(a[1], b[1], u) - math.sin(math.pi * u) * T * 0.5
            R = T * 0.2 * clamp01((t - 5.8) / 0.4)
            if t >= lava_t:
                R *= 1 - clamp01((t - lava_t - 0.3) / 0.9)
            if R > 2:
                col = mix((96, 180, 255), (255, 120, 20), clamp01((t - lava_t) / 1.0))
                pos = (int(px), int(py))
                self.add_glow(c, pos, R * 3, mix((0, 0, 0), col, 0.5 * vis), 0.9)
                pygame.draw.circle(c, mix(bg, col, vis), pos, int(R))
                pygame.draw.circle(c, mix(bg, CREAM, vis), pos, int(R), max(2, int(R // 6)))

    # -------------------------------- loop --------------------------------
    def run(self):
        while True:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()


def main():
    global FULLSCREEN, HORIZONTAL, MUSIC
    if "--fullscreen" in sys.argv:
        FULLSCREEN = True
    if "--vertical" in sys.argv:
        HORIZONTAL = False
    if "--no-music" in sys.argv:
        MUSIC = False
    game = Game()
    if "--skip-intro" in sys.argv:
        game.set_state("menu")
    game.run()


if __name__ == "__main__":
    main()
