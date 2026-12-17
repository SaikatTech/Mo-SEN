const STAR_COLLECTOR_ANIMALS = [
  { name: "Lion", emoji: "🦁" },
  { name: "Tiger", emoji: "🐯" },
  { name: "Elephant", emoji: "🐘" },
  { name: "Monkey", emoji: "🐵" },
  { name: "Panda", emoji: "🐼" },
  { name: "Giraffe", emoji: "🦒" },
  { name: "Bear", emoji: "🐻" },
  { name: "Zebra", emoji: "🦓" },
  { name: "Fox", emoji: "🦊" },
  { name: "Deer", emoji: "🦌" },
  { name: "Rabbit", emoji: "🐰" },
  { name: "Koala", emoji: "🐨" }
];

window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.star_collector = {
  id: "star_collector",
  title: "Animal Creature",
  icon: "⭐",
  desc: "Find the target animal in a lively jungle chase",
  singlePlayerOnly: true,
  runners: [],
  particles: [],
  targetAnimal: null,
  currentLevel: 0,
  caughtThisLevel: 0,
  totalCaught: 0,
  roundDelay: 0,
  wrongTimer: 0,
  wrongPosition: null,
  levelFlash: 0,
  elapsed: 0,
  lastUpdate: 0,

  init() {
    this.runners = [];
    this.particles = [];
    this.targetAnimal = null;
    this.currentLevel = 0;
    this.caughtThisLevel = 0;
    this.totalCaught = 0;
    this.roundDelay = 0;
    this.wrongTimer = 0;
    this.wrongPosition = null;
    this.levelFlash = 0;
    this.elapsed = 0;
    this.lastUpdate = 0;
  },

  getDifficulty(level) {
    const tier = Math.min(3, Math.max(1, Math.floor(level) || 1));
    return {
      tier,
      animalCount: tier + 2,
      speed: [78, 104, 132][tier - 1]
    };
  },

  startRound(level, w, h) {
    const difficulty = this.getDifficulty(level);
    const shuffled = [...STAR_COLLECTOR_ANIMALS];
    for (let i = shuffled.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }

    const selected = shuffled.slice(0, difficulty.animalCount);
    this.targetAnimal = selected[Math.floor(Math.random() * selected.length)];
    const scale = Math.min(w / 960, h / 600);
    const runnerWidth = 250 * scale;
    const lanePositions = [0.51, 0.67, 0.82];

    this.runners = selected.map((animal, index) => {
      const startOffsets = [-0.28, -1.2, -2.05, -0.75, -1.65];
      return {
        animal,
        target: animal === this.targetAnimal,
        lane: index % lanePositions.length,
        x: startOffsets[index] * runnerWidth + Math.random() * runnerWidth * 0.12,
        y: lanePositions[index % lanePositions.length] * h,
        speed: difficulty.speed * scale,
        phase: Math.random() * Math.PI * 2,
        caught: false
      };
    });
    this.roundDelay = 0;
  },

  update(ctx, w, h, inputs, addScore, level = 1) {
    const now = performance.now() / 1000;
    const dt = this.lastUpdate
      ? Math.min(0.05, Math.max(1 / 240, now - this.lastUpdate))
      : 1 / 60;
    this.lastUpdate = now;
    this.elapsed += dt;
    this.wrongTimer = Math.max(0, this.wrongTimer - dt);
    this.levelFlash = Math.max(0, this.levelFlash - dt);

    const safeLevel = Math.max(1, Math.floor(level) || 1);
    if (this.currentLevel !== safeLevel) {
      const isLevelUp = this.currentLevel !== 0;
      this.currentLevel = safeLevel;
      this.caughtThisLevel = 0;
      if (isLevelUp) this.levelFlash = 1.4;
      this.startRound(safeLevel, w, h);
    } else if (this.runners.length === 0) {
      this.startRound(safeLevel, w, h);
    }

    const scale = Math.min(w / 960, h / 600);
    const difficulty = this.getDifficulty(safeLevel);
    for (const runner of this.runners) {
      if (runner.caught || this.roundDelay > 0) continue;
      runner.x += runner.speed * dt;
      const runnerWidth = 250 * scale * this.getDepth(runner.lane);
      if (runner.x > w + runnerWidth * 0.7) {
        runner.x = -runnerWidth * 0.7 - Math.random() * runnerWidth;
      }
    }

    if (this.roundDelay > 0) {
      this.roundDelay = Math.max(0, this.roundDelay - dt);
      if (this.roundDelay === 0) this.startRound(safeLevel, w, h);
    } else {
      this.checkInputs(inputs, w, h, scale, addScore);
    }

    this.updateParticles(dt, scale);
    this.drawJungle(ctx, w, h, scale);
    this.drawRunners(ctx, w, h, scale);
    this.drawTargetCard(ctx, w, h, scale);
    this.drawParticles(ctx);
    this.drawFeedback(ctx, w, h, scale, difficulty);
  },

  getDepth(lane) {
    return [0.64, 0.81, 1][lane] || 0.64;
  },

  checkInputs(inputs, w, h, scale, addScore) {
    if (!Array.isArray(inputs)) return;
    for (const point of inputs) {
      if (
        !Number.isFinite(point.x) ||
        !Number.isFinite(point.y) ||
        point.x < 0 ||
        point.x > 1 ||
        point.y < 0 ||
        point.y > 1
      ) {
        continue;
      }
      const x = point.x * w;
      const y = point.y * h;
      const hitRadius = window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0;
      for (const runner of this.runners) {
        if (runner.caught) continue;
        const depth = this.getDepth(runner.lane);
        const runnerWidth = 250 * scale * depth;
        const runnerHeight = 190 * scale * depth;
        const hit = Math.abs(x - runner.x) < runnerWidth * 0.48 + hitRadius &&
          Math.abs(y - runner.y) < runnerHeight * 0.5 + hitRadius;
        if (!hit) continue;

        if (runner.target) {
          runner.caught = true;
          this.caughtThisLevel += 1;
          this.totalCaught += 1;
          this.roundDelay = 0.72;
          this.spawnStarBurst(runner.x, runner.y - runnerHeight * 0.25, scale);
          if (window.SFX && typeof window.SFX.pop === "function") {
            window.SFX.pop();
          }
          if (typeof addScore === "function") {
            addScore(20, point.x);
          }
        } else {
          this.wrongTimer = 0.45;
          this.wrongPosition = { x, y };
          if (window.SFX && typeof window.SFX.laserHit === "function") {
            window.SFX.laserHit();
          }
        }
        return;
      }
    }
  },

  spawnStarBurst(x, y, scale) {
    const icons = ["⭐", "🌟", "✨", "💫"];
    for (let i = 0; i < 14; i += 1) {
      const angle = Math.random() * Math.PI * 2;
      const speed = (45 + Math.random() * 150) * scale;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed - 35 * scale,
        age: 0,
        life: 0.7 + Math.random() * 0.45,
        size: (15 + Math.random() * 11) * scale,
        icon: icons[Math.floor(Math.random() * icons.length)]
      });
    }
  },

  updateParticles(dt, scale) {
    for (const particle of this.particles) {
      particle.age += dt;
      particle.x += particle.vx * dt;
      particle.y += particle.vy * dt;
      particle.vy += 120 * scale * dt;
    }
    this.particles = this.particles.filter((particle) => particle.age < particle.life);
  },

  drawJungle(ctx, w, h, scale) {
    ctx.save();
    const sky = ctx.createLinearGradient(0, 0, 0, h);
    sky.addColorStop(0, "#29b6f6");
    sky.addColorStop(0.38, "#b3e5fc");
    sky.addColorStop(0.54, "#aed581");
    sky.addColorStop(1, "#558b2f");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);

    this.drawSun(ctx, w, h, scale);
    this.drawCloud(ctx, (w * 0.14 + this.elapsed * 9 * scale) % (w * 1.3) - w * 0.1, h * 0.14, 0.72 * scale);
    this.drawCloud(ctx, (w * 0.7 + this.elapsed * 5 * scale) % (w * 1.25) - w * 0.12, h * 0.22, 0.5 * scale);
    this.drawRainbow(ctx, w, h, scale);
    this.drawHills(ctx, w, h);
    this.drawTrees(ctx, w, h, scale);
    this.drawTracks(ctx, w, h, scale);
    this.drawRiver(ctx, w, h, scale);
    ctx.restore();
  },

  drawSun(ctx, w, h, scale) {
    const x = w * 0.83;
    const y = h * 0.14;
    const radius = 30 * scale;
    const glow = ctx.createRadialGradient(x, y, radius * 0.2, x, y, radius * 2.4);
    glow.addColorStop(0, "rgba(255, 224, 102, 0.75)");
    glow.addColorStop(1, "rgba(255, 224, 102, 0)");
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(x, y, radius * 2.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#ffdf57";
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
  },

  drawCloud(ctx, x, y, scale) {
    ctx.save();
    ctx.fillStyle = "rgba(255, 255, 255, 0.78)";
    ctx.beginPath();
    ctx.ellipse(x, y, 42 * scale, 15 * scale, 0, 0, Math.PI * 2);
    ctx.ellipse(x - 18 * scale, y - 7 * scale, 19 * scale, 18 * scale, 0, 0, Math.PI * 2);
    ctx.ellipse(x + 5 * scale, y - 15 * scale, 24 * scale, 22 * scale, 0, 0, Math.PI * 2);
    ctx.ellipse(x + 27 * scale, y - 6 * scale, 20 * scale, 17 * scale, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  },

  drawRainbow(ctx, w, h, scale) {
    const cx = w * 0.5;
    const cy = h * 0.47;
    const radius = Math.min(w * 0.38, h * 0.39);
    const colors = ["#f44336", "#ff9800", "#ffeb3b", "#4caf50", "#2196f3", "#9c27b0"];
    ctx.save();
    ctx.globalAlpha = 0.52;
    ctx.lineWidth = Math.max(3, 10 * scale);
    colors.forEach((color, index) => {
      ctx.strokeStyle = color;
      ctx.beginPath();
      ctx.arc(cx, cy, radius - index * 11 * scale, Math.PI, Math.PI * 2);
      ctx.stroke();
    });
    ctx.restore();
  },

  drawHills(ctx, w, h) {
    ctx.fillStyle = "#9ccc65";
    ctx.beginPath();
    ctx.moveTo(0, h * 0.47);
    ctx.bezierCurveTo(w * 0.18, h * 0.33, w * 0.35, h * 0.42, w * 0.5, h * 0.48);
    ctx.bezierCurveTo(w * 0.68, h * 0.39, w * 0.82, h * 0.32, w, h * 0.46);
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#72b746";
    ctx.beginPath();
    ctx.moveTo(0, h * 0.59);
    ctx.bezierCurveTo(w * 0.2, h * 0.43, w * 0.35, h * 0.55, w * 0.52, h * 0.6);
    ctx.bezierCurveTo(w * 0.72, h * 0.47, w * 0.83, h * 0.52, w, h * 0.57);
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fill();
  },

  drawTrees(ctx, w, h, scale) {
    const trees = [
      [0.025, 0.55, 1.1],
      [0.15, 0.59, 0.72],
      [0.83, 0.57, 0.76],
      [0.965, 0.54, 1.05]
    ];
    for (const [ratioX, ratioY, size] of trees) {
      const x = ratioX * w;
      const y = ratioY * h;
      const r = 30 * scale * size;
      ctx.fillStyle = "#795548";
      ctx.fillRect(x - 5 * scale * size, y - 18 * scale * size, 10 * scale * size, 48 * scale * size);
      ctx.fillStyle = "#2e7d32";
      for (const [dx, dy, factor] of [[0, -42, 1], [-19, -25, 0.75], [19, -26, 0.78]]) {
        ctx.beginPath();
        ctx.arc(x + dx * scale * size, y + dy * scale * size, r * factor, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  },

  drawTracks(ctx, w, h, scale) {
    const lanes = [0.51, 0.67, 0.82];
    ctx.save();
    ctx.setLineDash([12 * scale, 9 * scale]);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.32)";
    ctx.lineWidth = Math.max(1, 2 * scale);
    for (const lane of lanes) {
      ctx.beginPath();
      ctx.moveTo(0, lane * h + 18 * scale);
      ctx.lineTo(w, lane * h + 18 * scale);
      ctx.stroke();
    }
    ctx.restore();
  },

  drawRiver(ctx, w, h, scale) {
    const y = h * 0.91;
    const gradient = ctx.createLinearGradient(0, y, 0, h);
    gradient.addColorStop(0, "#4fc3f7");
    gradient.addColorStop(1, "#0288d1");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, y, w, h - y);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.5)";
    ctx.lineWidth = Math.max(1, 2 * scale);
    for (let i = 0; i < 5; i += 1) {
      const x = ((i / 5 + this.elapsed * 0.07) % 1) * w;
      const waveY = y + (9 + i % 2 * 10) * scale;
      ctx.beginPath();
      ctx.moveTo(x, waveY);
      ctx.quadraticCurveTo(x + 16 * scale, waveY - 5 * scale, x + 32 * scale, waveY);
      ctx.stroke();
    }
  },

  drawRunners(ctx, w, h, scale) {
    const sorted = [...this.runners].sort((a, b) => a.lane - b.lane);
    for (const runner of sorted) {
      const depth = this.getDepth(runner.lane);
      const width = 250 * scale * depth;
      const height = 190 * scale * depth;
      const bob = Math.sin(this.elapsed * 11 + runner.phase) * 5 * scale * depth;
      const lean = Math.sin(this.elapsed * 11 + runner.phase) * 0.055;

      ctx.save();
      ctx.fillStyle = "rgba(20, 52, 18, 0.32)";
      ctx.beginPath();
      ctx.ellipse(runner.x, runner.y + 4 * scale, width * 0.35, 10 * scale * depth, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.translate(runner.x, runner.y - bob);
      ctx.rotate(lean);
      ctx.scale(0.93 + Math.abs(Math.sin(this.elapsed * 11 + runner.phase)) * 0.1, 1);
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#ffffff";
      ctx.font = `${Math.round(118 * scale * depth)}px "Segoe UI Emoji", "Apple Color Emoji", sans-serif`;
      ctx.shadowColor = "rgba(20, 34, 18, 0.45)";
      ctx.shadowBlur = 12 * scale * depth;
      ctx.fillText(runner.animal.emoji, 0, 0);
      ctx.restore();

      if (!runner.caught) {
        this.drawLabel(ctx, runner.x, runner.y + 10 * scale, runner.animal.name, "#234d25", scale * depth);
      }
    }
  },

  drawLabel(ctx, x, y, text, color, scale) {
    ctx.save();
    ctx.font = `700 ${Math.max(10, Math.round(13 * scale))}px system-ui, sans-serif`;
    const width = ctx.measureText(text).width + 16 * scale;
    const height = Math.max(16, 22 * scale);
    this.roundedRect(ctx, x - width / 2, y, width, height, height / 2);
    ctx.fillStyle = "rgba(255,255,255,0.82)";
    ctx.fill();
    ctx.fillStyle = color;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x, y + height / 2);
    ctx.restore();
  },

  drawTargetCard(ctx, w, h, scale) {
    if (!this.targetAnimal) return;
    const width = Math.min(w * 0.54, 350 * scale);
    const height = Math.min(h * 0.26, 145 * scale);
    const x = (w - width) / 2;
    const y = h * 0.1;
    ctx.save();
    ctx.shadowColor = "rgba(0, 0, 0, 0.28)";
    ctx.shadowBlur = 16 * scale;
    this.roundedRect(ctx, x, y, width, height, 20 * scale);
    ctx.fillStyle = "rgba(255,255,255,0.91)";
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = Math.max(2, 4 * scale);
    ctx.stroke();

    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    window.FLOOR_GAMES_UI.drawDisplayText(
      ctx,
      "FIND THIS ANIMAL",
      w / 2,
      y + height * 0.19,
      Math.max(11, 16 * scale),
      "#37633a"
    );
    ctx.font = `${Math.round(Math.min(height * 0.48, 76 * scale))}px "Segoe UI Emoji", "Apple Color Emoji", sans-serif`;
    ctx.fillText(this.targetAnimal.emoji, w / 2, y + height * 0.67);
    ctx.fillStyle = "#5b5241";
    ctx.font = `700 ${Math.max(11, 15 * scale)}px system-ui, sans-serif`;
    ctx.fillText(this.targetAnimal.name.toUpperCase(), w / 2, y + height * 0.9);
    ctx.restore();
  },

  drawParticles(ctx) {
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const particle of this.particles) {
      ctx.globalAlpha = Math.max(0, 1 - particle.age / particle.life);
      ctx.font = `${Math.max(8, particle.size)}px "Segoe UI Emoji", "Apple Color Emoji", sans-serif`;
      ctx.fillText(particle.icon, particle.x, particle.y);
    }
    ctx.restore();
  },

  drawFeedback(ctx, w, h, scale, difficulty) {
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.font = `800 ${Math.max(12, 16 * scale)}px system-ui, sans-serif`;
    ctx.fillStyle = "rgba(18, 64, 29, 0.86)";
    ctx.fillText(`LEVEL ${difficulty.tier}  •  FOUND ${this.caughtThisLevel}`, w / 2, h * 0.395);
    ctx.font = `700 ${Math.max(10, 13 * scale)}px system-ui, sans-serif`;
    ctx.fillStyle = "rgba(255,255,255,0.92)";
    ctx.fillText(`TOTAL STARS: ${this.totalCaught}`, w * 0.5, h * 0.965);

    if (this.wrongTimer > 0 && this.wrongPosition) {
      ctx.globalAlpha = this.wrongTimer / 0.45;
      window.FLOOR_GAMES_UI.drawDisplayText(
        ctx,
        "✕ NOT THE TARGET!",
        this.wrongPosition.x,
        this.wrongPosition.y - 24 * scale,
        Math.max(18, 34 * scale),
        "#c62828",
        true
      );
    }

    if (this.levelFlash > 0) {
      ctx.globalAlpha = Math.min(1, this.levelFlash);
      window.FLOOR_GAMES_UI.drawDisplayText(
        ctx,
        `LEVEL ${this.currentLevel}!`,
        w / 2,
        h * 0.35,
        Math.max(18, 32 * scale),
        "#fff8d5",
        true
      );
    }
    ctx.restore();
  },

  roundedRect(ctx, x, y, width, height, radius) {
    const r = Math.min(radius, width / 2, height / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + width - r, y);
    ctx.quadraticCurveTo(x + width, y, x + width, y + r);
    ctx.lineTo(x + width, y + height - r);
    ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
    ctx.lineTo(x + r, y + height);
    ctx.quadraticCurveTo(x, y + height, x, y + height - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }
};
