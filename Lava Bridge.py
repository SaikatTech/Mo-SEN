#!/usr/bin/env python3
"""
LAVA BRIDGE  -  projector / interactive-floor edition  (Python + pygame)

Install :  pip install pygame
Run     :  python lava_bridge.py --fullscreen
           python lava_bridge.py --vertical      (path runs bottom -> top)
           python lava_bridge.py --skip-intro

The game
--------
* A green START strip, then a bridge of connected boxes: 4 boxes per step,
  only ONE of them is safe.  Safe boxes always touch the previous safe box
  (same lane or the next lane over), so you can simply walk the path.
* The safe path is shown on the floor for a few seconds - memorise it.
* Then the floor goes blue and the timer starts.  Walk the path:
    safe box  -> turns GREEN, +10 points
    wrong box -> the whole floor floods with LAVA and you lose a life
    time out  -> lava as well
* Step on the LAST box and the level is complete.
* Multiplayer: players go one by one; every level the preview time and the
  crossing time get shorter.  From level 4 the path appears step by step.

Input
-----
Floor mode (default): the player is wherever `Tracker.get_position()` says.
   Out of the box that is the MOUSE POINTER (handy for testing / touch floors).
   Plug in your camera / depth sensor / pressure mat there.
Keyboard mode (menu): arrow keys / WASD.
The operator only needs the keyboard for the menu.  F11 fullscreen, ESC menu/quit.
Any key skips the opening film.
"""
import array
import json
import math
import os
import random
import sys
from datetime import datetime

import pygame

# =============================== SETTINGS ===============================
COLS = 4                    # boxes per step (only ONE is safe)
DEFAULT_STEPS = 7
MIN_STEPS, MAX_STEPS = 4, 12
POINTS_PER_BOX = 10

START_PREVIEW, PREVIEW_STEP, MIN_PREVIEW = 10, 1, 3     # seconds
START_PLAY, PLAY_STEP, MIN_PLAY = 60, 5, 15             # seconds
REVEAL_FROM_LEVEL = 4       # from this level the path appears step by step
INTRO_SECONDS = 5           # "get ready" before every turn
STAND_TIME = 0.35           # seconds a foot must stay on a box (floor mode)
MAX_PLAYERS = 6
RESULTS_SECONDS = 12        # results screen, then back to the menu
FILM_LENGTH = 9.0           # opening film (any key skips)
FILM_SHIFT = 4.0            # internal: film timeline offset

STRIP_FRAC = 0.6            # width of the green start strip, in box-lengths
SQUARE_TILES = False        # False: boxes stretch to fill the projected area
HORIZONTAL = True           # True: start on the left; --vertical: start at the bottom
FULLSCREEN = False
DEFAULT_INPUT = "mouse"     # "mouse" (floor tracker) or "keyboard"
ASPECT = (16, 10)           # the game always renders at this ratio (black bars if the screen differs)
WINDOW_SIZE = (1280, 800)
SCORE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lava_bridge_scores.json")

# projector-friendly palette: saturated, high contrast, black = no light
BLUE = (25, 70, 175)
BLUE_HI = (45, 105, 225)
LINE = (215, 225, 255)
GREEN = (0, 200, 70)
YELLOW = (255, 225, 0)
PLAYER_COLORS = [(255, 90, 90), (90, 175, 255), (255, 214, 70),
                 (190, 125, 255), (80, 230, 165), (255, 150, 60)]


def level_params(level):
    """(preview_seconds, crossing_seconds) - gets harder every level."""
    return (max(MIN_PREVIEW, START_PREVIEW - (level - 1) * PREVIEW_STEP),
            max(MIN_PLAY, START_PLAY - (level - 1) * PLAY_STEP))


def make_path(rows):
    """One safe lane per step; each safe box touches the previous one."""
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


# ============================= FLOOR TRACKER =============================
class Tracker:
    """
    Where is the player standing?  Return (x, y) in SCREEN PIXELS, or None.

    Default = mouse pointer, so you can test without hardware.  For the real
    floor replace get_position() with your sensor data, e.g.
      - OpenCV person / blob tracking from an overhead camera
      - Kinect / RealSense depth blob
      - TUIO / OSC from a pressure mat or touch floor
    (map sensor coordinates to the projected screen area first).
    """

    def get_position(self):
        return pygame.mouse.get_pos()


