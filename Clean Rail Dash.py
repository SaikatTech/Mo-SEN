"""
CLEAN RAIL DASH 2D FRONT - THE HIND CLASSES      (Train Track Dash + Waste Sorting)
Flat 2-D FRONT VIEW: you run in the foreground (seen from behind), three tracks run up the screen
and trains, waste and bins come down toward you, growing as they get close.

HOW TO PLAY
  1. Move left / right to switch tracks and DODGE THE TRAINS.
  2. Run over waste on the track to PICK IT UP (one item at a time).
  3. Every so often a SORTING STATION crosses the screen with three bins (WET / DRY / PLASTIC).
     Be in the lane of the CORRECT bin as the station passes you.
        right bin = bonus points + combo      wrong bin = you lose a life
  4. Power-ups: SHIELD (blocks one train) and MAGNET (pulls waste from nearby tracks).

CONTROLS
  Mouse left/right      steer
  Arrow keys / A D      keyboard steering
  Camera foot tracking  fill in external_x() below (return an x pixel 0..W, or None)
  After game over: click or SPACE to play again
  N                     music on/off (only if music.ogg / music.mp3 / music.wav is next to the script)
  ESC                   quit

INSTALL   pip install pygame
"""
import array
import math
import os
import random
import sys
import time

import pygame

pygame.mixer.pre_init(22050, -16, 1, 512)
pygame.init()

# =====================================================
# SETTINGS
# =====================================================
W, H = 1280, 800
FPS = 60
FULLSCREEN = True

FOLLOW = 0.35            # how fast the runner follows the mouse (0..1 per frame)
KEY_SPEED = 13           # keyboard steering speed (pixels per frame)
GAMEOVER_LOCK = 1.0      # ignore clicks for this long after game over

LIVES = 3
BASE_SPEED = 6.0         # pixels per frame the ground scrolls
SPEED_STEP = 0.7
MAX_SPEED = 14.0
LEVEL_DIST = 200         # metres per level
STATION_EVERY = 50       # metres between sorting stations
MUSIC_VOLUME = 0.5
MUSIC_FILES = ("music.ogg", "music.mp3", "music.wav")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

flags = pygame.SCALED | (pygame.FULLSCREEN if FULLSCREEN else 0)
screen = pygame.display.set_mode((W, H), flags)
pygame.display.set_caption("CLEAN RAIL DASH 2D FRONT - THE HIND CLASSES")
pygame.mouse.set_visible(False)
if FULLSCREEN:
    pygame.event.set_grab(True)
clock = pygame.time.Clock()

WHITE = (255, 255, 255)
YELLOW = (255, 220, 20)
GREEN = (60, 205, 95)
ORANGE = (255, 140, 20)
RED = (245, 55, 55)
CYAN = (60, 220, 255)

title_font = pygame.font.SysFont("arial", 88, bold=True)
big_font = pygame.font.SysFont("arial", 44, bold=True)
font = pygame.font.SysFont("arial", 30, bold=True)
small_font = pygame.font.SysFont("arial", 21, bold=True)
tiny_font = pygame.font.SysFont("arial", 16, bold=True)
label_font = pygame.font.SysFont("arial", 40, bold=True)


def external_x():
    """HOOK FOR CAMERA FOOT TRACKING.
    Return the player's x position in pixels (0..W), or None to use mouse/keyboard.
    Example:  return tracker.foot_x   (mapped to the 0..W range)"""
    return None


# =====================================================
# HELPERS
# =====================================================
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_col(c1, c2, t):
    return tuple(int(lerp(c1[i], c2[i], t)) for i in range(3))


def shade(c, f):
    return tuple(int(clamp(v * f, 0, 255)) for v in c)


def draw_text(text, fnt, color, x, y, center=True, shadow=False, alpha=None):
    img = fnt.render(str(text), True, color)
    if alpha is not None:
        img.set_alpha(int(alpha))
    rect = img.get_rect()
    if center:
        rect.center = (x, y)
    else:
        rect.topleft = (x, y)
    if shadow:
        sh = fnt.render(str(text), True, (0, 0, 0))
        sh.set_alpha(150 if alpha is None else min(150, int(alpha)))
        screen.blit(sh, rect.move(3, 4))
    screen.blit(img, rect)


def make_panel(w, h, fill=(8, 16, 34, 205), border=(60, 140, 255), radius=22, bw=3):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(s, fill, (0, 0, w, h), border_radius=radius)
    pygame.draw.rect(s, border, (0, 0, w, h), bw, border_radius=radius)
    return s


def draw_heart(cx, cy, s, color):
    r = s * 0.28
    pygame.draw.circle(screen, color, (int(cx - r), int(cy - r * 0.4)), int(r) + 1)
    pygame.draw.circle(screen, color, (int(cx + r), int(cy - r * 0.4)), int(r) + 1)
    pygame.draw.polygon(screen, color, [(cx - s * 0.53, cy - r * 0.1),
                                        (cx + s * 0.53, cy - r * 0.1),
                                        (cx, cy + s * 0.55)])


# =====================================================
# SOUND (made from scratch, no files needed)
# =====================================================
TAU = 2.0 * math.pi


