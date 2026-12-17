class SoundEngine {
  constructor() {
    this.ctx = null;
    this.muted = false;
  }

  init() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === "suspended") {
      this.ctx.resume();
    }
  }

  toggleMute() {
    this.muted = !this.muted;
    return this.muted;
  }

  playTone(freq, type, duration, vol = 0.2, slideTo = null) {
    if (this.muted) return;
    this.init();
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();

    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    if (slideTo) {
      osc.frequency.exponentialRampToValueAtTime(slideTo, now + duration);
    }

    gain.gain.setValueAtTime(vol, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);

    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.start(now);
    osc.stop(now + duration);
  }

  pop() {
    this.playTone(320, "sine", 0.14, 0.25, 680);
  }

  stomp() {
    this.playTone(180, "triangle", 0.16, 0.3, 60);
  }

  kick() {
    this.playTone(140, "sine", 0.18, 0.35, 45);
  }

  goal() {
    this.playTone(523.25, "triangle", 0.15, 0.25);
    setTimeout(() => this.playTone(659.25, "triangle", 0.15, 0.25), 110);
    setTimeout(() => this.playTone(783.99, "triangle", 0.3, 0.3), 220);
  }

  laserHit() {
    this.playTone(220, "sawtooth", 0.25, 0.25, 75);
  }

  levelUp() {
    const notes = [440, 554.37, 659.25, 880];
    notes.forEach((n, i) => {
      setTimeout(() => this.playTone(n, "square", 0.16, 0.18), i * 90);
    });
  }

  gameOver() {
    const notes = [440, 392, 349.23, 293.66];
    notes.forEach((n, i) => {
      setTimeout(() => this.playTone(n, "sawtooth", 0.25, 0.2), i * 160);
    });
  }

  celebration() {
    const notes = [523.25, 659.25, 783.99, 1046.5];
    notes.forEach((note, index) => {
      setTimeout(
        () => this.playTone(note, "triangle", index === notes.length - 1 ? 0.3 : 0.2, 0.22),
        index * 110
      );
    });
  }
}

window.SFX = new SoundEngine();