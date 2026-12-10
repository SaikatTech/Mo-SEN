"""
FLOOR TIC TAC TOE — LIDAR / HOVER CONTROL
-----------------------------------------
Designed for projector + floor interaction (kids).
Lidar / body tracking maps to pointer position.

Aspect ratio: 16:10 (1280 × 800)

Controls:
- Stand / point over a menu option or empty board cell.
- Hold still for 1.5 seconds to confirm.
- No mouse clicks required.

Run:
    python tic_tac_toe_floor.py

Optional: press F for fullscreen, Esc to exit fullscreen.
Requires: pygame (pip install pygame)
"""

import tkinter as tk
import random
import math
import os
import struct
import wave
import tempfile

# Initialize the mixer once, before creating any sounds.
HAS_AUDIO = False
try:
    import pygame
    try:
        pygame.mixer.pre_init(
            frequency=44100,
            size=-16,
            channels=2,
            buffer=2048,
            allowedchanges=0,
        )
        pygame.mixer.init()
        HAS_AUDIO = pygame.mixer.get_init() is not None
        if HAS_AUDIO:
            # Reserve enough channels for simultaneous sound effects.
            pygame.mixer.set_num_channels(16)
            print("[audio] Mixer initialized:", pygame.mixer.get_init())
    except pygame.error as e:
        HAS_AUDIO = False
        print(f"[audio] Mixer initialization failed: {e}")
except ImportError:
    HAS_AUDIO = False
    print("[audio] Pygame is not installed. Install it with: pip install pygame")


# 16:10
WIDTH = 1280
HEIGHT = 800
HOVER_SECONDS = 1.5
POLL_MS = 22
NEAR_THRESHOLD = 55

# Deep neon palette
BG = "#06091A"
BOARD_BG = "#0C142E"
GRID = "#1E3A6E"
TEXT = "#F0F6FF"
MUTED = "#7A8CB0"
X_COLOR = "#00F0FF"
O_COLOR = "#FF2ECF"
ACCENT = "#B8FF3C"
GOLD = "#FFD93D"
PURPLE = "#9B5CFF"
LOSE_RED = "#FF4060"


# ------------------------------------------------------------------
# Audio helpers – generate soft neon-style SFX + ambient loop
# ------------------------------------------------------------------
def _write_wav(path, samples, rate=22050):
    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(max(-1.0, min(1.0, s)) * 32767))
            for s in samples
        )
        wf.writeframes(frames)


def _tone(freq, duration, volume=0.35, rate=22050, attack=0.02, release=0.08):
    n = int(rate * duration)
    samples = []
    for i in range(n):
        t = i / rate
        env = 1.0
        if t < attack:
            env = t / attack
        elif t > duration - release:
            env = max(0.0, (duration - t) / release)
        samples.append(math.sin(2 * math.pi * freq * t) * volume * env)
    return samples


def _chord(freqs, duration, volume=0.25, rate=22050):
    n = int(rate * duration)
    samples = [0.0] * n
    for f in freqs:
        tone = _tone(f, duration, volume=volume / max(1, len(freqs)), rate=rate)
        for i, s in enumerate(tone):
            samples[i] += s
    return samples