def sfx_samples(kind, sr):
    out = []
    rnd = random.Random(1)

    def tone(freq, dur, vol=0.35, wave="sq", decay=6.0, slide=0.0):
        m = int(dur * sr)
        ph = 0.0
        for i in range(m):
            t = i / sr
            ph += (freq + slide * t) / sr
            if wave == "sq":
                v = 1.0 if (ph % 1.0) < 0.5 else -1.0
            elif wave == "saw":
                v = 2.0 * (ph % 1.0) - 1.0
            else:
                v = math.sin(TAU * ph)
            out.append(v * vol * math.exp(-t * decay) * min(1.0, i / 40.0))

    if kind == "pick":
        tone(660, 0.05, decay=4.0)
        tone(880, 0.10, decay=8.0)
    elif kind == "good":
        tone(784, 0.07, decay=3.0)
        tone(1047, 0.07, decay=3.0)
        tone(1319, 0.22, decay=7.0)
    elif kind == "bad":
        tone(220, 0.18, wave="saw", decay=3.0)
        tone(165, 0.30, wave="saw", decay=4.0)
    elif kind == "power":
        for f in (440, 554, 659, 880):
            tone(f, 0.06, decay=3.0)
    elif kind == "level":
        for f in (523, 659, 784, 1047):
            tone(f, 0.09, decay=3.0)
        tone(1319, 0.3, decay=6.0)
    elif kind == "crash":
        m = int(0.5 * sr)
        ph = 0.0
        for i in range(m):
            t = i / sr
            ph += (95.0 * math.exp(-t * 4.0) + 30.0) / sr
            noise = rnd.uniform(-1, 1) * math.exp(-t * 7.0)
            thump = math.sin(TAU * ph) * math.exp(-t * 5.0)
            out.append(clamp(0.55 * noise + 0.8 * thump, -1, 1) * 0.8)
    elif kind == "over":
        for f in (392, 330, 262):
            tone(f, 0.22, vol=0.3, wave="saw", decay=3.0)
        tone(196, 0.7, vol=0.3, wave="saw", decay=2.5)
    return out


def samples_to_bytes(samples, channels):
    data = array.array("h", [int(clamp(x, -1, 1) * 32000) for x in samples])
    if channels == 2:
        stereo = array.array("h", [0]) * (2 * len(data))
        stereo[0::2] = data
        stereo[1::2] = data
        data = stereo
    return data.tobytes()


class Audio:
    def __init__(self):
        self.ok = False
        self.on = True
        self.sfx = {}
        self.music = False
        info = pygame.mixer.get_init()
        if not info:
            print("No audio device found - the game will be silent.")
            return
        self.ok = True
        sr, _, ch = info
        for k in ("pick", "good", "bad", "power", "level", "crash", "over"):
            self.sfx[k] = pygame.mixer.Sound(buffer=samples_to_bytes(sfx_samples(k, sr), ch))
            self.sfx[k].set_volume(0.7)
        for name in MUSIC_FILES:
            path = os.path.join(BASE_DIR, name)
            if os.path.exists(path):
                try:
                    pygame.mixer.music.load(path)
                    pygame.mixer.music.set_volume(MUSIC_VOLUME)
                    pygame.mixer.music.play(-1, fade_ms=1500)
                    self.music = True
                    break
                except pygame.error as e:
                    print("Could not load", name, ":", e)

    def toggle(self):
        self.on = not self.on
        if self.music:
            pygame.mixer.music.set_volume(MUSIC_VOLUME if self.on else 0.0)

    def play(self, name):
        if self.ok and self.on and name in self.sfx:
            self.sfx[name].play()


audio = Audio()

# =====================================================
# WASTE DATA
# =====================================================
ITEMS = {"banana": "wet", "apple": "wet", "paper": "dry", "box": "dry",
         "bottle": "plastic", "cup": "plastic"}
ITEM_NAME = {"banana": "BANANA PEEL", "apple": "APPLE CORE", "paper": "NEWSPAPER",
             "box": "CARDBOARD BOX", "bottle": "PLASTIC BOTTLE", "cup": "PLASTIC CUP"}
BIN_COL = {"wet": (50, 185, 90), "dry": (40, 130, 255), "plastic": (255, 185, 30)}
BIN_NAME = {"wet": "WET", "dry": "DRY", "plastic": "PLASTIC"}
LABELS = {}
for _k in BIN_NAME:
    _img = label_font.render(BIN_NAME[_k], True, WHITE)
    _w = 124
    LABELS[_k] = pygame.transform.smoothscale(_img, (_w, int(_img.get_height() * _w / _img.get_width())))
TRAIN_COLORS = [(210, 50, 50), (40, 120, 220), (240, 150, 30), (120, 70, 190), (40, 160, 110)]


