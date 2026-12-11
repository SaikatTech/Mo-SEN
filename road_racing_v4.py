"""
ROAD RACING - THE HIND CLASSES   (v6 - realistic textures)
One-player projector game. Steer the car with the MOUSE.

CONTROLS
  Mouse left/right      steer the car
  The game starts at once.  After a crash: click or SPACE to play again
  Arrow keys / A D      keyboard steering (works too)
  N                     music on / off
  G                     low-graphics mode
  D                     debug info
  F12                   save a clean screenshot (png) next to this script
  ESC                   quit

MUSIC
  The game makes its own music (no files needed). If you put a file named
  music.ogg, music.mp3 or music.wav next to this script, it plays that instead.

INSTALL   pip install pygame
"""
import array
import math
import os
import random
import sys
import threading
import time

import pygame

# audio must be configured before pygame.init()
pygame.mixer.pre_init(22050, -16, 2, 512)
pygame.init()

# =====================================================
# SETTINGS
# =====================================================
W, H = 1280, 800
FPS = 60
HORIZON = 300
FULLSCREEN = True

FOLLOW = 0.35             # how fast the car follows the mouse (0..1 per frame)
KEY_SPEED = 11            # keyboard steering speed
GAMEOVER_WAIT = 8         # seconds before returning to the menu
START_DIRECTLY = True      # True: the game starts the moment you open it (no menu)
GAMEOVER_LOCK = 1.0       # ignore clicks for this long after a crash (no accidental restart)

# ---- gameplay ----
LIVES = 3
BASE_SPEED = 14.0
SPEED_STEP = 2.0
MAX_SPEED = 34.0
LEVEL_DIST = 400

# ---- audio ----
MUSIC_VOLUME = 0.55
MUSIC_FILES = ("music.ogg", "music.mp3", "music.wav")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

flags = pygame.SCALED | (pygame.FULLSCREEN if FULLSCREEN else 0)
screen = pygame.display.set_mode((W, H), flags)
pygame.display.set_caption("ROAD RACING - THE HIND CLASSES")
pygame.mouse.set_visible(False)
if FULLSCREEN:
    pygame.event.set_grab(True)       # keep the mouse inside the game window
clock = pygame.time.Clock()

WHITE = (255, 255, 255)
BLACK = (10, 15, 20)
BLUE = (25, 140, 255)
RED = (245, 55, 55)
YELLOW = (255, 220, 20)
GREEN = (60, 205, 95)
ORANGE = (255, 140, 20)
CYAN = (60, 220, 255)

title_font = pygame.font.SysFont("arial", 96, bold=True)
big_font = pygame.font.SysFont("arial", 44, bold=True)
font = pygame.font.SysFont("arial", 30, bold=True)
small_font = pygame.font.SysFont("arial", 21, bold=True)
tiny_font = pygame.font.SysFont("arial", 16, bold=True)


# =====================================================
# SMALL HELPERS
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
        img.set_alpha(alpha)
    rect = img.get_rect()
    if center:
        rect.center = (x, y)
    else:
        rect.topleft = (x, y)
    if shadow:
        sh = fnt.render(str(text), True, (0, 0, 0))
        sh.set_alpha(150 if alpha is None else min(150, alpha))
        screen.blit(sh, rect.move(3, 4))
    screen.blit(img, rect)


def make_panel(w, h, fill=(8, 16, 34, 205), border=(60, 140, 255), radius=24, bw=3):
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
# MUSIC + SOUND EFFECTS (made from scratch, no files needed)
# =====================================================
# An upbeat synthwave racing loop: A minor, Am - F - C - G, 124 BPM, 16 bars (~31 s).
BPM = 124
BEAT = 60.0 / BPM
BAR = BEAT * 4
TAU = 2.0 * math.pi


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def build_music_samples(sr):
    """Returns (left, right) lists of floats in -1..1. Pure Python, no extra libraries."""
    bars = 16
    n = int(BAR * bars * sr)
    mid = [0.0] * n          # centre: drums + bass + pad
    lead = [0.0] * n         # lead + arpeggio (gets echo and stereo width)
    cache = {}
    rnd = random.Random(5)

    def add(buf, start, samp, gain):
        end = min(n, start + len(samp))
        if end <= start:
            return
        for i, v in enumerate(samp[:end - start], start):
            buf[i] += v * gain

    def fade(i, m, a=60.0, r=200.0):
        return min(1.0, i / a, (m - i) / r)

    # ----- instruments -----
    def bass_note(f, dur):
        m = int(dur * sr)
        out = [0.0] * m
        for i in range(m):
            t = i / sr
            saw = 2.0 * ((f * t) % 1.0) - 1.0
            out[i] = (0.62 * math.sin(TAU * f * t) + 0.28 * saw) * math.exp(-t * 3.2) * fade(i, m)
        return out

    def pluck_note(f, dur):
        m = int(dur * sr)
        out = [0.0] * m
        for i in range(m):
            t = i / sr
            saw = 2.0 * ((f * t) % 1.0) - 1.0
            sq = 1.0 if (f * 2.003 * t) % 1.0 < 0.5 else -1.0
            out[i] = (0.6 * saw + 0.3 * sq) * math.exp(-t * 13.0) * fade(i, m, 30.0, 100.0)
        return out

    def lead_note(f, dur):
        m = int(dur * sr)
        out = [0.0] * m
        for i in range(m):
            t = i / sr
            vib = 1.0 + 0.0045 * math.sin(TAU * 5.5 * t) * min(1.0, t / 0.25)
            a = 2.0 * ((f * vib * t) % 1.0) - 1.0
            b = 2.0 * ((f * vib * 1.006 * t) % 1.0) - 1.0
            env = min(1.0, t / 0.015) * min(1.0, (dur - t) / 0.10)
            out[i] = (a + b) * 0.5 * env
        return out

    def pad_chord(tones, dur):
        m = int(dur * sr)
        out = [0.0] * m
        for f in tones:
            for i in range(m):
                t = i / sr
                out[i] += math.sin(TAU * f * t) + 0.35 * math.sin(TAU * f * 2.0 * t + 0.6)
        for i in range(m):
            t = i / sr
            out[i] *= min(1.0, t / 0.35) * min(1.0, (dur - t) / 0.5) / (len(tones) * 1.6)
        return out

    def kick():
        m = int(0.24 * sr)
        out = [0.0] * m
        ph = 0.0
        for i in range(m):
            t = i / sr
            ph += TAU * (46.0 + 120.0 * math.exp(-t * 32.0)) / sr
            out[i] = math.sin(ph) * math.exp(-t * 12.0) * fade(i, m, 8.0, 100.0)
        return out

    def snare():
        m = int(0.20 * sr)
        out = [0.0] * m
        for i in range(m):
            t = i / sr
            out[i] = (rnd.uniform(-1, 1) * math.exp(-t * 20.0) * 0.8
                      + math.sin(TAU * 185.0 * t) * math.exp(-t * 28.0) * 0.5)
        return out

    def hat(length=0.05, decay=85.0):
        m = int(length * sr)
        out = [0.0] * m
        prev = 0.0
        for i in range(m):
            t = i / sr
            x = rnd.uniform(-1, 1)
            out[i] = (x - prev) * math.exp(-t * decay) * 0.55     # crude high-pass
            prev = x
        return out

    def get(key, fn, *args):
        k = (key,) + args
        s = cache.get(k)
        if s is None:
            s = fn(*args)
            cache[k] = s
        return s

    def at(seconds):
        return int(round(seconds * sr))

    # ----- the song -----
    bass_roots = [33, 29, 36, 31]                        # A1  F1  C2  G1
    bass_pat = [0, 0, 12, 0, 0, 12, 0, 7]
    pads = [[57, 60, 64], [57, 60, 65], [55, 60, 64], [55, 59, 62]]
    arp_pat = [0, 1, 2, 3, 2, 1, 2, 1, 0, 1, 2, 3, 2, 1, 2, 3]
    phrases = [
        [(0, 76, 1), (1, 72, .5), (1.5, 74, .5), (2, 76, 1), (3, 79, 1)],
        [(0, 77, 1), (1, 76, .5), (1.5, 72, .5), (2, 74, 1), (3, 72, 1)],
        [(0, 76, 1), (1, 79, 1), (2, 76, .5), (2.5, 74, .5), (3, 72, 1)],
        [(0, 74, 1), (1, 71, .5), (1.5, 74, .5), (2, 79, 1.5), (3.5, 77, .5)],
    ]

    for bar in range(bars):
        c = bar % 4
        t0 = bar * BAR

        add(mid, at(t0), get("pad", pad_chord, tuple(midi_hz(m) for m in pads[c]), BAR), 0.30)

        for k, off in enumerate(bass_pat):
            f = midi_hz(bass_roots[c] + off)
            add(mid, at(t0 + k * BEAT / 2), get("bass", bass_note, f, BEAT * 0.5), 0.55)

        if bar >= 2:
            tones = pads[c] + [pads[c][0] + 12]
            for k, idx in enumerate(arp_pat):
                f = midi_hz(tones[idx] + 12)
                add(lead, at(t0 + k * BEAT / 4), get("pluck", pluck_note, f, BEAT * 0.25), 0.22)

        for b in range(4):
            add(mid, at(t0 + b * BEAT), get("kick", kick), 0.85)
            if bar >= 2 and b in (1, 3):
                add(mid, at(t0 + b * BEAT), get("snare", snare), 0.42)
            if bar >= 1:
                add(mid, at(t0 + b * BEAT + BEAT / 2), get("hat", hat), 0.30)
                if bar >= 8:
                    add(mid, at(t0 + b * BEAT + BEAT / 4), get("hat2", hat, 0.03, 120.0), 0.18)
                    add(mid, at(t0 + b * BEAT + BEAT * 0.75), get("hat2", hat, 0.03, 120.0), 0.18)

        if bar >= 4:
            shift = 12 if bar >= 12 else 0
            for off, m, ln in phrases[c]:
                f = midi_hz(m + shift)
                add(lead, at(t0 + off * BEAT), get("lead", lead_note, f, ln * BEAT * 0.96), 0.32)

    # echo on the lead (dotted eighth, the classic synthwave delay)
    d = int(BEAT * 0.75 * sr)
    for i in range(d, n):
        lead[i] += 0.30 * lead[i - d]

    # stereo: right channel hears the lead a hair later
    h = int(0.012 * sr)
    left = [mid[i] + lead[i] * 0.9 for i in range(n)]
    right = [mid[i] + lead[(i - h) % n] * 0.9 for i in range(n)]
    peak = max(max(map(abs, left)), max(map(abs, right)), 1e-6)
    k = 0.85 / peak
    return [x * k for x in left], [x * k for x in right]


