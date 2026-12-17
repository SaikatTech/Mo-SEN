window.FLOOR_GAMES = window.FLOOR_GAMES || {};

window.FLOOR_GAMES.ocean_rescue = (() => {
  const TAU = Math.PI * 2;
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const random = (min, max) => min + Math.random() * (max - min);
  const missions = [
    { kind: "animal", title: "RESCUE MARINE LIFE", target: 3 },
    { kind: "waste", title: "CLEAN THE OCEAN", target: 4 },
    { kind: "coral", title: "RESTORE THE REEF", target: 2 }
  ];
  const titleColors = ["#d9fbff", "#72edf4", "#fde68a", "#a7f3d0", "#fbcfe8"];

  function roundedRect(ctx, x, y, width, height, radius) {
    const r = Math.min(radius, width / 2, height / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + width, y, x + width, y + height, r);
    ctx.arcTo(x + width, y + height, x, y + height, r);
    ctx.arcTo(x, y + height, x, y, r);
    ctx.arcTo(x, y, x + width, y, r);
    ctx.closePath();
  }

  function drawAnimatedText(ctx, text, x, y, size, time, options = {}) {
    ctx.save();
    ctx.font = `900 ${size}px "Luckiest Guy", "Bangers", Impact, "Arial Black", sans-serif`;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    const totalWidth = ctx.measureText(text).width;
    let cursor = x - totalWidth / 2;
    const amplitude = options.amplitude ?? Math.max(2, size * 0.075);
    const colorOffset = Math.floor(time * 2.2);

    for (let index = 0; index < text.length; index += 1) {
      const character = text[index];
      const width = ctx.measureText(character).width;
      if (!/\s/.test(character)) {
        const phase = time * 4.2 - index * 0.48;
        const scale = 1 + 0.055 * (0.5 + 0.5 * Math.sin(phase));
        ctx.save();
        ctx.translate(cursor + width / 2, y + Math.sin(phase) * amplitude);
        ctx.rotate(Math.sin(phase * 0.7) * 0.035);
        ctx.scale(scale, scale);
        ctx.shadowColor = "#50e4f4";
        ctx.shadowBlur = options.glow === false ? 0 : size * 0.24;
        ctx.lineWidth = Math.max(2, size * 0.13);
        ctx.strokeStyle = "rgba(4, 30, 55, 0.92)";
        ctx.strokeText(character, 0, 0);
        ctx.fillStyle = options.color || titleColors[(index + colorOffset) % titleColors.length];
        ctx.fillText(character, 0, 0);
        ctx.restore();
      }
      cursor += width;
    }
    ctx.restore();
  }

  const game = {
    id: "ocean_rescue",
    title: "Ocean Rescue",
    icon: "🐢",
    desc: "Rescue sea animals, clear ocean plastic, and restore glowing coral",
    duration: 180,

    init() {
      this.width = 0;
      this.height = 0;
      this.elapsed = 0;
      this.lastUpdate = 0;
      this.introTime = 2.8;
      this.health = 62;
      this.targets = [];
      this.hazards = [];
      this.particles = [];
      this.floaters = [];
      this.bubbles = Array.from({ length: 42 }, () => ({
        x: random(0, 1),
        y: random(0, 1),
        radius: random(2, 8),
        speed: random(0.018, 0.075),
        phase: random(0, TAU)
      }));
      this.fish = Array.from({ length: 13 }, (_, index) => ({
        x: random(0, 1),
        y: random(0.15, 0.88),
        speed: random(0.018, 0.055) * (index % 2 ? 1 : -1),
        size: random(9, 20),
        phase: random(0, TAU),
        color: ["#8ce9e8", "#f7c873", "#ffa5b7", "#b8ec9e"][index % 4]
      }));
      this.seaweed = Array.from({ length: 15 }, (_, index) => ({
        x: index / 14,
        height: random(0.08, 0.19),
        phase: random(0, TAU),
        color: ["#148b79", "#1a9c80", "#267f70"][index % 3]
      }));
      this.spawnTimer = 0.8;
      this.hazardTimer = 7;
      this.combo = 0;
      this.comboTimer = 0;
      this.missionIndex = 0;
      this.missionProgress = 0;
      this.banner = null;
      this.shake = 0;
      this.finished = false;
      this.musicStep = 0;
      this.musicTimer = null;
      this.startMusic();
    },

    startMusic() {
      this.stopMusic();
      const melody = [523.25, 659.25, 783.99, 659.25, 587.33, 698.46, 880, 698.46,
        523.25, 659.25, 783.99, 1046.5, 880, 783.99, 659.25, 587.33];
      this.musicStep = 0;
      this.musicTimer = window.setInterval(() => {
        if (window.SFX?.muted || typeof window.SFX?.playTone !== "function") return;
        const note = melody[this.musicStep % melody.length];
        window.SFX.playTone(note, "sine", 0.26, 0.045);
        if (this.musicStep % 4 === 0) {
          window.SFX.playTone(note / 2, "triangle", 0.38, 0.055);
        }
        this.musicStep += 1;
      }, 270);
    },

    stopMusic() {
      if (this.musicTimer !== null) {
        window.clearInterval(this.musicTimer);
        this.musicTimer = null;
      }
    },

    stop() {
      this.stopMusic();
      this.finished = true;
    },

    playEffect(type) {
      if (!window.SFX || window.SFX.muted) return;
      if (type === "hazard" && typeof window.SFX.laserHit === "function") {
        window.SFX.laserHit();
      } else if (type === "mission" && typeof window.SFX.celebration === "function") {
        window.SFX.celebration();
      } else if (type === "combo" && typeof window.SFX.levelUp === "function") {
        window.SFX.levelUp();
      } else if (type === "rescue" && typeof window.SFX.goal === "function") {
        window.SFX.goal();
      } else if (type === "collect" && typeof window.SFX.pop === "function") {
        window.SFX.pop();
      } else if (typeof window.SFX.bubble === "function") {
        window.SFX.bubble();
      } else if (typeof window.SFX.pop === "function") {
        window.SFX.pop();
      }
    },

    currentMission() {
      return missions[this.missionIndex % missions.length];
    },

    spawnTarget(level) {
      if (this.targets.length >= 8) return;
      const mission = this.currentMission();
      const focused = Math.random() < 0.62;
      const kinds = focused
        ? [mission.kind]
        : ["animal", "waste", "coral"];
      const kind = kinds[Math.floor(Math.random() * kinds.length)];
      const half = window.gameMode === "multi" ? (Math.random() < 0.5 ? 0 : 1) : -1;
      const x = half === 0 ? random(0.08, 0.44) : half === 1 ? random(0.56, 0.92) : random(0.08, 0.92);
      const y = random(0.2, 0.86);
      let species = "turtle";
      if (kind === "animal") {
        species = ["turtle", "dolphin", "fish", "octopus"][Math.floor(Math.random() * 4)];
      } else if (kind === "waste") {
        species = ["bottle", "bag", "wrapper"][Math.floor(Math.random() * 3)];
      }
      this.targets.push({
        kind,
        species,
        x,
        y,
        phase: random(0, TAU),
        radius: kind === "animal" ? 0.046 : kind === "coral" ? 0.043 : 0.035,
        age: 0,
        life: random(22, 30),
        progress: 0,
        collecting: 0,
        hold: Math.max(0.45, 0.72 - Math.min(0.2, (level - 1) * 0.025)),
        color: ["#ff8aaa", "#ffa95c", "#b78bff", "#53d6c1"][Math.floor(Math.random() * 4)]
      });
    },

    spawnHazard(level) {
      if (this.hazards.length >= Math.min(4, 2 + Math.floor(level / 3))) return;
      const kind = ["oil", "net", "toxic"][Math.floor(Math.random() * 3)];
      this.hazards.push({
        kind,
        x: random(0.12, 0.88),
        y: random(0.23, 0.82),
        radius: kind === "net" ? 0.065 : 0.055,
        vx: random(-0.018, 0.018),
        vy: random(-0.012, 0.012),
        phase: random(0, TAU),
        age: 0,
        life: random(18, 27),
        cooldown: 0
      });
    },

    burst(x, y, color, count = 18, kind = "spark") {
      for (let index = 0; index < count && this.particles.length < 280; index += 1) {
        const angle = random(0, TAU);
        const speed = random(45, 220);
        const life = random(0.45, 1.1);
        this.particles.push({
          x, y,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          size: random(2, 7),
          color,
          kind,
          age: 0,
          life
        });
      }
    },

    showBanner(text, color = "#c9fbff") {
      this.banner = { text, color, age: 0 };
    },

    resolveTarget(target, point, addScore) {
      target.collecting = 0.001;
      this.combo = this.comboTimer > 0 ? this.combo + 1 : 1;
      this.comboTimer = 5;
      const base = target.kind === "animal"
        ? (target.species === "turtle" ? 100 : target.species === "dolphin" ? 120 : 70)
        : target.kind === "coral" ? 90 : target.species === "bottle" ? 50 : 35;
      const comboBonus = this.combo >= 3 ? 15 * Math.min(5, this.combo - 2) : 0;
      addScore(base + comboBonus, point.x);

      const px = target.x * this.width;
      const py = target.y * this.height;
      const color = target.kind === "animal" ? "#a7f3d0" : target.kind === "coral" ? "#f0abfc" : "#b9f4ff";
      this.floaters.push({
        text: `+${base + comboBonus}`,
        x: px,
        y: py - 22,
        color,
        age: 0
      });
      this.burst(px, py, color, target.kind === "animal" ? 28 : 20, "spark");
      this.burst(px, py, "#e5fbff", 12, "bubble");

      if (target.kind === "animal") {
        this.health = Math.min(100, this.health + 10);
        this.showBanner(`${target.species.toUpperCase()} RESCUED!`, "#a7f3d0");
        this.playEffect("rescue");
      } else if (target.kind === "waste") {
        this.health = Math.min(100, this.health + 5);
        this.showBanner("OCEAN CLEANED!", "#8ce9ff");
        this.playEffect("collect");
      } else {
        this.health = Math.min(100, this.health + 8);
        this.showBanner("REEF RESTORED!", "#f0abfc");
        this.playEffect("rescue");
      }

      if (target.kind === this.currentMission().kind) {
        this.missionProgress += 1;
        if (this.missionProgress >= this.currentMission().target) {
          this.missionProgress = 0;
          this.missionIndex += 1;
          this.health = Math.min(100, this.health + 8);
          addScore(150, point.x);
          this.floaters.push({
            text: "MISSION +150",
            x: this.width / 2,
            y: this.height * 0.28,
            color: "#fde68a",
            age: 0
          });
          this.showBanner("MISSION COMPLETE!", "#fde68a");
          this.burst(this.width / 2, this.height * 0.3, "#fde68a", 46, "confetti");
          this.playEffect("mission");
        }
      }

      if (this.combo === 3 || this.combo === 6) {
        this.showBanner(`OCEAN HERO · COMBO x${this.combo}`, "#fde68a");
        this.playEffect("combo");
      }
    },

    hitHazard(hazard, point, addScore) {
      hazard.cooldown = 1.8;
      this.health = Math.max(0, this.health - 14);
      this.shake = 0.28;
      addScore(-25, point.x);
      this.floaters.push({
        text: "-25",
        x: point.x * this.width,
        y: point.y * this.height - 20,
        color: "#ff9b8a",
        age: 0
      });
      this.showBanner("WATCH OUT · OCEAN HAZARD!", "#ffb26b");
      this.burst(point.x * this.width, point.y * this.height, "#ff9b8a", 12, "spark");
      this.playEffect("hazard");
    },

    update(ctx, w, h, inputs, addScore, level = 1, endGame) {
      const now = performance.now() / 1000;
      const dt = this.lastUpdate
        ? Math.min(0.05, Math.max(1 / 240, now - this.lastUpdate))
        : 1 / 60;
      this.lastUpdate = now;
      this.elapsed += dt;
      this.width = w;
      this.height = h;

      for (const bubble of this.bubbles) {
        bubble.y -= bubble.speed * dt;
        bubble.x += Math.sin(this.elapsed * 1.4 + bubble.phase) * dt * 0.009;
        if (bubble.y < -0.03) {
          bubble.y = 1.03;
          bubble.x = random(0, 1);
        }
      }
      for (const fish of this.fish) {
        fish.x += fish.speed * dt;
        fish.y += Math.sin(this.elapsed * 1.2 + fish.phase) * dt * 0.012;
        if (fish.x < -0.08) fish.x = 1.08;
        if (fish.x > 1.08) fish.x = -0.08;
        fish.y = clamp(fish.y, 0.16, 0.9);
      }

      this.spawnTimer -= dt;
      if (this.elapsed > this.introTime && this.spawnTimer <= 0) {
        this.spawnTarget(level);
        this.spawnTimer = random(1.05, 1.65) / (1 + Math.max(0, level - 1) * 0.045);
      }
      this.hazardTimer -= dt;
      if (this.elapsed > 7 && this.hazardTimer <= 0) {
        this.spawnHazard(level);
        this.hazardTimer = random(6, 9) / (1 + Math.max(0, level - 1) * 0.04);
      }

      const points = (inputs || []).filter(point =>
        Number.isFinite(point.x) && Number.isFinite(point.y)
      );
      const scale = Math.min(w, h);
      for (const hazard of this.hazards) {
        hazard.age += dt;
        hazard.cooldown = Math.max(0, hazard.cooldown - dt);
        hazard.x = clamp(hazard.x + hazard.vx * dt, 0.08, 0.92);
        hazard.y = clamp(hazard.y + hazard.vy * dt, 0.18, 0.9);
        if (hazard.cooldown <= 0) {
          const point = points.find(candidate =>
            Math.hypot((candidate.x - hazard.x) * w, (candidate.y - hazard.y) * h) <
              hazard.radius * scale * 0.8 + (window.FLOOR_TOUCH?.radiusPx(candidate, w, h) || 0)
          );
          if (point) this.hitHazard(hazard, point, addScore);
        }
      }
      this.hazards = this.hazards.filter(hazard => hazard.age < hazard.life);

      for (const target of this.targets) {
        target.age += dt;
        target.phase += dt * 1.8;
        if (target.collecting > 0) {
          target.collecting += dt;
          continue;
        }
        const contactRadius = target.radius * scale * 1.28;
        let nearest = null;
        let nearestDistance = Infinity;
        for (const point of points) {
          const distance = Math.hypot((point.x - target.x) * w, (point.y - target.y) * h);
          const effectiveContactRadius = contactRadius + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0);
          if (distance < effectiveContactRadius && distance < nearestDistance) {
            nearest = point;
            nearestDistance = distance;
          }
        }
        if (nearest) {
          target.progress += dt / target.hold;
        } else {
          target.progress = Math.max(0, target.progress - dt * 1.7);
        }
        if (target.progress >= 1 && nearest) this.resolveTarget(target, nearest, addScore);
      }
      this.targets = this.targets.filter(target =>
        target.collecting > 0 ? target.collecting < 0.42 : target.age < target.life
      );

      this.comboTimer = Math.max(0, this.comboTimer - dt);
      if (this.comboTimer === 0) this.combo = 0;
      this.shake = Math.max(0, this.shake - dt);
      if (this.banner) {
        this.banner.age += dt;
        if (this.banner.age > 1.8) this.banner = null;
      }
      for (const particle of this.particles) {
        particle.age += dt;
        particle.x += particle.vx * dt;
        particle.y += particle.vy * dt;
        particle.vx *= 1 - Math.min(0.8, dt * 0.75);
        particle.vy = particle.kind === "bubble"
          ? particle.vy - dt * 24
          : particle.vy + dt * 85;
      }
      this.particles = this.particles.filter(particle => particle.age < particle.life);
      for (const floater of this.floaters) {
        floater.age += dt;
        floater.y -= dt * 44;
      }
      this.floaters = this.floaters.filter(floater => floater.age < 1.3);

      this.drawScene(ctx, w, h);
      if (this.health <= 0 && !this.finished) {
        this.finished = true;
        this.stopMusic();
        if (typeof endGame === "function") endGame();
      }
    },

    drawScene(ctx, w, h) {
      const time = this.elapsed;
      ctx.save();
      if (this.shake > 0) {
        ctx.translate(random(-1, 1) * this.shake * 16, random(-1, 1) * this.shake * 16);
      }

      const water = ctx.createLinearGradient(0, 0, 0, h);
      water.addColorStop(0, "#0b6d84");
      water.addColorStop(0.48, "#07536f");
      water.addColorStop(1, "#06263d");
      ctx.fillStyle = water;
      ctx.fillRect(0, 0, w, h);

      const light = ctx.createRadialGradient(w * 0.5, -h * 0.12, 0, w * 0.5, h * 0.15, h * 0.88);
      light.addColorStop(0, "rgba(160, 252, 255, 0.34)");
      light.addColorStop(1, "rgba(10, 65, 92, 0)");
      ctx.fillStyle = light;
      ctx.fillRect(0, 0, w, h);

      ctx.save();
      ctx.globalAlpha = 0.095 + 0.025 * Math.sin(time * 0.6);
      ctx.fillStyle = "#d9ffff";
      for (let index = 0; index < 9; index += 1) {
        const x = ((index * 0.17 + time * 0.018) % 1.3 - 0.15) * w;
        const width = w * (0.045 + (index % 3) * 0.018);
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x + width, 0);
        ctx.lineTo(x + width * 0.25 - 90, h);
        ctx.lineTo(x - 90, h);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();

      for (let index = 0; index < 28; index += 1) {
        const x = ((index * 83 + 31) % 997) / 997 * w;
        const y = ((index * 151 + 47) % 991) / 991 * h;
        const pulse = 0.28 + (Math.sin(time * 1.8 + index) + 1) * 0.19;
        ctx.fillStyle = `rgba(185, 251, 255, ${pulse})`;
        ctx.beginPath();
        ctx.arc(x, y, index % 5 === 0 ? 2.1 : 1.2, 0, TAU);
        ctx.fill();
      }

      this.drawSeabed(ctx, w, h, time);
      this.drawSeaweed(ctx, w, h, time);
      for (const fish of this.fish) this.drawFish(ctx, fish, w, h, time);
      for (const bubble of this.bubbles) this.drawBubble(ctx, bubble, w, h, time);
      for (const hazard of this.hazards) this.drawHazard(ctx, hazard, w, h, time);
      for (const target of this.targets) this.drawTarget(ctx, target, w, h, time);
      this.drawParticles(ctx);
      this.drawFloaters(ctx);
      this.drawHud(ctx, w, h, time);
      this.drawBanner(ctx, w, time);

      if (time < this.introTime) {
        const introAlpha = clamp(time / 0.35, 0, 1) * clamp((this.introTime - time) / 0.35, 0, 1);
        ctx.fillStyle = `rgba(2, 24, 42, ${0.22 * introAlpha})`;
        ctx.fillRect(0, 0, w, h);
        ctx.save();
        ctx.globalAlpha = introAlpha;
        drawAnimatedText(ctx, "OCEAN RESCUE", w / 2, h * 0.42, Math.min(76, w * 0.065), time, { amplitude: 8 });
        drawAnimatedText(ctx, "SAVE MARINE LIFE · RESTORE THE REEF", w / 2, h * 0.52,
          Math.min(24, w * 0.024), time, { amplitude: 3, color: "#e5fbff" });
        ctx.restore();
      }

      const shade = ctx.createRadialGradient(w / 2, h / 2, h * 0.22, w / 2, h / 2, h * 0.86);
      shade.addColorStop(0, "rgba(0, 15, 28, 0)");
      shade.addColorStop(1, "rgba(0, 12, 26, 0.38)");
      ctx.fillStyle = shade;
      ctx.fillRect(0, 0, w, h);
      ctx.restore();
    },

    drawSeabed(ctx, w, h, time) {
      ctx.fillStyle = "#092f3c";
      ctx.beginPath();
      ctx.moveTo(0, h * 0.93);
      ctx.bezierCurveTo(w * 0.24, h * 0.88, w * 0.32, h * 0.98, w * 0.53, h * 0.93);
      ctx.bezierCurveTo(w * 0.76, h * 0.87, w * 0.84, h * 0.99, w, h * 0.91);
      ctx.lineTo(w, h);
      ctx.lineTo(0, h);
      ctx.closePath();
      ctx.fill();

      for (let index = 0; index < 8; index += 1) {
        const x = ((index * 139 + 51) % 991) / 991 * w;
        const y = h * (0.94 + (index % 3) * 0.018);
        ctx.fillStyle = index % 2 ? "rgba(48, 119, 124, 0.3)" : "rgba(126, 181, 154, 0.25)";
        ctx.beginPath();
        ctx.ellipse(x, y, w * 0.045, h * 0.014, 0, 0, TAU);
        ctx.fill();
      }
    },

    drawSeaweed(ctx, w, h, time) {
      for (const plant of this.seaweed) {
        const rootX = plant.x * w;
        const rootY = h * 0.96;
        const length = plant.height * h;
        for (let leaf = 0; leaf < 4; leaf += 1) {
          const side = leaf % 2 ? 1 : -1;
          const sway = Math.sin(time * 1.4 + plant.phase + leaf) * 18;
          const rise = length * (0.42 + leaf * 0.14);
          ctx.strokeStyle = plant.color;
          ctx.lineWidth = Math.max(3, Math.min(w, h) * 0.008);
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.moveTo(rootX, rootY - rise * 0.5);
          ctx.quadraticCurveTo(rootX + sway, rootY - rise * 0.8, rootX + side * rise * 0.22 + sway, rootY - rise);
          ctx.stroke();
        }
      }
    },

    drawFish(ctx, fish, w, h, time) {
      const x = fish.x * w;
      const y = fish.y * h + Math.sin(time * 1.6 + fish.phase) * 5;
      const direction = fish.speed < 0 ? -1 : 1;
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(direction, 1);
      ctx.globalAlpha = 0.55;
      ctx.fillStyle = fish.color;
      ctx.beginPath();
      ctx.ellipse(0, 0, fish.size, fish.size * 0.48, 0, 0, TAU);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(-fish.size * 0.7, 0);
      ctx.lineTo(-fish.size * 1.5, -fish.size * 0.58);
      ctx.lineTo(-fish.size * 1.5, fish.size * 0.58);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "#efffff";
      ctx.beginPath();
      ctx.arc(fish.size * 0.38, -fish.size * 0.08, Math.max(1.5, fish.size * 0.09), 0, TAU);
      ctx.fill();
      ctx.restore();
    },

    drawBubble(ctx, bubble, w, h, time) {
      const x = bubble.x * w + Math.sin(time * 1.5 + bubble.phase) * 8;
      const y = bubble.y * h;
      const radius = bubble.radius;
      ctx.strokeStyle = "rgba(212, 251, 255, 0.6)";
      ctx.lineWidth = Math.max(1, radius * 0.22);
      ctx.beginPath();
      ctx.arc(x, y, radius, 0, TAU);
      ctx.stroke();
      ctx.fillStyle = "rgba(255, 255, 255, 0.75)";
      ctx.beginPath();
      ctx.arc(x - radius * 0.3, y - radius * 0.34, Math.max(1, radius * 0.18), 0, TAU);
      ctx.fill();
    },

    drawAnimal(ctx, target, x, y, radius, time) {
      const bob = Math.sin(target.phase * 2 + time) * radius * 0.08;
      ctx.save();
      ctx.translate(x, y + bob);
      if (target.species === "turtle") {
        ctx.fillStyle = "#69d5a5";
        for (const [dx, dy, angle] of [[-0.65, -0.45, -0.5], [0.62, -0.42, 0.5], [-0.62, 0.48, 0.5], [0.62, 0.48, -0.5]]) {
          ctx.save();
          ctx.translate(dx * radius, dy * radius);
          ctx.rotate(angle);
          ctx.beginPath();
          ctx.ellipse(0, 0, radius * 0.22, radius * 0.42, 0, 0, TAU);
          ctx.fill();
          ctx.restore();
        }
        ctx.fillStyle = "#8ee89c";
        ctx.beginPath();
        ctx.arc(radius * 0.72, -radius * 0.06, radius * 0.25, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#187a6f";
        ctx.beginPath();
        ctx.ellipse(-radius * 0.08, 0, radius * 0.68, radius * 0.48, 0, 0, TAU);
        ctx.fill();
        ctx.strokeStyle = "#b8f5b0";
        ctx.lineWidth = Math.max(2, radius * 0.08);
        ctx.beginPath();
        ctx.ellipse(-radius * 0.08, 0, radius * 0.48, radius * 0.33, 0, 0, TAU);
        ctx.stroke();
        ctx.fillStyle = "#072c3b";
        ctx.beginPath();
        ctx.arc(radius * 0.8, -radius * 0.12, Math.max(2, radius * 0.045), 0, TAU);
        ctx.fill();
      } else if (target.species === "dolphin") {
        ctx.fillStyle = "#62d4e5";
        ctx.beginPath();
        ctx.moveTo(-radius * 0.8, radius * 0.2);
        ctx.quadraticCurveTo(-radius * 0.4, -radius * 0.72, radius * 0.28, -radius * 0.36);
        ctx.quadraticCurveTo(radius * 0.7, -radius * 0.18, radius * 0.72, radius * 0.03);
        ctx.lineTo(radius * 1.08, radius * 0.14);
        ctx.lineTo(radius * 0.68, radius * 0.26);
        ctx.quadraticCurveTo(radius * 0.2, radius * 0.78, -radius * 0.8, radius * 0.2);
        ctx.fill();
        ctx.beginPath();
        ctx.moveTo(-radius * 0.05, -radius * 0.33);
        ctx.lineTo(radius * 0.16, -radius * 0.83);
        ctx.lineTo(radius * 0.38, -radius * 0.28);
        ctx.fill();
        ctx.fillStyle = "#082d48";
        ctx.beginPath();
        ctx.arc(radius * 0.5, -radius * 0.16, Math.max(2, radius * 0.04), 0, TAU);
        ctx.fill();
      } else if (target.species === "octopus") {
        ctx.strokeStyle = "#e0a1f2";
        ctx.lineWidth = Math.max(4, radius * 0.17);
        ctx.lineCap = "round";
        for (let arm = 0; arm < 6; arm += 1) {
          const angle = Math.PI * 0.12 + arm * Math.PI * 0.28;
          ctx.beginPath();
          ctx.moveTo(0, radius * 0.2);
          ctx.quadraticCurveTo(
            Math.cos(angle) * radius * 0.72,
            radius * 0.48 + Math.sin(time * 3 + arm) * radius * 0.12,
            Math.cos(angle) * radius,
            radius * 0.8
          );
          ctx.stroke();
        }
        ctx.fillStyle = "#ba6fd6";
        ctx.beginPath();
        ctx.arc(0, -radius * 0.12, radius * 0.52, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(-radius * 0.17, -radius * 0.2, radius * 0.09, 0, TAU);
        ctx.arc(radius * 0.17, -radius * 0.2, radius * 0.09, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#132b45";
        ctx.beginPath();
        ctx.arc(-radius * 0.17, -radius * 0.2, radius * 0.04, 0, TAU);
        ctx.arc(radius * 0.17, -radius * 0.2, radius * 0.04, 0, TAU);
        ctx.fill();
      } else {
        ctx.fillStyle = "#ffb958";
        ctx.beginPath();
        ctx.moveTo(-radius * 0.3, 0);
        ctx.lineTo(-radius, -radius * 0.48);
        ctx.lineTo(-radius, radius * 0.48);
        ctx.closePath();
        ctx.fill();
        ctx.beginPath();
        ctx.ellipse(0, 0, radius * 0.67, radius * 0.42, 0, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(radius * 0.28, -radius * 0.12, radius * 0.09, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#16334a";
        ctx.beginPath();
        ctx.arc(radius * 0.31, -radius * 0.12, radius * 0.045, 0, TAU);
        ctx.fill();
      }
      ctx.restore();

      ctx.save();
      ctx.strokeStyle = `rgba(255, 240, 150, ${0.72 + Math.sin(time * 4 + target.phase) * 0.2})`;
      ctx.lineWidth = Math.max(2, radius * 0.075);
      ctx.setLineDash([radius * 0.18, radius * 0.12]);
      ctx.beginPath();
      ctx.arc(x, y, radius * 1.22, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
    },

    drawWaste(ctx, target, x, y, radius, time) {
      ctx.save();
      ctx.translate(x, y + Math.sin(time * 2 + target.phase) * radius * 0.08);
      ctx.rotate(Math.sin(target.phase + time) * 0.12);
      ctx.shadowColor = "#8ce9ff";
      ctx.shadowBlur = radius * 0.36;
      if (target.species === "bottle") {
        ctx.fillStyle = "#9be9ff";
        roundedRect(ctx, -radius * 0.28, -radius * 0.52, radius * 0.56, radius, radius * 0.14);
        ctx.fill();
        ctx.fillStyle = "#f4feff";
        roundedRect(ctx, -radius * 0.14, -radius * 0.66, radius * 0.28, radius * 0.2, radius * 0.04);
        ctx.fill();
        ctx.fillStyle = "rgba(19, 118, 144, 0.55)";
        roundedRect(ctx, -radius * 0.21, -radius * 0.05, radius * 0.42, radius * 0.24, radius * 0.05);
        ctx.fill();
      } else if (target.species === "bag") {
        ctx.fillStyle = "#f3fbff";
        ctx.beginPath();
        ctx.moveTo(-radius * 0.48, -radius * 0.42);
        ctx.lineTo(-radius * 0.25, -radius * 0.54);
        ctx.lineTo(-radius * 0.08, -radius * 0.35);
        ctx.lineTo(radius * 0.08, -radius * 0.52);
        ctx.lineTo(radius * 0.46, -radius * 0.4);
        ctx.lineTo(radius * 0.38, radius * 0.44);
        ctx.quadraticCurveTo(0, radius * 0.6, -radius * 0.38, radius * 0.42);
        ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = "#b3f0ff";
        ctx.lineWidth = 2;
        ctx.stroke();
      } else {
        ctx.fillStyle = "#ff9e7d";
        ctx.beginPath();
        ctx.moveTo(-radius * 0.58, -radius * 0.24);
        ctx.lineTo(-radius * 0.3, -radius * 0.52);
        ctx.lineTo(radius * 0.2, -radius * 0.38);
        ctx.lineTo(radius * 0.55, -radius * 0.48);
        ctx.lineTo(radius * 0.46, radius * 0.35);
        ctx.lineTo(radius * 0.08, radius * 0.5);
        ctx.lineTo(-radius * 0.42, radius * 0.4);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = "#ffe6b0";
        ctx.fillRect(-radius * 0.18, -radius * 0.16, radius * 0.38, radius * 0.24);
      }
      ctx.restore();
    },

    drawCoral(ctx, target, x, y, radius, time) {
      ctx.save();
      ctx.translate(x, y + Math.sin(time * 1.8 + target.phase) * radius * 0.05);
      ctx.shadowColor = target.color;
      ctx.shadowBlur = radius * 0.4;
      ctx.strokeStyle = target.color;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.lineWidth = radius * 0.2;
      for (let branch = 0; branch < 5; branch += 1) {
        const baseX = (branch - 2) * radius * 0.24;
        const sway = Math.sin(time * 1.7 + target.phase + branch) * radius * 0.08;
        ctx.beginPath();
        ctx.moveTo(baseX, radius * 0.5);
        ctx.quadraticCurveTo(baseX + sway, -radius * 0.06, baseX + sway * 0.6, -radius * (0.58 + (branch % 2) * 0.14));
        ctx.stroke();
      }
      ctx.fillStyle = "#ffe8fa";
      for (let tip = 0; tip < 5; tip += 1) {
        ctx.beginPath();
        ctx.arc((tip - 2) * radius * 0.24, -radius * (0.58 + (tip % 2) * 0.14), radius * 0.06, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
    },

    drawTarget(ctx, target, w, h, time) {
      const x = target.x * w;
      const y = target.y * h;
      const radius = target.radius * Math.min(w, h);
      const pulse = 1 + Math.sin(time * 3.2 + target.phase) * 0.07;

      ctx.save();
      const collectionFade = target.collecting > 0
        ? clamp(1 - target.collecting / 0.42, 0, 1)
        : 1;
      const remainingLife = target.life - target.age;
      const expiryFade = remainingLife < 1.5 ? clamp(remainingLife / 1.5, 0, 1) : 1;
      ctx.globalAlpha *= collectionFade * expiryFade;
      ctx.shadowColor = target.color;
      ctx.shadowBlur = 18 + Math.sin(time * 4 + target.phase) * 6;
      ctx.strokeStyle = target.kind === "animal" ? "rgba(255, 226, 130, 0.55)" : `${target.color}88`;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(x, y, radius * 1.38 * pulse, 0, TAU);
      ctx.stroke();

      if (target.kind === "animal") this.drawAnimal(ctx, target, x, y, radius, time);
      else if (target.kind === "waste") this.drawWaste(ctx, target, x, y, radius, time);
      else this.drawCoral(ctx, target, x, y, radius, time);

      if (target.progress > 0 && target.collecting === 0) {
        ctx.strokeStyle = "#fff3a7";
        ctx.lineWidth = Math.max(4, radius * 0.12);
        ctx.beginPath();
        ctx.arc(x, y, radius * 1.52, -Math.PI / 2, -Math.PI / 2 + TAU * clamp(target.progress, 0, 1));
        ctx.stroke();
        drawAnimatedText(ctx, "HOLD TO HELP", x, y - radius * 1.55, Math.max(13, radius * 0.35), time,
          { amplitude: 2, color: "#fff6bf", glow: false });
      }
      ctx.restore();
    },

    drawHazard(ctx, hazard, w, h, time) {
      const x = hazard.x * w;
      const y = hazard.y * h;
      const radius = hazard.radius * Math.min(w, h);
      const pulse = 1 + Math.sin(time * 3 + hazard.phase) * 0.08;
      ctx.save();
      ctx.translate(x, y);
      if (hazard.kind === "oil") {
        ctx.scale(1.25, 0.66);
        const slick = ctx.createRadialGradient(-radius * 0.2, -radius * 0.2, radius * 0.08, 0, 0, radius * pulse);
        slick.addColorStop(0, "rgba(91, 62, 156, 0.92)");
        slick.addColorStop(0.62, "rgba(28, 43, 74, 0.94)");
        slick.addColorStop(1, "rgba(12, 28, 48, 0.1)");
        ctx.fillStyle = slick;
        ctx.beginPath();
        ctx.ellipse(0, 0, radius, radius * 0.78, 0, 0, TAU);
        ctx.fill();
        ctx.strokeStyle = "rgba(129, 238, 224, 0.7)";
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.ellipse(0, 0, radius * 0.64, radius * 0.5, 0.2, 0.2, Math.PI * 1.8);
        ctx.stroke();
      } else if (hazard.kind === "net") {
        ctx.rotate(time * 0.12);
        ctx.strokeStyle = "rgba(248, 197, 128, 0.88)";
        ctx.lineWidth = Math.max(2, radius * 0.045);
        for (let offset = -radius; offset <= radius; offset += radius * 0.34) {
          ctx.beginPath();
          ctx.moveTo(offset, -radius);
          ctx.lineTo(offset, radius);
          ctx.moveTo(-radius, offset);
          ctx.lineTo(radius, offset);
          ctx.stroke();
        }
        ctx.strokeStyle = "rgba(255, 155, 114, 0.75)";
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.arc(0, 0, radius * pulse, 0, TAU);
        ctx.stroke();
      } else {
        const cloud = ctx.createRadialGradient(0, 0, radius * 0.1, 0, 0, radius);
        cloud.addColorStop(0, "rgba(169, 236, 89, 0.52)");
        cloud.addColorStop(1, "rgba(113, 183, 70, 0)");
        ctx.fillStyle = cloud;
        ctx.beginPath();
        ctx.arc(0, 0, radius * pulse, 0, TAU);
        ctx.fill();
        ctx.fillStyle = "#d9f99d";
        ctx.beginPath();
        ctx.moveTo(0, -radius * 0.45);
        ctx.lineTo(radius * 0.42, radius * 0.34);
        ctx.lineTo(-radius * 0.42, radius * 0.34);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = "#365314";
        ctx.font = `900 ${radius * 0.48}px system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("!", 0, radius * 0.12);
      }
      ctx.restore();
    },

    drawParticles(ctx) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (const particle of this.particles) {
        const life = clamp(1 - particle.age / particle.life, 0, 1);
        ctx.globalAlpha = life;
        ctx.fillStyle = particle.color;
        if (particle.kind === "bubble") {
          ctx.strokeStyle = particle.color;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(particle.x, particle.y, particle.size * (0.7 + life * 0.3), 0, TAU);
          ctx.stroke();
        } else if (particle.kind === "confetti") {
          ctx.save();
          ctx.translate(particle.x, particle.y);
          ctx.rotate(particle.age * 7);
          ctx.fillRect(-particle.size / 2, -particle.size, particle.size, particle.size * 2);
          ctx.restore();
        } else {
          ctx.shadowColor = particle.color;
          ctx.shadowBlur = 10;
          ctx.beginPath();
          ctx.arc(particle.x, particle.y, particle.size * (0.4 + life * 0.6), 0, TAU);
          ctx.fill();
        }
      }
      ctx.restore();
    },

    drawFloaters(ctx) {
      for (const floater of this.floaters) {
        const alpha = clamp(1 - floater.age / 1.3, 0, 1);
        ctx.save();
        ctx.globalAlpha = alpha;
        drawAnimatedText(ctx, floater.text, floater.x, floater.y, 26, this.elapsed + floater.age,
          { amplitude: 2.5, color: floater.color });
        ctx.restore();
      }
    },

    drawHud(ctx, w, h, time) {
      drawAnimatedText(ctx, "OCEAN RESCUE", w / 2, h * 0.12, Math.min(40, w * 0.036), time,
        { amplitude: 2.6 });

      const mission = this.currentMission();
      const panelWidth = Math.min(w * 0.44, 500);
      const panelX = w / 2 - panelWidth / 2;
      const panelY = h - 84;
      ctx.save();
      roundedRect(ctx, panelX, panelY, panelWidth, 56, 16);
      ctx.fillStyle = "rgba(3, 30, 48, 0.72)";
      ctx.fill();
      ctx.strokeStyle = "rgba(143, 239, 248, 0.64)";
      ctx.lineWidth = 2;
      ctx.stroke();
      drawAnimatedText(ctx, mission.title, w / 2, panelY + 19, Math.min(19, w * 0.018), time,
        { amplitude: 1.4, color: "#e8fbff", glow: false });

      const progressWidth = panelWidth - 36;
      const progress = clamp(this.missionProgress / mission.target, 0, 1);
      roundedRect(ctx, panelX + 18, panelY + 34, progressWidth, 10, 5);
      ctx.fillStyle = "rgba(3, 13, 30, 0.78)";
      ctx.fill();
      if (progress > 0) {
        roundedRect(ctx, panelX + 18, panelY + 34, Math.max(10, progressWidth * progress), 10, 5);
        const bar = ctx.createLinearGradient(panelX, panelY, panelX + panelWidth, panelY);
        bar.addColorStop(0, "#41e0d0");
        bar.addColorStop(1, "#fff09a");
        ctx.fillStyle = bar;
        ctx.fill();
      }
      ctx.restore();

      const healthX = 22;
      const healthY = h - 76;
      const healthWidth = Math.min(w * 0.22, 230);
      roundedRect(ctx, healthX, healthY, healthWidth, 42, 14);
      ctx.fillStyle = "rgba(3, 30, 48, 0.76)";
      ctx.fill();
      const barWidth = (healthWidth - 58) * clamp(this.health / 100, 0, 1);
      roundedRect(ctx, healthX + 48, healthY + 14, healthWidth - 62, 14, 7);
      ctx.fillStyle = "rgba(0, 12, 28, 0.7)";
      ctx.fill();
      if (barWidth > 0) {
        roundedRect(ctx, healthX + 48, healthY + 14, barWidth, 14, 7);
        const healthColor = this.health > 55 ? "#58e3bd" : this.health > 25 ? "#ffd46e" : "#ff817f";
        ctx.fillStyle = healthColor;
        ctx.fill();
      }
      ctx.strokeStyle = "rgba(190, 248, 255, 0.5)";
      ctx.lineWidth = 1.5;
      roundedRect(ctx, healthX, healthY, healthWidth, 42, 14);
      ctx.stroke();
      ctx.font = '900 16px "Luckiest Guy", "Bangers", Impact, sans-serif';
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#e8fbff";
      ctx.fillText("♥", healthX + 13, healthY + 21);
      ctx.textAlign = "right";
      ctx.fillText(`${Math.round(this.health)}%`, healthX + healthWidth - 10, healthY + 21);

      if (this.combo > 1 && this.comboTimer > 0) {
        drawAnimatedText(ctx, `COMBO x${this.combo}`, w * 0.82, h * 0.2, Math.min(30, w * 0.028), time,
          { amplitude: 3, color: "#ffe784" });
      }
    },

    drawBanner(ctx, w, time) {
      if (!this.banner) return;
      const entrance = clamp(this.banner.age / 0.22, 0, 1);
      const fade = clamp((1.8 - this.banner.age) / 0.28, 0, 1);
      const panelWidth = Math.min(w * 0.82, 760) * (0.9 + entrance * 0.1);
      const panelHeight = 70;
      const x = (w - panelWidth) / 2;
      const y = 148 - (1 - entrance) * 22;
      ctx.save();
      ctx.globalAlpha = fade;
      roundedRect(ctx, x, y, panelWidth, panelHeight, panelHeight / 2);
      ctx.fillStyle = "rgba(3, 28, 46, 0.83)";
      ctx.fill();
      ctx.strokeStyle = this.banner.color;
      ctx.lineWidth = 3;
      ctx.shadowColor = this.banner.color;
      ctx.shadowBlur = 18;
      ctx.stroke();
      drawAnimatedText(ctx, this.banner.text, w / 2, y + panelHeight / 2, Math.min(35, w * 0.032),
        time + this.banner.age, { amplitude: 3, color: this.banner.color });
      ctx.restore();
    }
  };

  return game;
})();