def draw_item(name, x, y, r):
    x, y, r = int(x), int(y), max(3, int(r))
    d = pygame.draw
    if name == "banana":
        d.ellipse(screen, (250, 215, 40), (x - r, y - r // 2, 2 * r, r))
        d.ellipse(screen, (190, 150, 20), (x - r, y - r // 2, 2 * r, r), max(1, r // 6))
        d.circle(screen, (110, 70, 30), (x - r, y), max(1, r // 5))
        d.circle(screen, (110, 70, 30), (x + r, y), max(1, r // 5))
    elif name == "apple":
        d.circle(screen, (205, 40, 40), (x, y), int(r * 0.85))
        d.circle(screen, (240, 235, 200), (x, y), int(r * 0.45))
        d.line(screen, (90, 60, 30), (x, y - r), (x + r // 4, y - int(r * 1.3)), max(1, r // 6))
    elif name == "paper":
        d.rect(screen, (245, 245, 240), (x - int(r * 0.75), y - r, int(r * 1.5), 2 * r), border_radius=2)
        d.rect(screen, (120, 120, 130), (x - int(r * 0.75), y - r, int(r * 1.5), 2 * r), 1, border_radius=2)
        for k in range(4):
            yy = y - r + int(r * (0.35 + 0.38 * k))
            d.line(screen, (110, 110, 120), (x - int(r * 0.55), yy), (x + int(r * 0.55), yy), 1)
    elif name == "box":
        d.rect(screen, (190, 140, 80), (x - r, y - int(r * 0.8), 2 * r, int(r * 1.6)), border_radius=3)
        d.rect(screen, (150, 105, 55), (x - r, y - int(r * 0.8), 2 * r, int(r * 1.6)), 2, border_radius=3)
        d.rect(screen, (225, 200, 150), (x - max(1, r // 6), y - int(r * 0.8), max(2, r // 3), int(r * 1.6)))
    elif name == "bottle":
        d.rect(screen, (90, 190, 255), (x - int(r * 0.45), y - int(r * 0.55), int(r * 0.9), int(r * 1.5)), border_radius=4)
        d.rect(screen, (90, 190, 255), (x - int(r * 0.22), y - int(r * 1.0), int(r * 0.44), int(r * 0.5)), border_radius=2)
        d.rect(screen, (255, 255, 255), (x - int(r * 0.28), y - int(r * 1.15), int(r * 0.56), int(r * 0.2)))
        d.rect(screen, (255, 255, 255), (x - int(r * 0.45), y, int(r * 0.9), int(r * 0.4)))
    elif name == "cup":
        d.polygon(screen, (235, 60, 70), [(x - r, y - r), (x + r, y - r), (x + int(r * 0.6), y + r), (x - int(r * 0.6), y + r)])
        d.rect(screen, (255, 255, 255), (x - int(r * 0.9), y - int(r * 0.2), int(r * 1.8), int(r * 0.45)))
        d.rect(screen, (255, 255, 255), (x - int(r * 1.1), y - r - 2, int(r * 2.2), max(2, r // 4)))


# =====================================================
# WORLD (flat 2-D, top-down)
# =====================================================
LANE_GAP = 250
LANES = [W / 2 - LANE_GAP, W / 2, W / 2 + LANE_GAP]
BED_W = LANE_GAP * 3 - 20             # width of the gravel bed
PLAYER_Y = 700
HORIZON = 170
TRAIN_W, TRAIN_L = 112, 150
SLEEP_GAP = 44
SCEN_N = 7

_rs = random.Random(7)
SCEN = [(side, i, _rs.randint(0, 70), _rs.choice(["tree", "tree", "bush"]), _rs.randint(26, 46))
        for side in (-1, 1) for i in range(SCEN_N)]

THEMES = [
    dict(name="SUNNY MORNING", sky=((40, 120, 230), (150, 205, 250)), sun=(255, 246, 170), hill=(110, 160, 150),
         grass=((70, 185, 84), (62, 172, 76)), ballast=(136, 132, 124), tint=((0, 0, 0), 0), night=0.0),
    dict(name="SUNSET", sky=((48, 35, 105), (244, 142, 90)), sun=(255, 214, 120), hill=(100, 66, 110),
         grass=((78, 140, 72), (68, 128, 66)), ballast=(116, 108, 108), tint=((255, 120, 40), 40), night=0.0),
    dict(name="NIGHT", sky=((4, 6, 22), (28, 42, 92)), sun=(236, 240, 255), hill=(22, 30, 62),
         grass=((24, 74, 50), (19, 64, 44)), ballast=(74, 74, 88), tint=((10, 15, 60), 100), night=1.0),
]
HILLS = [(x, HORIZON - 6 - (22 + 18 * math.sin(x * 0.006) + 12 * math.sin(x * 0.017 + 1.0)))
         for x in range(0, W + 41, 40)]


def make_dots(w, h, seed, n):
    rnd = random.Random(seed)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for _ in range(n):
        x, y = rnd.randint(0, w - 1), rnd.randint(0, h - 1)
        c = (0, 0, 0, rnd.randint(30, 80)) if rnd.random() < 0.55 else (255, 255, 255, rnd.randint(18, 50))
        pygame.draw.circle(s, c, (x, y), rnd.choice([1, 1, 2]))
    return s


TEX_H = 256
BALLAST_TEX = make_dots(BED_W, TEX_H, 3, 2600)
GRASS_TEX = make_dots(W, TEX_H, 4, 5200)
TINT = pygame.Surface((W, H), pygame.SRCALPHA)
DIM = pygame.Surface((W, H), pygame.SRCALPHA)
DIM.fill((0, 0, 0, 150))
HUD_PANEL = make_panel(1240, 84, border=(40, 110, 220), radius=20, bw=2)
CARRY_PANEL = make_panel(250, 112, border=(60, 200, 120), radius=18, bw=2)
OVER_PANEL = make_panel(820, 520, fill=(6, 12, 28, 225), border=(245, 70, 70), radius=34)
GLOW = pygame.Surface((160, 160), pygame.SRCALPHA)
for _r in range(80, 0, -2):
    pygame.draw.circle(GLOW, (255, 245, 170, int(90 * (1 - _r / 80.0) ** 2)), (80, 80), _r)


def theme_mix(g):
    a, b, m = THEMES[g.theme_prev], THEMES[g.theme_cur], g.theme_mix
    return {"grass": [lerp_col(a["grass"][i], b["grass"][i], m) for i in (0, 1)],
            "ballast": lerp_col(a["ballast"], b["ballast"], m),
            "sky_top": lerp_col(a["sky"][0], b["sky"][0], m),
            "sky_bot": lerp_col(a["sky"][1], b["sky"][1], m),
            "sun": lerp_col(a["sun"], b["sun"], m),
            "hill": lerp_col(a["hill"], b["hill"], m),
            "tint_col": lerp_col(a["tint"][0], b["tint"][0], m),
            "tint_a": lerp(a["tint"][1], b["tint"][1], m),
            "night": lerp(a["night"], b["night"], m)}


# =====================================================
# PARTICLES + FLOATING TEXT
# =====================================================
particles = []     # [x, y, vx, vy, life_left, life_total, color, size, gravity]


def spawn_particles(x, y, n, colors, speed=(2, 8), life=(400, 900), size=(3, 8), gravity=0.0, up=0.0):
    for _ in range(n):
        a = random.uniform(0, math.tau)
        sp = random.uniform(*speed)
        lf = random.uniform(*life)
        particles.append([x, y, math.cos(a) * sp, math.sin(a) * sp - up, lf, lf,
                          random.choice(colors), random.uniform(*size), gravity])


def update_particles(dt):
    f = dt / 16.667
    for p in particles:
        p[0] += p[2] * f
        p[1] += p[3] * f
        p[3] += p[8] * f
        p[4] -= dt
    particles[:] = [p for p in particles if p[4] > 0]


def draw_particles():
    for p in particles:
        r = max(1, int(p[7] * p[4] / p[5]))
        pygame.draw.circle(screen, p[6], (int(p[0]), int(p[1])), r)


# =====================================================
# GAME STATE
# =====================================================
PLAYING, GAME_OVER = range(2)


class Game:
    def __init__(self):
        self.high_score = 0
        self.new_best = False
        self.over_time = 0.0
        self.reset()

    def reset(self):
        self.state = PLAYING
        self.theme_cur = self.theme_prev = 0
        self.theme_mix = 1.0
        self.player_x = W / 2
        self.travel = 0.0
        self.score_f = 0.0
        self.dist_f = 0.0
        self.level = 1
        self.speed = BASE_SPEED
        self.trains, self.waste, self.powers, self.stations = [], [], [], []
        self.train_acc = 0.0
        self.waste_acc = 0.0
        self.power_acc = 0.0
        self.next_station = STATION_EVERY * 0.6
        self.lives = LIVES
        self.invincible = 0.0
        self.shield = False
        self.magnet = 0.0
        self.carry = None
        self.combo = 0
        self.combo_timer = 0.0
        self.sorted = 0
        self.shake = 0.0
        self.flash = 0.0
        self.banner = 2600.0
        self.full_cd = 0.0
        self.floaters = []
        self.mouse_active = True
        particles.clear()

    @property
    def score(self):
        return int(self.score_f)

    @property
    def distance(self):
        return int(self.dist_f)

    def float_text(self, text, x, y, color):
        self.floaters.append([text, x, y, 1200.0, color])

    def end_run(self):
        self.new_best = self.score > self.high_score
        self.high_score = max(self.high_score, self.score)
        self.over_time = time.time()
        self.state = GAME_OVER
        audio.play("over")

    def hit(self):
        px = self.player_x
        if self.shield:
            self.shield = False
            self.invincible = 900.0
            self.shake = 10.0
            audio.play("crash")
            spawn_particles(px, PLAYER_Y, 30, [(60, 180, 255), WHITE, CYAN], speed=(2, 9),
                            life=(300, 800), size=(3, 8))
            self.float_text("SHIELD SAVED YOU!", px, PLAYER_Y - 190, CYAN)
            return
        self.lives -= 1
        self.combo = 0
        self.combo_timer = 0.0
        self.shake = 24.0
        self.flash = 1.0
        audio.play("crash")
        spawn_particles(px, PLAYER_Y, 55, [ORANGE, YELLOW, RED, (80, 80, 88), WHITE],
                        speed=(2, 11), life=(450, 1100), size=(4, 10))
        if self.lives <= 0:
            self.end_run()
        else:
            self.invincible = 2000.0

    # ---------- spawning ----------
    def spawn_train(self):
        if self.stations:
            return                              # a calm stretch while a station approaches
        recent = {o["lane"] for o in self.trains if o["y"] < 450}
        lanes = [0, 1, 2]
        if len(recent) >= 2:                    # never block all three tracks
            lanes = list(recent)
        self.trains.append({"lane": random.choice(lanes), "y": -30.0, "col": random.choice(TRAIN_COLORS)})

    def free_lanes(self):
        busy = {o["lane"] for o in self.trains if o["y"] < 400}
        return [l for l in (0, 1, 2) if l not in busy] or [0, 1, 2]

    def spawn_waste(self):
        name = random.choice(list(ITEMS))
        self.waste.append({"lane": random.choice(self.free_lanes()), "y": -40.0, "name": name,
                           "spin": random.uniform(0, 6)})

    def spawn_power(self):
        self.powers.append({"lane": random.choice(self.free_lanes()), "y": -40.0,
                            "kind": random.choice(["shield", "magnet"])})

    def spawn_station(self):
        bins = ["wet", "dry", "plastic"]
        if self.level >= 3:
            random.shuffle(bins)               # later levels: bins change places, read the labels!
        self.stations.append({"y": -90.0, "bins": bins, "done": False})

    # ---------- sorting ----------
    def resolve_station(self, st):
        st["done"] = True
        px = self.player_x
        lane = min(range(3), key=lambda k: abs(LANES[k] - px))
        bx = LANES[lane]
        if self.carry is None:
            self.float_text("NOTHING TO SORT", bx, PLAYER_Y - 190, (200, 210, 230))
            return
        item_type = ITEMS[self.carry]
        chosen = st["bins"][lane]
        self.carry = None
        if chosen == item_type:
            self.combo = min(5, self.combo + 1)
            self.combo_timer = 9000.0
            pts = 50 * self.combo
            self.score_f += pts
            self.sorted += 1
            audio.play("good")
            self.float_text("+%d  RIGHT BIN!" % pts, bx, PLAYER_Y - 190, GREEN)
            spawn_particles(bx, PLAYER_Y - 80, 36, [BIN_COL[chosen], WHITE, YELLOW],
                            speed=(2, 8), life=(400, 900), size=(3, 7))
        else:
            self.combo = 0
            self.combo_timer = 0.0
            audio.play("bad")
            self.float_text("WRONG BIN!  -1 LIFE", bx, PLAYER_Y - 190, RED)
            self.lives -= 1
            self.shake = 14.0
            self.flash = 0.6
            if self.lives <= 0:
                self.end_run()

    # ---------- main update ----------
    def update_playing(self, dt, keys):
        f = dt / 16.667

        # steering: keyboard > camera hook > mouse
        kb = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        ext = external_x()
        if kb != 0:
            self.mouse_active = False
            self.player_x += kb * KEY_SPEED * f
        elif ext is not None:
            self.player_x += (ext - self.player_x) * (1 - (1 - FOLLOW) ** f)
        elif self.mouse_active:
            target = pygame.mouse.get_pos()[0]
            self.player_x += (target - self.player_x) * (1 - (1 - FOLLOW) ** f)
        self.player_x = clamp(self.player_x, LANES[0] - 70, LANES[2] + 70)
        px = self.player_x

        # level and speed
        old_level = self.level
        self.level = 1 + int(self.dist_f // LEVEL_DIST)
        self.speed = min(MAX_SPEED, BASE_SPEED + (self.level - 1) * SPEED_STEP)
        if self.level > old_level:
            self.banner = 2400.0
            audio.play("level")
            new_theme = ((self.level - 1) // 2) % len(THEMES)
            if new_theme != self.theme_cur:
                self.theme_prev, self.theme_cur, self.theme_mix = self.theme_cur, new_theme, 0.0
        if self.theme_mix < 1.0:
            self.theme_mix = min(1.0, self.theme_mix + dt / 3000.0)

        step = self.speed * f
        self.travel += step
        d = step * 0.02
        self.dist_f += d
        self.score_f += d * 0.5

        # spawning
        self.train_acc += step
        if self.train_acc >= max(360.0, 820.0 - self.level * 45.0):
            self.train_acc = 0.0
            self.spawn_train()
        self.waste_acc += step
        if self.waste_acc >= 380.0:
            self.waste_acc = 0.0
            self.spawn_waste()
        self.power_acc += step
        if self.power_acc >= 2800.0:
            self.power_acc = 0.0
            self.spawn_power()
        if self.dist_f >= self.next_station and not self.stations:
            self.next_station += STATION_EVERY
            self.spawn_station()

        # movement (trains rush down faster than the ground scrolls)
        for o in self.trains:
            o["y"] += step * 1.5
        for lst in (self.waste, self.powers, self.stations):
            for o in lst:
                o["y"] += step

        # timers
        self.invincible = max(0.0, self.invincible - dt)
        self.magnet = max(0.0, self.magnet - dt)
        self.combo_timer = max(0.0, self.combo_timer - dt)
        if self.combo_timer <= 0:
            self.combo = 0
        self.flash = max(0.0, self.flash - dt / 500.0)
        self.banner = max(0.0, self.banner - dt)
        self.full_cd = max(0.0, self.full_cd - dt)

        # trains: the train body is a rectangle ending at its front (y); the runner is a circle
        if self.invincible <= 0:
            for o in self.trains[:]:
                tx = LANES[o["lane"]]
                if abs(px - tx) < TRAIN_W / 2 + 18 and o["y"] > PLAYER_Y - 22 and o["y"] - TRAIN_L < PLAYER_Y + 22:
                    self.trains.remove(o)
                    self.hit()
                    if self.state != PLAYING:
                        return

        # waste
        reach = 270 if self.magnet > 0 else 70
        for o in self.waste[:]:
            if abs(o["y"] - PLAYER_Y) < 48 and abs(LANES[o["lane"]] - px) < reach:
                ox = LANES[o["lane"]]
                if self.carry is None:
                    self.carry = o["name"]
                    self.waste.remove(o)
                    audio.play("pick")
                    self.float_text(ITEM_NAME[o["name"]], ox, PLAYER_Y - 190, YELLOW)
                    spawn_particles(ox, PLAYER_Y, 12, [YELLOW, WHITE], speed=(1, 5), life=(250, 550), size=(2, 5))
                elif self.full_cd <= 0:
                    self.full_cd = 1200.0
                    self.float_text("HANDS FULL - SORT IT FIRST", ox, PLAYER_Y - 190, (200, 210, 230))

        # power-ups
        for o in self.powers[:]:
            if abs(o["y"] - PLAYER_Y) < 48 and abs(LANES[o["lane"]] - px) < 80:
                ox = LANES[o["lane"]]
                self.powers.remove(o)
                audio.play("power")
                if o["kind"] == "shield":
                    self.shield = True
                    self.float_text("SHIELD ON!", ox, PLAYER_Y - 190, CYAN)
                else:
                    self.magnet = 8000.0
                    self.float_text("MAGNET! 8 SECONDS", ox, PLAYER_Y - 190, (255, 120, 120))

        # sorting stations
        for st in self.stations:
            if not st["done"] and st["y"] >= PLAYER_Y:
                self.resolve_station(st)
                if self.state != PLAYING:
                    return

        self.trains = [o for o in self.trains if o["y"] - TRAIN_L < H + 40]
        self.waste = [o for o in self.waste if o["y"] < H + 60]
        self.powers = [o for o in self.powers if o["y"] < H + 60]
        self.stations = [o for o in self.stations if o["y"] < H + 120]

        for fl in self.floaters:
            fl[3] -= dt
            fl[2] -= 0.7 * f
        self.floaters = [fl for fl in self.floaters if fl[3] > 0]


# =====================================================
# RENDERING
# =====================================================
def sc_of(y):
    """Things shrink toward the horizon and grow as they come down to the runner."""
    return clamp(0.42 + 0.58 * (y / float(PLAYER_Y)), 0.3, 1.3)


def draw_bin(x, y, kind, s):
    """Front-facing bin standing on the platform; y is the ground line."""
    w, h = int(150 * s), int(110 * s)
    if w < 10:
        return
    col = BIN_COL[kind]
    r = pygame.draw.rect
    x, y = int(x), int(y)
    rr = max(2, int(12 * s))
    pygame.draw.ellipse(screen, (24, 26, 30), (x - int(w * 0.55), y - int(h * 0.08), int(w * 1.1), max(3, int(h * 0.18))))
    r(screen, shade(col, 0.55), (x - w // 2, y - h, w, h), border_radius=rr)
    r(screen, col, (x - w // 2 + int(5 * s), y - h + int(22 * s), w - int(10 * s), h - int(27 * s)), border_radius=rr)
    r(screen, shade(col, 1.25), (x - w // 2 - int(4 * s), y - h, w + int(8 * s), max(3, int(22 * s))), border_radius=rr)
    lab = LABELS[kind]
    lw = int(lab.get_width() * s)
    if lw >= 20:
        lh = max(4, int(lab.get_height() * lw / float(lab.get_width())))
        screen.blit(pygame.transform.smoothscale(lab, (lw, lh)), (x - lw // 2, y - int(h * 0.58)))


def draw_train(x, y, col, night, s):
    """Front of a train coming toward us; y is the bottom (where it touches the track)."""
    w, h = int(TRAIN_W * s), int(TRAIN_L * s)
    if w < 8:
        return
    x, y = int(x), int(y)
    r = pygame.draw.rect
    rr = max(2, int(w * 0.12))
    pygame.draw.ellipse(screen, (24, 26, 30), (x - int(w * 0.6), y - int(h * 0.07), int(w * 1.2), max(3, int(h * 0.14))))
    r(screen, shade(col, 0.55), (x - w // 2, y - h, w, h), border_radius=rr)
    r(screen, col, (x - w // 2 + max(1, int(w * 0.04)), y - h + max(1, int(h * 0.03)), w - max(2, int(w * 0.08)), int(h * 0.94)),
      border_radius=rr)
    r(screen, shade(col, 1.35), (x - w // 2, y - h, w, max(2, int(h * 0.12))), border_radius=rr)                # roof edge
    r(screen, (28, 38, 58), (x - int(w * 0.38), y - int(h * 0.80), int(w * 0.76), int(h * 0.30)), border_radius=rr)   # windscreen
    r(screen, (120, 170, 220), (x - int(w * 0.34), y - int(h * 0.77), int(w * 0.28), max(2, int(h * 0.07))))
    r(screen, YELLOW, (x - w // 2, y - int(h * 0.42), w, max(2, int(h * 0.07))))                                # stripe
    r(screen, (40, 42, 50), (x - w // 2, y - int(h * 0.17), w, max(2, int(h * 0.12))), border_radius=max(1, rr // 2))  # bumper
    for sd in (-1, 1):
        r(screen, (22, 22, 26), (x + sd * int(w * 0.36) - int(w * 0.07), y - int(h * 0.06), int(w * 0.14), max(2, int(h * 0.08))))
        pygame.draw.circle(screen, (255, 250, 200), (x + sd * int(w * 0.3), y - int(h * 0.26)), max(2, int(w * 0.09)))
        if night > 0.3:
            gw = max(8, int(160 * s))
            screen.blit(pygame.transform.smoothscale(GLOW, (gw, gw)), (x + sd * int(w * 0.3) - gw // 2, y - int(h * 0.26) - gw // 2))


def draw_player(g, now):
    """The runner seen from behind."""
    px, y = int(g.player_x), PLAYER_Y
    sw = math.sin(g.travel * 0.12)
    r = pygame.draw.rect
    pygame.draw.ellipse(screen, (25, 25, 30), (px - 36, y - 9, 72, 20))
    for s_ in (-1, 1):                                                          # legs and shoes
        ly = y - 4 - max(0.0, s_ * sw) * 14
        r(screen, (40, 52, 96), (px + s_ * 14 - 8, ly - 50, 16, 50), border_radius=5)
        pygame.draw.ellipse(screen, (30, 30, 36), (px + s_ * 14 - 11, ly - 9, 22, 12))
    r(screen, (255, 140, 20), (px - 25, y - 108, 50, 64), border_radius=11)       # vest from behind
    r(screen, (235, 240, 150), (px - 25, y - 88, 50, 7))
    r(screen, (235, 240, 150), (px - 25, y - 70, 50, 7))
    for s_ in (-1, 1):                                                          # arms
        sx = px + s_ * 25
        pygame.draw.line(screen, (255, 140, 20), (sx, y - 100), (sx + s_ * 7, y - 66 + s_ * sw * 8), 10)
        pygame.draw.circle(screen, (240, 190, 150), (int(sx + s_ * 7), int(y - 62 + s_ * sw * 8)), 6)
    pygame.draw.circle(screen, (60, 40, 30), (px, y - 124), 17)                  # hair
    pygame.draw.circle(screen, (40, 170, 90), (px, y - 129), 17)                 # cap
    r(screen, (30, 130, 70), (px - 17, y - 124, 34, 6))
    if g.carry:
        if g.level <= 2:
            pygame.draw.circle(screen, BIN_COL[ITEMS[g.carry]], (px, y - 176), 32, 3)
        draw_item(g.carry, px, y - 176, 22)
    if g.shield:
        pygame.draw.circle(screen, (60, 180, 255), (px, y - 70), 90, 4)
        pygame.draw.circle(screen, (170, 225, 255), (px, y - 70), 84, 1)
    if g.magnet > 0:
        pygame.draw.circle(screen, (255, 120, 120), (px, y - 70), 110 + int(6 * math.sin(now * 8)), 2)


def draw_tree(x, y, kind, r, s):
    x, y = int(x), int(y)
    pygame.draw.ellipse(screen, (16, 40, 24), (x - int(r * s), y - int(8 * s), int(2 * r * s), max(3, int(16 * s))))
    if kind == "tree":
        pygame.draw.rect(screen, (96, 64, 34), (x - max(1, int(7 * s)), y - int(70 * s), max(2, int(14 * s)), int(70 * s)))
        pygame.draw.circle(screen, (24, 96, 44), (x, y - int((60 + r) * s)), max(3, int(r * 1.3 * s)))
        pygame.draw.circle(screen, (46, 130, 60), (x - int(r * 0.3 * s), y - int((70 + r) * s)), max(2, int(r * 0.85 * s)))
        pygame.draw.circle(screen, (96, 180, 90), (x - int(r * 0.5 * s), y - int((78 + r) * s)), max(2, int(r * 0.35 * s)))
    else:
        pygame.draw.circle(screen, (34, 118, 54), (x, y - int(r * 0.6 * s)), max(3, int(r * 0.8 * s)))
        pygame.draw.circle(screen, (80, 165, 86), (x - int(8 * s), y - int(r * 0.8 * s)), max(2, int(r * 0.4 * s)))


def render_scene(g, show_player=True):
    now = time.time()
    th = theme_mix(g)
    rect = pygame.draw.rect
    off = g.travel

    # sky, sun and far hills
    for y in range(0, HORIZON + 6, 6):
        rect(screen, lerp_col(th["sky_top"], th["sky_bot"], clamp(y / float(HORIZON), 0, 1) ** 1.2), (0, y, W, 6))
    pygame.draw.circle(screen, th["sun"], (1040, 105), 36)
    pygame.draw.polygon(screen, th["hill"], [(0, HORIZON + 2)] + HILLS + [(W, HORIZON + 2)])

    # ground (clipped below the horizon)
    screen.set_clip(pygame.Rect(0, HORIZON, W, H - HORIZON))
    band, sub = int(off) // 120, int(off) % 120
    for k in range(-1, (H - HORIZON) // 120 + 3):
        rect(screen, th["grass"][(k - band) % 2], (0, HORIZON + k * 120 + sub, W, 120))
    base = int(off) % TEX_H
    for yy in range(HORIZON + base - TEX_H, H, TEX_H):
        screen.blit(GRASS_TEX, (0, yy))
    bx = int(W / 2 - BED_W / 2)
    rect(screen, th["ballast"], (bx, HORIZON, BED_W, H))
    for yy in range(HORIZON + base - TEX_H, H, TEX_H):
        screen.blit(BALLAST_TEX, (bx, yy))
    rect(screen, shade(th["ballast"], 0.7), (bx - 6, HORIZON, 6, H))
    rect(screen, shade(th["ballast"], 0.7), (bx + BED_W, HORIZON, 6, H))
    soff = int(off) % SLEEP_GAP
    for lx in LANES:
        lx = int(lx)
        for yy in range(HORIZON + soff - SLEEP_GAP, H, SLEEP_GAP):
            rect(screen, (98, 68, 42), (lx - 72, yy, 144, 14), border_radius=3)
            rect(screen, (70, 48, 30), (lx - 72, yy + 11, 144, 3))
        for sd in (-1, 1):
            rect(screen, (95, 98, 108), (lx + sd * 46 - 4, HORIZON, 8, H))
            rect(screen, (215, 218, 226), (lx + sd * 46 - 2, HORIZON, 4, H))
    screen.set_clip(None)

    # everything that stands on the ground, far to near (smaller y = farther away)
    items = []
    span = H - HORIZON + 140
    for side, i, o, kind, r in SCEN:
        y = HORIZON + (i * (span / SCEN_N) + off) % span
        items.append((y, "scen", (side, o, kind, r)))
    for st in g.stations:
        items.append((st["y"], "station", st))
    for o in g.waste:
        items.append((o["y"], "waste", o))
    for o in g.powers:
        items.append((o["y"], "power", o))
    for o in g.trains:
        items.append((o["y"], "train", o))
    if show_player:
        items.append((PLAYER_Y, "player", None))
    items.sort(key=lambda it: it[0])

    for y, kind, o in items:
        s = sc_of(y)
        if kind == "scen":
            side, off_x, tk, r = o
            x = W / 2 + side * (BED_W / 2 + 80 + off_x + r)
            draw_tree(x, y, tk, r, s)
        elif kind == "station":
            yy = int(y)
            pw = LANE_GAP * 2 + 280
            rect(screen, (150, 154, 164), (int(LANES[0] - 140), yy - int(14 * s), pw, max(4, int(30 * s))), border_radius=6)
            rect(screen, (235, 200, 40), (int(LANES[0] - 140), yy + int(14 * s), pw, max(2, int(6 * s))))
            for k in range(3):
                draw_bin(LANES[k], yy, o["bins"][k], s)
        elif kind == "waste":
            x = LANES[o["lane"]]
            bob = math.sin(now * 4 + o["spin"]) * 3 * s
            pygame.draw.ellipse(screen, (28, 28, 32), (int(x - 26 * s), int(y - 6 * s), int(52 * s), max(3, int(14 * s))))
            if g.level <= 2:
                pygame.draw.circle(screen, BIN_COL[ITEMS[o["name"]]], (int(x), int(y - 26 * s + bob)), max(4, int(36 * s)), max(1, int(3 * s)))
            draw_item(o["name"], x, y - 26 * s + bob, 22 * s)
        elif kind == "power":
            x, cy, rad = int(LANES[o["lane"]]), int(y - 34 * s + math.sin(now * 5) * 4 * s), max(4, int(30 * s))
            pygame.draw.circle(screen, (235, 70, 70) if o["kind"] == "magnet" else (60, 180, 255), (x, cy), rad)
            pygame.draw.circle(screen, WHITE, (x, cy), rad, max(1, int(4 * s)))
            k = rad / 30.0
            if o["kind"] == "shield":
                pygame.draw.polygon(screen, WHITE, [(x - 13 * k, cy - 14 * k), (x + 13 * k, cy - 14 * k), (x + 12 * k, cy + 2 * k),
                                                    (x, cy + 17 * k), (x - 12 * k, cy + 2 * k)])
            else:
                lw_ = max(2, int(6 * k))
                pygame.draw.arc(screen, WHITE, (x - 14 * k, cy - 12 * k, 28 * k, 28 * k), math.pi, math.tau, lw_)
                pygame.draw.line(screen, WHITE, (x - 14 * k, cy - 14 * k), (x - 14 * k, cy + 2 * k), lw_)
                pygame.draw.line(screen, WHITE, (x + 14 * k, cy - 14 * k), (x + 14 * k, cy + 2 * k), lw_)
        elif kind == "train":
            draw_train(LANES[o["lane"]], y, o["col"], th["night"], s)
        elif kind == "player":
            if g.invincible > 0 and int(now * 12) % 2 == 0:
                continue
            draw_player(g, now)

    # sunset / night tint
    if th["tint_a"] > 5:
        TINT.fill(th["tint_col"] + (int(th["tint_a"]),))
        screen.blit(TINT, (0, 0))
        if th["night"] > 0.3:                                    # keep the lit trains bright
            for o in g.trains:
                draw_train(LANES[o["lane"]], o["y"], o["col"], th["night"], sc_of(o["y"]))

    draw_particles()
    for text, x, y, life, col in g.floaters:
        draw_text(text, small_font, col, x, y, shadow=True, alpha=clamp(life / 400.0, 0, 1) * 255)


def draw_hud(g):
    screen.blit(HUD_PANEL, (20, 14))

    def stat(label, value, x, color):
        draw_text(label, tiny_font, (140, 165, 205), x, 26, center=False)
        draw_text(value, font, color, x, 44, center=False)

    stat("SCORE", g.score, 52, YELLOW)
    stat("DISTANCE", "%d m" % g.distance, 270, WHITE)
    stat("LEVEL", g.level, 470, GREEN)
    stat("SORTED", g.sorted, 620, CYAN)
    stat("BEST", max(g.high_score, g.score), 800, WHITE)
    draw_text("LIVES", tiny_font, (140, 165, 205), 1010, 26, center=False)
    for i in range(LIVES):
        draw_heart(1025 + i * 52, 66, 30, (235, 55, 70) if i < g.lives else (60, 65, 85))

    # what you are carrying (left grass area)
    screen.blit(CARRY_PANEL, (20, 112))
    draw_text("CARRYING", tiny_font, (140, 165, 205), 36, 122, center=False)
    if g.carry:
        draw_item(g.carry, 58, 172, 20)
        draw_text(ITEM_NAME[g.carry], tiny_font, WHITE, 88, 154, center=False)
        if g.level <= 2:
            kind = ITEMS[g.carry]
            draw_text("%s BIN" % BIN_NAME[kind], small_font, BIN_COL[kind], 88, 174, center=False)
        else:
            draw_text("find the bin!", tiny_font, (170, 190, 220), 88, 178, center=False)
    else:
        draw_text("EMPTY - grab waste", tiny_font, (170, 190, 220), 36, 160, center=False)

    # power-ups (right grass area) and combo
    y = 120
    if g.shield:
        draw_text("SHIELD READY", small_font, CYAN, W - 250, y, center=False, shadow=True)
        y += 30
    if g.magnet > 0:
        draw_text("MAGNET %.0fs" % (g.magnet / 1000.0), small_font, (255, 130, 130), W - 250, y, center=False, shadow=True)
        y += 30
    if g.combo > 1:
        pill = make_panel(250, 44, fill=(40, 30, 0, 210), border=YELLOW, radius=22, bw=2)
        screen.blit(pill, (W - 270, y))
        draw_text("SORT COMBO  x%d" % g.combo, small_font, YELLOW, W - 145, y + 22)

    if g.banner > 0:
        a = 255 * clamp(min(g.banner / 400.0, (2600 - g.banner) / 300.0 if g.banner > 2200 else 1.0), 0, 1)
        if g.level == 1 and g.distance < 25:
            draw_text("DODGE TRAINS  -  GRAB WASTE  -  SORT IT", big_font, WHITE, W // 2, 260, shadow=True, alpha=a)
            draw_text("be in the right bin's lane at the sorting station", small_font, YELLOW, W // 2, 305,
                      shadow=True, alpha=a)
        else:
            draw_text("LEVEL %d" % g.level, title_font, WHITE, W // 2, 260, shadow=True, alpha=a)
            draw_text(THEMES[g.theme_cur]["name"], font, YELLOW, W // 2, 315, shadow=True, alpha=a)

    mx = int(g.player_x)
    pygame.draw.polygon(screen, CYAN, [(mx, H - 40), (mx - 16, H - 12), (mx + 16, H - 12)])
    pygame.draw.polygon(screen, WHITE, [(mx, H - 40), (mx - 16, H - 12), (mx + 16, H - 12)], 2)

    if g.flash > 0:
        fl = pygame.Surface((W, H), pygame.SRCALPHA)
        fl.fill((255, 40, 40, int(120 * g.flash)))
        screen.blit(fl, (0, 0))


def draw_cursor():
    mx, my = pygame.mouse.get_pos()
    pygame.draw.circle(screen, WHITE, (mx, my), 11, 3)
    pygame.draw.circle(screen, CYAN, (mx, my), 4)


def draw_game_over(g):
    render_scene(g, show_player=False)
    screen.blit(DIM, (0, 0))
    screen.blit(OVER_PANEL, (230, 140))
    draw_text("GAME OVER", title_font, RED, 640, 230, shadow=True)
    draw_text("YOUR SCORE: %d" % g.score, big_font, YELLOW, 640, 325, shadow=True)
    if g.new_best:
        draw_text("NEW BEST SCORE!", font, GREEN, 640, 383)
    else:
        draw_text("BEST SCORE: %d" % g.high_score, font, ORANGE, 640, 383)
    draw_text("WASTE SORTED: %d      DISTANCE: %d M      LEVEL: %d" % (g.sorted, g.distance, g.level),
              small_font, WHITE, 640, 440)
    draw_text("A CLEAN RAILWAY IS A SAFE RAILWAY", font, CYAN, 640, 495)
    draw_text("CLICK OR PRESS SPACE TO PLAY AGAIN", font, GREEN, 640, 560)
    draw_cursor()


# =====================================================
# MAIN LOOP
# =====================================================
def main():
    g = Game()
    running = True
    while running:
        dt = min(clock.tick(FPS), 34)
        now = time.time()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEMOTION:
                g.mouse_active = True
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if g.state == GAME_OVER and now - g.over_time > GAMEOVER_LOCK:
                    g.reset()
                    g.player_x = clamp(pygame.mouse.get_pos()[0], 0, W)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_n:
                    audio.toggle()
                elif event.key == pygame.K_SPACE:
                    if g.state == GAME_OVER and now - g.over_time > GAMEOVER_LOCK:
                        g.reset()

        keys = pygame.key.get_pressed()
        update_particles(dt)
        g.shake = max(0.0, g.shake - dt * 0.05)

        if g.state == PLAYING:
            g.update_playing(dt, keys)
            if g.state == PLAYING:
                render_scene(g)
                draw_hud(g)
        if g.state == GAME_OVER:
            draw_game_over(g)

        if g.shake > 0.5:
            snap = screen.copy()
            screen.fill((0, 0, 0))
            m = int(g.shake)
            screen.blit(snap, (random.randint(-m, m), random.randint(-m, m)))

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()