class AudioManager:
    def __init__(self):
        self.enabled = HAS_AUDIO
        self.sounds = {}
        self.tmpdir = None
        self.bgm_path = None
        if self.enabled:
            try:
                self._build_sounds()
                if self.bgm_path is None:
                    raise RuntimeError("No background music file was prepared")
            except Exception as e:
                print(f"[audio] Could not build sounds: {e}")
                self.enabled = False
        else:
            print("[audio] No audio device / pygame mixer unavailable. Game will run silently.")
            print("[audio] Check the system output device and install pygame if needed.")

    def _build_sounds(self):
        self.tmpdir = tempfile.mkdtemp(prefix="ttt_sfx_")
        rate = 22050

        # Move / confirm
        samples = _tone(880, 0.09, 0.35) + _tone(1320, 0.07, 0.25)
        path = os.path.join(self.tmpdir, "move.wav")
        _write_wav(path, samples, rate)
        self.sounds["move"] = pygame.mixer.Sound(path)
        self.sounds["move"].set_volume(0.7)

        # Menu select
        samples = _tone(660, 0.08, 0.32) + _tone(990, 0.1, 0.28)
        path = os.path.join(self.tmpdir, "select.wav")
        _write_wav(path, samples, rate)
        self.sounds["select"] = pygame.mixer.Sound(path)
        self.sounds["select"].set_volume(0.7)

        # Win fanfare
        samples = (
            _chord([523, 659, 784], 0.18, 0.35)
            + _chord([587, 740, 880], 0.18, 0.36)
            + _chord([659, 831, 988], 0.22, 0.38)
            + _chord([784, 988, 1175], 0.4, 0.4)
        )
        path = os.path.join(self.tmpdir, "win.wav")
        _write_wav(path, samples, rate)
        self.sounds["win"] = pygame.mixer.Sound(path)
        self.sounds["win"].set_volume(0.85)

        # Lose
        samples = (
            _tone(400, 0.2, 0.3)
            + _tone(320, 0.22, 0.28)
            + _tone(240, 0.35, 0.25)
        )
        path = os.path.join(self.tmpdir, "lose.wav")
        _write_wav(path, samples, rate)
        self.sounds["lose"] = pygame.mixer.Sound(path)
        self.sounds["lose"].set_volume(0.75)

        # Longer ambient music loop (~12 seconds) – soft neon pad + melody
        ambient = self._make_bgm(rate)
        path = os.path.join(self.tmpdir, "bgm.wav")
        _write_wav(path, ambient, rate)
        # Keep a file path for pygame.mixer.music. The music player has its
        # own stream and therefore cannot be interrupted by move/win/lose SFX.
        self.bgm_path = path

        # Optional external music overrides the generated ambient track.
        script_dir = os.path.dirname(os.path.abspath(__file__))
        for name in ("bgm.ogg", "bgm.wav", "bgm.mp3", "music.ogg", "music.wav", "music.mp3"):
            ext = os.path.join(script_dir, name)
            if os.path.isfile(ext):
                self.bgm_path = ext
                print(f"[audio] Using external background music: {name}")
                break

    def _make_bgm(self, rate=22050):
        """Gentle looping ambient track with bass + pad + light melody."""
        # Chord progression (Am - F - C - G style frequencies)
        chords = [
            [220.00, 261.63, 329.63],   # A minor
            [174.61, 220.00, 261.63],   # F
            [130.81, 196.00, 261.63],   # C
            [196.00, 246.94, 293.66],   # G
            [220.00, 261.63, 329.63],   # A minor
            [146.83, 220.00, 293.66],   # D minor
            [196.00, 246.94, 311.13],   # G
            [220.00, 277.18, 329.63],   # A
        ]
        melody = [
            440, 523, 494, 440, 392, 440, 523, 587,
            523, 494, 440, 392, 349, 392, 440, 494,
        ]
        beat = 0.55  # seconds per chord step
        samples = []
        total_beats = len(chords) * 2  # play progression twice

        for step in range(total_beats):
            chord = chords[step % len(chords)]
            # Soft pad chord
            pad = _chord(chord, beat, volume=0.14, rate=rate)
            # Quiet bass root
            bass = _tone(chord[0] * 0.5, beat, volume=0.11, rate=rate, attack=0.05, release=0.15)
            # Melody note every other step
            mel = [0.0] * len(pad)
            if step % 1 == 0:
                mf = melody[step % len(melody)]
                mel = _tone(mf, beat * 0.7, volume=0.08, rate=rate, attack=0.04, release=0.2)
                mel = mel + [0.0] * (len(pad) - len(mel))
            for i in range(len(pad)):
                samples.append(pad[i] + (bass[i] if i < len(bass) else 0) + (mel[i] if i < len(mel) else 0))

        # Soft fade in/out at loop edges
        fade = int(rate * 0.15)
        for i in range(fade):
            if i < len(samples):
                samples[i] *= i / fade
                samples[-1 - i] *= i / fade
        return samples

    def play(self, name):
        if not self.enabled or name not in self.sounds:
            return
        try:
            self.sounds[name].play()
        except Exception:
            pass

    def start_bgm(self):
        """Start (or safely restart) continuous background music."""
        if not self.enabled or not self.bgm_path:
            return
        try:
            # Do not restart music if it is already playing.
            if pygame.mixer.music.get_busy():
                return
            pygame.mixer.music.load(self.bgm_path)
            pygame.mixer.music.set_volume(0.35)
            pygame.mixer.music.play(loops=-1)
            print("[audio] Background music started")
        except (pygame.error, OSError) as e:
            print(f"[audio] Background music playback failed: {e}")

    def stop_bgm(self):
        """Stop only the background track; leave sound effects untouched."""
        if not self.enabled:
            return
        try:
            pygame.mixer.music.stop()
        except pygame.error as e:
            print(f"[audio] Could not stop background music: {e}")