def samples_to_bytes(left, right, channels):
    n = len(left)
    if channels == 2:
        out = array.array("h", [0]) * (2 * n)
        out[0::2] = array.array("h", [int(clamp(x, -1, 1) * 32000) for x in left])
        out[1::2] = array.array("h", [int(clamp(x, -1, 1) * 32000) for x in right])
    else:
        out = array.array("h", [int(clamp((a + b) * 0.5, -1, 1) * 32000)
                                for a, b in zip(left, right)])
    return out.tobytes()


def sfx_samples(kind, sr):
    """Tiny sound effects. Returns a list of floats."""
    out = []
    rnd = random.Random(1)

    def tone(freq, dur, vol=0.35, wave="sq", decay=6.0, slide=0.0):
        m = int(dur * sr)
        ph = 0.0
        for i in range(m):
            t = i / sr
            f = freq + slide * t
            ph += f / sr
            if wave == "sq":
                v = 1.0 if (ph % 1.0) < 0.5 else -1.0
            elif wave == "saw":
                v = 2.0 * (ph % 1.0) - 1.0
            else:
                v = math.sin(TAU * ph)
            out.append(v * vol * math.exp(-t * decay) * min(1.0, i / 40.0))

    if kind == "coin":
        tone(988, 0.06, decay=3.0)
        tone(1319, 0.22, decay=9.0)
    elif kind == "level":
        for f in (523, 659, 784, 1047):
            tone(f, 0.09, decay=3.0)
        tone(1319, 0.3, decay=6.0)
    elif kind == "crash":
        m = int(0.55 * sr)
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


class Audio:
    """Loads the music in the background so the game starts instantly."""

    def __init__(self):
        self.ok = False
        self.on = True
        self.sfx = {}
        self.sound = None
        self.chan = None
        self.file_music = False
        self.started = False
        self._data = None
        self._failed = False
        self.volume = MUSIC_VOLUME
        info = pygame.mixer.get_init()
        if not info:
            print("No audio device found - the game will be silent.")
            return
        self.sr, _, self.channels = info
        self.ok = True
        for name in MUSIC_FILES:
            path = os.path.join(BASE_DIR, name)
            if os.path.exists(path):
                try:
                    pygame.mixer.music.load(path)
                    self.file_music = True
                    break
                except pygame.error as e:
                    print("Could not load", name, ":", e)
        if not self.file_music:
            threading.Thread(target=self._build, daemon=True).start()
        for k in ("coin", "level", "crash", "over"):
            s = sfx_samples(k, self.sr)
            self.sfx[k] = pygame.mixer.Sound(buffer=samples_to_bytes(s, s, self.channels))
            self.sfx[k].set_volume(0.7)

    def _build(self):
        try:
            l, r = build_music_samples(self.sr)
            self._data = samples_to_bytes(l, r, self.channels)
        except Exception as e:
            print("Music generation failed:", e)
            self._failed = True

    def poll(self):
        """Call every frame: starts the music as soon as it is ready."""
        if not self.ok or self.started:
            return
        if self.file_music:
            pygame.mixer.music.set_volume(self.volume if self.on else 0.0)
            pygame.mixer.music.play(-1, fade_ms=1500)
            self.started = True
        elif self._data is not None:
            self.sound = pygame.mixer.Sound(buffer=self._data)
            self._data = None
            pygame.mixer.set_reserved(1)
            self.chan = pygame.mixer.Channel(0)
            self.chan.set_volume(self.volume if self.on else 0.0)
            self.chan.play(self.sound, loops=-1, fade_ms=1500)
            self.started = True

    def set_level(self, v):
        """Change the music volume (used to quieten it on game over)."""
        self.volume = v
        if not self.ok or not self.on:
            return
        if self.file_music:
            pygame.mixer.music.set_volume(v)
        elif self.chan:
            self.chan.set_volume(v)

    def toggle(self):
        self.on = not self.on
        if self.file_music:
            pygame.mixer.music.set_volume(self.volume if self.on else 0.0)
        elif self.chan:
            self.chan.set_volume(self.volume if self.on else 0.0)

    def play(self, name):
        if self.ok and self.on and name in self.sfx:
            self.sfx[name].play()


audio = Audio()


# =====================================================
# WORLD GEOMETRY (true perspective road)
# =====================================================
Z0 = 260.0                      # perspective strength
Z_SPAWN = 4200.0                # how far ahead objects appear
T_PLAYER = 0.72                 # where the player sits on screen (0 = horizon, 1 = bottom)
SPAN = H - HORIZON
PLAYER_Y = int(HORIZON + T_PLAYER * SPAN)
Z_PLAYER = Z0 * (1.0 / T_PLAYER - 1.0)
HIT_DZ = 34.0
CURVE_AMP = 100.0
STRIPE, RUMBLE, DASH = 90.0, 55.0, 110.0
SCEN_SPACING = 150.0
SCEN_COUNT = int(Z_SPAWN / SCEN_SPACING) + 3


def road_width(t):
    return 150 + t * 520


def road_center(t, travel):
    z = Z0 * (1.0 / max(t, 0.02) - 1.0)
    s = z + travel
    curve = math.sin(s * 0.00045) + 0.35 * math.sin(s * 0.0011 + 1.7)
    return W / 2 + curve * CURVE_AMP * (1.0 - 0.55 * t)


def lane_x(lane, t, travel):
    c = road_center(t, travel)
    w = road_width(t)
    return c - w / 2 + (lane + 0.5) * w / 3


# =====================================================
# THEMES (day -> sunset -> night, changes with level)
# =====================================================
THEMES = [
    dict(name="SUNNY DAY",
         sky_top=(28, 100, 222), sky_bot=(132, 196, 246),
         sun=(255, 246, 170), sun_glow=(255, 240, 170), sun_pos=(1010, 125), sun_r=46,
         mountains=[((125, 165, 205), HORIZON - 8, 85, 0.006),
                    ((92, 136, 175), HORIZON + 2, 55, 0.011)],
         grass=((64, 190, 84), (54, 176, 76)), road=((62, 62, 70), (56, 56, 64)),
         tint=((0, 0, 0), 0), glow=0.0, cloud=225, stars=False, fog=(132, 196, 246)),
    dict(name="SUNSET",
         sky_top=(48, 35, 105), sky_bot=(244, 142, 90),
         sun=(255, 214, 120), sun_glow=(255, 150, 70), sun_pos=(800, HORIZON - 8), sun_r=66,
         mountains=[((120, 72, 125), HORIZON - 8, 85, 0.006),
                    ((76, 46, 98), HORIZON + 2, 55, 0.011)],
         grass=((70, 138, 72), (62, 124, 66)), road=((62, 54, 68), (56, 48, 62)),
         tint=((255, 120, 40), 36), glow=0.6, cloud=150, stars=False, fog=(244, 142, 90)),
    dict(name="NIGHT RUN",
         sky_top=(4, 6, 22), sky_bot=(28, 42, 92),
         sun=(236, 240, 255), sun_glow=(120, 150, 255), sun_pos=(1000, 115), sun_r=34,
         mountains=[((28, 36, 74), HORIZON - 8, 85, 0.006),
                    ((16, 22, 52), HORIZON + 2, 55, 0.011)],
         grass=((24, 74, 50), (19, 64, 44)), road=((42, 44, 58), (36, 38, 50)),
         tint=((10, 15, 60), 92), glow=1.0, cloud=45, stars=True, fog=(28, 42, 92)),
]


