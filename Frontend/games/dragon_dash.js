window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.dragon_dash = (() => {
  const TAU = Math.PI * 2;
  const random = (min, max) => min + Math.random() * (max - min);
  const lerp = (a, b, amount) => a + (b - a) * amount;
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const segmentCount = 26;
  const notes = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21];
  const font = "'Luckiest Guy', 'Bangers', Impact, 'Arial Black', sans-serif";

  const game = {
    id: "dragon_dash",
    title: "Dragon Dash",
    icon: "🐉",
    desc: "Chase glowing pearls, freeze the dragon, and dodge its fire",
    singlePlayerOnly: true,

    init() {
      this.width = 0;
      this.height = 0;
      this.size = 0;
      this.time = 0;
      this.elapsed = 0;
      this.stage = "play";
      this.introTime = 2.4;
      this.overTime = 0;
      this.deathTime = 0;
      this.score = 0;
      this.displayScore = 0;
      this.lives = 3;
      this.combo = 0;
      this.comboTime = 0;
      this.invulnerable = 1.5;
      this.shake = 0;
      this.flash = 0;
      this.heartbeat = 0;
      this.musicTimer = 0;
      this.pearlTimer = 0;
      this.crystalTimer = random(9, 14);
      this.closeness = 0;
      this.actors = [];
      this.pearls = [];
      this.crystal = null;
      this.particles = [];
      this.rings = [];
      this.texts = [];
      this.dragon = null;
      this.finished = false;
      this.music = true;
      this.newBest = false;
      this.best = 0;
      this.lastFrame = performance.now() / 1000;
      this.audio = null;
      this.masterGain = null;
      this.glowCanvas = document.createElement("canvas");
      this.glowContext = this.glowCanvas.getContext("2d");
      try {
        this.best = Number(localStorage.getItem("dragon_dash_best")) || 0;
      } catch (error) {
        console.warn("Could not read the Dragon Dash local best score:", error);
      }
      this.ensureAudio();
      this.initDragon();
    },

    ensureAudio() {
      if (this.audio) {
        if (this.audio.state === "suspended") this.audio.resume();
        return;
      }
      const AudioContext = window.AudioContext || window.webkitAudioContext;
      if (!AudioContext) return;
      this.audio = new AudioContext();
      this.masterGain = this.audio.createGain();
      this.masterGain.connect(this.audio.destination);
      this.syncAudioMute();
    },

    syncAudioMute() {
      if (!this.masterGain || !this.audio) return;
      const muted = Boolean(window.SFX && window.SFX.muted);
      this.masterGain.gain.setTargetAtTime(
        muted ? 0 : 0.65,
        this.audio.currentTime,
        0.04
      );
    },

    tone(frequency, duration, type = "sine", volume = 0.2, slide = 0, delay = 0) {
      if (!this.audio || !this.masterGain || window.SFX?.muted) return;
      const at = this.audio.currentTime + delay;
      const oscillator = this.audio.createOscillator();
      const gain = this.audio.createGain();
      oscillator.type = type;
      oscillator.frequency.setValueAtTime(frequency, at);
      if (slide) {
        oscillator.frequency.exponentialRampToValueAtTime(
          Math.max(25, frequency * slide),
          at + duration
        );
      }
      gain.gain.setValueAtTime(volume, at);
      gain.gain.exponentialRampToValueAtTime(0.001, at + duration);
      oscillator.connect(gain).connect(this.masterGain);
      oscillator.start(at);
      oscillator.stop(at + duration);
    },

    noise(duration, volume = 0.3, cutoff = 900) {
      if (!this.audio || !this.masterGain || window.SFX?.muted) return;
      const length = Math.max(1, Math.floor(this.audio.sampleRate * duration));
      const buffer = this.audio.createBuffer(1, length, this.audio.sampleRate);
      const samples = buffer.getChannelData(0);
      for (let i = 0; i < length; i++) {
        samples[i] = (Math.random() * 2 - 1) * (1 - i / length);
      }
      const source = this.audio.createBufferSource();
      const filter = this.audio.createBiquadFilter();
      const gain = this.audio.createGain();
      filter.type = "lowpass";
      filter.frequency.value = cutoff;
      gain.gain.value = volume;
      source.buffer = buffer;
      source.connect(filter).connect(gain).connect(this.masterGain);
      source.start();
    },

    playSound(name, value = 0) {
      if (name === "pearl") {
        const frequency = 523 * Math.pow(2, notes[value % notes.length] / 12);
        this.tone(frequency, 0.3, "sine", 0.2, 1);
        this.tone(frequency * 2, 0.2, "triangle", 0.08, 1, 0.04);
      } else if (name === "ice") {
        [1568, 1976, 2349, 2637, 3136].forEach((frequency, index) => {
          this.tone(frequency, 0.35, "sine", 0.12, 1, index * 0.05);
        });
      } else if (name === "roar") {
        this.noise(0.7, 0.5, 500);
        this.tone(140, 0.7, "sawtooth", 0.22, 0.35);
      } else if (name === "hit") {
        this.noise(0.5, 0.7, 700);
        this.tone(90, 0.5, "square", 0.25, 0.3);
      } else if (name === "thump") {
        this.tone(62, 0.13, "sine", 0.28 + 0.25 * value, 0.6);
        this.tone(52, 0.13, "sine", 0.22 + 0.2 * value, 0.6, 0.16);
      } else if (name === "growl") {
        this.tone(95, 0.55, "sawtooth", 0.1, 0.55);
      } else if (name === "over") {
        [392, 330, 262, 196, 130].forEach((frequency, index) => {
          this.tone(frequency, 0.45, "triangle", 0.22, 0.9, index * 0.22);
        });
      } else if (name === "start") {
        [262, 330, 392, 523, 659].forEach((frequency, index) => {
          this.tone(frequency, 0.2, "square", 0.1, 1, index * 0.07);
        });
      }
    },

    initDragon() {
      const radius = this.size * 0.05;
      this.dragon = {
        x: -radius * 2,
        y: -radius * 2,
        angle: 0.8,
        segments: Array.from({ length: segmentCount }, () => ({
          x: -radius * 2,
          y: -radius * 2
        })),
        frozen: 0,
        stun: 0,
        headRadius: radius * 1.05
      };
    },

    initializeScene(width, height) {
      this.width = width;
      this.height = height;
      this.size = Math.min(width, height);
      this.glowCanvas.width = Math.max(8, Math.floor(width / 6));
      this.glowCanvas.height = Math.max(8, Math.floor(height / 6));
      this.embers = Array.from({ length: 60 }, () => ({
        x: random(0, width),
        y: random(0, height),
        speed: random(0.02, 0.08),
        size: random(0.5, 2),
        phase: random(0, 6),
        radius: random(1.5, 4)
      }));
      this.backgrounds = Array.from({ length: 30 }, () => ({
        x: random(0, width),
        y: random(0, height),
        radius: random(0.04, 0.14) * this.size,
        speed: random(0.08, 0.3),
        color: ["#00bfa5", "#2979ff", "#7c4dff", "#ff6d00"][
          Math.floor(random(0, 4))
        ],
        phase: random(0, 6)
      }));
      this.initDragon();
    },

    spawnPoint(minDistance) {
      for (let attempt = 0; attempt < 40; attempt++) {
        const point = {
          x: random(this.width * 0.08, this.width * 0.92),
          y: random(this.height * 0.16, this.height * 0.9)
        };
        if (
          Math.hypot(point.x - this.dragon.x, point.y - this.dragon.y) > minDistance &&
          !this.pearls.some(
            pearl => Math.hypot(pearl.x - point.x, pearl.y - point.y) < this.size * 0.15
          )
        ) {
          return point;
        }
      }
      return { x: this.width / 2, y: this.height / 2 };
    },

    actorInputs(inputs, environment) {
      const pointerPoints = Array.isArray(environment.pointerPoints)
        ? environment.pointerPoints
        : inputs;
      const lidarBlobs = Array.isArray(environment.lidarBlobs)
        ? environment.lidarBlobs
        : [];
      const radius = this.size * 0.035;
      return [...pointerPoints, ...lidarBlobs]
        .filter(point => Number.isFinite(point.x) && Number.isFinite(point.y))
        .map(point => ({
          x: clamp(point.x, 0, 1) * this.width,
          y: clamp(point.y, 0, 1) * this.height,
          radius: Math.max(radius, Number(point.r || 0) * this.width) + (window.FLOOR_TOUCH?.radiusPx(point, this.width, this.height) || 0),
          side: point.x
        }));
    },

    addText(x, y, text, color, size = 1) {
      this.texts.push({ x, y, text, color, life: 1, size });
    },

    burst(x, y, color, count, speed = 1) {
      for (let i = 0; i < count; i++) {
        const angle = random(0, TAU);
        const velocity = random(100, 520) * this.size / 700 * speed;
        this.particles.push({
          x,
          y,
          vx: Math.cos(angle) * velocity,
          vy: Math.sin(angle) * velocity,
          life: 1,
          color,
          size: random(3, 7)
        });
      }
    },

    multiplier() {
      return Math.min(5, 1 + Math.floor(this.combo / 3));
    },

    catchActor(actor) {
      const dragon = this.dragon;
      this.lives--;
      this.combo = 0;
      this.invulnerable = 2.6;
      this.shake = 1;
      this.flash = 1;
      this.playSound("hit");
      this.burst(actor.x, actor.y, "#ff9100", 80, 1.2);
      this.addText(actor.x, actor.y - this.size * 0.1, "CAUGHT!  -1 ♥", "#ff5252", 1.2);
      this.rings.push({ x: dragon.x, y: dragon.y, life: 1, color: "#ff9100" });

      const radius = this.size * 0.05;
      const corners = [
        [-radius, -radius],
        [this.width + radius, -radius],
        [-radius, this.height + radius],
        [this.width + radius, this.height + radius]
      ];
      let farthest = corners[0];
      for (const corner of corners) {
        if (
          Math.hypot(corner[0] - actor.x, corner[1] - actor.y) >
          Math.hypot(farthest[0] - actor.x, farthest[1] - actor.y)
        ) {
          farthest = corner;
        }
      }
      dragon.x = farthest[0];
      dragon.y = farthest[1];
      dragon.segments.forEach(segment => {
        segment.x = dragon.x;
        segment.y = dragon.y;
      });
      dragon.stun = 1.4;
      this.roarTimer = 0.2;
      this.rings.push({ x: dragon.x, y: dragon.y, life: 1, color: "#ff9100" });
      if (this.lives <= 0) this.deathTime = 0.6;
    },

    finishGame() {
      this.stage = "over";
      this.overTime = 1.8;
      this.displayScore = 0;
      this.playSound("over");
      this.newBest = this.score > this.best;
      if (this.newBest) {
        this.best = this.score;
        try {
          localStorage.setItem("dragon_dash_best", String(this.best));
        } catch (error) {
          console.warn("Could not save the Dragon Dash local best score:", error);
        }
      }
    },

    updateDragon(dt) {
      const dragon = this.dragon;
      let target = null;
      let nearest = Infinity;
      for (const actor of this.actors) {
        const distance = Math.hypot(actor.x - dragon.x, actor.y - dragon.y);
        if (distance < nearest) {
          nearest = distance;
          target = actor;
        }
      }
      this.closeness = target ? clamp(1 - nearest / (this.size * 0.5), 0, 1) : 0;
      dragon.frozen = Math.max(0, dragon.frozen - dt);
      dragon.stun = Math.max(0, dragon.stun - dt);
      const difficulty = clamp(this.elapsed / 120, 0, 1);
      const speed =
        lerp(0.2, 0.5, difficulty) *
        this.size *
        (dragon.frozen > 0 ? 0 : dragon.stun > 0 ? 0.35 : 1);
      const turnSpeed = lerp(1.9, 3, difficulty);
      const wantedAngle = target
        ? Math.atan2(target.y - dragon.y, target.x - dragon.x)
        : Math.atan2(this.height / 2 - dragon.y, this.width / 2 - dragon.x) +
          Math.sin(this.time * 0.8) * 0.9;
      const angleDifference = Math.atan2(
        Math.sin(wantedAngle - dragon.angle),
        Math.cos(wantedAngle - dragon.angle)
      );
      dragon.angle += clamp(angleDifference, -turnSpeed * dt, turnSpeed * dt);
      const radius = this.size * 0.05;
      dragon.x = clamp(
        dragon.x + Math.cos(dragon.angle) * speed * dt,
        -radius * 3,
        this.width + radius * 3
      );
      dragon.y = clamp(
        dragon.y + Math.sin(dragon.angle) * speed * dt,
        -radius * 3,
        this.height + radius * 3
      );

      const spacing = radius * 0.62;
      let previousX = dragon.x;
      let previousY = dragon.y;
      dragon.segments.forEach(segment => {
        const dx = previousX - segment.x;
        const dy = previousY - segment.y;
        const distance = Math.hypot(dx, dy);
        if (distance > spacing) {
          segment.x += (dx / distance) * (distance - spacing);
          segment.y += (dy / distance) * (distance - spacing);
        }
        previousX = segment.x;
        previousY = segment.y;
      });

      if (dragon.frozen > 0 && Math.random() < 0.5) {
        this.particles.push({
          x: dragon.x + random(-radius, radius),
          y: dragon.y + random(-radius, radius),
          vx: random(-30, 30),
          vy: random(-60, 0),
          life: 0.8,
          color: "#b3e5fc",
          size: random(2, 5)
        });
      } else if (dragon.frozen <= 0 && nearest < this.size * 0.3 && Math.random() < 0.6) {
        this.particles.push({
          x: dragon.x + Math.cos(dragon.angle) * dragon.headRadius,
          y: dragon.y + Math.sin(dragon.angle) * dragon.headRadius,
          vx: Math.cos(dragon.angle) * 200 + random(-60, 60),
          vy: Math.sin(dragon.angle) * 200 + random(-60, 60),
          life: 0.5,
          color: Math.random() < 0.5 ? "#ff9100" : "#ffea00",
          size: random(3, 7)
        });
      }
    },

    updateGame(dt, addScore, endGame) {
      this.time += dt;
      this.displayScore =
        Math.abs(this.score - this.displayScore) < 1
          ? this.score
          : this.displayScore +
            (this.score - this.displayScore) * Math.min(1, dt * (this.stage === "over" ? 2.2 : 10));
      this.shake = Math.max(0, this.shake - dt * 2.2);
      this.flash = Math.max(0, this.flash - dt * 2);

      if (this.stage === "play") {
        this.elapsed += dt;
        this.introTime = Math.max(0, this.introTime - dt);
        this.invulnerable = Math.max(0, this.invulnerable - dt);
        this.comboTime -= dt;
        if (this.comboTime <= 0) this.combo = 0;
        this.updateDragon(dt);

        if (this.roarTimer > 0) {
          this.roarTimer -= dt;
          if (this.roarTimer <= 0) this.playSound("roar");
        }
        this.updateMusic(dt);

        if (this.closeness > 0.12) {
          this.heartbeat -= dt;
          if (this.heartbeat <= 0) {
            this.playSound("thump", this.closeness);
            this.heartbeat = lerp(0.85, 0.24, this.closeness);
          }
          if (this.closeness > 0.65 && Math.random() < dt * 0.7) {
            this.playSound("growl");
          }
        }

        this.pearlTimer -= dt;
        if (this.pearlTimer <= 0 && this.pearls.length < Math.min(5, 3 + Math.floor(this.elapsed / 40))) {
          const point = this.spawnPoint(this.size * 0.25);
          this.pearls.push({ ...point, time: 0, radius: this.size * 0.025 });
          this.pearlTimer = 0.5;
        }
        this.pearls.forEach(pearl => {
          pearl.time += dt;
          const actor = this.actors.find(
            item =>
              Math.hypot(item.x - pearl.x, item.y - pearl.y) <
              pearl.radius + this.size * 0.0275 + item.radius * 0.4
          );
          if (actor) {
            pearl.collected = true;
            this.combo++;
            this.comboTime = 2.5;
            const points = 10 * this.multiplier();
            this.score += points;
            addScore(points, actor.side);
            this.playSound("pearl", this.combo - 1);
            this.burst(pearl.x, pearl.y, "#ffe082", 36);
            this.rings.push({ x: pearl.x, y: pearl.y, life: 1, color: "#ffe082" });
            this.addText(pearl.x, pearl.y - this.size * 0.05, `+${points}`, "#ffe082");
          }
        });
        this.pearls = this.pearls.filter(pearl => !pearl.collected);

        if (!this.crystal) {
          this.crystalTimer -= dt;
          if (this.crystalTimer <= 0) {
            this.crystal = { ...this.spawnPoint(this.size * 0.3), time: 0 };
          }
        } else {
          this.crystal.time += dt;
          const actor = this.actors.find(
            item => Math.hypot(item.x - this.crystal.x, item.y - this.crystal.y) <
              this.size * 0.065 + item.radius * 0.4
          );
          if (actor) {
            this.dragon.frozen = 3.2;
            this.score += 25;
            addScore(25, actor.side);
            this.playSound("ice");
            this.burst(this.crystal.x, this.crystal.y, "#b3e5fc", 70);
            this.addText(this.crystal.x, this.crystal.y - this.size * 0.05, "FROZEN! +25", "#80d8ff", 1.2);
            this.crystal = null;
            this.crystalTimer = random(14, 20);
          } else if (this.crystal.time > 9) {
            this.crystal = null;
            this.crystalTimer = random(10, 15);
          }
        }

        if (this.invulnerable <= 0 && this.lives > 0 && this.dragon.stun <= 0) {
          const actor = this.actors.find(
            item =>
              Math.hypot(item.x - this.dragon.x, item.y - this.dragon.y) <
              this.dragon.headRadius * 0.85 + item.radius * 0.35
          );
          if (actor) this.catchActor(actor);
        }
        if (this.deathTime > 0) {
          this.deathTime -= dt;
          if (this.deathTime <= 0) this.finishGame();
        }
      } else if (this.stage === "over") {
        this.overTime -= dt;
        this.updateDragon(dt);
        this.closeness = 0;
        if (this.overTime <= 0 && !this.finished) {
          this.finished = true;
          endGame();
        }
      }

      this.actors.forEach(actor => {
        if (Math.random() < 0.8) {
          this.particles.push({
            x: actor.x + random(-8, 8),
            y: actor.y + random(-8, 8),
            vx: random(-30, 30),
            vy: random(-30, 30),
            life: 0.6,
            color: "#80f0ff",
            size: random(2, 5)
          });
        }
      });
      if (Math.random() < dt * 5) {
        this.actors.forEach(actor => {
          this.rings.push({ x: actor.x, y: actor.y, life: 0.7, color: "#80f0ff", foot: true });
        });
      }
      if (this.stage === "over" && this.newBest && Math.random() < dt * 14) {
        this.particles.push({
          x: random(0, this.width),
          y: -10,
          vx: random(-40, 40),
          vy: random(120, 300),
          life: 3,
          color: this.hue(random(0, 360)),
          size: random(3, 6)
        });
      }
      this.particles.forEach(particle => {
        particle.x += particle.vx * dt;
        particle.y += particle.vy * dt;
        particle.life -= dt * 1.2;
      });
      this.particles = this.particles.filter(particle => particle.life > 0);
      this.rings.forEach(ring => {
        ring.life -= dt * 1.6;
      });
      this.rings = this.rings.filter(ring => ring.life > 0);
      this.texts.forEach(text => {
        text.y -= 70 * dt * this.size / 700;
        text.life -= dt * 0.9;
      });
      this.texts = this.texts.filter(text => text.life > 0);
    },

    updateMusic(dt) {
      if (!this.music || this.stage !== "play") return;
      this.musicTimer += dt;
      while (this.musicTimer >= 0.2) {
        this.musicTimer -= 0.2;
        const bass = [55, 55, 65.4, 49];
        const step = Math.floor(this.elapsed / 0.2);
        if (step % 2 === 0) {
          this.tone(bass[(step >> 1) % bass.length], 0.4, "sawtooth", 0.06, 0.9);
        }
        if (step % 4 === 2 && Math.random() < 0.7) {
          this.tone(220 * Math.pow(2, notes[Math.floor(random(0, 5))] / 12), 0.2, "triangle", 0.04);
        }
        if (step % 2 === 1) this.noise(0.04, 0.05 + this.closeness * 0.1, 6000);
      }
    },

    update(ctx, width, height, inputs, addScore, _level, endGame, environment = {}) {
      this.ctx = ctx;
      if (this.width !== width || this.height !== height) this.initializeScene(width, height);
      this.actors = this.actorInputs(inputs, environment);
      this.syncAudioMute();
      const now = performance.now() / 1000;
      const delta = Math.min(0.05, Math.max(0, now - this.lastFrame));
      this.lastFrame = now;
      this.updateGame(delta, addScore, endGame);
      this.draw();
    },

    colorMix(from, to, amount) {
      const rgb = color =>
        [1, 3, 5].map(index => parseInt(color.substr(index, 2), 16));
      const first = rgb(from);
      const second = rgb(to);
      return `rgb(${first.map((value, index) =>
        Math.round(lerp(value, second[index], amount))
      ).join(",")})`;
    },

    hue(hue) {
      const channel = offset => {
        const k = (offset + hue / 30) % 12;
        return Math.round(255 * (0.6 - 0.4 * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
      };
      return `#${[channel(0), channel(8), channel(4)]
        .map(value => value.toString(16).padStart(2, "0"))
        .join("")}`;
    },

    fittedSize(text, size, maxWidth) {
      const ctx = this.ctx;
      ctx.font = `${size}px ${font}`;
      const width = ctx.measureText(text).width;
      return width > maxWidth ? size * maxWidth / width : size;
    },

    glyph(text, x, y, size, color, glow) {
      const ctx = this.ctx;
      const normalizedColor = color.length === 4
        ? `#${color[1]}${color[1]}${color[2]}${color[2]}${color[3]}${color[3]}`
        : color;
      ctx.save();
      ctx.font = `${size}px ${font}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.lineJoin = "round";
      ctx.fillStyle = this.colorMix(normalizedColor, "#000000", 0.7);
      for (let depth = size * 0.09; depth > 0; depth -= 1.5) {
        ctx.fillText(text, x, y + depth);
      }
      ctx.shadowColor = normalizedColor;
      ctx.shadowBlur = glow ? size * 0.4 : 0;
      ctx.lineWidth = size * 0.2;
      ctx.strokeStyle = "#14042b";
      ctx.strokeText(text, x, y);
      ctx.shadowBlur = 0;
      const gradient = ctx.createLinearGradient(0, y - size * 0.5, 0, y + size * 0.5);
      gradient.addColorStop(0, this.colorMix(normalizedColor, "#ffffff", 0.75));
      gradient.addColorStop(0.5, normalizedColor);
      gradient.addColorStop(1, this.colorMix(normalizedColor, "#000000", 0.35));
      ctx.fillStyle = gradient;
      ctx.fillText(text, x, y);
      ctx.restore();
    },

    pill(text, x, y, size, color = "#ffffff", options = {}) {
      const ctx = this.ctx;
      size = this.fittedSize(text, size, this.width * 0.92);
      if (!options.wave && !options.rainbow) {
        this.glyph(text, x, y, size, color, size > this.size * 0.04);
        return;
      }
      ctx.save();
      ctx.font = `${size}px ${font}`;
      const characters = [...text];
      const widths = characters.map(character => ctx.measureText(character).width);
      ctx.restore();
      const total = widths.reduce((sum, width) => sum + width, 0);
      let cursor = x - total / 2;
      characters.forEach((character, index) => {
        const width = widths[index];
        const wave = options.wave || 0;
        ctx.save();
        ctx.translate(
          cursor + width / 2,
          y + Math.sin(this.time * 5 + index * 0.6) * size * 0.07 * wave
        );
        ctx.rotate(Math.sin(this.time * 3 + index) * 0.04 * wave);
        this.glyph(
          character,
          0,
          0,
          size,
          options.rainbow ? this.hue((index * 28 + this.time * 120) % 360) : color,
          true
        );
        ctx.restore();
        cursor += width;
      });
    },

    panel(x, y, width, height, alpha = 0.55) {
      const ctx = this.ctx;
      ctx.save();
      ctx.beginPath();
      ctx.roundRect(x, y, width, height, Math.min(40, height * 0.2));
      const gradient = ctx.createLinearGradient(0, y, 0, y + height);
      gradient.addColorStop(0, `rgba(70,55,150,${alpha})`);
      gradient.addColorStop(1, `rgba(10,8,40,${Math.min(0.9, alpha + 0.25)})`);
      ctx.fillStyle = gradient;
      ctx.shadowColor = "rgba(124,77,255,0.7)";
      ctx.shadowBlur = 30;
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.lineWidth = 3;
      ctx.strokeStyle = "rgba(190,170,255,0.6)";
      ctx.stroke();
      ctx.restore();
    },

    heartPath(x, y, size) {
      const ctx = this.ctx;
      ctx.beginPath();
      ctx.moveTo(x, y + size * 0.9);
      ctx.bezierCurveTo(x - size * 1.5, y - size * 0.1, x - size * 0.9, y - size * 1.1, x, y - size * 0.45);
      ctx.bezierCurveTo(x + size * 0.9, y - size * 1.1, x + size * 1.5, y - size * 0.1, x, y + size * 0.9);
      ctx.closePath();
    },

    drawPearl(x, y, radius) {
      const ctx = this.ctx;
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      let gradient = ctx.createRadialGradient(x, y, 0, x, y, radius * 2.6);
      gradient.addColorStop(0, "rgba(255,224,130,0.6)");
      gradient.addColorStop(1, "#0000");
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.arc(x, y, radius * 2.6, 0, TAU);
      ctx.fill();
      ctx.restore();
      gradient = ctx.createRadialGradient(
        x - radius * 0.3, y - radius * 0.3, radius * 0.1, x, y, radius
      );
      gradient.addColorStop(0, "#ffffff");
      gradient.addColorStop(0.5, "#ffe082");
      gradient.addColorStop(1, "#ff8f00");
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, TAU);
      ctx.fill();
    },

    drawCrystal(x, y, radius) {
      const ctx = this.ctx;
      ctx.save();
      ctx.translate(x, y);
      ctx.shadowColor = "#40c4ff";
      ctx.shadowBlur = radius;
      ctx.fillStyle = "#b3e5fc";
      ctx.beginPath();
      ctx.moveTo(0, -radius * 1.3);
      ctx.lineTo(radius * 0.8, 0);
      ctx.lineTo(0, radius * 1.3);
      ctx.lineTo(-radius * 0.8, 0);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,0.55)";
      ctx.beginPath();
      ctx.moveTo(0, -radius * 1.3);
      ctx.lineTo(radius * 0.25, 0);
      ctx.lineTo(0, radius * 1.3);
      ctx.lineTo(-radius * 0.8, 0);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    },

    drawHeart(x, y, radius, active, scale = 1) {
      const ctx = this.ctx;
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(scale, scale);
      ctx.shadowColor = active ? "#ff4081" : "#000000";
      ctx.shadowBlur = active ? radius : 0;
      const gradient = ctx.createRadialGradient(
        -radius * 0.3, -radius * 0.3, radius * 0.1, 0, 0, radius * 1.4
      );
      gradient.addColorStop(0, active ? "#ffc1d9" : "#666666");
      gradient.addColorStop(1, active ? "#e91e63" : "#222222");
      ctx.fillStyle = gradient;
      this.heartPath(0, 0, radius);
      ctx.fill();
      ctx.restore();
    },

    drawStar(x, y, radius, active) {
      const ctx = this.ctx;
      ctx.save();
      ctx.translate(x, y);
      ctx.beginPath();
      for (let i = 0; i < 10; i++) {
        const angle = -Math.PI / 2 + i * Math.PI / 5;
        const pointRadius = i % 2 ? radius * 0.45 : radius;
        const method = i === 0 ? "moveTo" : "lineTo";
        ctx[method](Math.cos(angle) * pointRadius, Math.sin(angle) * pointRadius);
      }
      ctx.closePath();
      ctx.shadowColor = active ? "#ffd740" : "#000000";
      ctx.shadowBlur = active ? radius : 0;
      ctx.fillStyle = active ? "#ffd740" : "rgba(255,255,255,0.12)";
      ctx.fill();
      ctx.lineWidth = radius * 0.12;
      ctx.lineJoin = "round";
      ctx.strokeStyle = active ? "#ff8f00" : "rgba(255,255,255,0.25)";
      ctx.stroke();
      ctx.restore();
    },

    drawBackground() {
      const ctx = this.ctx;
      const gradient = ctx.createLinearGradient(0, 0, 0, this.height);
      gradient.addColorStop(0, "#03121f");
      gradient.addColorStop(1, "#0b0a2e");
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, this.width, this.height);
      ctx.globalCompositeOperation = "lighter";
      this.backgrounds.forEach(background => {
        const x = background.x + Math.sin(this.time * background.speed + background.phase) * this.size * 0.05;
        const y = background.y + Math.cos(this.time * background.speed * 0.8 + background.phase) * this.size * 0.05;
        const glow = ctx.createRadialGradient(x, y, 0, x, y, background.radius);
        glow.addColorStop(0, `${background.color}26`);
        glow.addColorStop(1, "#0000");
        ctx.fillStyle = glow;
        ctx.fillRect(x - background.radius, y - background.radius, background.radius * 2, background.radius * 2);
      });
      ctx.strokeStyle = "rgba(120,200,255,0.05)";
      ctx.lineWidth = 1;
      const gridSize = this.size / 10;
      for (let x = 0; x < this.width; x += gridSize) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, this.height);
        ctx.stroke();
      }
      for (let y = 0; y < this.height; y += gridSize) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(this.width, y);
        ctx.stroke();
      }
      ctx.globalCompositeOperation = "source-over";
      ctx.globalCompositeOperation = "lighter";
      [
        ["#00e5ff", 0.3, 0],
        ["#7c4dff", 0.5, 2],
        ["#00e676", 0.7, 4]
      ].forEach(([color, position, phase]) => {
        ctx.beginPath();
        ctx.moveTo(0, this.height);
        for (let x = 0; x <= this.width + 1; x += this.width / 24) {
          const y =
            this.height * position +
            Math.sin((x / this.width) * 5 + this.time * 0.3 + phase) * this.height * 0.07 +
            Math.sin((x / this.width) * 11 - this.time * 0.2 + phase) * this.height * 0.03;
          ctx.lineTo(x, y);
        }
        ctx.lineTo(this.width, this.height);
        const wave = ctx.createLinearGradient(
          0,
          this.height * (position - 0.12),
          0,
          this.height * (position + 0.22)
        );
        wave.addColorStop(0, `${color}00`);
        wave.addColorStop(0.4, `${color}16`);
        wave.addColorStop(1, `${color}00`);
        ctx.fillStyle = wave;
        ctx.fill();
      });
      this.embers.forEach(ember => {
        const y = ((ember.y - this.time * ember.speed * this.size) % this.height + this.height) % this.height;
        const x = ember.x + Math.sin(this.time * ember.size + ember.phase) * this.size * 0.03;
        ctx.globalAlpha = 0.25 + 0.55 * Math.pow(Math.sin(this.time * 2 + ember.phase), 2);
        ctx.fillStyle = "#ffab40";
        ctx.beginPath();
        ctx.arc(x, y, ember.radius, 0, TAU);
        ctx.fill();
      });
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "source-over";
      const vignette = ctx.createRadialGradient(
        this.width / 2, this.height / 2, this.size * 0.3,
        this.width / 2, this.height / 2, Math.max(this.width, this.height) * 0.75
      );
      vignette.addColorStop(0, "#0000");
      vignette.addColorStop(1, "rgba(0,0,0,0.55)");
      ctx.fillStyle = vignette;
      ctx.fillRect(0, 0, this.width, this.height);
    },

    drawDragon() {
      const ctx = this.ctx;
      const dragon = this.dragon;
      const frozen = dragon.frozen > 0;
      const headColor = frozen ? "#b3e5fc" : "#ff7a18";
      const tailColor = frozen ? "#4fc3f7" : "#7c4dff";
      const points = [{ x: dragon.x, y: dragon.y }, ...dragon.segments];
      const radius = this.size * 0.05;
      ctx.save();
      ctx.fillStyle = "rgba(0,0,0,0.35)";
      points.forEach((point, index) => {
        ctx.beginPath();
        ctx.arc(
          point.x + radius * 0.35,
          point.y + radius * 0.55,
          dragon.headRadius * lerp(1, 0.38, Math.pow(index / points.length, 0.7)) * 0.8,
          0,
          TAU
        );
        ctx.fill();
      });
      ctx.restore();

      const wingIndex = 5;
      const wing = points[wingIndex];
      const next = points[wingIndex - 1];
      const angle = Math.atan2(next.y - wing.y, next.x - wing.x);
      const flap = Math.sin(this.time * (frozen ? 0 : 9)) * 0.35;
      ctx.save();
      ctx.globalAlpha = 0.75;
      [-1, 1].forEach(side => {
        ctx.save();
        ctx.translate(wing.x, wing.y);
        ctx.rotate(angle + side * (1.35 + flap));
        const gradient = ctx.createLinearGradient(0, 0, radius * 3.2, 0);
        gradient.addColorStop(0, frozen ? "#4fc3f7" : "#ff9100");
        gradient.addColorStop(1, frozen ? "#e1f5fe00" : "#7c4dff00");
        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.quadraticCurveTo(radius * 1.6, -radius * 1.7 * side, radius * 3.4, -radius * 0.2 * side);
        ctx.quadraticCurveTo(radius * 1.8, radius * 0.2 * side, 0, radius * 0.3 * side);
        ctx.fill();
        ctx.restore();
      });
      ctx.restore();

      for (let i = points.length - 1; i >= 0; i--) {
        const point = points[i];
        const fraction = i / points.length;
        const segmentRadius =
          dragon.headRadius * lerp(1, 0.38, Math.pow(fraction, 0.7)) * (i === 0 ? 1 : 0.82);
        ctx.save();
        ctx.shadowColor = this.colorMix(headColor, tailColor, fraction);
        ctx.shadowBlur = frozen ? 18 : 26;
        const body = ctx.createRadialGradient(
          point.x - segmentRadius * 0.3,
          point.y - segmentRadius * 0.3,
          segmentRadius * 0.1,
          point.x,
          point.y,
          segmentRadius
        );
        body.addColorStop(0, "#fff6e0");
        body.addColorStop(0.35, this.colorMix(headColor, tailColor, fraction));
        body.addColorStop(1, this.colorMix(tailColor, "#1a0638", 0.5 + fraction * 0.3));
        ctx.fillStyle = body;
        ctx.beginPath();
        ctx.arc(point.x, point.y, segmentRadius, 0, TAU);
        ctx.fill();
        ctx.restore();
        ctx.strokeStyle = "rgba(0,0,0,0.25)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(point.x, point.y, segmentRadius * 0.7, 0, TAU);
        ctx.stroke();
        if (i > 0 && i % 3 === 0) {
          const following = points[i - 1];
          const spikeAngle = Math.atan2(following.y - point.y, following.x - point.x) + Math.PI;
          ctx.fillStyle = this.colorMix("#ffd740", tailColor, fraction);
          ctx.beginPath();
          ctx.moveTo(
            point.x + Math.cos(spikeAngle + 1.57) * segmentRadius * 0.3,
            point.y + Math.sin(spikeAngle + 1.57) * segmentRadius * 0.3
          );
          ctx.lineTo(
            point.x + Math.cos(spikeAngle) * segmentRadius * 1.1,
            point.y + Math.sin(spikeAngle) * segmentRadius * 1.1
          );
          ctx.lineTo(
            point.x + Math.cos(spikeAngle - 1.57) * segmentRadius * 0.3,
            point.y + Math.sin(spikeAngle - 1.57) * segmentRadius * 0.3
          );
          ctx.fill();
        }
      }

      ctx.save();
      ctx.translate(dragon.x, dragon.y);
      ctx.rotate(dragon.angle);
      const headRadius = dragon.headRadius;
      ctx.fillStyle = frozen ? "#81d4fa" : "#ff3d00";
      [-1, 1].forEach(side => {
        ctx.beginPath();
        ctx.moveTo(-headRadius * 0.1, side * headRadius * 0.5);
        ctx.lineTo(-headRadius * 1.1, side * headRadius * 1.2);
        ctx.lineTo(headRadius * 0.2, side * headRadius * 0.8);
        ctx.fill();
      });
      const head = ctx.createRadialGradient(0, 0, headRadius * 0.1, 0, 0, headRadius * 1.2);
      head.addColorStop(0, frozen ? "#e1f5fe" : "#ffd180");
      head.addColorStop(1, frozen ? "#039be5" : "#e65100");
      ctx.fillStyle = head;
      ctx.beginPath();
      ctx.ellipse(headRadius * 0.2, 0, headRadius * 1.25, headRadius * 0.95, 0, 0, TAU);
      ctx.fill();
      if (this.closeness > 0.5 && !frozen) {
        ctx.fillStyle = `rgba(255,230,80,${this.closeness - 0.4})`;
        ctx.beginPath();
        ctx.arc(headRadius * 1.35, 0, headRadius * 0.5, 0, TAU);
        ctx.fill();
      }
      [-1, 1].forEach(side => {
        ctx.fillStyle = "#ffee58";
        ctx.beginPath();
        ctx.ellipse(headRadius * 0.55, side * headRadius * 0.45, headRadius * 0.28, headRadius * 0.2, 0, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#000000";
        ctx.beginPath();
        ctx.ellipse(headRadius * 0.62, side * headRadius * 0.45, headRadius * 0.05, headRadius * 0.17, 0, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#4e1500";
        ctx.beginPath();
        ctx.arc(headRadius * 1.3, side * headRadius * 0.25, headRadius * 0.07, 0, TAU);
        ctx.fill();
      });
      ctx.restore();
    },

    drawRays(x, y, color) {
      const ctx = this.ctx;
      const length = Math.max(this.width, this.height);
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      ctx.translate(x, y);
      ctx.rotate(this.time * 0.12);
      for (let i = 0; i < 14; i++) {
        ctx.rotate(TAU / 14);
        const gradient = ctx.createLinearGradient(0, 0, length, 0);
        gradient.addColorStop(0, `${color}50`);
        gradient.addColorStop(1, `${color}00`);
        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(length, -this.size * 0.06);
        ctx.lineTo(length, this.size * 0.06);
        ctx.fill();
      }
      ctx.restore();
    },

    drawPortal(progress, label) {
      const ctx = this.ctx;
      const x = this.width / 2;
      const y = this.height * 0.8;
      const radius = this.size * 0.12;
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let ring = 0; ring < 4; ring++) {
        ctx.setLineDash([radius * (0.3 - ring * 0.04), radius * 0.12]);
        ctx.lineDashOffset = -this.time * 50 * (ring % 2 ? -1 : 1);
        ctx.strokeStyle = this.hue((this.time * 60 + ring * 70) % 360);
        ctx.globalAlpha = 0.85 - ring * 0.14;
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.arc(x, y, radius * (1.1 - ring * 0.2), 0, TAU);
        ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      const glow = ctx.createRadialGradient(x, y, 0, x, y, radius);
      glow.addColorStop(0, `rgba(255,213,79,${0.35 + progress * 0.5})`);
      glow.addColorStop(1, "#0000");
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, TAU);
      ctx.fill();
      ctx.restore();
      ctx.save();
      ctx.font = `${radius * 1.1 * (1 + 0.08 * Math.sin(this.time * 5))}px serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("👣", x, y);
      ctx.restore();
      this.pill(label, x, y + radius * 1.4, this.size * 0.036, "#ffe082");
    },

    drawHud() {
      const py = this.size * 0.025;
      const panelHeight = this.size * 0.11;
      const px = this.size * 0.03;
      const panelWidth = this.size * 0.46;
      this.panel(px, py, panelWidth, panelHeight, 0.5);
      this.drawPearl(px + panelHeight * 0.55, py + panelHeight / 2, panelHeight * 0.27);
      this.pill(
        String(Math.round(this.displayScore)),
        px + panelWidth * 0.6,
        py + panelHeight * 0.52,
        panelHeight * 0.66,
        "#ffe082"
      );
      this.pill(
        `BEST ${this.best}`,
        px + panelWidth * 0.5,
        py + panelHeight + this.size * 0.035,
        this.size * 0.03,
        "#90caf9"
      );
      const healthWidth = this.size * 0.36;
      const healthX = this.width - healthWidth - this.size * 0.03;
      this.panel(healthX, py, healthWidth, panelHeight, 0.5);
      for (let i = 0; i < 3; i++) {
        const active = i < this.lives;
        const scale = active && this.lives === 1
          ? 1 + 0.2 * Math.abs(Math.sin(this.time * 7))
          : 1;
        this.drawHeart(
          healthX + healthWidth * (0.2 + 0.3 * i),
          py + panelHeight / 2,
          panelHeight * 0.27,
          active,
          scale
        );
      }
      if (this.combo >= 3) {
        this.pill("CHAIN x" + this.multiplier(), this.width / 2, this.size * 0.17, this.size * 0.06, "#69f0ae", {
          wave: 1,
          rainbow: true
        });
      }
      if (this.dragon.frozen > 0) {
        this.pill("FROZEN " + this.dragon.frozen.toFixed(1), this.width / 2, this.size * 0.25, this.size * 0.05, "#80d8ff", {
          wave: 0.6
        });
      }
    },

    drawResults() {
      const ctx = this.ctx;
      ctx.fillStyle = "rgba(2,8,20,0.62)";
      ctx.fillRect(0, 0, this.width, this.height);
      this.drawRays(this.width / 2, this.height * 0.17, "#ff5252");
      this.pill("THE DRAGON", this.width / 2, this.height * 0.13, this.size * 0.09, "#ff5252", {
        wave: 0.8
      });
      this.pill("GOT YOU!", this.width / 2, this.height * 0.22, this.size * 0.13, "#ff8a50", {
        wave: 1.2
      });
      const panelWidth = Math.min(this.width * 0.86, this.size * 0.9);
      this.panel(this.width / 2 - panelWidth / 2, this.height * 0.3, panelWidth, this.height * 0.34, 0.5);
      this.pill("SCORE", this.width / 2, this.height * 0.345, this.size * 0.04, "#b9d9ff");
      this.pill(String(Math.round(this.displayScore)), this.width / 2, this.height * 0.43, this.size * 0.13, "#ffe082", {
        wave: this.newBest ? 1.3 : 0,
        rainbow: this.newBest && this.displayScore >= this.score - 1
      });
      const stars = this.score >= 600 ? 3 : this.score >= 300 ? 2 : this.score >= 100 ? 1 : 0;
      for (let i = 0; i < 3; i++) {
        this.drawStar(
          this.width / 2 + (i - 1) * this.size * 0.12,
          this.height * 0.525,
          this.size * 0.048,
          i < stars
        );
      }
      this.pill(
        this.newBest ? "NEW BEST!" : `BEST ${this.best}`,
        this.width / 2,
        this.height * 0.6,
        this.size * (this.newBest ? 0.055 : 0.045),
        this.newBest ? "#69f0ae" : "#b9d9ff",
        { wave: this.newBest ? 1.5 : 0, rainbow: this.newBest }
      );
      this.drawPortal(0, "RETURN TO GAMES");
    },

    draw() {
      const ctx = this.ctx;
      ctx.save();
      if (this.shake > 0) {
        ctx.translate(
          random(-1, 1) * this.shake * this.size * 0.02,
          random(-1, 1) * this.shake * this.size * 0.02
        );
      }
      this.drawBackground();
      this.pearls.forEach(pearl => {
        const scale = Math.min(1, pearl.time * 4) * (1 + Math.sin(this.time * 6 + pearl.x) * 0.08);
        ctx.save();
        ctx.globalCompositeOperation = "lighter";
        const glow = ctx.createRadialGradient(
          pearl.x, pearl.y, 0, pearl.x, pearl.y, pearl.radius * 3.2 * scale
        );
        glow.addColorStop(0, "rgba(255,224,130,0.7)");
        glow.addColorStop(1, "#0000");
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(pearl.x, pearl.y, pearl.radius * 3.2 * scale, 0, TAU);
        ctx.fill();
        ctx.restore();
        this.drawPearl(pearl.x, pearl.y, pearl.radius * scale);
      });
      if (this.crystal) {
        const crystal = this.crystal;
        if (!(crystal.time > 6 && Math.sin(this.time * 14) > 0)) {
          const x = crystal.x;
          const y = crystal.y + Math.sin(this.time * 3) * 5;
          ctx.save();
          ctx.globalCompositeOperation = "lighter";
          const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, this.size * 0.15);
          glow.addColorStop(0, "rgba(64,196,255,0.5)");
          glow.addColorStop(1, "#0000");
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(x, y, this.size * 0.15, 0, TAU);
          ctx.fill();
          ctx.restore();
          this.drawCrystal(x, y, this.size * 0.055);
        }
      }
      this.drawDragon();
      this.rings.forEach(ring => {
        ctx.strokeStyle = ring.color;
        ctx.globalAlpha = ring.life;
        ctx.lineWidth = ring.foot ? 3 : 7 * ring.life;
        ctx.beginPath();
        ctx.arc(
          ring.x,
          ring.y,
          ring.foot
            ? this.size * (0.04 + 0.1 * (1 - ring.life))
            : this.size * (0.2 - 0.15 * ring.life),
          0,
          TAU
        );
        ctx.stroke();
      });
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = "lighter";
      this.particles.forEach(particle => {
        ctx.globalAlpha = clamp(particle.life, 0, 1);
        ctx.fillStyle = particle.color;
        ctx.beginPath();
        ctx.arc(particle.x, particle.y, particle.size, 0, TAU);
        ctx.fill();
      });
      ctx.globalAlpha = 1;
      this.actors.forEach(actor => {
        const glow = ctx.createRadialGradient(actor.x, actor.y, 0, actor.x, actor.y, actor.radius * 1.5);
        glow.addColorStop(0, "rgba(255,255,255,0.95)");
        glow.addColorStop(0.4, "rgba(120,230,255,0.55)");
        glow.addColorStop(1, "#0000");
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(actor.x, actor.y, actor.radius * 1.5, 0, TAU);
        ctx.fill();
      });
      ctx.globalCompositeOperation = "source-over";
      this.drawBloom();
      if (this.stage === "play" && this.invulnerable > 0) {
        this.actors.forEach(actor => {
          ctx.strokeStyle = `rgba(128,216,255,${0.4 + 0.4 * Math.sin(this.time * 16)})`;
          ctx.lineWidth = 5;
          ctx.beginPath();
          ctx.arc(actor.x, actor.y, this.size * 0.075, 0, TAU);
          ctx.stroke();
        });
      }
      this.texts.forEach(text => {
        ctx.globalAlpha = Math.min(1, text.life * 1.5);
        this.pill(text.text, text.x, text.y, this.size * 0.055 * text.size, text.color);
      });
      ctx.globalAlpha = 1;
      if (this.flash > 0) {
        ctx.fillStyle = `rgba(255,60,20,${this.flash * 0.45})`;
        ctx.fillRect(0, 0, this.width, this.height);
      }
      if (this.closeness > 0.5 && this.stage === "play") {
        const danger = ctx.createRadialGradient(
          this.width / 2, this.height / 2, this.size * 0.35,
          this.width / 2, this.height / 2, Math.max(this.width, this.height) * 0.7
        );
        danger.addColorStop(0, "#0000");
        danger.addColorStop(1, `rgba(255,40,0,${(this.closeness - 0.5) * 0.7})`);
        ctx.fillStyle = danger;
        ctx.fillRect(0, 0, this.width, this.height);
      }
      if (this.stage === "play") {
        this.drawHud();
        if (this.introTime > 0) {
          this.pill("DRAGON DASH", this.width / 2, this.height * 0.36, this.size * 0.09, "#ffab40", {
            wave: 0.8
          });
          this.pill("GRAB PEARLS  •  FREEZE THE DRAGON", this.width / 2, this.height * 0.43, this.size * 0.035, "#ffffff");
        }
        if (!this.actors.length) {
          this.pill("STEP ON THE FLOOR TO PLAY", this.width / 2, this.height * 0.93, this.size * 0.03, "#90caf9");
        }
      } else {
        this.drawResults();
      }
      ctx.restore();
    },

    drawBloom() {
      const ctx = this.ctx;
      const glowContext = this.glowContext;
      glowContext.filter = "contrast(1.9) brightness(0.85)";
      glowContext.clearRect(0, 0, this.glowCanvas.width, this.glowCanvas.height);
      glowContext.drawImage(ctx.canvas, 0, 0, this.glowCanvas.width, this.glowCanvas.height);
      glowContext.filter = "none";
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      ctx.globalAlpha = 0.55;
      ctx.drawImage(this.glowCanvas, 0, 0, this.width, this.height);
      ctx.restore();
    }
  };

  window.addEventListener("keydown", event => {
    if (game.stage !== "play") return;
    if (event.key === "m" || event.key === "M") game.music = !game.music;
    if (event.key === "f" || event.key === "F") {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen();
    }
  });

  return game;
})();
