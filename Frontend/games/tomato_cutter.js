window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.tomato_cutter = {
  id: "tomato_cutter",
  title: "Tomato Cutter",
  icon: "🍅",
  desc: "Squash ripe tomatoes and avoid green ones and bombs",
  tomatoes: [],
  stains: [],
  particles: [],
  floaters: [],
  spawnTimer: 0,
  bombIn: 10,
  nextHalf: 0,
  elapsed: 0,
  bombEndTriggered: false,

  init() {
    this.tomatoes = [];
    this.stains = [];
    this.particles = [];
    this.floaters = [];
    this.spawnTimer = 0;
    this.bombIn = 10;
    this.nextHalf = 0;
    this.elapsed = 0;
    this.bombEndTriggered = false;
  },

  randomInt(min, max) {
    return min + Math.floor(Math.random() * (max - min + 1));
  },

  spawn(w, h) {
    const half = window.gameMode === "multi" ? this.nextHalf : 0;
    if (window.gameMode === "multi") this.nextHalf = 1 - this.nextHalf;

    const x0 = window.gameMode === "multi" ? (half === 0 ? 0.06 : 0.56) : 0.06;
    const x1 = window.gameMode === "multi" ? (half === 0 ? 0.44 : 0.94) : 0.94;
    const p = Math.random();
    let type = this.bombIn <= 0 ? "bomb" : (p < 0.05 ? "gold" : (p < 0.20 ? "green" : "red"));
    const r = type === "gold" ? 62 : (type === "bomb" ? 70 : this.randomInt(66, 90));

    for (let attempt = 0; attempt < 25; attempt++) {
      const x = (x0 + Math.random() * (x1 - x0));
      const y = 0.12 + Math.random() * 0.78;
      const px = x * w, py = y * h, pr = r * Math.min(w / 1600, h / 1000);

      const clear = this.tomatoes.every((tomato) => {
        const tx = tomato.x * w, ty = tomato.y * h;
        return Math.hypot(tx - px, ty - py) > tomato.r + pr + 14;
      });

      if (clear) {
        this.tomatoes.push({
          x,
          y,
          r: pr,
          type,
          half,
          age: 0,
          life: 4.2 - (this.elapsed / 60) * 1.4
        });
        if (type === "bomb") this.bombIn = this.randomInt(8, 12);
        else this.bombIn--;
        return;
      }
    }
  },

  splat(tomato, w, h, addScore) {
    this.tomatoes = this.tomatoes.filter((item) => item !== tomato);
    const hIndex = tomato.half;
    const points = tomato.type === "gold" ? 5 : (tomato.type === "green" ? -3 : 1);
    const hitX = hIndex === 1 ? 0.75 : 0.25;

    if (tomato.type === "bomb") {
      if (this.bombEndTriggered) return;
      this.bombEndTriggered = true;
      window.SFX.stomp();
      if (typeof this.endGame === "function") {
        this.endGame({
          bomb: true,
          loserName: window.gameMode === "multi" ? (hIndex === 0 ? window.p1Name : window.p2Name) : window.p1Name,
          winnerName: hIndex === 0 ? window.p2Name : window.p1Name
        });
      }
      return;
    }

    addScore(points, hitX);

    const red = tomato.type === "red";
    const gold = tomato.type === "gold";
    const color = gold ? "#facc15" : (red ? "#dc2626" : "#84cc16");
    const dark = gold ? "#a16207" : (red ? "#7f1d1d" : "#4d7c0f");
    const cx = tomato.x * w, cy = tomato.y * h;

    for (let i = 0; i < 9; i++) {
      const angle = Math.random() * Math.PI * 2;
      const distance = tomato.r * (0.35 + Math.random() * 1.15);
      this.stains.push({
        x: cx + Math.cos(angle) * distance,
        y: cy + Math.sin(angle) * distance * 0.55,
        r: tomato.r * (0.12 + Math.random() * 0.34),
        color,
        dark,
        age: 0,
        life: 12
      });
    }

    for (let i = 0; i < 18; i++) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 200 + Math.random() * 420;
      this.particles.push({
        x: cx,
        y: cy,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        age: 0,
        life: 0.5 + Math.random() * 0.4,
        r: 6 + Math.random() * 9,
        color: Math.random() < 0.5 ? color : dark
      });
    }

    this.floaters.push({
      x: cx,
      y: cy - tomato.r,
      text: (points > 0 ? "+" : "") + points,
      color: points > 0 ? "#ffffff" : "#fecaca",
      age: 0
    });

    window.SFX.stomp();
  },

  drawTomato(ctx, x, y, r, type) {
    ctx.fillStyle = type === "green" ? "#65a30d" : (type === "gold" ? "#facc15" : "#ef4444");
    ctx.beginPath();
    ctx.ellipse(x, y, r, r * 0.92, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.35)";
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.fillStyle = "#15803d";
    ctx.beginPath();
    for (let i = 0; i < 10; i++) {
      const angle = i * Math.PI / 5 - Math.PI / 2;
      const rr = i % 2 ? r * 0.12 : r * 0.36;
      ctx.lineTo(x + Math.cos(angle) * rr, y - r * 0.5 + Math.sin(angle) * rr * 0.6);
    }
    ctx.closePath();
    ctx.fill();
  },

  drawBomb(ctx, x, y, r, now) {
    ctx.strokeStyle = `rgba(239,68,68,${0.45 + 0.4 * Math.sin(now / 120)})`;
    ctx.lineWidth = 8;
    ctx.beginPath();
    ctx.arc(x, y, r * 1.3, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = "#374151";
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = "#374151";
    ctx.fillRect(x - r * 0.2, y - r * 1.12, r * 0.4, r * 0.24);
    ctx.strokeStyle = "#d6a45f";
    ctx.lineWidth = 7;
    ctx.beginPath();
    ctx.moveTo(x, y - r * 1.1);
    ctx.quadraticCurveTo(x + r * 0.35, y - r * 1.5, x + r * 0.65, y - r * 1.3);
    ctx.stroke();

    const fuseX = x + r * 0.65, fuseY = y - r * 1.3;
    ctx.fillStyle = "#fb923c";
    ctx.beginPath();
    ctx.arc(fuseX, fuseY, r * 0.22, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fde047";
    ctx.beginPath();
    ctx.arc(fuseX, fuseY, r * 0.08, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#f3f4f6";
    ctx.font = `bold ${r * 0.85}px system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("☠", x, y + r * 0.08);
  },

  update(ctx, w, h, inputs, addScore, level, endGame) {
    this.endGame = endGame;
    this.elapsed = Math.min(60, this.elapsed + 1 / 60);
    this.spawnTimer -= 1 / 60;

    if (this.spawnTimer <= 0) {
      this.spawn(w, h);
      const prog = this.elapsed / 60;
      this.spawnTimer = Math.max(0.4, 1 - prog * 0.55) / (window.gameMode === "multi" ? 1.6 : 1);
    }

    for (const tomato of this.tomatoes) {
      tomato.age += 1 / 60;
      const cx = tomato.x * w, cy = tomato.y * h;
      const touched = inputs.some((point) =>
        Math.hypot(cx - point.x * w, cy - point.y * h) < tomato.r * 1.1 + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
      );
      if (touched) this.splat(tomato, w, h, addScore);
    }

    this.tomatoes = this.tomatoes.filter((tomato) => tomato.age < tomato.life);

    for (const particle of this.particles) {
      particle.age += 1 / 60;
      particle.x += particle.vx / 60;
      particle.y += particle.vy / 60;
      particle.vx *= 0.93;
      particle.vy *= 0.93;
    }
    this.particles = this.particles.filter((particle) => particle.age < particle.life);

    for (const floater of this.floaters) {
      floater.age += 1 / 60;
      floater.y -= 60 / 60;
    }
    this.floaters = this.floaters.filter((floater) => floater.age < 1);

    for (const stain of this.stains) stain.age += 1 / 60;
    this.stains = this.stains.filter((stain) => stain.age < stain.life);
    for (const stain of this.stains) {
      ctx.save();
      ctx.globalAlpha = Math.max(0.25, 1 - stain.age / stain.life);
      ctx.fillStyle = stain.dark;
      ctx.beginPath();
      ctx.ellipse(stain.x, stain.y, stain.r, stain.r * 0.42, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = stain.color;
      ctx.beginPath();
      ctx.arc(stain.x - stain.r * 0.18, stain.y - stain.r * 0.08, stain.r * 0.62, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    for (const tomato of this.tomatoes) {
      const x = tomato.x * w, y = tomato.y * h;
      const grow = Math.min(1, tomato.age / 0.25);
      const elastic = grow < 1 ? 1 + 2.2 * Math.pow(grow - 1, 3) + 1.2 * Math.pow(grow - 1, 2) : 1;
      const remaining = tomato.life - tomato.age;
      const fade = remaining < 0.9 ? Math.max(0, remaining / 0.9) : 1;
      ctx.save();
      ctx.globalAlpha = fade;
      if (tomato.type === "bomb") this.drawBomb(ctx, x, y, tomato.r * Math.max(0.01, elastic), performance.now());
      else this.drawTomato(ctx, x, y, tomato.r * Math.max(0.01, elastic), tomato.type);
      ctx.restore();
    }

    for (const particle of this.particles) {
      ctx.globalAlpha = Math.max(0, 1 - particle.age / particle.life);
      ctx.fillStyle = particle.color;
      ctx.beginPath();
      ctx.arc(particle.x, particle.y, particle.r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    for (const floater of this.floaters) {
      ctx.globalAlpha = Math.max(0, 1 - floater.age);
      window.FLOOR_GAMES_UI.drawDisplayText(
        ctx,
        floater.text,
        floater.x,
        floater.y,
        54,
        floater.color
      );
    }
    ctx.globalAlpha = 1;
  }
};