class TicTacToe:
    def __init__(self, root):
        self.root = root
        self.root.title("Floor Tic Tac Toe")
        self.root.geometry(f"{WIDTH}x{HEIGHT}")
        self.root.configure(bg=BG)
        self.root.resizable(True, True)

        self.canvas = tk.Canvas(
            root, width=WIDTH, height=HEIGHT,
            bg=BG, highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.audio = AudioManager()
        self.audio.start_bgm()

        self.animation_tick = 0
        self.background_items = []
        self.background_ready = False
        self.celebration_items = []
        self.celebration_until = 0
        self.loss_items = []
        self.loss_until = 0
        self.win_line_items = []
        self.win_line_coords = None
        self.win_line_progress = 0.0
        self.winning_combo = None
        self.mode = None
        self.board = [""] * 9
        self.current_player = "X"
        self.game_over = False
        self.result_message = ""
        self.computer_thinking = False
        self.hover_target = None
        self.hover_started = None
        self.last_progress = -1
        self.near_target = None
        self.pointer = None
        self.cell = 175
        self.board_left = 0
        self.board_top = 0
        self.board_size = 0
        self.fullscreen = False

        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", self.on_leave)
        self.root.bind("<F>", self.toggle_fullscreen)
        self.root.bind("<f>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.root.bind("<Configure>", self.on_resize)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.draw_menu()
        self.root.after(POLL_MS, self.update_hover)
        self.root.after(28, self.animate_background)

    def on_close(self):
        self.audio.stop_bgm()
        self.root.destroy()

    def toggle_fullscreen(self, _event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def exit_fullscreen(self, _event=None):
        self.fullscreen = False
        self.root.attributes("-fullscreen", False)

    def on_resize(self, event):
        if event.widget == self.root:
            self.canvas.config(width=event.width, height=event.height)

    def on_motion(self, event):
        self.pointer = (event.x, event.y)

    def on_leave(self, _event):
        self.pointer = None
        self.reset_hover()
        self.near_target = None

    def reset_hover(self):
        self.hover_target = None
        self.hover_started = None
        self.last_progress = -1
        self.canvas.delete("hover_progress")
        self.canvas.delete("near_glow")

    def draw_neon_background(self):
        self.canvas.configure(bg=BG)
        if self.background_ready:
            return
        self.background_ready = True

        for x in range(0, WIDTH + 1, 48):
            self.canvas.create_line(x, 0, x, HEIGHT, fill="#0B1228", width=1, tags=("background_static",))
        for y in range(0, HEIGHT + 1, 48):
            self.canvas.create_line(0, y, WIDTH, y, fill="#0B1228", width=1, tags=("background_static",))

        for cx, cy, r, color in (
            (WIDTH * 0.2, HEIGHT * 0.3, 180, "#0A1A35"),
            (WIDTH * 0.8, HEIGHT * 0.7, 200, "#1A0A2A"),
            (WIDTH * 0.5, HEIGHT * 0.5, 260, "#0A1528"),
        ):
            self.canvas.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                fill=color, outline="", tags=("background_static",)
            )

        palette = [X_COLOR, O_COLOR, ACCENT, PURPLE, GOLD, "#FF6B9A"]

        for i in range(36):
            x = (i * 149 + 37) % WIDTH
            y = (i * 97 + 19) % HEIGHT
            radius = 1.6 + (i % 3) * 0.7
            color = palette[i % len(palette)]
            halo = self.canvas.create_oval(
                x - radius * 3.5, y - radius * 3.5,
                x + radius * 3.5, y + radius * 3.5,
                outline="#152040", width=1, tags=("animated_bg",)
            )
            dot = self.canvas.create_oval(
                x - radius, y - radius, x + radius, y + radius,
                fill=color, outline="", tags=("animated_bg",)
            )
            self.background_items.append((dot, halo, x, y, radius, i, "particle"))

        streak_colors = ("#0E2A4A", "#2A0E3A", "#0E2A2A", "#1A1540", "#0A2540")
        for i, color in enumerate(streak_colors):
            y = 70 + i * 145
            trail = self.canvas.create_line(
                -280, y, -20, y, fill=color, width=2, tags=("animated_bg",)
            )
            self.background_items.append((trail, None, None, y, 0, 100 + i, "streak"))

        for i in range(4):
            x = 180 + i * 300
            beam = self.canvas.create_line(
                x, -40, x, 40, fill="#0C1A30", width=18, tags=("animated_bg",)
            )
            self.background_items.append((beam, None, x, None, 0, 200 + i, "beam"))

        self.canvas.tag_lower("animated_bg")
        self.canvas.tag_lower("background_static")

    def animate_background(self):
        self.animation_tick += 1
        t = self.animation_tick

        for item, halo, base_x, base_y, radius, index, kind in self.background_items:
            if kind == "streak":
                speed = 1.6 + (index % 5) * 0.28
                x1 = ((t * speed + index * 61) % (WIDTH + 520)) - 520
                y = base_y + math.sin(t / 22 + index) * 9
                self.canvas.coords(item, x1, y, x1 + 260, y)
            elif kind == "beam":
                speed = 0.55 + (index % 3) * 0.12
                y1 = ((t * speed + index * 40) % (HEIGHT + 120)) - 120
                x = base_x + math.sin(t / 35 + index) * 8
                self.canvas.coords(item, x, y1, x, y1 + 100)
            else:
                x = (base_x + math.sin(t / 28 + index) * 26) % WIDTH
                y = (base_y - t * (0.32 + (index % 4) * 0.11)) % HEIGHT
                pulse = 1.0 + 0.28 * math.sin(t / 7 + index)
                r = radius * pulse
                self.canvas.coords(item, x - r, y - r, x + r, y + r)
                if halo:
                    hr = r * 3.0
                    self.canvas.coords(halo, x - hr, y - hr, x + hr, y + hr)

        if self.win_line_items and self.win_line_coords:
            self.win_line_progress = min(1.0, self.win_line_progress + 0.07)
            x1, y1, x2, y2 = self.win_line_coords
            end_x = x1 + (x2 - x1) * self.win_line_progress
            end_y = y1 + (y2 - y1) * self.win_line_progress
            for item in self.win_line_items:
                self.canvas.coords(item, x1, y1, end_x, end_y)
            pulse = 1.0 + 0.14 * math.sin(t / 5)
            widths = (16 * pulse, 7 * pulse, 2.2 * pulse)
            for item, width in zip(self.win_line_items, widths):
                self.canvas.itemconfigure(item, width=width)

        self.canvas.tag_lower("animated_bg")
        self.canvas.tag_lower("background_static")
        self.animate_celebration()
        self.animate_loss()
        self.root.after(28, self.animate_background)

    def clear_foreground(self):
        for item in self.canvas.find_all():
            tags = self.canvas.gettags(item)
            if "background_static" not in tags and "animated_bg" not in tags:
                self.canvas.delete(item)
        self.win_line_items = []
        self.win_line_coords = None
        self.win_line_progress = 0.0
        self.celebration_items = []
        self.loss_items = []
        self.canvas.delete("hover_progress")
        self.canvas.delete("near_glow")

    def draw_menu(self):
        self.clear_foreground()
        self.reset_hover()
        self.draw_neon_background()

        # Centered menu block
        self.canvas.create_text(
            WIDTH / 2, HEIGHT * 0.20 + 6, text="TIC TAC TOE",
            font=("Arial", 56, "bold"), fill="#0E2A4A"
        )
        self.canvas.create_text(
            WIDTH / 2, HEIGHT * 0.20, text="TIC TAC TOE",
            font=("Arial", 52, "bold"), fill=TEXT
        )
        self.canvas.create_text(
            WIDTH / 2, HEIGHT * 0.28, text="CHOOSE MODE",
            font=("Arial", 16, "bold"), fill=MUTED
        )

        btn_w, btn_h = 600, 110
        bx1 = (WIDTH - btn_w) / 2
        bx2 = bx1 + btn_w
        by1 = HEIGHT * 0.36
        by2 = by1 + btn_h
        self.draw_hover_option(
            "mode_2p", bx1, by1, bx2, by2,
            "2 PLAYERS", "Play with a friend", X_COLOR
        )
        gap = 30
        self.draw_hover_option(
            "mode_ai", bx1, by2 + gap, bx2, by2 + gap + btn_h,
            "VS COMPUTER", "Play against the robot", O_COLOR
        )
        # Store for hit testing
        self._menu_bounds = {
            "mode_2p": (bx1, by1, bx2, by2),
            "mode_ai": (bx1, by2 + gap, bx2, by2 + gap + btn_h),
        }

    def draw_hover_option(self, tag, x1, y1, x2, y2, title, subtitle, color):
        self.canvas.create_rectangle(
            x1 - 5, y1 - 5, x2 + 5, y2 + 5,
            fill=BG, outline=color, width=1, tags=(tag, "option")
        )
        self.canvas.create_rectangle(
            x1, y1, x2, y2, fill=BOARD_BG,
            outline=color, width=2, tags=(tag, "option")
        )
        self.canvas.create_text(
            (x1 + x2) / 2, y1 + 42, text=title,
            font=("Arial", 28, "bold"), fill=color, tags=(tag, "option")
        )
        if subtitle:
            self.canvas.create_text(
                (x1 + x2) / 2, y1 + 84, text=subtitle,
                font=("Arial", 15), fill=MUTED, tags=(tag, "option")
            )

    def draw_game(self):
        self.clear_foreground()
        self.reset_hover()
        self.draw_neon_background()

        # Board size
        self.cell = 160
        self.board_size = self.cell * 3
        self.board_left = (WIDTH - self.board_size) / 2

        # True vertical center of the whole block:
        # title(40) + mode(28) + status(36) + gap(16) + board + gap(24) + button(65)
        header_h = 40 + 28 + 36 + 16
        footer_h = 24 + 65
        total_h = header_h + self.board_size + footer_h
        block_top = (HEIGHT - total_h) / 2

        title_y = block_top + 20
        status_y = block_top + 40 + 28 + 18
        self.board_top = block_top + header_h

        self.canvas.create_text(
            WIDTH / 2, title_y + 4, text="TIC TAC TOE",
            font=("Arial", 34, "bold"), fill="#0E2A4A"
        )
        self.canvas.create_text(
            WIDTH / 2, title_y, text="TIC TAC TOE",
            font=("Arial", 32, "bold"), fill=TEXT
        )

        mode_text = "2 PLAYERS" if self.mode == "2p" else "VS COMPUTER"
        self.canvas.create_text(
            WIDTH / 2, title_y + 36, text=mode_text,
            font=("Arial", 14, "bold"), fill=MUTED
        )

        if self.game_over:
            message = self.result_message
            if "ROBOT" in message:
                message_color = LOSE_RED
            elif "WIN" in message:
                message_color = ACCENT
            else:
                message_color = MUTED
        elif self.mode == "ai" and self.current_player == "O":
            message = "Robot is thinking..."
            message_color = O_COLOR
        else:
            if self.mode == "2p":
                who = "PLAYER 1" if self.current_player == "X" else "PLAYER 2"
            else:
                who = "YOUR TURN"
            message = f"{who}  —  {self.current_player}"
            message_color = X_COLOR if self.current_player == "X" else O_COLOR

        # Status always above the board, never covered
        self.canvas.create_text(
            WIDTH / 2, status_y, text=message,
            font=("Arial", 24, "bold"), fill=message_color
        )

        self.canvas.create_rectangle(
            self.board_left - 12, self.board_top - 12,
            self.board_left + self.board_size + 12,
            self.board_top + self.board_size + 12,
            fill="#081020", outline=GRID, width=2
        )
        self.canvas.create_rectangle(
            self.board_left - 4, self.board_top - 4,
            self.board_left + self.board_size + 4,
            self.board_top + self.board_size + 4,
            fill=BOARD_BG, outline="#2A4A7A", width=2
        )

        for i in (1, 2):
            x = self.board_left + i * self.cell
            y = self.board_top + i * self.cell
            self.canvas.create_line(
                x, self.board_top + 6, x, self.board_top + self.board_size - 6,
                fill=GRID, width=4, capstyle=tk.ROUND
            )
            self.canvas.create_line(
                self.board_left + 6, y, self.board_left + self.board_size - 6, y,
                fill=GRID, width=4, capstyle=tk.ROUND
            )

        for index, value in enumerate(self.board):
            if value:
                self.draw_symbol(index, value)

        if self.game_over and self.winning_combo:
            self.draw_winning_cells()
            self.draw_winning_line()

        if self.game_over:
            btn_y1 = self.board_top + self.board_size + 28
            btn_y2 = btn_y1 + 65
            self.draw_hover_option(
                "restart",
                WIDTH / 2 - 200, btn_y1, WIDTH / 2 + 200, btn_y2,
                "PLAY AGAIN", "", ACCENT
            )
            self.draw_hover_option(
                "menu", 40, 28, 200, 95,
                "MENU", "", MUTED
            )

    def draw_symbol(self, index, symbol):
        row, col = divmod(index, 3)
        cx = self.board_left + col * self.cell + self.cell / 2
        cy = self.board_top + row * self.cell + self.cell / 2
        color = X_COLOR if symbol == "X" else O_COLOR

        if symbol == "X":
            offset = 50
            for width, glow in ((30, "#063040"), (20, "#0A6A7A"), (12, color)):
                self.canvas.create_line(
                    cx - offset, cy - offset, cx + offset, cy + offset,
                    fill=glow, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND
                )
                self.canvas.create_line(
                    cx + offset, cy - offset, cx - offset, cy + offset,
                    fill=glow, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND
                )
        else:
            for width, glow in ((30, "#3A0A3A"), (20, "#7A2A6A"), (12, color)):
                self.canvas.create_oval(
                    cx - 54, cy - 54, cx + 54, cy + 54,
                    outline=glow, width=width
                )

    def pointer_target(self, x, y):
        if self.mode is None:
            bounds = getattr(self, "_menu_bounds", {
                "mode_2p": (340, 290, 940, 410),
                "mode_ai": (340, 450, 940, 570),
            })
            for tag, (x1, y1, x2, y2) in bounds.items():
                if x1 <= x <= x2 and y1 <= y <= y2:
                    return tag
            return None

        if self.game_over:
            btn_y1 = self.board_top + self.board_size + 28
            btn_y2 = btn_y1 + 65
            if WIDTH / 2 - 200 <= x <= WIDTH / 2 + 200 and btn_y1 <= y <= btn_y2:
                return "restart"
            if 40 <= x <= 200 and 28 <= y <= 95:
                return "menu"
            return None

        if self.computer_thinking:
            return None

        if (self.board_left <= x < self.board_left + self.board_size and
                self.board_top <= y < self.board_top + self.board_size):
            col = int((x - self.board_left) // self.cell)
            row = int((y - self.board_top) // self.cell)
            index = row * 3 + col
            if 0 <= index < 9 and self.board[index] == "":
                return f"cell_{index}"
        return None

    def find_near_target(self, x, y):
        if self.mode is None:
            bounds = getattr(self, "_menu_bounds", {
                "mode_2p": (340, 290, 940, 410),
                "mode_ai": (340, 450, 940, 570),
            })
            candidates = [(tag, *rect) for tag, rect in bounds.items()]
        elif self.game_over:
            btn_y1 = self.board_top + self.board_size + 28
            btn_y2 = btn_y1 + 65
            candidates = [
                ("restart", WIDTH / 2 - 200, btn_y1, WIDTH / 2 + 200, btn_y2),
                ("menu", 40, 28, 200, 95),
            ]
        else:
            if self.computer_thinking:
                return None
            candidates = []
            for i in range(9):
                if self.board[i] == "":
                    r, c = divmod(i, 3)
                    x1 = self.board_left + c * self.cell
                    y1 = self.board_top + r * self.cell
                    candidates.append((f"cell_{i}", x1, y1, x1 + self.cell, y1 + self.cell))

        best = None
        best_dist = NEAR_THRESHOLD
        for tag, x1, y1, x2, y2 in candidates:
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            dist = math.hypot(x - cx, y - cy)
            if dist < best_dist:
                best_dist = dist
                best = (tag, x1, y1, x2, y2)
        return best

    def update_hover(self):
        pointer = getattr(self, "pointer", None)
        target = self.pointer_target(*pointer) if pointer else None

        self.canvas.delete("near_glow")
        if pointer and not target:
            near = self.find_near_target(*pointer)
            if near:
                tag, x1, y1, x2, y2 = near
                self.near_target = tag
                color = X_COLOR if (self.current_player == "X" or tag.startswith("mode_2p")) else O_COLOR
                if tag == "restart":
                    color = ACCENT
                if tag == "menu":
                    color = MUTED
                self.canvas.create_rectangle(
                    x1 + 10, y1 + 10, x2 - 10, y2 - 10,
                    outline=color, width=2, tags="near_glow"
                )
            else:
                self.near_target = None
        else:
            self.near_target = None

        if target != self.hover_target:
            self.hover_target = target
            self.hover_started = self.root.tk.call("clock", "milliseconds") if target else None
            self.last_progress = -1
            self.canvas.delete("hover_progress")

        if target and self.hover_started is not None:
            now = int(self.root.tk.call("clock", "milliseconds"))
            elapsed = (now - int(self.hover_started)) / 1000.0
            progress = min(1.0, elapsed / HOVER_SECONDS)
            step = int(progress * 28)

            if step != self.last_progress:
                self.last_progress = step
                self.draw_hover_progress(target, progress)

            if elapsed >= HOVER_SECONDS:
                self.reset_hover()
                self.activate_target(target)

        self.root.after(POLL_MS, self.update_hover)

    def draw_hover_progress(self, target, progress):
        self.canvas.delete("hover_progress")

        if target.startswith("cell_"):
            index = int(target.split("_")[1])
            row, col = divmod(index, 3)
            x1 = self.board_left + col * self.cell + 14
            y1 = self.board_top + row * self.cell + 14
            x2 = x1 + self.cell - 28
            y2 = y1 + self.cell - 28
            color = X_COLOR if self.current_player == "X" else O_COLOR

            self.canvas.create_rectangle(
                x1, y1, x2, y2, outline=color, width=3, tags="hover_progress"
            )
            cx = (x1 + x2) / 2
            cy = (y1 + y2) / 2
            r = min(x2 - x1, y2 - y1) * 0.34
            self.canvas.create_oval(
                cx - r, cy - r, cx + r, cy + r,
                outline="#1A2A4A", width=5, tags="hover_progress"
            )
            self.canvas.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=-90, extent=int(360 * progress),
                style=tk.ARC, outline=color, width=6, tags="hover_progress"
            )
        else:
            if target == "restart":
                btn_y1 = self.board_top + self.board_size + 28
                btn_y2 = btn_y1 + 65
                x1, y1, x2, y2, color = WIDTH / 2 - 200, btn_y1, WIDTH / 2 + 200, btn_y2, ACCENT
            elif target == "menu":
                x1, y1, x2, y2, color = 40, 28, 200, 95, MUTED
            elif target in ("mode_2p", "mode_ai"):
                bounds = getattr(self, "_menu_bounds", {
                    "mode_2p": (340, 290, 940, 410),
                    "mode_ai": (340, 450, 940, 570),
                })
                x1, y1, x2, y2 = bounds[target]
                color = X_COLOR if target == "mode_2p" else O_COLOR
            else:
                return

            self.canvas.create_rectangle(
                x1 + 18, y2 - 18,
                x1 + 18 + (x2 - x1 - 36) * progress,
                y2 - 11,
                fill=color, outline="", tags="hover_progress"
            )
            self.canvas.create_rectangle(
                x1 + 6, y1 + 6, x2 - 6, y2 - 6,
                outline=color, width=3, tags="hover_progress"
            )

    def activate_target(self, target):
        if target in ("mode_2p", "mode_ai", "restart", "menu"):
            self.audio.play("select")
        if target == "mode_2p":
            self.mode = "2p"
            self.new_game()
        elif target == "mode_ai":
            self.mode = "ai"
            self.new_game()
        elif target == "restart":
            self.new_game()
        elif target == "menu":
            self.mode = None
            self.draw_menu()
        elif target.startswith("cell_"):
            index = int(target.split("_")[1])
            self.make_move(index)

    def new_game(self):
        self.board = [""] * 9
        self.current_player = "X"
        self.game_over = False
        self.computer_thinking = False
        self.winning_combo = None
        self.result_message = ""
        self.draw_game()

    def make_move(self, index):
        if self.game_over or self.board[index] or self.computer_thinking:
            return

        self.board[index] = self.current_player
        self.audio.play("move")
        winner = self.get_winner()
        if winner:
            if self.mode == "ai" and winner == "O":
                self.finish_game("ROBOT WINS!", won=False)
            else:
                self.finish_game(f"{winner} WINS!", won=True)
            return
        if all(self.board):
            self.finish_game("IT'S A DRAW!", won=None)
            return

        if self.mode == "ai" and self.current_player == "X":
            self.current_player = "O"
            self.computer_thinking = True
            self.draw_game()
            self.root.after(380, self.computer_move)
        else:
            self.current_player = "O" if self.current_player == "X" else "X"
            self.draw_game()

    def computer_move(self):
        if self.game_over:
            return
        move = self.choose_computer_move()
        if move is not None:
            self.board[move] = "O"
            self.audio.play("move")

        winner = self.get_winner()
        if winner:
            self.finish_game("ROBOT WINS!", won=False)
        elif all(self.board):
            self.finish_game("IT'S A DRAW!", won=None)
        else:
            self.current_player = "X"
            self.computer_thinking = False
            self.draw_game()

    def choose_computer_move(self):
        """Kid-friendly AI that deliberately makes mistakes sometimes.

        - Takes an immediate winning move whenever one is available.
        - 40% of the time, deliberately chooses a weaker move (and may
          ignore a chance to block the player), giving children a chance
          to win.
        - Otherwise, plays a stronger strategic move.
        """
        empty = [i for i, value in enumerate(self.board) if value == ""]
        if not empty:
            return None

        # Always take an immediate win so the computer does not miss
        # an obvious chance to finish the game.
        for i in empty:
            self.board[i] = "O"
            is_winning_move = self.get_winner() == "O"
            self.board[i] = ""
            if is_winning_move:
                return i

        # Sometimes make an intentional mistake to give the player
        # a realistic opportunity to win.
        if random.random() < 0.40 and len(empty) > 1:
            scored_moves = []
            for i in empty:
                self.board[i] = "O"
                score = self.minimax(False, 0)
                self.board[i] = ""
                scored_moves.append((score, i))

            # Prefer one of the weakest available moves. Randomly choose
            # among equally weak moves so the computer feels less scripted.
            weakest_score = min(score for score, _ in scored_moves)
            weak_moves = [i for score, i in scored_moves if score == weakest_score]
            return random.choice(weak_moves)

        # On normal turns, block an immediate player win if necessary.
        for i in empty:
            self.board[i] = "X"
            player_can_win = self.get_winner() == "X"
            self.board[i] = ""
            if player_can_win:
                return i

        # Otherwise use the stronger strategic move.
        return self.best_computer_move()

    def best_computer_move(self):
        best_score = -math.inf
        best_moves = []
        for i, value in enumerate(self.board):
            if value == "":
                self.board[i] = "O"
                score = self.minimax(False, 0)
                self.board[i] = ""
                if score > best_score:
                    best_score = score
                    best_moves = [i]
                elif score == best_score:
                    best_moves.append(i)
        return random.choice(best_moves) if best_moves else None

    def minimax(self, is_maximizing, depth):
        winner = self.get_winner()
        if winner == "O":
            return 10 - depth
        if winner == "X":
            return depth - 10
        if all(self.board):
            return 0

        if is_maximizing:
            best = -math.inf
            for i in range(9):
                if self.board[i] == "":
                    self.board[i] = "O"
                    best = max(best, self.minimax(False, depth + 1))
                    self.board[i] = ""
            return best
        else:
            best = math.inf
            for i in range(9):
                if self.board[i] == "":
                    self.board[i] = "X"
                    best = min(best, self.minimax(True, depth + 1))
                    self.board[i] = ""
            return best

    def get_winner(self):
        lines = (
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6)
        )
        for a, b, c in lines:
            if self.board[a] and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        return None

    def get_winning_combo(self):
        lines = (
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6)
        )
        for a, b, c in lines:
            if self.board[a] and self.board[a] == self.board[b] == self.board[c]:
                return (a, b, c)
        return None

    def start_celebration(self):
        """Modern win celebration: burst from winning cells + floating orbs + sparks."""
        self.celebration_items = []
        palette = [X_COLOR, O_COLOR, ACCENT, PURPLE, GOLD, "#FFFFFF", "#FF7EB6", "#7CF5FF"]

        # Origins = centers of the three winning cells (or board center)
        origins = []
        if self.winning_combo:
            for idx in self.winning_combo:
                r, c = divmod(idx, 3)
                ox = self.board_left + c * self.cell + self.cell / 2
                oy = self.board_top + r * self.cell + self.cell / 2
                origins.append((ox, oy))
        else:
            origins = [(self.board_left + self.board_size / 2,
                        self.board_top + self.board_size / 2)]

        # Expanding glow rings from each winning cell
        for ox, oy in origins:
            for i, color in enumerate((X_COLOR, ACCENT, O_COLOR)):
                ring = self.canvas.create_oval(
                    ox - 6, oy - 6, ox + 6, oy + 6,
                    outline=color, width=2
                )
                self.celebration_items.append({
                    "kind": "ring", "item": ring,
                    "cx": ox, "cy": oy, "r": 6.0 + i * 4,
                    "speed": 3.8 + i * 0.9, "life": 40 + i * 10,
                })

        # Radial spark bursts from each winning cell
        for ox, oy in origins:
            for _ in range(22):
                angle = random.uniform(0, math.tau)
                speed = random.uniform(2.5, 9.0)
                vx = math.cos(angle) * speed
                vy = math.sin(angle) * speed
                length = random.uniform(8, 20)
                color = random.choice(palette)
                item = self.canvas.create_line(
                    ox, oy, ox + math.cos(angle) * length, oy + math.sin(angle) * length,
                    fill=color, width=random.choice((2, 3, 4)), capstyle=tk.ROUND
                )
                self.celebration_items.append({
                    "kind": "spark", "item": item,
                    "x": ox, "y": oy, "vx": vx, "vy": vy,
                    "life": random.randint(20, 40), "length": length
                })

        # Floating glowing orbs that rise and fade
        for _ in range(28):
            ox, oy = random.choice(origins)
            x = ox + random.uniform(-40, 40)
            y = oy + random.uniform(-30, 30)
            size = random.uniform(3.5, 8.0)
            color = random.choice(palette)
            item = self.canvas.create_oval(
                x - size, y - size, x + size, y + size,
                fill=color, outline=""
            )
            self.celebration_items.append({
                "kind": "orb", "item": item,
                "x": x, "y": y,
                "vx": random.uniform(-1.2, 1.2),
                "vy": random.uniform(-4.5, -1.5),
                "life": random.randint(50, 95),
                "size": size, "base_size": size
            })

        # Soft confetti ribbons
        for _ in range(36):
            ox, oy = random.choice(origins)
            angle = random.uniform(0, math.tau)
            speed = random.uniform(2.0, 6.5)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed - random.uniform(1.5, 4.0)
            size = random.uniform(3.0, 6.5)
            color = random.choice(palette)
            angle0 = random.uniform(0, math.tau)
            item = self.canvas.create_polygon(
                *self.ribbon_points(ox, oy, size, angle0),
                fill=color, outline=""
            )
            self.celebration_items.append({
                "kind": "paper", "item": item, "x": ox, "y": oy,
                "vx": vx, "vy": vy, "size": size,
                "angle": angle0, "spin": random.uniform(-0.3, 0.3),
                "life": random.randint(60, 110)
            })

        self.celebration_until = self.animation_tick + 130

    def start_loss_effect(self):
        self.loss_items = []
        for i in range(2):
            rect = self.canvas.create_rectangle(
                self.board_left - 14 - i * 6,
                self.board_top - 14 - i * 6,
                self.board_left + self.board_size + 14 + i * 6,
                self.board_top + self.board_size + 14 + i * 6,
                outline=LOSE_RED if i == 0 else "#4A1020",
                width=3 if i == 0 else 1
            )
            self.loss_items.append({
                "kind": "border", "item": rect, "life": 90, "phase": i
            })

        for _ in range(40):
            x = self.board_left + random.uniform(0, self.board_size)
            y = self.board_top + random.uniform(-20, self.board_size * 0.3)
            size = random.uniform(2, 5)
            color = random.choice([LOSE_RED, "#FF7080", "#6A2030", "#FF9AA8"])
            item = self.canvas.create_oval(
                x - size, y - size, x + size, y + size,
                fill=color, outline=""
            )
            self.loss_items.append({
                "kind": "ash", "item": item,
                "x": x, "y": y,
                "vx": random.uniform(-0.6, 0.6),
                "vy": random.uniform(0.8, 2.2),
                "life": random.randint(50, 90),
                "size": size
            })

        self.loss_until = self.animation_tick + 100

    def ribbon_points(self, x, y, size, angle):
        length = size * 1.85
        width = size * 0.7
        dx, dy = math.cos(angle), math.sin(angle)
        px, py = -dy, dx
        return (
            x - dx * length / 2 - px * width / 2, y - dy * length / 2 - py * width / 2,
            x + dx * length / 2 - px * width / 2, y + dy * length / 2 - py * width / 2,
            x + dx * length / 2 + px * width / 2, y + dy * length / 2 + py * width / 2,
            x - dx * length / 2 + px * width / 2, y - dy * length / 2 + py * width / 2,
        )

    def animate_celebration(self):
        if not self.celebration_items:
            return
        remaining = []
        for effect in self.celebration_items:
            effect["life"] -= 1
            if effect["life"] <= 0 or self.animation_tick >= self.celebration_until:
                self.canvas.delete(effect["item"])
                continue

            kind = effect["kind"]
            if kind == "ring":
                effect["r"] += effect["speed"]
                r = effect["r"]
                self.canvas.coords(
                    effect["item"],
                    effect["cx"] - r, effect["cy"] - r,
                    effect["cx"] + r, effect["cy"] + r
                )
                w = max(1.0, 3.5 * (effect["life"] / 50))
                self.canvas.itemconfigure(effect["item"], width=w)
            elif kind == "spark":
                effect["x"] += effect["vx"]
                effect["y"] += effect["vy"]
                effect["vx"] *= 0.93
                effect["vy"] *= 0.93
                tail = effect["length"] * max(0.1, effect["life"] / 32)
                self.canvas.coords(
                    effect["item"],
                    effect["x"], effect["y"],
                    effect["x"] - effect["vx"] * tail,
                    effect["y"] - effect["vy"] * tail
                )
            elif kind == "orb":
                effect["x"] += effect["vx"]
                effect["y"] += effect["vy"]
                effect["vy"] *= 0.98
                # Shrink as it fades
                s = effect["base_size"] * max(0.2, effect["life"] / 80)
                self.canvas.coords(
                    effect["item"],
                    effect["x"] - s, effect["y"] - s,
                    effect["x"] + s, effect["y"] + s
                )
            else:  # paper
                effect["x"] += effect["vx"]
                effect["y"] += effect["vy"]
                effect["vy"] += 0.12
                effect["vx"] *= 0.99
                effect["angle"] += effect["spin"]
                self.canvas.coords(
                    effect["item"],
                    *self.ribbon_points(
                        effect["x"], effect["y"],
                        effect["size"], effect["angle"]
                    )
                )
            remaining.append(effect)
        self.celebration_items = remaining

    def animate_loss(self):
        if not self.loss_items:
            return
        remaining = []
        for effect in self.loss_items:
            effect["life"] -= 1
            if effect["life"] <= 0 or self.animation_tick >= self.loss_until:
                self.canvas.delete(effect["item"])
                continue

            if effect["kind"] == "border":
                pulse = 1.0 + 0.4 * math.sin(self.animation_tick / 4 + effect["phase"])
                self.canvas.itemconfigure(
                    effect["item"],
                    width=max(1, 3 * pulse if effect["phase"] == 0 else 1)
                )
            else:
                effect["x"] += effect["vx"]
                effect["y"] += effect["vy"]
                effect["vy"] += 0.04
                s = effect["size"] * max(0.3, effect["life"] / 70)
                self.canvas.coords(
                    effect["item"],
                    effect["x"] - s, effect["y"] - s,
                    effect["x"] + s, effect["y"] + s
                )
            remaining.append(effect)
        self.loss_items = remaining

    def draw_winning_line(self):
        if not self.winning_combo:
            return
        first, _, last = self.winning_combo
        r1, c1 = divmod(first, 3)
        r2, c2 = divmod(last, 3)
        x1 = self.board_left + c1 * self.cell + self.cell / 2
        y1 = self.board_top + r1 * self.cell + self.cell / 2
        x2 = self.board_left + c2 * self.cell + self.cell / 2
        y2 = self.board_top + r2 * self.cell + self.cell / 2
        self.win_line_coords = (x1, y1, x2, y2)
        self.win_line_progress = 0.01

        winner = self.board[first]
        color = X_COLOR if winner == "X" else O_COLOR
        self.win_line_items = [
            self.canvas.create_line(x1, y1, x1, y1, fill=color, width=16, capstyle=tk.ROUND),
            self.canvas.create_line(x1, y1, x1, y1, fill=color, width=7, capstyle=tk.ROUND),
            self.canvas.create_line(x1, y1, x1, y1, fill="#FFFFFF", width=2.2, capstyle=tk.ROUND),
        ]

    def draw_winning_cells(self):
        if not self.winning_combo:
            return
        winner = self.board[self.winning_combo[0]]
        color = X_COLOR if winner == "X" else O_COLOR
        for index in self.winning_combo:
            row, col = divmod(index, 3)
            x1 = self.board_left + col * self.cell + 14
            y1 = self.board_top + row * self.cell + 14
            x2 = x1 + self.cell - 28
            y2 = y1 + self.cell - 28
            self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=3)

    def finish_game(self, message, won=True):
        self.game_over = True
        self.result_message = message
        self.winning_combo = self.get_winning_combo()
        self.computer_thinking = False
        self.draw_game()

        if won is True:
            self.audio.play("win")
            if self.winning_combo:
                self.start_celebration()
        elif won is False:
            self.audio.play("lose")
            self.start_loss_effect()


if __name__ == "__main__":
    root = tk.Tk()
    app = TicTacToe(root)
    root.mainloop()