BG_PAD = 120                    # extra width so the far hills can slide when the road curves
BGW = W + 2 * BG_PAD


def make_background(th, seed):
    rnd = random.Random(seed)
    s = pygame.Surface((BGW, H)).convert()
    s.fill(th["grass"][0])
    for y in range(0, HORIZON + 70):
        t = clamp(y / (HORIZON + 20.0), 0, 1)
        pygame.draw.line(s, lerp_col(th["sky_top"], th["sky_bot"], t ** 1.2), (0, y), (BGW, y))
    if th["stars"]:
        for _ in range(230):
            x, y = rnd.randint(0, BGW), rnd.randint(0, HORIZON - 50)
            b = rnd.randint(140, 255)
            s.set_at((x, y), (b, b, b))
            if rnd.random() < 0.18:
                pygame.draw.circle(s, (b, b, b), (x, y), 1)
    sx, sy = th["sun_pos"]
    sx += BG_PAD
    glow = pygame.Surface((520, 520), pygame.SRCALPHA)
    for r in range(260, 0, -4):
        a = int(80 * (1 - r / 260.0) ** 2)
        pygame.draw.circle(glow, th["sun_glow"] + (a,), (260, 260), r)
    s.blit(glow, (sx - 260, sy - 260))
    pygame.draw.circle(s, th["sun"], (sx, sy), th["sun_r"])
    for col, base, amp, freq in th["mountains"]:
        phase = rnd.random() * 10
        pts = [(0, HORIZON + 6)]
        for x in range(0, BGW + 41, 40):
            h = amp * (0.55 + 0.45 * math.sin(x * freq + phase)) \
                + amp * 0.35 * math.sin(x * freq * 2.7 + phase * 1.7)
            pts.append((x, base - max(h, amp * 0.1)))
        pts.append((BGW, HORIZON + 6))
        pygame.draw.polygon(s, col, pts)
    # distant tree line along the horizon
    hz = lerp_col(th["mountains"][-1][0], th["grass"][0], 0.5)
    for x in range(-10, BGW + 10, 7):
        r = rnd.randint(7, 15)
        pygame.draw.circle(s, shade(hz, rnd.uniform(0.85, 1.1)), (x, HORIZON + 4 - r // 2), r)
    pygame.draw.rect(s, hz, (0, HORIZON + 2, BGW, 12))
    return s


def make_fog(col):
    """Haze that fades the far ground into the sky colour. It only covers the ground
    (below the horizon), so there is no bright band across the sky."""
    s = pygame.Surface((W, 80), pygame.SRCALPHA)
    for y in range(80):
        a = int(150 * (1 - y / 80.0) ** 1.8)
        pygame.draw.line(s, col + (a,), (0, y), (W, y))
    return s


THEME_ASSETS = [dict(bg=make_background(t, 11 + i), fog=make_fog(t["fog"]))
                for i, t in enumerate(THEMES)]


# =====================================================
# SPRITES
# =====================================================
CAR_COLORS = [(235, 50, 50), (255, 140, 20), (160, 70, 220), (235, 235, 235),
              (35, 190, 110), (250, 205, 30), (30, 190, 220)]
SPR = {}


def register(name, surf, anchor_y, lights=()):
    SPR[name] = {"s": surf, "ay": anchor_y, "key": name, "lights": lights}


def finish_sprite(s, edge=60, shine=55, shadow=55):
    """Adds rounded-edge darkening, a glossy top highlight and bottom shade,
    clipped to the sprite's own shape. This is what makes the flat shapes look solid."""
    w, h = s.get_size()
    clip = pygame.mask.from_surface(s, 40).to_surface(setcolor=(255, 255, 255, 255),
                                                       unsetcolor=(0, 0, 0, 0))
    e = pygame.Surface((w, h), pygame.SRCALPHA)
    for x in range(w):
        a = int(edge * (abs(x - w / 2.0) / (w / 2.0)) ** 2.2)
        pygame.draw.line(e, (0, 0, 0, a), (x, 0), (x, h))
    sh = pygame.Surface((w, h), pygame.SRCALPHA)
    dk = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        f = y / float(h)
        if f < 0.45:
            pygame.draw.line(sh, (255, 255, 255, int(shine * (1 - f / 0.45) ** 1.6)), (0, y), (w, y))
        if f > 0.6:
            pygame.draw.line(dk, (0, 0, 0, int(shadow * ((f - 0.6) / 0.4) ** 1.4)), (0, y), (w, y))
    for layer in (e, sh, dk):
        layer.blit(clip, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        s.blit(layer, (0, 0))
    return s


def _bbox(pts):
    xs = [p_[0] for p_ in pts]
    ys = [p_[1] for p_ in pts]
    x0, y0 = int(min(xs)), int(min(ys))
    return x0, y0, int(max(xs)) + 1 - x0, int(max(ys)) + 1 - y0


def _gradient(w, h, c1, c2):
    g = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    for i in range(h):
        pygame.draw.line(g, lerp_col(c1, c2, i / max(1, h - 1)) + (255,), (0, i), (w, i))
    return g


def grect(s, rect, c1, c2, radius=0):
    """Rounded rectangle filled with a top-to-bottom colour gradient."""
    x, y, w, h = rect
    g = _gradient(w, h, c1, c2)
    m = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, w, h), border_radius=radius)
    g.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(g, (x, y))


def gpoly(s, pts, c1, c2):
    """Polygon filled with a top-to-bottom colour gradient."""
    x0, y0, w, h = _bbox(pts)
    g = _gradient(w, h, c1, c2)
    m = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.polygon(m, (255, 255, 255, 255), [(x - x0, y - y0) for x, y in pts])
    g.blit(m, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    s.blit(g, (x0, y0))


def apoly(s, pts, rgba):
    """Semi-transparent polygon (used for reflections and highlights)."""
    x0, y0, w, h = _bbox(pts)
    t = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.polygon(t, rgba, [(x - x0, y - y0) for x, y in pts])
    s.blit(t, (x0, y0))


def make_car_sprite(body, player=False):
    """Rear view of a glossy car: gradient paint, glass with sky reflections, chrome and lights."""
    w, h = 100, 150
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    for x in (cx - 43, cx + 29):                                         # tires
        for y0, hh in ((100, 40), (22, 30)):
            grect(s, (x, y0, 14, hh), (46, 46, 54), (10, 10, 13), 5)
            pygame.draw.line(s, (92, 92, 104), (x + 2, y0 + 4), (x + 2, y0 + hh - 5), 1)
    grect(s, (cx - 39, 16, 78, 124), shade(body, 0.55), shade(body, 0.30), 21)     # dark outline
    grect(s, (cx - 37, 16, 74, 120), shade(body, 1.30), shade(body, 0.78), 19)     # painted body
    # bonnet
    gpoly(s, [(cx - 26, 18), (cx + 26, 18), (cx + 31, 42), (cx - 31, 42)], shade(body, 1.6), shade(body, 1.1))
    apoly(s, [(cx - 15, 20), (cx - 5, 20), (cx - 11, 40), (cx - 22, 40)], (255, 255, 255, 80))
    # windscreen
    gpoly(s, [(cx - 27, 42), (cx + 27, 42), (cx + 29, 50), (cx - 29, 50)], (74, 112, 152), (14, 22, 36))
    apoly(s, [(cx - 25, 43), (cx + 5, 43), (cx - 2, 49), (cx - 27, 49)], (170, 210, 255, 120))
    # roof
    gpoly(s, [(cx - 28, 50), (cx + 28, 50), (cx + 31, 70), (cx - 31, 70)], shade(body, 1.45), shade(body, 0.95))
    apoly(s, [(cx - 18, 53), (cx + 8, 53), (cx + 2, 67), (cx - 22, 67)], (255, 255, 255, 62))
    # rear window with sky reflection
    gpoly(s, [(cx - 29, 70), (cx + 29, 70), (cx + 33, 94), (cx - 33, 94)], (44, 66, 96), (8, 14, 24))
    apoly(s, [(cx - 27, 72), (cx + 27, 72), (cx + 23, 80), (cx - 30, 80)], (150, 200, 255, 110))
    apoly(s, [(cx - 22, 72), (cx - 8, 72), (cx - 22, 92), (cx - 31, 92)], (255, 255, 255, 62))
    # boot lid
    gpoly(s, [(cx - 34, 94), (cx + 34, 94), (cx + 36, 122), (cx - 36, 122)], shade(body, 1.38), shade(body, 0.78))
    apoly(s, [(cx - 29, 98), (cx + 29, 98), (cx + 31, 103), (cx - 31, 103)], (255, 255, 255, 85))
    if player:
        for y0, y1 in ((18, 42), (50, 70), (96, 120)):                   # racing stripes
            pygame.draw.rect(s, (240, 242, 248), (cx - 9, y0, 6, y1 - y0))
            pygame.draw.rect(s, (240, 242, 248), (cx + 3, y0, 6, y1 - y0))
        grect(s, (cx - 38, 108, 76, 8), (40, 52, 80), (10, 14, 26), 3)    # spoiler
        pygame.draw.rect(s, (120, 150, 200), (cx - 38, 108, 76, 2), border_radius=1)
    # rear bumper, tail lights, number plate, exhausts
    grect(s, (cx - 38, 120, 76, 17), (52, 54, 62), (14, 14, 18), 7)
    for lx in (cx - 35, cx + 17):
        grect(s, (lx, 122, 18, 9), (255, 84, 84), (170, 12, 22), 3)
        apoly(s, [(lx + 2, 123), (lx + 12, 123), (lx + 9, 126), (lx + 2, 126)], (255, 215, 215, 170))
    pygame.draw.rect(s, (238, 238, 228), (cx - 10, 125, 20, 8), border_radius=2)
    pygame.draw.rect(s, (60, 60, 70), (cx - 10, 125, 20, 8), 1, border_radius=2)
    grect(s, (cx - 44, 58, 8, 7), shade(body, 1.2), shade(body, 0.7), 2)  # mirrors
    grect(s, (cx + 36, 58, 8, 7), shade(body, 1.2), shade(body, 0.7), 2)
    for ex in (cx - 20, cx + 20):
        pygame.draw.circle(s, (150, 154, 162), (ex, 139), 5)
        pygame.draw.circle(s, (24, 24, 28), (ex, 139), 3)
    return finish_sprite(s, 62, 38, 55)


def make_truck_sprite(accent):
    w, h = 100, 190
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    for x in (cx - 44, cx + 30):
        pygame.draw.rect(s, (18, 18, 22), (x, 134, 14, 44), border_radius=5)
        pygame.draw.rect(s, (18, 18, 22), (x, 96, 14, 34), border_radius=5)
    pygame.draw.rect(s, (60, 64, 74), (cx - 38, 20, 76, 156), border_radius=8)
    pygame.draw.rect(s, (232, 234, 238), (cx - 40, 8, 80, 150), border_radius=8)
    pygame.draw.rect(s, (252, 252, 255), (cx - 40, 8, 80, 22), border_radius=8)
    pygame.draw.rect(s, accent, (cx - 40, 36, 80, 12))
    pygame.draw.rect(s, shade(accent, 0.7), (cx - 40, 44, 80, 4))
    pygame.draw.line(s, (170, 174, 184), (cx, 52), (cx, 150), 3)
    pygame.draw.line(s, (200, 204, 212), (cx - 38, 100), (cx + 38, 100), 2)
    for hx in (cx - 8, cx + 5):
        pygame.draw.rect(s, (130, 134, 144), (hx, 96, 3, 14))
    pygame.draw.rect(s, (50, 54, 64), (cx - 40, 152, 80, 18), border_radius=5)
    for lx in (cx - 37, cx + 21):
        pygame.draw.rect(s, (255, 45, 45), (lx, 155, 16, 9), border_radius=3)
        pygame.draw.rect(s, (255, 170, 170), (lx + 2, 156, 7, 3), border_radius=1)
    pygame.draw.rect(s, (240, 240, 228), (cx - 10, 160, 20, 8), border_radius=2)
    return finish_sprite(s, 55, 55, 45)


def leaf_crown(s, cx, cy, rx, ry, rnd, n, base, lo=5, hi=11):
    """Foliage made of many small leaf clumps, lit from the top-left."""
    for _ in range(n):
        a = rnd.uniform(0, math.tau)
        r = math.sqrt(rnd.random())
        x = cx + math.cos(a) * rx * r
        y = cy + math.sin(a) * ry * r
        light = 0.58 + 0.60 * clamp((cx - x) / rx * 0.5 + (cy - y) / ry * 0.7 + 0.5, 0.0, 1.0)
        pygame.draw.circle(s, shade(base, light * rnd.uniform(0.85, 1.12)), (int(x), int(y)), rnd.randint(lo, hi))


def make_pine():
    w, h = 110, 200
    rnd = random.Random(11)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    grect(s, (cx - 8, 150, 16, 46), (118, 80, 44), (60, 38, 20), 3)
    for k in range(5):
        apex, base, hw = 6 + k * 30, 54 + k * 32, 20 + k * 8
        pygame.draw.polygon(s, (16, 68, 38), [(cx, apex), (cx - hw, base), (cx + hw, base)])
        for _ in range(110):
            ty = rnd.uniform(apex, base)
            half = hw * (ty - apex) / float(base - apex)
            x = cx + rnd.uniform(-half, half)
            lit = clamp((cx - x) / float(hw) * 0.55 + 0.5, 0.0, 1.0) * rnd.uniform(0.55, 1.1)
            col = lerp_col((14, 62, 36), (86, 178, 96), clamp(lit, 0.0, 1.0))
            pygame.draw.line(s, col, (x, ty), (x + rnd.uniform(-5, 5), ty + rnd.uniform(3, 9)), 2)
    return finish_sprite(s, 50, 22, 65)


def make_round_tree():
    w, h = 120, 190
    rnd = random.Random(12)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    grect(s, (cx - 9, 104, 18, 82), (124, 86, 48), (58, 36, 18), 4)         # trunk
    for _ in range(14):                                                     # bark lines
        bx = cx + rnd.randint(-6, 6)
        by = rnd.randint(110, 175)
        pygame.draw.line(s, (50, 30, 16), (bx, by), (bx + rnd.randint(-1, 1), by + rnd.randint(6, 16)), 1)
    leaf_crown(s, cx, 76, 56, 58, rnd, 80, (18, 76, 34), 9, 16)            # shadowed core
    leaf_crown(s, cx, 72, 54, 55, rnd, 240, (40, 134, 54))                  # main foliage
    leaf_crown(s, cx - 14, 54, 30, 28, rnd, 50, (118, 200, 92), 3, 6)       # sun-lit highlights
    return finish_sprite(s, 40, 22, 70)


def make_lamp():
    s = pygame.Surface((40, 170), pygame.SRCALPHA)
    pygame.draw.rect(s, (70, 74, 84), (17, 14, 6, 154), border_radius=2)
    pygame.draw.rect(s, (90, 94, 104), (17, 14, 2, 154))
    pygame.draw.ellipse(s, (255, 238, 170), (8, 4, 24, 14))
    pygame.draw.ellipse(s, (255, 255, 230), (13, 6, 14, 7))
    return s


def make_cloud(scale):
    """Soft, layered cloud: many translucent puffs, bright on top, blue-grey underneath."""
    rnd = random.Random(int(scale * 100))
    w, h = int(260 * scale), int(100 * scale)
    K = 2
    BW, BH = w * K, h * K
    big = pygame.Surface((BW, BH), pygame.SRCALPHA)
    puffs = []
    for _ in range(int(30 * scale + 14)):
        u = rnd.random()
        dome = math.sin(u * math.pi)
        x = BW * (0.14 + 0.72 * u)
        y = BH * (0.70 - 0.40 * dome * rnd.random())
        r = BH * (0.17 + 0.16 * dome * rnd.random())
        puffs.append((x, y, r))
    puffs.sort(key=lambda p_: -p_[1])                      # low puffs first, high ones on top
    for x, y, r in puffs:
        lit = clamp(1.0 - (y / BH - 0.28) / 0.5, 0.0, 1.0)  # 1 = top (sunlit), 0 = bottom (shaded)
        col = lerp_col((168, 184, 212), (255, 255, 255), lit ** 0.8)
        ri = int(r)
        tmp = pygame.Surface((ri * 2 + 2, ri * 2 + 2), pygame.SRCALPHA)
        for i in range(10):
            pygame.draw.circle(tmp, col + (int(22 + i * 15),), (ri + 1, ri + 1), max(1, int(ri * (1.0 - i * 0.07))))
        big.blit(tmp, (int(x - ri - 1), int(y - ri - 1)))
    return pygame.transform.smoothscale(big, (w, h))


def make_bush():
    w, h = 120, 70
    rnd = random.Random(13)
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    leaf_crown(s, 60, 42, 52, 26, rnd, 70, (22, 90, 40), 7, 12)
    leaf_crown(s, 60, 38, 50, 24, rnd, 150, (44, 140, 58), 4, 8)
    leaf_crown(s, 48, 28, 24, 12, rnd, 30, (120, 200, 96), 2, 4)
    return finish_sprite(s, 45, 25, 65)


def make_sign():
    w, h = 120, 180
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    for x in (cx - 30, cx + 25):
        pygame.draw.rect(s, (110, 114, 124), (x, 70, 5, 108))
    pygame.draw.rect(s, (255, 255, 255), (cx - 54, 12, 108, 66), border_radius=7)
    pygame.draw.rect(s, (16, 110, 64), (cx - 50, 16, 100, 58), border_radius=5)
    pygame.draw.rect(s, (255, 255, 255), (cx - 38, 26, 50, 7), border_radius=3)
    pygame.draw.rect(s, (255, 255, 255), (cx - 38, 40, 34, 6), border_radius=3)
    pygame.draw.polygon(s, (255, 255, 255), [(cx + 40, 44), (cx + 20, 28), (cx + 20, 36),
                                             (cx + 6, 36), (cx + 6, 52), (cx + 20, 52), (cx + 20, 60)])
    return finish_sprite(s, 40, 40, 30)


def make_glow(color, size=128):
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    c = size // 2
    for r in range(c, 0, -2):
        a = int(130 * (1 - r / float(c)) ** 2)
        pygame.draw.circle(s, color + (a,), (c, c), r)
    return s


def make_cone():
    w, h = 300, 330
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        f = y / float(h)
        half = lerp(25, 95, f)
        a = int(75 * f ** 1.5)
        pygame.draw.line(s, (255, 240, 190, a), (w / 2 - half, y), (w / 2 + half, y))
    return s


def build_sprites():
    for i, col in enumerate(CAR_COLORS):
        register("car%d" % i, make_car_sprite(col), 140, [(-26, -31), (26, -31)])
    register("player", make_car_sprite((25, 140, 255), player=True), 140, [(-26, -31), (26, -31)])
    for i, col in enumerate(CAR_COLORS[:4]):
        register("truck%d" % i, make_truck_sprite(col), 178, [(-29, -20), (29, -20)])
    register("pine", make_pine(), 196)
    register("round", make_round_tree(), 186)
    register("lamp", make_lamp(), 166)
    register("bush", make_bush(), 62)
    register("sign", make_sign(), 176)
    sh = pygame.Surface((130, 34), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (0, 0, 0, 105), (0, 0, 130, 34))
    pygame.draw.ellipse(sh, (0, 0, 0, 60), (14, 6, 102, 22))
    register("shadow", sh, 17)


build_sprites()
CLOUD_SPRITES = [make_cloud(s) for s in (0.8, 1.1, 1.5)]
GLOWS = {"red": make_glow((255, 50, 40)), "warm": make_glow((255, 215, 130)),
         "gold": make_glow((255, 220, 60))}
CONE = make_cone()
HUD_PANEL = make_panel(1240, 84, border=(40, 110, 220), radius=20, bw=2)
MENU_PANEL = make_panel(940, 590, fill=(6, 14, 32, 215), radius=36)
OVER_PANEL = make_panel(820, 520, fill=(6, 12, 28, 225), border=(245, 70, 70), radius=34)
DIM = pygame.Surface((W, H), pygame.SRCALPHA)
DIM.fill((0, 0, 0, 150))
TINT = pygame.Surface((W, H), pygame.SRCALPHA)
FXS = pygame.Surface((W, H), pygame.SRCALPHA)          # white speed streaks are drawn here


def make_vignette():
    sw, sh = 64, 40
    v = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for y in range(sh):
        for x in range(sw):
            dx = (x - sw / 2.0 + 0.5) / (sw / 2.0)
            dy = (y - sh / 2.0 + 0.5) / (sh / 2.0)
            d = math.sqrt(dx * dx + dy * dy) / 1.414
            v.set_at((x, y), (0, 0, 0, int(clamp((d - 0.45) / 0.55, 0, 1) ** 1.6 * 255)))
    return pygame.transform.smoothscale(v, (W, H))


VIGNETTE = make_vignette()
_sr = random.Random(21)
STREAKS = []
for _k in range(24):
    _a = math.radians(_sr.uniform(12, 52))
    if _k % 2:
        _a = math.pi - _a
    STREAKS.append((_a, _sr.random(), _sr.uniform(0.6, 1.3)))

# ---- asphalt: grain, worn wheel tracks, patches, oil stains and cracks ----
RT_W, RT_H = 512, 256


def make_road_texture():
    rnd = random.Random(33)
    lay = pygame.Surface((RT_W, RT_H), pygame.SRCALPHA)
    for k in range(3):                                   # worn wheel tracks in every lane
        for off in (-0.085, 0.085):
            xc = int(((k + 0.5) / 3.0 + off) * RT_W)
            for dx in range(-15, 16):
                pygame.draw.line(lay, (0, 0, 0, int(36 * (1 - abs(dx) / 16.0))), (xc + dx, 0), (xc + dx, RT_H))
    for _ in range(7):                                   # repair patches
        c = (0, 0, 0, 22) if rnd.random() < 0.6 else (255, 255, 255, 10)
        pygame.draw.rect(lay, c, (rnd.randint(0, RT_W - 120), rnd.randint(0, RT_H - 60),
                                  rnd.randint(60, 120), rnd.randint(20, 50)), border_radius=6)
    for _ in range(5):                                   # oil stains
        pygame.draw.ellipse(lay, (0, 0, 0, 30), (rnd.randint(0, RT_W - 50), rnd.randint(0, RT_H - 30),
                                                 rnd.randint(18, 50), rnd.randint(10, 26)))
    for _ in range(9):                                   # cracks
        x, y = rnd.uniform(0, RT_W), rnd.uniform(0, RT_H)
        for _ in range(rnd.randint(10, 28)):
            nx, ny = x + rnd.uniform(-7, 7), y + rnd.uniform(1, 6)
            pygame.draw.line(lay, (0, 0, 0, 80), (x, y), (nx, ny), 1)
            x, y = nx, ny
    n = RT_W * RT_H
    raw = bytes(rnd.getrandbits(8) for _ in range(n))
    col = raw.translate(bytes(255 if i > 128 else 0 for i in range(256)))
    alp = raw.translate(bytes(((i - 128) // 5) if i > 128 else ((128 - i) // 4) for i in range(256)))
    buf = bytearray(4 * n)
    buf[0::4] = col
    buf[1::4] = col
    buf[2::4] = col
    buf[3::4] = alp
    lay.blit(pygame.image.frombuffer(bytes(buf), (RT_W, RT_H), "RGBA").copy(), (0, 0))
    return lay


# ---- grass: three blade sizes (fine far away, bigger close to the camera) ----
GRASS_H = 192


def make_grass_texture(blade, count, seed):
    rnd = random.Random(seed)
    s = pygame.Surface((W + 64, GRASS_H), pygame.SRCALPHA)
    cols = [(14, 52, 22), (30, 104, 42), (66, 156, 66), (112, 204, 90), (18, 70, 30)]
    for _ in range(count):
        x, y = rnd.randint(0, W + 64), rnd.randint(0, GRASS_H)
        ln = rnd.randint(blade, blade * 3)
        pygame.draw.line(s, rnd.choice(cols) + (rnd.randint(40, 120),), (x, y),
                         (x + rnd.randint(-blade, blade), y - ln), max(1, blade // 2))
    return s


ROAD_TEX = make_road_texture()
GRASS_TEX = [make_grass_texture(1, 16000, 1), make_grass_texture(2, 9000, 2), make_grass_texture(4, 4200, 3)]
sprite_cache = {}


def scaled(spr, sc):
    q = max(2, int(sc * 48))
    key = (spr["key"], q)
    img = sprite_cache.get(key)
    if img is None:
        base = spr["s"]
        w = max(2, base.get_width() * q // 48)
        h = max(2, base.get_height() * q // 48)
        img = pygame.transform.smoothscale(base, (w, h))
        if len(sprite_cache) > 2500:
            sprite_cache.clear()
        sprite_cache[key] = img
    return img


def blit_sprite(spr, x, y, sc):
    if sc < 0.02:
        return
    img = scaled(spr, sc)
    ratio = img.get_height() / float(spr["s"].get_height())
    screen.blit(img, (int(x - img.get_width() / 2), int(y - spr["ay"] * ratio)))


_rs = random.Random(7)
SCEN = {}
for _side in (-1, 1):
    for _i in range(SCEN_COUNT):
        SCEN[(_side, _i)] = (3 if _i % 13 == 5 else _rs.choice([0, 0, 1, 1, 2]),
                             _rs.randint(0, 90), _i % 7 == 0)


# =====================================================
# PARTICLES
# =====================================================
particles = []     # [x, y, vx, vy, life_left, life_total, color, size, gravity]


def spawn_particles(x, y, n, colors, speed=(2, 8), life=(400, 900), size=(3, 8),
                    gravity=0.15, up=0.0):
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
MENU, PLAYING, GAME_OVER = range(3)


class Game:
    def __init__(self):
        self.state = MENU
        self.high_score = 0
        self.new_best = False
        self.game_over_time = 0.0
        self.travel = 0.0
        self.theme_cur = self.theme_prev = 0
        self.theme_mix = 1.0
        self.low_fx = False
        self.debug = False
        self.mouse_active = True
        self.clouds = [[random.uniform(0, W), random.uniform(30, HORIZON - 100),
                        random.uniform(5, 14), random.randrange(3)] for _ in range(6)]
        self.reset_run_vars()

    def reset_run_vars(self):
        self.player_x = W / 2
        self.steer = 0.0
        self.score_f = 0.0
        self.distance_f = 0.0
        self.level = 1
        self.speed = BASE_SPEED
        self.traffic = []
        self.coins = []
        self.spawn_acc = 0.0
        self.coin_acc = 0.0
        self.coin_streak = 0
        self.coin_lane = 1
        self.lives = LIVES
        self.invincible = 0.0
        self.combo = 0
        self.combo_timer = 0.0
        self.shake = 0.0
        self.flash = 0.0
        self.banner = 0.0
        self.puff_t = 0.0

    @property
    def score(self):
        return int(self.score_f)

    @property
    def distance(self):
        return int(self.distance_f)

    # ---------- run control ----------
    def start_run(self):
        self.reset_run_vars()
        particles.clear()
        self.theme_cur = self.theme_prev = 0
        self.theme_mix = 1.0
        self.banner = 1800.0
        self.mouse_active = True
        self.player_x = clamp(pygame.mouse.get_pos()[0], 0, W)
        audio.set_level(MUSIC_VOLUME)
        self.state = PLAYING

    def end_run(self):
        self.new_best = self.score > self.high_score
        self.high_score = max(self.high_score, self.score)
        self.game_over_time = time.time()
        self.state = GAME_OVER
        audio.set_level(MUSIC_VOLUME * 0.45)
        audio.play("over")

    # ---------- ambient ----------
    def update_ambient(self, dt):
        for c in self.clouds:
            c[0] += c[2] * dt / 1000.0
            if c[0] > W + 250:
                c[0] = -300
        if self.theme_mix < 1.0:
            self.theme_mix = min(1.0, self.theme_mix + dt / 3000.0)

    # ---------- spawning ----------
    def spawn_traffic(self):
        recent = {o["lane"] for o in self.traffic if o["z"] > Z_SPAWN - 1000}
        lanes = [0, 1, 2]
        if len(recent) >= 2:               # never block all three lanes
            lanes = list(recent)
        if self.coin_streak > 0 and self.coin_lane in lanes and len(lanes) > 1:
            lanes.remove(self.coin_lane)
        lane = random.choice(lanes)
        if self.level >= 2 and random.random() < 0.16:
            sprite = "truck%d" % random.randrange(4)
            width = 66
        else:
            sprite = "car%d" % random.randrange(len(CAR_COLORS))
            width = 60
        self.traffic.append({"lane": lane, "z": Z_SPAWN, "pz": Z_SPAWN,
                             "sprite": sprite, "w": width})

    def update_coins_spawn(self, step):
        self.coin_acc += step
        if self.coin_streak > 0:
            if self.coin_acc >= 150:
                self.coin_acc = 0
                self.coins.append({"lane": self.coin_lane, "z": Z_SPAWN, "pz": Z_SPAWN,
                                   "spin": random.uniform(0, 6)})
                self.coin_streak -= 1
        elif self.coin_acc >= 1500:
            self.coin_acc = 0
            busy = {o["lane"] for o in self.traffic if o["z"] > Z_SPAWN - 700}
            free = [l for l in (0, 1, 2) if l not in busy] or [0, 1, 2]
            self.coin_lane = random.choice(free)
            self.coin_streak = random.randint(3, 6)

    # ---------- play update ----------
    def update_playing(self, dt, keys):
        f = dt / 16.667

        # ---- steering: keyboard if an arrow key is held, otherwise the mouse ----
        kb = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        old_x = self.player_x
        if kb != 0:
            self.mouse_active = False
            self.player_x += kb * KEY_SPEED * f
        elif self.mouse_active:
            target = pygame.mouse.get_pos()[0]
            self.player_x += (target - self.player_x) * (1 - (1 - FOLLOW) ** f)

        c = road_center(T_PLAYER, self.travel)
        rw = road_width(T_PLAYER)
        self.player_x = clamp(self.player_x, c - rw / 2 + 44, c + rw / 2 - 44)
        vx = (self.player_x - old_x) / max(f, 0.01)
        self.steer += (clamp(-vx * 0.9, -9, 9) - self.steer) * 0.25

        old_level = self.level
        self.level = 1 + int(self.distance_f // LEVEL_DIST)
        self.speed = min(MAX_SPEED, BASE_SPEED + (self.level - 1) * SPEED_STEP)
        if self.level > old_level:
            self.banner = 2200.0
            audio.play("level")
            new_theme = ((self.level - 1) // 3) % len(THEMES)
            if new_theme != self.theme_cur:
                self.theme_prev, self.theme_cur, self.theme_mix = self.theme_cur, new_theme, 0.0

        step = self.speed * f
        self.travel += step
        d = step * 0.04
        self.distance_f += d
        self.score_f += d * 0.5

        self.spawn_acc += step
        if self.spawn_acc >= max(560.0, 1500.0 - self.level * 85.0):
            self.spawn_acc = 0.0
            self.spawn_traffic()
        self.update_coins_spawn(step)

        for o in self.traffic:
            o["pz"] = o["z"]
            o["z"] -= step * 0.72
        for cn in self.coins:
            cn["pz"] = cn["z"]
            cn["z"] -= step

        self.invincible = max(0.0, self.invincible - dt)
        self.combo_timer = max(0.0, self.combo_timer - dt)
        if self.combo_timer <= 0:
            self.combo = 0
        self.flash = max(0.0, self.flash - dt / 500.0)
        self.banner = max(0.0, self.banner - dt)

        px = self.player_x
        for o in self.traffic[:]:
            crossed = o["pz"] >= Z_PLAYER - HIT_DZ and o["z"] <= Z_PLAYER + HIT_DZ
            if crossed and self.invincible <= 0:
                ox = lane_x(o["lane"], T_PLAYER, self.travel)
                if abs(ox - px) < o["w"] - 2:
                    self.traffic.remove(o)
                    self.hit()
                    if self.state != PLAYING:
                        return
        for cn in self.coins[:]:
            if cn["pz"] >= Z_PLAYER - 40 and cn["z"] <= Z_PLAYER + 40:
                cx_ = lane_x(cn["lane"], T_PLAYER, self.travel)
                if abs(cx_ - px) < 56:
                    self.coins.remove(cn)
                    self.combo = min(5, self.combo + 1)
                    self.combo_timer = 2200.0
                    self.score_f += 10 * self.combo
                    audio.play("coin")
                    spawn_particles(px, PLAYER_Y - 60, 14, [YELLOW, WHITE, (255, 240, 140)],
                                    speed=(2, 7), life=(300, 650), size=(3, 6), gravity=0.05, up=2)

        self.traffic = [o for o in self.traffic if o["z"] > -220]
        self.coins = [c_ for c_ in self.coins if c_["z"] > -220]

        self.puff_t -= dt
        if self.puff_t <= 0:
            self.puff_t = 55.0
            slide = abs(vx) > 5                      # steering hard: white tire smoke
            for sx in (-19, 19):
                spawn_particles(px + sx, PLAYER_Y + 4, 2 if slide else 1,
                                [(240, 240, 245), (215, 218, 226)] if slide else [(205, 208, 218), (160, 164, 176)],
                                speed=(0.3, 1.6 if slide else 1.2), life=(300, 700 if slide else 480),
                                size=(4, 9) if slide else (3, 6), gravity=-0.01)

    def hit(self):
        self.lives -= 1
        self.combo = 0
        self.combo_timer = 0
        self.shake = 24.0
        self.flash = 1.0
        audio.play("crash")
        px = self.player_x
        spawn_particles(px, PLAYER_Y - 50, 55, [ORANGE, YELLOW, RED, (80, 80, 88), WHITE],
                        speed=(2, 11), life=(450, 1100), size=(4, 10), gravity=0.22, up=3)
        if self.lives <= 0:
            self.end_run()
        else:
            self.invincible = 2000.0


game = Game()


# =====================================================
# RENDERING
# =====================================================
def theme_colors(g):
    a, b, m = THEMES[g.theme_prev], THEMES[g.theme_cur], g.theme_mix
    grass = [lerp_col(a["grass"][i], b["grass"][i], m) for i in (0, 1)]
    road = [lerp_col(a["road"][i], b["road"][i], m) for i in (0, 1)]
    tint_col = lerp_col(a["tint"][0], b["tint"][0], m)
    tint_a = lerp(a["tint"][1], b["tint"][1], m)
    glow = lerp(a["glow"], b["glow"], m)
    cloud = lerp(a["cloud"], b["cloud"], m)
    return grass, road, tint_col, tint_a, glow, cloud


def render_scene(g, show_traffic=True, show_player=True):
    now = time.time()
    travel = g.travel
    grass, road, tint_col, tint_a, glow_f, cloud_a = theme_colors(g)
    A, B = THEME_ASSETS[g.theme_prev], THEME_ASSETS[g.theme_cur]

    # sky (the far hills slide a little when the road bends: parallax)
    shift = int(-(road_center(0.05, travel) - W / 2) * 0.4)
    bx = -BG_PAD + shift
    if g.theme_mix < 1.0:
        screen.blit(A["bg"], (bx, 0))
        B["bg"].set_alpha(int(255 * g.theme_mix))
        screen.blit(B["bg"], (bx, 0))
    else:
        B["bg"].set_alpha(None)
        screen.blit(B["bg"], (bx, 0))
    if not g.low_fx:
        for cx_, cy_, _, var in g.clouds:
            spr = CLOUD_SPRITES[var]
            spr.set_alpha(int(cloud_a))
            screen.blit(spr, (int(cx_), int(cy_)))

    # ground, shoulder, asphalt, white lines and guard rails: perspective strips
    rect = pygame.draw.rect
    STEP = 3
    fancy = not g.low_fx
    road_s = [[shade(road[s_], 0.965 + 0.009 * k) for k in range(8)] for s_ in (0, 1)]
    grass_s = [[shade(grass[s_], 0.95 + 0.014 * k) for k in range(8)] for s_ in (0, 1)]
    dirt = lerp_col(grass[0], (150, 134, 104), 0.75)
    dirt_s = (dirt, shade(dirt, 0.93))
    LINE_S = [lerp_col(road[0], (236, 236, 230), k / 15.0) for k in range(16)]
    RAIL_A = [lerp_col(dirt, (200, 204, 210), k / 15.0) for k in range(16)]
    RAIL_B = [lerp_col(dirt, (160, 165, 174), k / 15.0) for k in range(16)]
    POST = 140.0
    last_post = None
    for y in range(HORIZON, H, STEP):
        t = max(0.004, (y + STEP * 0.5 - HORIZON) / float(SPAN))
        z = Z0 * (1.0 / t - 1.0)
        d = z + travel
        cx_ = road_center(t, travel)
        rw = road_width(t)
        left = cx_ - rw / 2
        stripe = int(d / STRIPE) % 2
        nz = ((int(d / 14.0) * 2654435761) >> 9) & 7        # fine grain so the surface looks textured
        rect(screen, grass_s[stripe][nz], (0, y, W, STEP))
        if fancy:                                            # grass blades
            lvl = 0 if t < 0.35 else (1 if t < 0.7 else 2)
            screen.blit(GRASS_TEX[lvl], (-((int(d / 40.0) * 13) % 64), y),
                        (0, (int(d / 3.0) * 5) % (GRASS_H - STEP), W + 64, STEP))
        sw = rw * 0.13
        rect(screen, dirt_s[stripe], (int(left - sw), y, int(sw) + 1, STEP))
        rect(screen, dirt_s[stripe], (int(left + rw), y, int(sw) + 1, STEP))
        rect(screen, road_s[stripe][nz], (int(left), y, int(rw) + 1, STEP))
        if fancy and t > 0.22:                               # asphalt texture, stretched to the road width
            row = ROAD_TEX.subsurface((0, int(d / 2.5) % (RT_H - STEP), RT_W, STEP))
            screen.blit(pygame.transform.scale(row, (int(rw) + 1, STEP)), (int(left), y))
        lw = max(1, int(rw * 0.016))
        fi = int((clamp(t / 0.30, 0.0, 1.0) ** 0.8) * 15)     # far away = faded, near = bright white
        line = LINE_S[fi]
        rect(screen, line, (int(left + rw * 0.025), y, lw + 1, STEP))
        rect(screen, line, (int(left + rw * 0.975) - lw, y, lw + 1, STEP))
        if int(d / DASH) % 2 == 0:
            for k in (1, 2):
                rect(screen, line, (int(left + rw * k / 3.0 - lw / 2), y, lw + 1, STEP))
        if fancy and t > 0.03:
            sc_ = t / T_PLAYER
            ro = rw * 0.5 + sw + rw * 0.05
            hi = max(3, int(5 * sc_))
            ry1, ry2 = int(y - 34 * sc_), int(y - 17 * sc_)
            rail = (RAIL_A if int(d / 95.0) % 2 == 0 else RAIL_B)[fi]
            for sd in (-1, 1):
                rxl = int(cx_ + sd * ro)
                rect(screen, rail, (rxl - 1, ry1, 3, hi))
                rect(screen, rail, (rxl - 1, ry2, 3, hi))
            pidx = int(d / POST)
            if pidx != last_post:
                last_post = pidx
                ph_, pw = max(3, int(36 * sc_)), max(2, int(5 * sc_))
                for sd in (-1, 1):
                    rxl = int(cx_ + sd * ro)
                    rect(screen, (92, 96, 106), (rxl - pw // 2, int(y - ph_), pw, ph_))
                    rect(screen, line, (rxl - pw // 2, int(y - ph_), pw, hi))

    # distance fog
    if g.theme_mix < 1.0:
        A["fog"].set_alpha(None)
        screen.blit(A["fog"], (0, HORIZON - 2))
        B["fog"].set_alpha(int(255 * g.theme_mix))
        screen.blit(B["fog"], (0, HORIZON - 2))
    else:
        B["fog"].set_alpha(None)
        screen.blit(B["fog"], (0, HORIZON - 2))

    # white speed streaks rushing past the sides
    if not g.low_fx and g.state == PLAYING:
        sp = g.speed / MAX_SPEED
        FXS.fill((0, 0, 0, 0))
        ox, oy = W / 2, HORIZON - 20
        for ang, off, ln in STREAKS:
            ph = (now * (0.9 + 1.4 * sp) + off) % 1.0
            r1 = 220 + (ph ** 1.7) * 950
            r2 = r1 + (20 + 170 * ph) * ln * (0.5 + sp)
            a = int(80 * min(1.0, ph * 2.2) * (0.35 + 0.65 * sp))
            ca, sa = math.cos(ang), math.sin(ang)
            pygame.draw.line(FXS, (255, 255, 255, a), (ox + ca * r1, oy + sa * r1),
                             (ox + ca * r2, oy + sa * r2), 1 + int(ph * 1.5))
        screen.blit(FXS, (0, 0))

    # build and draw everything that has depth, far to near
    items = []
    for side in (-1, 1):
        for i in range(SCEN_COUNT):
            z = (i * SCEN_SPACING - travel) % (SCEN_COUNT * SCEN_SPACING)
            items.append((z, "scen", (side, i)))
    if show_traffic:
        for o in g.traffic:
            items.append((o["z"], "traffic", o))
        for c in g.coins:
            items.append((c["z"], "coin", c))
    if show_player:
        items.append((Z_PLAYER, "player", None))
    items.sort(key=lambda it: -it[0])

    glows = []
    for z, kind, data in items:
        t = Z0 / (Z0 + z)
        y = HORIZON + t * SPAN
        sc = t / T_PLAYER
        if kind == "scen":
            side, i = data
            var, off, lamp = SCEN[(side, i)]
            c_ = road_center(t, travel)
            rw = road_width(t)
            if lamp:
                x = c_ + side * (rw * 0.74 + 30 * sc)
                blit_sprite(SPR["lamp"], x, y, sc)
                if glow_f > 0.3 and sc > 0.06:
                    glows.append(("warm", x, y - 154 * sc, sc * 0.9))
            elif var == 3:
                x = c_ + side * (rw * 0.78 + 70 * sc)
                blit_sprite(SPR["sign"], x, y, sc * 0.95)
            else:
                x = c_ + side * (rw * 0.76 + (70 + off) * sc)
                if -250 < x < W + 250:
                    blit_sprite(SPR["shadow"], x, y, sc * (1.5 if var < 2 else 0.9))
                    blit_sprite(SPR[("pine", "round", "bush")[var]], x, y, sc * (0.95 if var < 2 else 0.9))
        elif kind == "traffic":
            x = lane_x(data["lane"], t, travel)
            spr = SPR[data["sprite"]]
            blit_sprite(SPR["shadow"], x, y, sc * (1.0 if data["w"] < 62 else 1.15))
            blit_sprite(spr, x, y, sc)
            if glow_f > 0.3 and sc > 0.08:
                for lx, ly in spr["lights"]:
                    glows.append(("red", x + lx * sc, y + ly * sc, sc * 0.45))
        elif kind == "coin":
            x = lane_x(data["lane"], t, travel)
            r = 21 * sc
            if r >= 2:
                wd = max(2.0, r * abs(math.cos(now * 5.0 + data["spin"])))
                cy_ = y - 34 * sc
                pygame.draw.ellipse(screen, (0, 0, 0), (x - r * 0.9, y - 4 * sc, r * 1.8, r * 0.35))
                pygame.draw.ellipse(screen, (190, 125, 10), (x - wd, cy_ - r, wd * 2, r * 2))
                pygame.draw.ellipse(screen, YELLOW, (x - wd * 0.86, cy_ - r * 0.86, wd * 1.72, r * 1.72))
                pygame.draw.ellipse(screen, (255, 245, 150), (x - wd * 0.55, cy_ - r * 0.55, wd * 1.1, r * 1.1), max(1, int(2 * sc)))
        elif kind == "player":
            px = int(g.player_x)
            if g.invincible > 0 and int(now * 12) % 2 == 0:
                continue
            blit_sprite(SPR["shadow"], px, PLAYER_Y, 1.0)
            img = pygame.transform.rotozoom(SPR["player"]["s"], g.steer, 1.0)
            screen.blit(img, img.get_rect(center=(px, PLAYER_Y - 65)))
            if glow_f > 0.3:
                glows.append(("red", px - 26, PLAYER_Y - 31, 0.5))
                glows.append(("red", px + 26, PLAYER_Y - 31, 0.5))

    # night / sunset color tint (HUD is drawn afterwards, so it stays bright)
    if tint_a > 5 and not g.low_fx:
        TINT.fill(tint_col + (int(tint_a),))
        screen.blit(TINT, (0, 0))
    if glow_f > 0.3:
        if show_player:
            screen.blit(CONE, (int(g.player_x) - 150, PLAYER_Y - 345))
        for name, gx, gy, gs in glows:
            img = scaled({"s": GLOWS[name], "key": "glow_" + name}, gs)
            screen.blit(img, (int(gx - img.get_width() / 2), int(gy - img.get_height() / 2)))

    draw_particles()
    if not g.low_fx:
        VIGNETTE.set_alpha(int(30 + 40 * (g.speed / MAX_SPEED if g.state == PLAYING else 0.3)))
        screen.blit(VIGNETTE, (0, 0))


def draw_hud(g):
    screen.blit(HUD_PANEL, (20, 14))

    def stat(label, value, x, color):
        draw_text(label, tiny_font, (140, 165, 205), x, 26, center=False)
        draw_text(value, font, color, x, 44, center=False)

    stat("SCORE", g.score, 52, YELLOW)
    stat("DISTANCE", "%d m" % g.distance, 290, WHITE)
    stat("LEVEL", g.level, 520, GREEN)
    stat("SPEED", "%d km/h" % int(g.speed * 6), 680, ORANGE)
    stat("BEST", max(g.high_score, g.score), 900, WHITE)
    draw_text("LIVES", tiny_font, (140, 165, 205), 1075, 26, center=False)
    for i in range(LIVES):
        draw_heart(1090 + i * 52, 66, 30, (235, 55, 70) if i < g.lives else (60, 65, 85))

    if g.combo > 1:
        pill = make_panel(260, 44, fill=(40, 30, 0, 210), border=YELLOW, radius=22, bw=2)
        screen.blit(pill, (W // 2 - 130, 108))
        draw_text("COIN COMBO  x%d" % g.combo, small_font, YELLOW, W // 2, 130)
        pygame.draw.rect(screen, YELLOW, (W // 2 - 110, 150, int(220 * g.combo_timer / 2200.0), 4))

    if g.banner > 0:
        a = int(255 * clamp(min(g.banner / 400.0, (2200 - g.banner) / 300.0 if g.banner > 1800 else 1.0), 0, 1))
        draw_text("LEVEL %d" % g.level, title_font, WHITE, W // 2, 235, shadow=True, alpha=a)
        draw_text(THEMES[g.theme_cur]["name"], font, YELLOW, W // 2, 290, shadow=True, alpha=a)

    # little marker at the bottom that follows the car
    mx = int(g.player_x)
    pygame.draw.polygon(screen, CYAN, [(mx, H - 40), (mx - 16, H - 12), (mx + 16, H - 12)])
    pygame.draw.polygon(screen, WHITE, [(mx, H - 40), (mx - 16, H - 12), (mx + 16, H - 12)], 2)

    if not audio.on:
        draw_text("MUSIC OFF  (N)", tiny_font, (170, 185, 210), W - 90, H - 20)

    if g.flash > 0:
        fl = pygame.Surface((W, H), pygame.SRCALPHA)
        fl.fill((255, 40, 40, int(120 * g.flash)))
        screen.blit(fl, (0, 0))


def draw_cursor():
    """The real mouse cursor is hidden, so draw a small one on the menu screens."""
    mx, my = pygame.mouse.get_pos()
    pygame.draw.circle(screen, WHITE, (mx, my), 11, 3)
    pygame.draw.circle(screen, CYAN, (mx, my), 4)


def draw_menu(g):
    render_scene(g, show_traffic=False, show_player=True)
    screen.blit(DIM, (0, 0))
    screen.blit(MENU_PANEL, (170, 105))
    pulse = 1.0 + 0.03 * math.sin(time.time() * 3)
    title = title_font.render("ROAD RACING", True, YELLOW)
    title = pygame.transform.rotozoom(title, 0, pulse)
    sh = pygame.transform.rotozoom(title_font.render("ROAD RACING", True, (0, 0, 0)), 0, pulse)
    screen.blit(sh, sh.get_rect(center=(643, 214)))
    screen.blit(title, title.get_rect(center=(640, 210)))
    draw_text("", font, CYAN, 640, 285)
    draw_text("MOVE THE MOUSE LEFT AND RIGHT TO STEER", small_font, WHITE, 640, 360)
    draw_text("DODGE THE TRAFFIC   |   GRAB COINS FOR COMBOS   |   %d LIVES" % LIVES,
              small_font, (170, 200, 240), 640, 396)

    blink = 0.65 + 0.35 * math.sin(time.time() * 4)
    draw_text("CLICK OR PRESS SPACE TO START", big_font, GREEN, 640, 505, alpha=int(255 * blink))
    if g.high_score > 0:
        draw_text("BEST SCORE: %d" % g.high_score, font, ORANGE, 640, 575)
    if not audio.started and audio.ok and not audio._failed:
        draw_text("loading music...", tiny_font, (120, 150, 190), 640, 625)

    draw_text("N = music   G = low graphics   ESC = quit",
              tiny_font, (120, 150, 190), 640, 655)
    draw_cursor()


def draw_game_over(g, seconds_left):
    render_scene(g, show_traffic=True, show_player=False)
    screen.blit(DIM, (0, 0))
    screen.blit(OVER_PANEL, (230, 140))
    draw_text("GAME OVER", title_font, RED, 640, 235, shadow=True)
    draw_text("YOUR SCORE: %d" % g.score, big_font, YELLOW, 640, 335, shadow=True)
    if g.new_best:
        draw_text("NEW BEST SCORE!", font, GREEN, 640, 393)
    else:
        draw_text("BEST SCORE: %d" % g.high_score, font, ORANGE, 640, 393)
    draw_text("DISTANCE: %d METERS     LEVEL: %d" % (g.distance, g.level), font, WHITE, 640, 450)
    draw_text("CLICK OR PRESS SPACE TO PLAY AGAIN", font, GREEN, 640, 535)
    if seconds_left is not None:
        draw_text("menu in %d..." % seconds_left, small_font, WHITE, 640, 590)
    draw_cursor()


def draw_debug(g, fps):
    lines = ["FPS %d" % fps,
             "mouse x: %d  active: %s" % (pygame.mouse.get_pos()[0], g.mouse_active),
             "speed %.1f  level %d  objs %d" % (g.speed, g.level, len(g.traffic) + len(g.coins)),
             "music: %s" % ("file" if audio.file_music else ("playing" if audio.started else "loading"))]
    for i, ln in enumerate(lines):
        draw_text(ln, tiny_font, WHITE, 24, 112 + i * 20, center=False, shadow=True)


# =====================================================
# MAIN LOOP
# =====================================================
def main():
    g = game
    running = True
    want_shot = False
    if START_DIRECTLY:
        g.start_run()
    while running:
        dt = min(clock.tick(FPS), 50)
        now = time.time()
        f = dt / 16.667

        def try_start():
            if g.state == MENU:
                g.start_run()
            elif g.state == GAME_OVER and now - g.game_over_time > GAMEOVER_LOCK:
                g.start_run()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.MOUSEMOTION:
                g.mouse_active = True
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                try_start()
            elif event.type == pygame.KEYDOWN:
                k = event.key
                if k == pygame.K_ESCAPE:
                    running = False
                elif k == pygame.K_g:
                    g.low_fx = not g.low_fx
                elif k == pygame.K_d:
                    g.debug = not g.debug
                elif k == pygame.K_n:
                    audio.toggle()
                elif k == pygame.K_F12:
                    want_shot = True
                elif k == pygame.K_SPACE:
                    try_start()

        keys = pygame.key.get_pressed()
        audio.poll()
        g.update_ambient(dt)
        update_particles(dt)

        # screen shake fades out in EVERY state (this was the "screen keeps moving
        # after game over" bug: it used to fade only while playing)
        g.shake = max(0.0, g.shake - dt * 0.05)

        if g.state == MENU:
            g.travel += 9.0 * f
            g.player_x = W / 2 + math.sin(now * 0.8) * 90
            draw_menu(g)

        elif g.state == PLAYING:
            g.update_playing(dt, keys)
            if g.state == PLAYING:
                render_scene(g)
                draw_hud(g)

        if g.state == GAME_OVER:
            remaining = GAMEOVER_WAIT - (now - g.game_over_time)
            if START_DIRECTLY:
                draw_game_over(g, None)            # stays here until you click
            elif remaining <= 0:
                g.state = MENU
                g.shake = 0.0
                audio.set_level(MUSIC_VOLUME)
            else:
                draw_game_over(g, int(remaining) + 1)

        if g.debug:
            draw_debug(g, clock.get_fps())

        if g.shake > 0.5:
            snap = screen.copy()
            screen.fill((0, 0, 0))
            m = int(g.shake)
            screen.blit(snap, (random.randint(-m, m), random.randint(-m, m)))

        if want_shot:
            want_shot = False
            name = os.path.join(BASE_DIR, "screenshot_%d.png" % int(time.time()))
            pygame.image.save(screen, name)
            print("Saved", name)

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()