# ================================ SOUND ==================================
class Sfx:
    SR = 22050

    def __init__(self):
        self.sounds = {}
        try:
            pygame.mixer.init(self.SR, -16, 1, 512, None, 0)
            self.sounds["step"] = self._seq([(660, 70), (990, 120)])
            self.sounds["tick"] = self._seq([(1200, 45)], 0.2)
            self.sounds["go"] = self._seq([(523, 90), (659, 90), (784, 90), (1046, 240)])
            self.sounds["win"] = self._seq([(523, 110), (659, 110), (784, 110), (1046, 110),
                                            (784, 110), (1318, 380)])
            self.sounds["lava"] = self._rumble(1000)
            self.sounds["shimmer"] = self._seq([(880, 110), (1175, 110), (1568, 160), (2093, 520)], 0.14)
            self.sounds["boom"] = self._boom(1200)
        except Exception:
            self.sounds = {}   # no audio device -> silent game

    def _seq(self, notes, vol=0.3):
        buf = array.array("h")
        for freq, ms in notes:
            n = int(self.SR * ms / 1000)
            for i in range(n):
                env = min(1.0, i / 200.0) * (1 - i / n)
                buf.append(int(32767 * vol * env * math.sin(2 * math.pi * freq * i / self.SR)))
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _rumble(self, ms, vol=0.35):
        n = int(self.SR * ms / 1000)
        buf = array.array("h")
        lp = 0.0
        for i in range(n):
            lp += (random.uniform(-1, 1) - lp) * 0.08
            env = (1 - i / n) ** 1.5
            tone = 0.5 * math.sin(2 * math.pi * (320 - 230 * i / n) * i / self.SR)
            buf.append(int(32767 * vol * env * max(-1.0, min(1.0, lp * 3 + tone))))
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _boom(self, ms, vol=0.55):
        n = int(self.SR * ms / 1000)
        buf = array.array("h")
        phase, lp = 0.0, 0.0
        for i in range(n):
            phase += 2 * math.pi * (140 - 105 * i / n) / self.SR
            lp += (random.uniform(-1, 1) - lp) * 0.05
            env = (1 - i / n) ** 2
            buf.append(int(32767 * vol * env * max(-1.0, min(1.0, math.sin(phase) * 0.9 + lp * 1.2))))
        return pygame.mixer.Sound(buffer=buf.tobytes())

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

        self.cfg = {"players": 1, "steps": DEFAULT_STEPS, "lives": 1, "input": DEFAULT_INPUT}
        self.menu_idx = 0
        self.state = "film"                 # opening film, then the menu
        self.state_t = 0.0
        self.t = 0.0
        self.shake = 0.0
        self.particles = []
        self.floaters = []
        self.embers = []
        self._ember_init = False
        self.film_hits = set()
        self._gkey = None
        self._gsurf = None
        self.last_tick = None
        self.scores = self.load_scores()

        self.rows = DEFAULT_STEPS
        self.players = []
        self.order = []
        self.cur = 0
        self.level = 1
        self.path = []
        self.next_row = 0
        self.cleared = {}
        self.cell = (-1, 1)
        self.dwell_cell = None
        self.dwell = 0.0
        self.preview_t, self.play_t = level_params(1)
        self.lava_origin = (0, 0)
        self.timeout = False
        self.frozen_pos = (0, 0)
        self.turn_start_score = 0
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

    def font(self, size, bold=True):
        key = (int(size), bold)
        if key not in self._fonts:
            self._fonts[key] = pygame.font.SysFont("segoeui,arial,helvetica,dejavusans", int(size), bold=bold)
        return self._fonts[key]

    def text(self, surf, s, size, color, pos, anchor="center", shadow=True):
        """Text with a thick black outline - readable on any projected colour."""
        f = self.font(size)
        img = f.render(s, True, color)
        r = img.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        if shadow:
            o = max(2, int(size) // 16)
            blk = f.render(s, True, (0, 0, 0))
            for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, o), (-o, o), (o, -o)):
                surf.blit(blk, r.move(dx, dy))
        surf.blit(img, r)
        return r

    def fancy(self, c, s, size, color, center, spacing=0.0, alpha=1.0, scale=1.0, anchor="center"):
        """Letter-spaced text with a thick black outline, optional fade and pop-scale."""
        o = max(2, int(size) // 14)
        base = self.word_surface(s, size, color, spacing)
        blk = self.word_surface(s, size, (0, 0, 0), spacing)
        pad = o + 2
        surf = pygame.Surface((base.get_width() + 2 * pad, base.get_height() + 2 * pad), pygame.SRCALPHA)
        for dx, dy in ((-o, 0), (o, 0), (0, -o), (0, o), (-o, -o), (o, o), (-o, o), (o, -o)):
            surf.blit(blk, (pad + dx, pad + dy))
        surf.blit(base, (pad, pad))
        if scale != 1.0:
            surf = pygame.transform.smoothscale(
                surf, (max(1, int(surf.get_width() * scale)), max(1, int(surf.get_height() * scale))))
        surf.set_alpha(int(255 * clamp01(alpha)))
        r = surf.get_rect(**{anchor: (int(center[0]), int(center[1]))})
        c.blit(surf, r)
        return r

    def pill(self, c, s, size, color, center, fill=(12, 14, 28)):
        img = self.font(size).render(s, True, color)
        r = pygame.Rect(0, 0, img.get_width() + int(size * 1.2), int(size * 1.7))
        r.center = (int(center[0]), int(center[1]))
        pygame.draw.rect(c, fill, r, border_radius=r.h // 2)
        pygame.draw.rect(c, color, r, max(2, int(size) // 12), border_radius=r.h // 2)
        c.blit(img, img.get_rect(center=r.center))
        return r

    def ribbon(self, c, cy, height, fill, edge, progress=1.0):
        """Full-width banner that slides in from the left."""
        x = int((1 - ease_out_cubic(progress)) * -self.w)
        h = int(height)
        top = int(cy - h / 2)
        e = max(3, h // 40)
        pygame.draw.rect(c, fill, (x, top, self.w, h))
        pygame.draw.rect(c, edge, (x, top, self.w, e))
        pygame.draw.rect(c, edge, (x, top + h - e, self.w, e))

    def ring(self, c, center, radius, frac, width, color, track=(40, 44, 70)):
        pygame.draw.circle(c, track, (int(center[0]), int(center[1])), int(radius), int(width))
        n = int(90 * clamp01(frac))
        for i in range(n + 1):
            a = -math.pi / 2 + math.tau * i / 90
            pygame.draw.circle(c, color, (int(center[0] + radius * math.cos(a)),
                                          int(center[1] + radius * math.sin(a))), max(2, int(width // 2)))

    def set_state(self, s):
        self.state = s
        self.state_t = 0.0
        self.last_tick = None
        if s == "film":
            self.film_hits = set()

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

    # ------------------------------ layout ------------------------------
    def compute_layout(self, w, h):
        self.w, self.h = w, h
        self.hud_h = int(h * 0.15)
        aw = w * 0.985
        ah = h - self.hud_h - h * 0.015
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
        self.oy = self.hud_h + (ah - self.bh) / 2

    def uv_rect(self, u0, u1, v0, v1):
        """u runs along the path (start -> end), v runs across the lanes."""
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

    def tracker_pos(self):
        """Tracker position converted from screen pixels to the 16:10 game area."""
        p = self.tracker.get_position()
        if p is None:
            return None
        return (p[0] - self.view.x, p[1] - self.view.y)

    def player_cell(self):
        if self.cfg["input"] == "keyboard":
            return self.cell
        return self.cell_at(self.tracker_pos())

    def avatar_pos(self):
        if self.state == "lava":
            return self.frozen_pos
        if self.cfg["input"] == "keyboard":
            return self.tile_rect(*self.cell).center
        return self.tracker_pos()

    # ----------------------------- game flow -----------------------------
    def new_game(self):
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
        self.cell = (-1, 1)
        self.dwell_cell, self.dwell = None, 0.0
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
        if multi or not failed:                  # solo: retry the same level after a fail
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
            self.burst(r.centerx, r.centery, (255, 255, 255), 14)
            self.floaters.append({"x": r.centerx, "y": r.centery, "life": 1.0})
            self.dwell_cell, self.dwell = None, 0.0
            if self.next_row >= self.rows:       # last box -> level complete
                self.win()
        else:
            self.fail(cell)

    def fail(self, cell, timeout=False):
        self.lava_origin = cell
        self.timeout = timeout
        self.frozen_pos = self.avatar_pos() or (self.w // 2, self.h // 2)
        self.shake = 18
        self.sfx.play("lava")
        self.set_state("lava")

    def win(self):
        self.sfx.play("win")
        for _ in range(6):
            self.burst(random.randint(int(self.w * 0.15), int(self.w * 0.85)),
                       random.randint(int(self.h * 0.25), int(self.h * 0.7)),
                       random.choice(PLAYER_COLORS), 26, speed=380)
        self.set_state("win")

    def burst(self, x, y, color, n, speed=240):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            v = random.uniform(0.3, 1.0) * speed
            self.particles.append({"x": x, "y": y, "vx": math.cos(a) * v, "vy": math.sin(a) * v - 80,
                                   "life": random.uniform(0.5, 1.1), "max": 1.1, "color": color,
                                   "size": random.randint(4, 9)})

    # ------------------------------- events -------------------------------
    def handle_event(self, e):
        if e.type == pygame.QUIT:
            pygame.quit()
            sys.exit()
        if self.state == "film" and e.type == pygame.MOUSEBUTTONDOWN:
            self.set_state("menu")
            return
        if e.type != pygame.KEYDOWN:
            return
        k = e.key
        if k == pygame.K_F11:
            self.fullscreen = not self.fullscreen
            self.apply_display()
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
        elif self.state == "play" and self.cfg["input"] == "keyboard":
            if HORIZONTAL:
                keymap = {pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0), pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0),
                          pygame.K_UP: (0, -1), pygame.K_w: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1)}
            else:
                keymap = {pygame.K_UP: (1, 0), pygame.K_w: (1, 0), pygame.K_DOWN: (-1, 0), pygame.K_s: (-1, 0),
                          pygame.K_LEFT: (0, -1), pygame.K_a: (0, -1), pygame.K_RIGHT: (0, 1), pygame.K_d: (0, 1)}
            if k in keymap:
                ds, dl = keymap[k]
                step, lane = self.cell
                ns, nl = step + ds, lane + dl
                if 0 <= nl < COLS and -1 <= ns <= self.next_row:
                    self.cell = (ns, nl)

    def menu_key(self, k):
        if k in (pygame.K_UP, pygame.K_w):
            self.menu_idx = (self.menu_idx - 1) % 5
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.menu_idx = (self.menu_idx + 1) % 5
        elif k in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
            d = -1 if k in (pygame.K_LEFT, pygame.K_a) else 1
            if self.menu_idx == 0:
                self.cfg["players"] = max(1, min(MAX_PLAYERS, self.cfg["players"] + d))
            elif self.menu_idx == 1:
                self.cfg["steps"] = max(MIN_STEPS, min(MAX_STEPS, self.cfg["steps"] + d))
            elif self.menu_idx == 2:
                self.cfg["lives"] = max(1, min(3, self.cfg["lives"] + d))
            elif self.menu_idx == 3:
                self.cfg["input"] = "keyboard" if self.cfg["input"] == "mouse" else "mouse"
        elif k in (pygame.K_RETURN, pygame.K_SPACE):
            self.new_game()

    # ------------------------------- update -------------------------------
    def update(self, dt):
        self.t += dt
        self.state_t += dt
        self.shake = max(0.0, self.shake - dt * 30)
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

        s = self.state
        if s in ("film", "menu"):
            self.update_embers(dt)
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
            if self.state_t < 2.2 and random.random() < 0.6:
                r = self.tile_rect(random.randrange(self.rows), random.randrange(COLS))
                self.particles.append({"x": r.centerx + random.randint(-30, 30), "y": r.centery,
                                       "vx": random.uniform(-30, 30), "vy": random.uniform(-300, -140),
                                       "life": 0.8, "max": 1.1, "color": (255, random.randint(120, 220), 0),
                                       "size": random.randint(5, 9)})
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
        need = 0.0 if self.cfg["input"] == "keyboard" else STAND_TIME
        if cell and cell[0] == self.next_row and self.dwell >= need:
            self.commit(cell)

    # ------------------------------- drawing -------------------------------
    def draw(self):
        sw, sh = self.screen.get_size()
        if sw * ASPECT[1] > sh * ASPECT[0]:          # screen is wider than 16:10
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
            c.fill((9, 11, 24))
            self.draw_embers(c)
            self.draw_menu(c)
        elif self.state == "results":
            c.fill((9, 11, 24))
            self.draw_results(c)
        else:
            self.compute_layout(w, h)
            self.draw_board(c)
            self.draw_avatar(c)
            self.draw_effects(c)
            self.draw_hud(c)
            self.draw_overlay(c)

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
        return (255, int(40 + 110 * wave), 0)

    def draw_board(self, c):
        s = self.state
        lw = max(2, int(min(self.along, self.across) * 0.035))
        pulse = 0.5 + 0.5 * math.sin(self.t * 6)
        revealed = self.revealed_steps() if s == "preview" else 0
        cur = self.player_cell() if s == "play" else None
        pts = []

        # the green start strip
        strip = self.uv_rect(0, self.strip, 0, self.across * COLS)
        fill = GREEN
        if s == "win":
            fill = mix(fill, (0, 235, 90), clamp01(self.state_t * 4) * (0.7 + 0.3 * pulse))
        if s == "lava":
            f = self.flood(-1, COLS / 2 - 0.5)
            fill = mix(fill, self.lava_rgb(-1, 1), f)
        pygame.draw.rect(c, fill, strip)

        # the bridge: connected boxes, no gaps
        for step in range(self.rows):
            for lane in range(COLS):
                r = self.tile_rect(step, lane)
                fill, border, num = BLUE, LINE, None
                if self.cleared.get(step) == lane:
                    fill = GREEN
                elif s == "preview" and step < revealed and self.path[step] == lane:
                    fill, num = YELLOW, str(step + 1)
                    pts.append(r.center)
                elif s == "play" and step == self.next_row:
                    fill = BLUE_HI
                if s == "win":
                    fill = mix(fill, (0, 235, 90), clamp01(self.state_t * 4) * (0.7 + 0.3 * pulse))
                if s == "lava":
                    f = self.flood(step, lane)
                    if f > 0:
                        fill = mix(fill, self.lava_rgb(step, lane), f)
                        border = mix(border, (255, 220, 60), f)
                pygame.draw.rect(c, fill, r)
                pygame.draw.rect(c, border, r, lw)
                if num:
                    self.text(c, num, int(min(r.w, r.h) * 0.5), (0, 0, 0), r.center, shadow=False)

        if len(pts) >= 2:
            pygame.draw.lines(c, (20, 20, 20), False, pts, max(4, lw * 3))
            for p in pts:
                pygame.draw.circle(c, (20, 20, 20), p, max(4, lw * 2))

        # highlight the column you must step into next
        if s == "play" and self.next_row < self.rows:
            u0 = self.strip + self.next_row * self.along
            col_rect = self.uv_rect(u0, u0 + self.along, 0, self.across * COLS)
            pygame.draw.rect(c, mix((120, 100, 0), YELLOW, pulse), col_rect, lw * 3)

        # foot progress: the box under the player fills up while they stand on it
        if s == "play" and self.cfg["input"] == "mouse" and cur and cur[0] == self.next_row and self.dwell > 0:
            r = self.tile_rect(*cur)
            frac = min(1.0, self.dwell / STAND_TIME)
            inner = r.inflate(-int(r.w * (1 - frac)), -int(r.h * (1 - frac)))
            pygame.draw.rect(c, (255, 255, 255), inner)

        # after lava: show where the safe path was
        if s == "lava" and self.state_t > 1.8:
            for step in range(self.rows):
                r = self.tile_rect(step, self.path[step])
                pygame.draw.circle(c, (255, 255, 255), r.center, int(min(r.w, r.h) * 0.16))

    def draw_avatar(self, c):
        if self.state in ("intro", "preview"):
            return
        pos = self.avatar_pos()
        if not pos:
            return
        color = self.players[self.cur]["color"]
        R = min(self.along, self.across) * 0.2
        if self.state == "lava":
            shrink = 1.0 - clamp01((self.state_t - 0.4) / 1.4)
            R *= shrink
            color = mix(color, (255, 120, 20), 1 - shrink)
        if R < 3:
            return
        pos = (int(pos[0]), int(pos[1]))
        pygame.draw.circle(c, (0, 0, 0), pos, int(R) + 5)
        pygame.draw.circle(c, color, pos, int(R))
        pygame.draw.circle(c, (255, 255, 255), pos, int(R), max(3, int(R // 5)))

    def draw_effects(self, c):
        for p in self.particles:
            a = max(0.0, p["life"] / p["max"])
            pygame.draw.circle(c, mix((0, 0, 0), p["color"], a + 0.25), (int(p["x"]), int(p["y"])),
                               max(2, int(p["size"] * a)))
        for f in self.floaters:
            self.text(c, f"+{POINTS_PER_BOX}", int(self.across * 0.45), (255, 255, 255), (f["x"], f["y"]))

    def draw_hud(self, c):
        w, h = self.w, self.hud_h
        p = self.players[self.cur]
        s = self.state
        # who is playing (left)
        pygame.draw.circle(c, p["color"], (int(w * 0.03), int(h * 0.36)), int(h * 0.2))
        self.text(c, p["name"], int(h * 0.5), p["color"], (int(w * 0.055), int(h * 0.34)), "midleft")
        self.fancy(c, f"LEVEL {self.level}", int(h * 0.2), (215, 225, 245), (int(w * 0.055), int(h * 0.72)),
                   spacing=h * 0.04, anchor="midleft")
        for i in range(self.cfg["lives"]):
            col = (255, 60, 80) if i < p["lives"] else (70, 70, 85)
            pygame.draw.circle(c, col, (int(w * 0.29) + i * int(h * 0.36), int(h * 0.36)), int(h * 0.14))

        # big timer (centre)
        label, val, col, frac, scale = "", "", (255, 255, 255), 0.0, 1.0
        if s == "intro":
            rem = max(0.0, INTRO_SECONDS - self.state_t)
            label, val, col, frac = "GET READY", str(math.ceil(rem)), (215, 215, 235), rem / INTRO_SECONDS
        elif s == "preview":
            rem = max(0.0, self.preview_t - self.state_t)
            label, val, col, frac = "MEMORISE", str(math.ceil(rem)), (0, 225, 255), rem / self.preview_t
        elif s == "play":
            rem = max(0.0, self.play_t - self.state_t)
            frac = rem / self.play_t
            col = (255, 255, 255) if frac > 0.25 else (255, 70, 60)
            label, val = "CROSS", str(math.ceil(rem))
            if rem <= 10:                                   # tick-tock pulse in the last 10 seconds
                scale = 1.0 + 0.2 * (rem - math.floor(rem))
        elif s == "lava":
            label, col = ("OUT OF TIME" if self.timeout else "WRONG BOX"), (255, 120, 70)
        elif s == "win":
            label, col = "WELL DONE", (80, 255, 130)
        if label:
            self.fancy(c, label, int(h * 0.2), col, (w // 2, int(h * 0.17)), spacing=h * 0.05)
        if val:
            self.fancy(c, val, int(h * 0.62), col, (w // 2, int(h * 0.6)), scale=scale)

        # score (right)
        self.text(c, str(p["score"]), int(h * 0.6), (255, 255, 255), (int(w * 0.97), int(h * 0.4)), "midright")
        self.fancy(c, "POINTS", int(h * 0.2), (215, 225, 245), (int(w * 0.97), int(h * 0.76)),
                   spacing=h * 0.04, anchor="midright")

        # timer bar across the whole width
        bar_h = int(h * 0.1)
        y = h - bar_h
        pygame.draw.rect(c, (45, 50, 80), (0, y, w, bar_h))
        if frac > 0:
            bc = (0, 225, 255) if s in ("preview", "intro") else (
                (60, 220, 110) if frac > 0.5 else (255, 200, 40) if frac > 0.25 else (255, 70, 60))
            pygame.draw.rect(c, bc, (0, y, int(w * frac), bar_h))

    def draw_overlay(self, c):
        s, t = self.state, self.state_t
        cx, cy = int(self.ox + self.bw / 2), int(self.oy + self.bh / 2)
        B = int(min(self.bh, self.bw) * 0.2)
        p = self.players[self.cur]

        if s == "intro":
            a = ease_out_cubic(t / 0.45)
            dy = int((1 - a) * B * 0.5)
            panel = pygame.Surface((int(self.bw), int(self.bh)), pygame.SRCALPHA)
            panel.fill((0, 0, 0, 228))
            c.blit(panel, (int(self.ox), int(self.oy)))
            self.fancy(c, f"LEVEL {self.level}", int(B * 0.5), YELLOW, (cx, cy - int(B * 1.8) + dy),
                       spacing=B * 0.3, alpha=a)
            self.fancy(c, p["name"], int(B * 1.3), p["color"], (cx, cy - int(B * 1.0) + dy),
                       spacing=B * 0.08, alpha=a)
            self.fancy(c, "STAND ON THE GREEN STRIP", int(B * 0.36), (255, 255, 255),
                       (cx, cy - int(B * 0.2) + dy), spacing=B * 0.1, alpha=a)
            if a > 0.5:
                self.pill(c, f"MEMORISE  {self.preview_t}s", int(B * 0.34), (0, 225, 255),
                          (cx - int(B * 2.0), cy + int(B * 0.5)))
                self.pill(c, f"CROSS  {self.play_t}s", int(B * 0.34), (80, 255, 130),
                          (cx + int(B * 2.0), cy + int(B * 0.5)))
            rem = max(0.0, INTRO_SECONDS - t)
            self.ring(c, (cx, cy + int(B * 1.5)), B * 0.52, rem / INTRO_SECONDS, max(5, int(B * 0.1)), YELLOW)
            self.fancy(c, str(math.ceil(rem)), int(B * 0.8), (255, 255, 255), (cx, cy + int(B * 1.5)))
            if self.level >= REVEAL_FROM_LEVEL:
                self.pill(c, "REVEAL MODE - THE PATH APPEARS STEP BY STEP", int(B * 0.26), (255, 120, 120),
                          (cx, int(self.oy + self.bh - B * 0.3)))

        elif s == "play" and t < 1.1:
            sc = lerp(0.5, 1.2, ease_out_cubic(t / 0.5))
            al = 1.0 - clamp01((t - 0.55) / 0.5)
            self.fancy(c, "GO!", int(B * 2.0), (120, 255, 150), (cx, cy), spacing=B * 0.1, alpha=al, scale=sc)

        elif s == "lava" and t > 0.5:
            pr = (t - 0.5) / 0.35
            self.ribbon(c, cy, B * 2.9, (30, 0, 0), (255, 140, 30), pr)
            if pr >= 0.6:
                a = clamp01((pr - 0.6) / 0.4)
                jit = int(max(0.0, 1 - (t - 0.9)) * B * 0.05)
                title = "TIME'S UP!" if self.timeout else "LAVA!"
                self.fancy(c, title, int(B * 1.6), (255, 245, 230),
                           (cx + random.randint(-jit, jit), cy - int(B * 0.55)), spacing=B * 0.12, alpha=a)
                self.fancy(c, "YOU RAN OUT OF TIME" if self.timeout else "THAT WAS THE WRONG BOX", int(B * 0.36),
                           (255, 190, 110), (cx, cy + int(B * 0.35)), spacing=B * 0.1, alpha=a)
                left = p["lives"] - 1
                if left <= 0:
                    msg = f"{p['name']} IS OUT"
                else:
                    msg = f"{left} {'LIFE' if left == 1 else 'LIVES'} LEFT"
                if a > 0.6:
                    self.pill(c, msg, int(B * 0.34), (255, 90, 80), (cx, cy + int(B * 1.0)), fill=(40, 6, 6))

        elif s == "win" and t > 0.3:
            pr = (t - 0.3) / 0.35
            self.ribbon(c, cy, B * 2.9, (0, 55, 22), (120, 255, 160), pr)
            if pr >= 0.6:
                a = clamp01((pr - 0.6) / 0.4)
                gained = p["score"] - self.turn_start_score
                shown = int(gained * ease_out_cubic((t - 0.8) / 0.8))
                self.fancy(c, "LEVEL CLEAR", int(B * 1.45), (255, 255, 255), (cx, cy - int(B * 0.6)),
                           spacing=B * 0.1, alpha=a)
                self.fancy(c, f"+{shown} POINTS", int(B * 0.8), YELLOW, (cx, cy + int(B * 0.4)),
                           spacing=B * 0.06, alpha=a)
                if a > 0.6:
                    self.pill(c, f"TOTAL  {p['score']}", int(B * 0.34), (200, 255, 215),
                              (cx, cy + int(B * 1.1)), fill=(0, 30, 12))

    def draw_menu(self, c):
        w, h = c.get_size()
        hue = 0.5 + 0.5 * math.sin(self.t * 2)
        self.text(c, "LAVA BRIDGE", int(h * 0.16), mix((255, 120, 40), (255, 220, 80), hue), (w // 2, int(h * 0.14)))
        self.text(c, "interactive floor game", int(h * 0.04), (170, 185, 220), (w // 2, int(h * 0.25)))
        cfg = self.cfg
        n = cfg["players"]
        items = [
            ("PLAYERS", f"{n}  ({'solo' if n == 1 else 'one by one'})"),
            ("STEPS TO CROSS", str(cfg["steps"])),
            ("LIVES", str(cfg["lives"])),
            ("INPUT", "FLOOR TRACKER / MOUSE" if cfg["input"] == "mouse" else "KEYBOARD"),
            ("", "START GAME"),
        ]
        y0, gap = int(h * 0.36), int(h * 0.095)
        for i, (k, v) in enumerate(items):
            sel = i == self.menu_idx
            y = y0 + i * gap
            if sel:
                pygame.draw.rect(c, (30, 38, 70), (int(w * 0.2), y - gap // 2 + 4, int(w * 0.6), gap - 8),
                                 border_radius=14)
            col = (255, 255, 255) if sel else (150, 160, 190)
            if i == 4:
                self.text(c, v, int(h * 0.06), (120, 255, 150) if sel else (80, 170, 110), (w // 2, y))
            else:
                self.text(c, k, int(h * 0.045), col, (int(w * 0.24), y), "midleft")
                self.text(c, ("< " + v + " >") if sel else v, int(h * 0.045), col, (int(w * 0.76), y), "midright")
        self.text(c, "UP/DOWN select   LEFT/RIGHT change   ENTER start   F11 fullscreen   ESC quit",
                  int(h * 0.03), (130, 140, 170), (w // 2, int(h * 0.92)))
        if self.scores:
            top = self.scores[0]
            self.text(c, f"BEST SCORE: {top['score']} pts  (level {top['level']})", int(h * 0.035),
                      (255, 214, 70), (w // 2, int(h * 0.86)))

    def draw_results(self, c):
        w, h = c.get_size()
        t = self.state_t
        multi = len(self.players) > 1
        ranking = sorted(self.players, key=lambda p: p["score"], reverse=True)
        top = ranking[0]
        if multi:
            self.fancy(c, "WINNER", int(h * 0.05), (255, 214, 70), (w // 2, int(h * 0.1)), spacing=h * 0.02)
            self.fancy(c, top["name"], int(h * 0.17), top["color"], (w // 2, int(h * 0.23)), spacing=h * 0.01)
        else:
            self.fancy(c, "GAME OVER", int(h * 0.12), (255, 255, 255), (w // 2, int(h * 0.2)), spacing=h * 0.015)
            self.fancy(c, f"FINAL SCORE  {top['score']}", int(h * 0.08), YELLOW, (w // 2, int(h * 0.38)),
                       spacing=h * 0.008)
        self.fancy(c, f"REACHED LEVEL {self.level}", int(h * 0.036), (180, 190, 220),
                   (w // 2, int(h * (0.36 if multi else 0.5))), spacing=h * 0.012)
        if multi:
            medals = [(255, 214, 70), (205, 210, 222), (205, 127, 50)]
            for i, p in enumerate(ranking):
                a = ease_out_cubic((t - 0.15 * i) / 0.4)
                if a <= 0:
                    continue
                cw, ch = int(w * 0.5), int(h * 0.075)
                x = (w - cw) // 2 + int((1 - a) * w * 0.3)
                y = int(h * 0.46) + i * int(h * 0.09)
                pygame.draw.rect(c, (24, 29, 56), (x, y, cw, ch), border_radius=ch // 2)
                pygame.draw.rect(c, p["color"], (x, y, cw, ch), 4, border_radius=ch // 2)
                medal = medals[i] if i < 3 else (110, 118, 150)
                pygame.draw.circle(c, medal, (x + ch // 2, y + ch // 2), int(ch * 0.36))
                self.text(c, str(i + 1), int(ch * 0.5), (10, 10, 20), (x + ch // 2, y + ch // 2), shadow=False)
                self.text(c, p["name"], int(ch * 0.55), p["color"], (x + int(ch * 1.1), y + ch // 2), "midleft")
                self.text(c, f"{p['score']} pts", int(ch * 0.55), (255, 255, 255),
                          (x + cw - int(ch * 0.6), y + ch // 2), "midright")
        self.fancy(c, "BACK TO THE MENU SOON", int(h * 0.028), (130, 140, 170), (w // 2, int(h * 0.95)),
                   spacing=h * 0.01)

    # ======================== OPENING CINEMATIC ========================
    def update_embers(self, dt):
        while len(self.embers) < 80:
            y = random.uniform(0, 1.1) if not self._ember_init else 1.05
            self.embers.append([random.random(), y, random.uniform(0.03, 0.12),
                                random.randint(1, 3), random.uniform(0, 6.28)])
        self._ember_init = True
        for e in self.embers:
            e[1] -= e[2] * dt
            e[0] += math.sin(self.t * 1.3 + e[4]) * 0.02 * dt
        self.embers = [e for e in self.embers if e[1] > -0.05]

    def draw_embers(self, c, alpha=1.0):
        w, h = c.get_size()
        base = c.get_at((2, 2))[:3]
        for x, y, v, size, ph in self.embers:
            tw = 0.5 + 0.5 * math.sin(self.t * 3 + ph)
            a = alpha * (0.3 + 0.55 * tw) * clamp01(1.25 - y * 0.9)
            pygame.draw.circle(c, mix(base, (255, 150 + int(80 * tw), 50), a), (int(x * w), int(y * h)), size)

    def film_cues(self):
        t = self.state_t + FILM_SHIFT
        cues = [(6.1 + 0.3 * k, "step", 0) for k in range(1, 6)]
        cues += [(7.95, "lava", 16), (8.6, "boom", 26)]
        for i, (ct, snd, shake) in enumerate(cues):
            if t >= ct and i not in self.film_hits:
                self.film_hits.add(i)
                self.sfx.play(snd)
                self.shake = max(self.shake, shake)

    def word_surface(self, s, size, color, spacing, alphas=None):
        f = self.font(size)
        imgs = [f.render(ch, True, color) for ch in s]
        ws = [im.get_width() for im in imgs]
        total = int(sum(ws) + spacing * (len(s) - 1))
        surf = pygame.Surface((max(1, total), imgs[0].get_height()), pygame.SRCALPHA)
        x = 0.0
        for i, im in enumerate(imgs):
            a = 1.0 if alphas is None else alphas[i]
            if a > 0:
                im.set_alpha(int(255 * clamp01(a)))
                surf.blit(im, (int(x), 0))
            x += ws[i] + spacing
        return surf

    def blit_glowing(self, c, surf, center, glow_color, strength=2, alpha=1.0):
        p = 40
        pad = pygame.Surface((surf.get_width() + 2 * p, surf.get_height() + 2 * p), pygame.SRCALPHA)
        pad.blit(surf, (p, p))
        w, h = pad.get_size()
        small = pygame.transform.smoothscale(pad, (max(1, w // 8), max(1, h // 8)))
        big = pygame.transform.smoothscale(small, (w, h))
        big.fill((*glow_color, 255), special_flags=pygame.BLEND_RGBA_MULT)
        big.set_alpha(int(255 * clamp01(alpha)))
        r = big.get_rect(center=center)
        for _ in range(strength):
            c.blit(big, r)
        surf.set_alpha(int(255 * clamp01(alpha)))
        c.blit(surf, surf.get_rect(center=center))

    def warm_glow(self, w, h):
        if self._gkey != (w, h):
            base = pygame.Surface((256, 256), pygame.SRCALPHA)
            for r in range(128, 0, -4):
                pygame.draw.circle(base, (255, 110, 30, int(120 * (1 - r / 128) ** 2)), (128, 128), r)
            self._gsurf = pygame.transform.smoothscale(base, (int(w * 1.4), int(h * 1.0)))
            self._gkey = (w, h)
        return self._gsurf

    def draw_film(self, c):
        w, h = c.get_size()
        tr = self.state_t                       # real time since the film started
        t = tr + FILM_SHIFT                     # position on the film timeline
        cx, cy = w // 2, h // 2
        warm = clamp01((t - 7.8) / 1.5) * (1 - 0.45 * clamp01((t - 10.0) / 2.0))
        bg = mix((6, 7, 16), (36, 11, 8), warm)
        c.fill(bg)
        if warm > 0:
            g = self.warm_glow(w, h)
            g.set_alpha(int(255 * warm))
            c.blit(g, g.get_rect(midbottom=(cx, h + int(h * 0.18))))
        self.draw_embers(c, 0.55 + 0.45 * warm)

        # the bridge, the hops, the lava
        if 4.9 <= t < 9.8:
            vis = clamp01((t - 4.9) / 0.6) * (1 - ease_in_out((t - 9.0) / 0.8))
            self.draw_film_board(c, t, vis, bg)

        # title
        if t >= 8.6:
            p = ease_out_cubic((t - 8.6) / 0.55)
            size = int(h * 0.19)
            title = self.word_surface("LAVA BRIDGE", size, (255, 232, 150), int(size * 0.06))
            if title.get_width() > w * 0.82:
                size = int(size * w * 0.82 / title.get_width())
                title = self.word_surface("LAVA BRIDGE", size, (255, 232, 150), int(size * 0.06))
            scale = lerp(1.6, 1.0, p)
            if scale != 1.0:
                title = pygame.transform.smoothscale(
                    title, (int(title.get_width() * scale), int(title.get_height() * scale)))
            self.blit_glowing(c, title, (cx, cy - int(h * 0.05)), (255, 105, 20), 3, p)
            if t >= 9.2:
                lw = int(w * 0.5 * ease_out_cubic((t - 9.2) / 0.8))
                y = cy + int(h * 0.08)
                pygame.draw.line(c, (255, 140, 40), (cx - lw // 2, y), (cx + lw // 2, y), 3)
            if t >= 9.6:
                ts = int(h * 0.036)
                a = ease_in_out((t - 9.6) / 0.7)
                tag = self.word_surface("INTERACTIVE FLOOR GAME", ts, (255, 205, 165), int(ts * 0.5), [a] * 22)
                self.blit_glowing(c, tag, (cx, cy + int(h * 0.15)), (255, 120, 40), 1, 1.0)
            if t >= 10.8:
                blink = 0.55 + 0.45 * math.sin(t * 4)
                self.text(c, "PRESS ANY KEY", int(h * 0.032), mix(bg, (255, 255, 255), blink),
                          (cx, int(h * 0.82)), shadow=False)

        if 8.6 <= t < 9.15:
            fl = pygame.Surface((w, h))
            fl.fill((255, 245, 225))
            fl.set_alpha(int(235 * (1 - (t - 8.6) / 0.55)))
            c.blit(fl, (0, 0))

        bars = int(h * 0.11 * ease_in_out((tr - 0.2) / 1.0))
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
        # (step, lane): start strip, five safe boxes, then a WRONG box
        cells = [(-1, 1), (0, 1), (1, 2), (2, 2), (3, 3), (4, 3), (5, 2)]
        hop0, hop, lava_t = 6.1, 0.3, 7.95
        lw = max(2, int(T / 28))

        def land(k):
            return hop0 + k * hop

        def centre(cell):
            s, lane = cell
            cx = x0 + sw / 2 if s < 0 else x0 + sw + s * T + T / 2
            return (cx, y0 + lane * T + T / 2)

        def lava_fx(fill, border, step, lane):
            if t < lava_t:
                return fill, border
            d = math.hypot(step - cells[6][0], lane - cells[6][1])
            f = clamp01(((t - lava_t) * 6 - d) / 1.2)
            if f > 0:
                wave = 0.5 + 0.5 * math.sin(t * 5 + step * 1.3 + lane * 0.9)
                fill = mix(fill, (255, int(40 + 110 * wave), 0), f)
                border = mix(border, (255, 220, 60), f)
            return fill, border

        # green start strip
        pstrip = ease_out_cubic((t - 5.0) / 0.5)
        if pstrip > 0:
            fill, _ = lava_fx(GREEN, LINE, -1, 1.5)
            r = pygame.Rect(round(x0), round(y0), round(sw), round(T * COLS))
            pygame.draw.rect(c, mix(bg, fill, vis * pstrip), r)

        for step in range(steps):
            for lane in range(COLS):
                p = ease_out_cubic((t - (5.1 + step * 0.08 + lane * 0.04)) / 0.5)
                if p <= 0:
                    continue
                fill, border = BLUE, LINE
                for k in range(1, 6):
                    if cells[k] == (step, lane) and t >= land(k):
                        fill = GREEN
                if cells[6] == (step, lane) and land(6) <= t < lava_t + 0.3:
                    fill = (230, 30, 30)
                fill, border = lava_fx(fill, border, step, lane)
                left, right = round(x0 + sw + step * T), round(x0 + sw + (step + 1) * T)
                top, bottom = round(y0 + lane * T), round(y0 + (lane + 1) * T)
                r = pygame.Rect(left, top, right - left, bottom - top)
                pygame.draw.rect(c, mix(bg, fill, vis * p), r)
                pygame.draw.rect(c, mix(bg, border, vis * p), r, lw)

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
                col = mix((90, 175, 255), (255, 120, 20), clamp01((t - lava_t) / 1.0))
                pos = (int(px), int(py))
                pygame.draw.circle(c, mix(bg, (0, 0, 0), vis), (pos[0] + 3, pos[1] + 5), int(R))
                pygame.draw.circle(c, mix(bg, col, vis), pos, int(R))
                pygame.draw.circle(c, mix(bg, (255, 255, 255), vis), pos, int(R), max(2, int(R // 6)))

    # -------------------------------- loop --------------------------------
    def run(self):
        while True:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()


def main():
    global FULLSCREEN, HORIZONTAL
    if "--fullscreen" in sys.argv:
        FULLSCREEN = True
    if "--vertical" in sys.argv:
        HORIZONTAL = False
    game = Game()
    if "--skip-intro" in sys.argv:
        game.set_state("menu")
    game.run()


if __name__ == "__main__":
    main()