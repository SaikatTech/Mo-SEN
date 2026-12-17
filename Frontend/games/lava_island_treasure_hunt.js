window.FLOOR_GAMES = window.FLOOR_GAMES || {};

window.FLOOR_GAMES.balloon_pop = (() => {
  const TAU = Math.PI * 2;
  const LEVEL_NAMES = [
    "Explorer",
    "Adventurer",
    "Treasure Hunter",
    "Gold Seeker",
    "Master Explorer",
    "Island Champion",
    "Pirate Slayer",
    "Treasure Guardian",
    "Island Legend",
    "Treasure Master"
  ];
  const STAGES = [
    "Tutorial Island",
    "Treasure Beach",
    "Burning Path",
    "Spider Forest",
    "Ghost Cave",
    "Pirate Bay",
    "Volcano Valley",
    "Dark Island",
    "Ancient Maze",
    "Temple of Legends"
  ];
  const XP_THRESHOLDS = [0, 100, 250, 450, 700, 1000, 1400, 1850, 2350, 3000];
  const MISSIONS = [
    { type: "coins", target: 5, label: "Collect 5 coins" },
    { type: "treasure", target: 1, label: "Find a treasure" },
    { type: "avoid", target: 1, label: "Complete without damage" },
    { type: "gems", target: 2, label: "Collect 2 gems" },
    { type: "miniBoss", target: 1, label: "Defeat the cave ghost" },
    { type: "treasure", target: 2, label: "Find 2 treasures" },
    { type: "coins", target: 12, label: "Collect 12 coins" },
    { type: "avoid", target: 1, label: "Avoid all traps" },
    { type: "treasure", target: 2, label: "Find 2 treasures" },
    { type: "boss", target: 1, label: "Defeat the Lava King" }
  ];
  const POWERS = ["magnet", "shield", "speed", "freeze", "compass", "radar", "double"];
  const ENEMIES = {
    ghost: { icon: "👻", color: "#c4b5fd", speed: 0.045 },
    spider: { icon: "🕷️", color: "#e879f9", speed: 0.034 },
    pirate: { icon: "🏴‍☠️", color: "#fbbf24", speed: 0.029 },
    lava: { icon: "👹", color: "#fb7185", speed: 0.038 }
  };
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const random = (min, max) => min + Math.random() * (max - min);
  const distance = (a, b, w, h) => Math.hypot((a.x - b.x) * w, (a.y - b.y) * h);

  function roundedRect(ctx, x, y, width, height, radius) {
    const r = Math.min(radius, width / 2, height / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + width, y, x + width, y + height, r);
    ctx.arcTo(x + width, y + height, x, y + height, r);
    ctx.arcTo(x, y + height, x + width, y + height, r);
    ctx.arcTo(x, y, x + width, y, r);
    ctx.closePath();
  }

  function drawText(ctx, text, x, y, size, color, options = {}) {
    ctx.save();
    ctx.font = `${options.weight || 800} ${size}px system-ui, sans-serif`;
    ctx.textAlign = options.align || "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = color;
    if (options.glow) {
      ctx.shadowColor = options.glow;
      ctx.shadowBlur = size * 0.55;
    }
    if (options.stroke) {
      ctx.lineWidth = Math.max(2, size * 0.15);
      ctx.strokeStyle = "rgba(34, 20, 12, 0.86)";
      ctx.strokeText(text, x, y);
    }
    ctx.fillText(text, x, y);
    ctx.restore();
  }

  const game = {
    id: "balloon_pop",
    title: "Lava Island Treasure Hunt",
    icon: "🏴‍☠️",
    desc: "Explore the island, find treasure, dodge traps, and defeat the Lava King",
    duration: 900,
    selfManaged: true,
    requiresPlayerSetup: true,
    singlePlayerOnly: true,
    usesCustomLevel: true,

    init(options = {}) {
      this.runToken = (this.runToken || 0) + 1;
      if (this.progressSaveTimer) clearTimeout(this.progressSaveTimer);
      this.playerName = window.p1Name || "Explorer";
      this.endlessMode = Boolean(options.endless);
      this.endlessRound = 0;
      this.stage = this.endlessMode ? 10 : 1;
      this.level = this.stage;
      this.hearts = 3;
      this.score = 0;
      this.runCoins = 0;
      this.runXp = 0;
      this.highestCombo = 0;
      this.combo = 0;
      this.actions = 0;
      this.successfulActions = 0;
      this.levelsCleared = this.endlessMode ? 9 : 0;
      this.treasuresFound = 0;
      this.stageTreasures = 0;
      this.stageDamage = 0;
      this.elapsed = 0;
      this.lastFrameAt = performance.now();
      this.startedAt = Date.now();
      this.finished = false;
      this.ending = false;
      this.introUntil = 2500;
      this.banner = { text: this.endlessMode ? "ENDLESS ADVENTURE!" : "WELCOME, EXPLORER!", color: "#fde68a", at: 0 };
      this.bannerUntil = 2300;
      this.missionProgress = 0;
      this.missionDone = false;
      this.mission = MISSIONS[this.stage - 1];
      this.items = [];
      this.enemies = [];
      this.hazards = [];
      this.particles = [];
      this.floaters = [];
      this.heartCrystals = [];
      this.playerTracks = [null, null];
      this.powerups = {};
      this.shieldCharges = 0;
      this.damageImmuneUntil = 0;
      this.damageCooldownUntil = 0;
      this.enemySpawnAt = 7000;
      this.itemSpawnAt = 1200;
      this.lastCompassSoundAt = 0;
      this.treasure = this.makeTreasure();
      this.treasureStandMs = 0;
      this.treasureMoveMeter = 0;
      this.treasureLastProgressAt = 0;
      this.miniBoss = null;
      this.boss = this.endlessMode
        ? { x: 0.5, y: 0.46, hp: 100, maxHp: 100, phase: 1, nextAttackAt: 4500, warning: null, defeated: false }
        : null;
      this.eruption = null;
      this.nextEruptionAt = random(32000, 43000);
      this.screenShake = 0;
      this.levelTransitionUntil = 0;
      this.victoryUntil = 0;
      this.endlessUnlocked = false;
      this.profile = {
        level: 1,
        xp: 0,
        coins: 0,
        badges: [],
        cosmetics: [],
        endless_unlocked: false,
        highest_combo: 0,
        levels_cleared: 0
      };
      this.loadLocalProgress();
      this.startMusic();
      this.loadProgress(this.runToken);
      this.spawnItem("coin");
      this.spawnItem("coin");
      this.spawnItem("heart");
    },

    stop() {
      this.finished = true;
      this.stopMusic();
      if (this.progressSaveTimer) {
        clearTimeout(this.progressSaveTimer);
        this.progressSaveTimer = null;
        this.persistProgress();
      }
    },

    backendUrl(path) {
      return new URL(path, window.FLOOR_BACKEND_URL || window.location.origin);
    },

    loadLocalProgress() {
      try {
        const saved = window.localStorage.getItem(`lava-island:${this.playerName}`);
        if (!saved) return;
        const progress = JSON.parse(saved);
        if (!progress || typeof progress !== "object") return;
        this.mergeProgress(progress);
      } catch (error) {
        console.warn("Could not load local Lava Island progress:", error);
      }
    },

    async loadProgress(runToken) {
      try {
        const response = await fetch(
          this.backendUrl(`/api/lava-island/progression?player_name=${encodeURIComponent(this.playerName)}`)
        );
        if (!response.ok) throw new Error(`Progress request failed (${response.status})`);
        const data = await response.json();
        if (runToken !== this.runToken || this.finished || !data.progression) return;
        this.mergeProgress(data.progression);
        this.drawProgressLoaded();
      } catch (error) {
        console.warn("Could not load Lava Island progress from the backend:", error);
      }
    },

    mergeProgress(progress) {
      this.profile.level = Math.max(this.profile.level, 1, Number(progress.level) || 1);
      this.profile.xp = Math.max(this.profile.xp, 0, Number(progress.xp) || 0);
      this.profile.coins = Math.max(this.profile.coins, 0, Number(progress.coins) || 0);
      this.profile.badges = [...new Set([
        ...this.profile.badges,
        ...(Array.isArray(progress.badges) ? progress.badges.slice(0, 100) : [])
      ])].slice(0, 100);
      this.profile.cosmetics = [...new Set([
        ...this.profile.cosmetics,
        ...(Array.isArray(progress.cosmetics) ? progress.cosmetics.slice(0, 100) : [])
      ])].slice(0, 100);
      this.profile.endless_unlocked = this.profile.endless_unlocked || Boolean(progress.endless_unlocked);
      this.profile.highest_combo = Math.max(this.profile.highest_combo, 0, Number(progress.highest_combo) || 0);
      this.profile.levels_cleared = Math.max(this.profile.levels_cleared, 0, Number(progress.levels_cleared) || 0);
      this.endlessUnlocked = this.profile.endless_unlocked;
    },

    progressionPayload() {
      return {
        player_name: this.playerName,
        level: this.profile.level,
        xp: this.profile.xp,
        coins: this.profile.coins,
        badges: this.profile.badges,
        cosmetics: this.profile.cosmetics,
        endless_unlocked: this.profile.endless_unlocked,
        highest_combo: this.profile.highest_combo,
        levels_cleared: this.profile.levels_cleared
      };
    },

    persistProgress(immediate = false) {
      try {
        window.localStorage.setItem(
          `lava-island:${this.playerName}`,
          JSON.stringify(this.progressionPayload())
        );
      } catch (error) {
        console.warn("Could not save local Lava Island progress:", error);
      }
      if (!immediate) {
        if (this.progressSaveTimer) clearTimeout(this.progressSaveTimer);
        this.progressSaveTimer = setTimeout(() => {
          this.progressSaveTimer = null;
          this.persistProgress(true);
        }, 800);
        return;
      }
      fetch(this.backendUrl("/api/lava-island/progression"), {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(this.progressionPayload())
      }).then(response => {
        if (!response.ok) throw new Error(`Progress save failed (${response.status})`);
      }).catch(error => {
        console.warn("Could not save Lava Island progress to the backend:", error);
      });
    },

    drawProgressLoaded() {
      this.addFloater(0.5, 0.18, `WELCOME BACK, ${this.playerName.toUpperCase()}!`, "#fde68a", 2200);
    },

    startMusic() {
      this.stopMusic();
      const melody = [392, 523.25, 587.33, 659.25, 587.33, 523.25, 440, 523.25];
      this.musicStep = 0;
      this.musicTimer = window.setInterval(() => {
        if (window.SFX?.muted || typeof window.SFX?.playTone !== "function") return;
        const note = melody[this.musicStep % melody.length];
        window.SFX.playTone(note, "triangle", 0.3, 0.035);
        if (this.musicStep % 4 === 0) window.SFX.playTone(note / 2, "sine", 0.38, 0.025);
        this.musicStep += 1;
      }, 420);
    },

    stopMusic() {
      if (this.musicTimer !== undefined && this.musicTimer !== null) {
        window.clearInterval(this.musicTimer);
        this.musicTimer = null;
      }
    },

    sound(kind) {
      if (!window.SFX || window.SFX.muted) return;
      if (kind === "coin") window.SFX.pop();
      else if (kind === "treasure" || kind === "mission") window.SFX.celebration();
      else if (kind === "damage" || kind === "boss") window.SFX.laserHit();
      else if (kind === "level") window.SFX.levelUp();
      else if (kind === "trap") window.SFX.kick();
      else if (kind === "compass" && typeof window.SFX.playTone === "function") {
        window.SFX.playTone(880, "sine", 0.12, 0.07);
      }
      else window.SFX.stomp();
    },

    makeTreasure() {
      return { x: random(0.16, 0.84), y: random(0.26, 0.78), opened: false, fake: false };
    },

    currentXpLevel() {
      let level = 1;
      for (let index = 1; index < XP_THRESHOLDS.length; index += 1) {
        if (this.profile.xp >= XP_THRESHOLDS[index]) level = index + 1;
      }
      return level;
    },

    currentXpProgress() {
      const playerLevel = this.currentXpLevel();
      if (playerLevel >= 10) return { level: playerLevel, current: 1, needed: 1 };
      const start = XP_THRESHOLDS[playerLevel - 1];
      const end = XP_THRESHOLDS[playerLevel];
      return {
        level: playerLevel,
        current: this.profile.xp - start,
        needed: end - start
      };
    },

    award(points, x, label, color = "#fde68a") {
      const multiplier = this.combo >= 20 ? 5 : this.combo >= 10 ? 3 : this.combo >= 5 ? 2 : 1;
      const value = Math.max(0, Math.round(points * multiplier));
      this.score += value;
      this.successfulActions += value > 0 ? 1 : 0;
      if (typeof this.addScore === "function" && value > 0) this.addScore(value, x);
      if (label) this.addFloater(x, 0.58, `${label} +${value}${multiplier > 1 ? ` · x${multiplier}` : ""}`, color, 1200);
    },

    addExperience(amount, x = 0.5) {
      const oldLevel = this.currentXpLevel();
      const value = Math.max(0, Math.floor(amount));
      this.runXp += value;
      this.profile.xp += value;
      const newLevel = this.currentXpLevel();
      this.profile.level = Math.max(this.profile.level, newLevel);
      if (newLevel > oldLevel) {
        const bonus = newLevel * 20;
        this.addCoins(bonus, x, false);
        const badge = `xp-level-${newLevel}`;
        const cosmetic = `island-outfit-${newLevel}`;
        if (!this.profile.badges.includes(badge)) this.profile.badges.push(badge);
        if (!this.profile.cosmetics.includes(cosmetic)) this.profile.cosmetics.push(cosmetic);
        this.banner = { text: `⭐ LEVEL UP! ${LEVEL_NAMES[newLevel - 1]} ⭐`, color: "#fde68a", at: this.elapsed };
        this.bannerUntil = this.elapsed + 2400;
        this.levelTransitionUntil = this.elapsed + 1100;
        this.sound("level");
        this.addBurst(0.5, 0.42, "#facc15", 28);
      }
      this.persistProgress();
    },

    addCoins(amount, x = 0.5, scoreCoins = true) {
      const multiplier = this.elapsed < (this.powerups.double || 0) ? 2 : 1;
      const coins = Math.max(0, Math.floor(amount * multiplier));
      this.runCoins += coins;
      this.profile.coins += coins;
      if (scoreCoins && coins > 0) this.award(coins * 10, x, `${coins} COINS`, "#facc15");
      this.missionAction("coins", coins);
      if (scoreCoins) this.addExperience(Math.ceil(coins / 2), x);
      if (coins > 0) this.sound("coin");
      this.persistProgress();
    },

    addFloater(x, y, text, color, duration = 900) {
      this.floaters.push({ x: clamp(x, 0.04, 0.96), y, text, color, startedAt: this.elapsed, duration });
      if (this.floaters.length > 50) this.floaters.shift();
    },

    addBurst(x, y, color, count = 14) {
      for (let index = 0; index < count; index += 1) {
        const angle = random(0, TAU);
        this.particles.push({
          x, y, vx: Math.cos(angle) * random(0.08, 0.3), vy: Math.sin(angle) * random(0.08, 0.3),
          color, size: random(2, 7), life: random(0.45, 1)
        });
      }
    },

    spawnItem(type, x = random(0.09, 0.91), y = random(0.2, 0.82)) {
      this.items.push({ type, x, y, phase: random(0, TAU), age: 0, collected: false });
    },

    spawnHazard(type, x = random(0.12, 0.88), y = random(0.23, 0.82), life = random(6, 12)) {
      this.hazards.push({
        type, x, y, age: 0, life, phase: random(0, TAU),
        vx: random(-0.09, 0.09), vy: random(-0.06, 0.06),
        damageAt: 0, warned: false
      });
      if (this.hazards.length > 14) this.hazards.shift();
    },

    spawnEnemy() {
      const stage = this.stage;
      let types = ["ghost"];
      if (stage >= 3) types.push("lava");
      if (stage >= 4) types.push("spider");
      if (stage >= 6) types.push("pirate");
      const type = types[Math.floor(Math.random() * types.length)];
      const direction = Math.random() < 0.5 ? -1 : 1;
      this.enemies.push({
        type,
        x: random(0.12, 0.88),
        y: random(0.22, 0.8),
        vx: random(0.025, 0.07) * direction,
        vy: random(-0.025, 0.025),
        phase: random(0, TAU),
        avoided: false,
        age: 0,
        hp: 1
      });
      if (this.enemies.length > Math.min(7, 2 + Math.floor(stage / 2))) this.enemies.shift();
    },

    getTreasureGoal() {
      return this.stage < 4 ? 1 : this.stage < 7 ? 2 : 3;
    },

    update(ctx, width, height, inputs, addScore, level, endGame) {
      if (this.finished) return;
      const now = performance.now();
      const delta = Math.min(0.05, Math.max(0, (now - this.lastFrameAt) / 1000));
      this.lastFrameAt = now;
      this.elapsed += delta * 1000;
      this.addScore = addScore;
      const points = inputs.filter(point =>
        Number.isFinite(point.x) && Number.isFinite(point.y) &&
        point.x >= 0 && point.x <= 1 && point.y >= 0 && point.y <= 1
      );

      this.updateEvents(delta);
      this.updateItems(delta);
      this.handleFootsteps(points, width, height);
      this.updateEnemies(delta, points, width, height);
      this.updateHazards(delta, points, width, height);
      this.updateTreasure(delta, points, width, height);
      this.updateBoss(delta, points, width, height);
      this.updateMissionAndStage(endGame);
      this.updateParticles(delta);

      ctx.save();
      if (this.screenShake > 0) {
        ctx.translate(random(-this.screenShake, this.screenShake), random(-this.screenShake, this.screenShake));
        this.screenShake *= 0.89;
      }
      this.drawWorld(ctx, width, height);
      this.drawHazards(ctx, width, height);
      this.drawTreasure(ctx, width, height, points);
      this.drawItems(ctx, width, height);
      this.drawEnemies(ctx, width, height);
      this.drawBoss(ctx, width, height);
      this.drawParticles(ctx, width, height);
      ctx.restore();
      this.drawHud(ctx, width, height);
      this.drawFloaters(ctx, width, height);
      this.drawBanner(ctx, width, height);
      this.drawEruptionWarning(ctx, width, height);

      if (this.hearts <= 0 && !this.ending) {
        this.ending = true;
        this.finished = true;
        this.persistProgress(true);
        this.stopMusic();
        if (typeof endGame === "function") {
          endGame({ outOfHearts: true, lavaIsland: true, stats: this.getLeaderboardStats() });
        }
      } else if (this.victoryUntil && this.elapsed >= this.victoryUntil && !this.ending) {
        if (this.endlessMode) this.startEndlessRound();
        else {
          this.ending = true;
          this.finished = true;
          this.persistProgress(true);
          this.stopMusic();
          if (typeof endGame === "function") {
            endGame({ victory: true, lavaIsland: true, stats: this.getLeaderboardStats() });
          }
        }
      }
    },

    updateEvents(delta) {
      if (this.elapsed >= this.nextEruptionAt && !this.eruption) {
        this.eruption = { startedAt: this.elapsed, endsAt: this.elapsed + 7000, nextFireballAt: this.elapsed + 1200 };
        this.banner = { text: "🌋 VOLCANO ERUPTION!", color: "#fb7185", at: this.elapsed };
        this.bannerUntil = this.elapsed + 2500;
        this.screenShake = 14;
        this.sound("damage");
      }
      if (this.eruption) {
        this.screenShake = Math.max(this.screenShake, 2.5);
        if (this.elapsed >= this.eruption.nextFireballAt) {
          this.spawnHazard("fireball", random(0.1, 0.9), random(0.2, 0.82), 4.5);
          this.eruption.nextFireballAt += 1100;
        }
        if (this.elapsed >= this.eruption.endsAt) {
          this.eruption = null;
          this.nextEruptionAt = this.elapsed + random(38000, 52000);
          this.award(75, 0.5, "ERUPTION SURVIVED", "#fdba74");
          this.addExperience(40);
        }
      }
      if (this.elapsed >= this.itemSpawnAt && this.items.filter(item => !item.collected).length < 9) {
        const type = Math.random() < 0.16 ? "gem" : Math.random() < 0.06 && this.hearts < 3 ? "heart" : "coin";
        this.spawnItem(type);
        this.itemSpawnAt = this.elapsed + random(1800, 3100) / Math.max(1, this.stage / 3);
      }
      if (this.elapsed >= this.enemySpawnAt && this.stage >= 2 && this.stage < 10) {
        this.spawnEnemy();
        this.enemySpawnAt = this.elapsed + random(7000, 11500) * (this.elapsed < (this.powerups.freeze || 0) ? 1.6 : 1);
      }
      if (this.stage >= 3 && Math.random() < delta * 0.07 && this.hazards.length < 6) {
        const trapTypes = this.stage >= 7
          ? ["web", "bomb", "fire", "quicksand", "lavaTile"]
          : this.stage >= 5 ? ["web", "bomb", "fire", "quicksand"] : ["web", "fire"];
        const type = trapTypes[Math.floor(Math.random() * trapTypes.length)];
        this.spawnHazard(type);
      }
    },

    updateItems(delta) {
      this.items.forEach(item => { item.age += delta; });
      this.items = this.items.filter(item => !item.collected && item.age < 22);
      this.heartCrystals = this.heartCrystals.filter(crystal => this.elapsed < crystal.expiresAt);
    },

    updateEnemies(delta, points, width, height) {
      this.enemies = this.enemies.filter(enemy => enemy.age < 35);
      for (const enemy of this.enemies) {
        enemy.age += delta;
        if (this.elapsed < (this.powerups.freeze || 0)) continue;
        enemy.x += enemy.vx * delta;
        enemy.y += enemy.vy * delta;
        if (enemy.x < 0.08 || enemy.x > 0.92) enemy.vx *= -1;
        if (enemy.y < 0.19 || enemy.y > 0.86) enemy.vy *= -1;
        for (const point of points) {
          const gap = distance(enemy, point, width, height) / Math.min(width, height);
          if (gap < 0.055 + (Number(point.hitRadius) || 0) && this.elapsed >= this.damageCooldownUntil) {
            this.damage("enemy", point.x);
            this.damageCooldownUntil = this.elapsed + 1300;
            enemy.vx *= -1;
            break;
          }
          if (gap < 0.12 + (Number(point.hitRadius) || 0) && !enemy.avoided) {
            enemy.avoided = true;
            this.award(20, point.x, "ENEMY AVOIDED", "#a7f3d0");
            this.addExperience(8, point.x);
          }
          if (gap > 0.16 + (Number(point.hitRadius) || 0)) enemy.avoided = false;
        }
      }
    },

    updateHazards(delta, points, width, height) {
      this.hazards = this.hazards.filter(hazard => hazard.age < hazard.life);
      for (const hazard of this.hazards) {
        hazard.age += delta;
        if (hazard.type === "lavaTile") {
          hazard.x += hazard.vx * delta;
          if (hazard.x < 0.08 || hazard.x > 0.92) hazard.vx *= -1;
        }
        if (hazard.type === "quicksand") {
          hazard.x += Math.sin(this.elapsed / 1100 + hazard.phase) * delta * 0.01;
        }
        for (const point of points) {
          const threshold = hazard.type === "web" ? 0.062 : hazard.type === "lavaTile" ? 0.075 : 0.052;
          if (
            distance(hazard, point, width, height) / Math.min(width, height) < threshold + (Number(point.hitRadius) || 0) &&
            this.elapsed >= this.damageCooldownUntil &&
            hazard.age > 0.55
          ) {
            this.damage(hazard.type, point.x);
            this.damageCooldownUntil = this.elapsed + 1450;
            hazard.damageAt = this.elapsed;
            if (hazard.type === "bomb" || hazard.type === "fireball") hazard.age = hazard.life;
            break;
          }
        }
      }
    },

    updateTreasure(delta, points, width, height) {
      if (this.treasure.opened || this.levelTransitionUntil > this.elapsed) return;
      const nearest = points.reduce((best, point) => {
        const gap = distance(this.treasure, point, width, height) / Math.min(width, height);
        return gap < best.gap ? { point, gap } : best;
      }, { point: null, gap: Infinity });

      if (nearest.point && nearest.gap < 0.082 + (Number(nearest.point?.hitRadius) || 0)) this.treasureStandMs += delta * 1000;
      else this.treasureStandMs = Math.max(0, this.treasureStandMs - delta * 1000 * 1.3);

      for (const point of points) {
        const index = window.gameMode === "multi" && point.x >= 0.5 ? 1 : 0;
        const previous = this.playerTracks[index];
        if (previous) {
          const movement = distance(point, previous, width, height) / Math.min(width, height);
          const nearTreasure = distance(this.treasure, point, width, height) / Math.min(width, height) < 0.2;
          if (nearTreasure && movement > 0.008) {
            this.treasureMoveMeter += movement;
            this.treasureLastProgressAt = this.elapsed;
          }
        }
        this.playerTracks[index] = { x: point.x, y: point.y };
      }
      if (this.elapsed - this.treasureLastProgressAt > 900) this.treasureMoveMeter = Math.max(0, this.treasureMoveMeter - delta * 0.08);

      if ((this.treasureStandMs >= 800 || this.treasureMoveMeter >= 0.26) && !this.treasure.opened) {
        this.openTreasure(nearest.point ? nearest.point.x : 0.5);
      }
      if (nearest.point && nearest.gap < 0.56 && this.elapsed - this.lastCompassSoundAt > 2400) {
        this.sound("compass");
        this.lastCompassSoundAt = this.elapsed;
      }
    },

    openTreasure(hitX) {
      if (this.stage === 10 && this.boss && this.boss.hp > 0) return;
      this.treasure.opened = true;
      this.treasuresFound += 1;
      this.stageTreasures += 1;
      this.missionAction("treasure", 1);
      const fake = this.stage === 2 && Math.random() < 0.28;
      this.treasure.fake = fake;
      this.addBurst(this.treasure.x, this.treasure.y, fake ? "#a78bfa" : "#facc15", 32);
      this.sound(fake ? "trap" : "treasure");
      if (fake) {
        this.addFloater(this.treasure.x, this.treasure.y - 0.05, "FAKE TREASURE!", "#c4b5fd", 1700);
        this.spawnHazard("bomb", this.treasure.x, this.treasure.y, 1.4);
        this.damage("fake", hitX);
      } else {
        const quality = this.stage >= 10
          ? "legendary"
          : Math.random() < 0.1 || this.stage >= 7 && Math.random() < 0.22
            ? "golden"
            : "normal";
        const rewards = { normal: { score: 100, coins: 8 }, golden: { score: 300, coins: 20 }, legendary: { score: 1000, coins: 60 } };
        const reward = rewards[quality];
        this.award(reward.score, hitX, `${quality.toUpperCase()} TREASURE`, "#fde68a");
        this.addCoins(reward.coins, hitX);
        this.addExperience(quality === "legendary" ? 160 : quality === "golden" ? 70 : 35, hitX);
        if (this.hearts < 3 && Math.random() < 0.25) this.collectHeart(this.treasure.x, this.treasure.y);
        else if (Math.random() < 0.38) this.applyPowerup(POWERS[Math.floor(Math.random() * POWERS.length)], hitX);
        if (quality === "legendary") this.endlessUnlocked = true;
      }
      if (this.stage === 10 && this.boss && this.boss.hp <= 0 && !fake) {
        this.victoryUntil = this.elapsed + 4200;
        this.banner = { text: "🏆 TREASURE MASTER! 🏆", color: "#fde68a", at: this.elapsed };
        this.bannerUntil = this.victoryUntil;
        this.addBurst(0.5, 0.42, "#facc15", 90);
      }
      this.persistProgress();
      this.addFloater(this.treasure.x, this.treasure.y - 0.12, "TREASURE FOUND!", "#fbbf24", 1600);
      this.screenShake = 9;
    },

    missionAction(type, amount) {
      if (this.missionDone || this.mission.type !== type) return;
      this.missionProgress = Math.min(this.mission.target, this.missionProgress + amount);
      if (this.missionProgress >= this.mission.target) this.completeMission();
    },

    missionComplete() {
      if (this.missionDone) return false;
      if (this.mission.type === "avoid") return this.stageDamage === 0;
      if (this.mission.type === "treasure") return this.stageTreasures >= this.mission.target;
      if (this.mission.type === "miniBoss") return Boolean(this.miniBossDefeated);
      if (this.mission.type === "boss") return this.boss && this.boss.hp <= 0;
      return this.missionProgress >= this.mission.target;
    },

    completeMission() {
      if (this.missionDone) return;
      this.missionDone = true;
      this.award(100, 0.5, "MISSION COMPLETE", "#a7f3d0");
      this.addCoins(5, 0.5);
      this.addExperience(70);
      const badge = `mission-${this.stage}`;
      if (!this.profile.badges.includes(badge)) this.profile.badges.push(badge);
      this.banner = { text: "MISSION COMPLETE! +100", color: "#86efac", at: this.elapsed };
      this.bannerUntil = this.elapsed + 1800;
      this.sound("mission");
      this.addBurst(0.5, 0.45, "#86efac", 24);
      this.persistProgress();
    },

    updateMissionAndStage(endGame) {
      if (!this.missionDone && this.mission.type !== "avoid" && this.missionComplete()) {
        this.completeMission();
      }
      if (this.ending || this.stage >= 10 || this.levelTransitionUntil > this.elapsed) return;
      const goal = this.getTreasureGoal();
      const miniBossRequired = this.stage === 5;
      if (miniBossRequired && this.stageTreasures >= goal && !this.miniBoss && !this.miniBossDefeated) {
        this.miniBoss = { x: 0.5, y: 0.43, hp: 3, maxHp: 3, nextAttackAt: this.elapsed + 3500, warning: null };
      }
      if (this.stageTreasures >= goal && (!miniBossRequired || this.miniBossDefeated)) {
        if (!this.missionDone && this.mission.type === "avoid" && this.missionComplete()) {
          this.completeMission();
        }
        this.completeStage(endGame);
      }
    },

    completeStage() {
      const perfect = this.stageDamage === 0;
      this.award(500, 0.5, `LEVEL ${this.stage} COMPLETE`, "#fde68a");
      if (perfect) {
        this.award(300, 0.5, "PERFECT LEVEL", "#67e8f9");
        this.addExperience(100);
      }
      this.addCoins(12 + this.stage * 2, 0.5);
      this.addExperience(90 + this.stage * 12);
      this.levelsCleared = Math.max(this.levelsCleared, this.stage);
      this.profile.levels_cleared = Math.max(this.profile.levels_cleared, this.levelsCleared);
      this.missionAction("level", 1);
      this.stage += 1;
      this.level = this.stage;
      this.stageTreasures = 0;
      this.stageDamage = 0;
      this.missionProgress = 0;
      this.missionDone = false;
      this.mission = MISSIONS[this.stage - 1] || MISSIONS[0];
      this.treasure = this.makeTreasure();
      this.treasureStandMs = 0;
      this.treasureMoveMeter = 0;
      this.miniBossDefeated = false;
      this.enemies = [];
      this.hazards = [];
      this.items = this.items.filter(item => item.type === "heart");
      this.levelTransitionUntil = this.elapsed + 2500;
      this.banner = { text: `🏝️ ${STAGES[this.stage - 1] || "Endless Island"}!`, color: "#fde68a", at: this.elapsed };
      this.bannerUntil = this.levelTransitionUntil;
      this.sound("level");
      this.screenShake = 10;
      this.persistProgress();
      if (this.stage === 10) {
        this.boss = { x: 0.5, y: 0.46, hp: 100, maxHp: 100, phase: 1, nextAttackAt: this.elapsed + 4500, warning: null, defeated: false };
        this.banner = { text: "🔥 THE LAVA KING AWAKENS!", color: "#fb7185", at: this.elapsed };
        this.bannerUntil = this.elapsed + 3000;
        this.sound("boss");
      }
    },

    updateBoss(delta, points, width, height) {
      const boss = this.boss || this.miniBoss;
      if (!boss || boss.hp <= 0) return;
      if (boss.warning) {
        boss.warning.elapsed += delta;
        if (boss.warning.elapsed >= 1.6) {
          const attack = boss.warning;
          this.spawnHazard(attack.type, attack.x, attack.y, 3.2);
          if (points.some(point => distance({ x: attack.x, y: attack.y }, point, width, height) / Math.min(width, height) < 0.08 + (Number(point.hitRadius) || 0))) {
            this.damage(attack.type, attack.x);
          }
          boss.warning = null;
          boss.nextAttackAt = this.elapsed + (boss.phase >= 3 ? 2600 : boss.phase === 2 ? 3400 : 4700);
        }
      } else if (this.elapsed >= boss.nextAttackAt) {
        const attacks = ["lavaWave", "fireball", "crack", "burningZone", "ghost"];
        const type = attacks[Math.floor(Math.random() * attacks.length)];
        boss.warning = { type, x: random(0.18, 0.82), y: random(0.25, 0.78), elapsed: 0 };
        this.sound("boss");
      }
    },

    hitBoss(point) {
      if (this.boss && this.boss.hp > 0 && this.elapsed >= (this.boss.hitReadyAt || 0) && distance(this.boss, point, this.width || 1440, this.height || 900) / Math.min(this.width || 1440, this.height || 900) < 0.105 + (Number(point.hitRadius) || 0)) {
        this.boss.hitReadyAt = this.elapsed + 500;
        this.boss.hp = Math.max(0, this.boss.hp - 8);
        this.boss.phase = this.boss.hp <= 34 ? 3 : this.boss.hp <= 67 ? 2 : 1;
        this.award(20, point.x, "LAVA KING HIT", "#fb7185");
        this.addExperience(10, point.x);
        this.addBurst(this.boss.x, this.boss.y, "#fb7185", 12);
        this.sound("boss");
        if (this.boss.hp === 0) this.defeatBoss();
        return true;
      }
      if (this.miniBoss && this.miniBoss.hp > 0 && this.elapsed >= (this.miniBoss.hitReadyAt || 0) && distance(this.miniBoss, point, this.width || 1440, this.height || 900) / Math.min(this.width || 1440, this.height || 900) < 0.085 + (Number(point.hitRadius) || 0)) {
        this.miniBoss.hitReadyAt = this.elapsed + 500;
        this.miniBoss.hp -= 1;
        this.award(25, point.x, "GHOST HIT", "#c4b5fd");
        if (this.miniBoss.hp <= 0) {
          this.miniBoss = null;
          this.miniBossDefeated = true;
          this.award(150, point.x, "GHOST DEFEATED", "#c4b5fd");
          this.missionAction("miniBoss", 1);
          this.addExperience(60, point.x);
        }
        return true;
      }
      return false;
    },

    defeatBoss() {
      this.boss.defeated = true;
      this.missionAction("boss", 1);
      this.award(1500, 0.5, "LAVA KING DEFEATED", "#fde68a");
      this.addCoins(60, 0.5);
      this.addExperience(300);
      this.levelsCleared = 10;
      this.profile.levels_cleared = Math.max(this.profile.levels_cleared, 10);
      this.profile.endless_unlocked = true;
      this.endlessUnlocked = true;
      this.profile.badges = [...new Set([...this.profile.badges, "lava-king-slayer", "treasure-master"])];
      this.banner = { text: "🏆 TREASURE MASTER! 🏆", color: "#fde68a", at: this.elapsed };
      this.bannerUntil = this.elapsed + 3000;
      this.victoryUntil = 0;
      this.treasure = this.makeTreasure();
      this.treasureStandMs = 0;
      this.treasureMoveMeter = 0;
      this.sound("mission");
      this.addBurst(0.5, 0.45, "#facc15", 90);
      this.persistProgress(true);
    },

    startEndlessRound() {
      this.victoryUntil = 0;
      this.boss = {
        x: 0.5, y: 0.46, hp: 100 + this.endlessRound * 25,
        maxHp: 100 + this.endlessRound * 25,
        phase: 1, nextAttackAt: this.elapsed + 2800, warning: null, defeated: false
      };
      this.endlessRound = (this.endlessRound || 0) + 1;
      this.stage = 10;
      this.level = 10;
      this.treasure = this.makeTreasure();
      this.banner = { text: `ENDLESS ROUND ${this.endlessRound}`, color: "#67e8f9", at: this.elapsed };
      this.bannerUntil = this.elapsed + 2500;
    },

    damage(reason, x = 0.5) {
      if (this.elapsed < this.damageImmuneUntil || this.hearts <= 0) return false;
      const protectedByShield = this.shieldCharges > 0;
      if (protectedByShield) this.shieldCharges -= 1;
      else {
        this.hearts -= 1;
        this.stageDamage += 1;
        this.actions += 1;
      }
      this.damageImmuneUntil = this.elapsed + 1350;
      this.combo = 0;
      this.screenShake = 12;
      this.addBurst(x, 0.58, protectedByShield ? "#67e8f9" : "#fb7185", 18);
      this.addFloater(x, 0.58, protectedByShield ? "SHIELD BLOCK!" : `${reason.toUpperCase()}! -1 ❤️`, protectedByShield ? "#67e8f9" : "#fb7185");
      this.sound(protectedByShield ? "shield" : "damage");
      if (!protectedByShield && this.hearts > 0 && Math.random() < 0.65) {
        this.heartCrystals.push({ type: "heart", x: random(0.15, 0.85), y: random(0.28, 0.75), expiresAt: this.elapsed + 12000 });
      }
      return true;
    },

    collectHeart(x, y) {
      if (this.hearts >= 3) return;
      this.hearts += 1;
      this.addBurst(x, y, "#f9a8d4", 18);
      this.addFloater(x, y, "HEART RESTORED!", "#f9a8d4");
      this.sound("level");
    },

    applyPowerup(type, x = 0.5) {
      if (type === "shield") this.shieldCharges = Math.min(2, this.shieldCharges + 1);
      else if (type === "double") this.powerups.double = this.elapsed + 12000;
      else this.powerups[type] = this.elapsed + 12000;
      const labels = {
        magnet: "TREASURE MAGNET",
        shield: "SHIELD",
        speed: "SPEED BOOST",
        freeze: "FREEZE",
        compass: "GOLDEN COMPASS",
        radar: "TREASURE RADAR",
        double: "DOUBLE COINS"
      };
      this.addFloater(x, 0.5, labels[type] || "POWER UP!", "#67e8f9", 1500);
      this.addExperience(20, x);
      this.sound("level");
    },

    collectItem(item, point) {
      item.collected = true;
      this.combo += 1;
      this.highestCombo = Math.max(this.highestCombo, this.combo);
      this.profile.highest_combo = Math.max(this.profile.highest_combo, this.highestCombo);
      this.actions += 1;
      if ([5, 10, 20].includes(this.combo)) {
        const multiplier = this.combo >= 20 ? 5 : this.combo >= 10 ? 3 : 2;
        this.addFloater(item.x, item.y - 0.08, `${this.combo} COMBO! x${multiplier}`, "#facc15", 1300);
        this.addBurst(item.x, item.y, "#facc15", 16);
        this.sound("level");
      }
      if (item.type === "coin") this.addCoins(1, point.x);
      else if (item.type === "gem") {
        this.award(25, point.x, "GEM", "#67e8f9");
        this.addExperience(12, point.x);
        this.missionAction("gems", 1);
        this.sound("coin");
      } else if (item.type === "heart") this.collectHeart(item.x, item.y);
      else if (item.type === "power") this.applyPowerup(item.power, point.x);
    },

    collectItems(points, width, height) {
      for (const item of this.items) {
        if (item.collected) continue;
        for (const point of points) {
          let radius = item.type === "heart" ? 0.065 : 0.048;
          if (this.elapsed < (this.powerups.speed || 0)) radius *= 1.5;
          if (this.elapsed < (this.powerups.magnet || 0) && item.type === "coin") radius = 0.23;
          if (distance(item, point, width, height) / Math.min(width, height) <= radius + (Number(point.hitRadius) || 0)) {
            this.collectItem(item, point);
            break;
          }
        }
      }
      for (const crystal of this.heartCrystals) {
        const point = points.find(candidate =>
          distance(crystal, candidate, width, height) / Math.min(width, height) <= 0.07 + (Number(candidate.hitRadius) || 0)
        );
        if (point) {
          this.collectHeart(crystal.x, crystal.y);
          crystal.expiresAt = 0;
        }
      }
    },

    handleFootsteps(points, width, height) {
      this.width = width;
      this.height = height;
      this.collectItems(points, width, height);
      for (const point of points) this.hitBoss(point);
    },

    drawWorld(ctx, width, height) {
      const palettes = [
        ["#092c45", "#20a78a", "#f7ba59"],
        ["#103f59", "#2dba9b", "#f7c568"],
        ["#2b2431", "#ca6638", "#fb923c"],
        ["#173b35", "#278b69", "#f8b25e"],
        ["#151935", "#463273", "#fbbf24"],
        ["#143b47", "#268e74", "#facc15"],
        ["#261a30", "#c14432", "#fb923c"],
        ["#111832", "#34426d", "#fbbf24"],
        ["#1b2435", "#5a7765", "#facc15"],
        ["#25162b", "#aa3b29", "#fde68a"]
      ];
      const colors = palettes[(this.stage - 1) % palettes.length];
      const background = ctx.createLinearGradient(0, 0, width, height);
      background.addColorStop(0, colors[0]);
      background.addColorStop(0.58, colors[1]);
      background.addColorStop(1, "#071624");
      ctx.fillStyle = background;
      ctx.fillRect(0, 0, width, height);

      ctx.fillStyle = "rgba(6, 20, 30, 0.28)";
      ctx.beginPath();
      ctx.ellipse(width * 0.5, height * 0.59, width * 0.48, height * 0.44, 0, 0, TAU);
      ctx.fill();
      ctx.fillStyle = colors[1];
      ctx.beginPath();
      ctx.ellipse(width * 0.5, height * 0.54, width * 0.44, height * 0.41, -0.035, 0, TAU);
      ctx.fill();
      ctx.strokeStyle = "rgba(255, 232, 161, 0.18)";
      ctx.lineWidth = Math.max(4, width * 0.012);
      ctx.stroke();

      this.drawLavaRiver(ctx, width, height, colors[2]);
      this.drawVolcano(ctx, width, height, colors[2]);
      this.drawPalms(ctx, width, height);
      this.drawRuins(ctx, width, height);
      if (this.stage === 9) this.drawMaze(ctx, width, height);
      this.drawBubbles(ctx, width, height, colors[2]);
      if (this.stage === 8) {
        const darkness = ctx.createRadialGradient(width * 0.5, height * 0.5, width * 0.13, width * 0.5, height * 0.5, width * 0.75);
        darkness.addColorStop(0, "rgba(8, 12, 31, 0)");
        darkness.addColorStop(1, "rgba(4, 8, 20, 0.72)");
        ctx.fillStyle = darkness;
        ctx.fillRect(0, 0, width, height);
      }
      if (this.eruption) {
        ctx.fillStyle = `rgba(255, 78, 20, ${0.08 + Math.sin(this.elapsed / 90) * 0.035})`;
        ctx.fillRect(0, 0, width, height);
      }
    },

    drawLavaRiver(ctx, width, height, color) {
      const phase = this.elapsed / 900;
      ctx.save();
      ctx.fillStyle = "#30162b";
      ctx.beginPath();
      ctx.moveTo(0, height * 0.81);
      for (let step = 0; step <= 12; step += 1) {
        const x = step / 12 * width;
        const y = height * (0.82 + Math.sin(phase + step * 0.85) * 0.018);
        ctx.lineTo(x, y);
      }
      ctx.lineTo(width, height);
      ctx.lineTo(0, height);
      ctx.closePath();
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(9, width * 0.022);
      ctx.shadowColor = "#fb5a24";
      ctx.shadowBlur = 24;
      ctx.stroke();
      ctx.restore();
    },

    drawVolcano(ctx, width, height, color) {
      const x = width * 0.5;
      const y = height * 0.15;
      ctx.save();
      ctx.fillStyle = "rgba(42, 26, 39, 0.68)";
      ctx.beginPath();
      ctx.moveTo(x - width * 0.17, y + height * 0.28);
      ctx.lineTo(x - width * 0.08, y);
      ctx.lineTo(x - width * 0.03, y + height * 0.065);
      ctx.lineTo(x + width * 0.02, y - height * 0.01);
      ctx.lineTo(x + width * 0.12, y + height * 0.28);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.ellipse(x - width * 0.005, y + height * 0.075, width * 0.047, height * 0.022, 0, 0, TAU);
      ctx.fill();
      drawText(ctx, "☁️", x - width * 0.07, y - height * 0.025, Math.min(width, height) * 0.08, "#fff");
      ctx.restore();
    },

    drawPalms(ctx, width, height) {
      const trees = [[0.15, 0.43], [0.83, 0.49], [0.2, 0.69], [0.78, 0.69]];
      for (const [x, y] of trees) {
        const size = Math.min(width, height) * 0.055;
        ctx.save();
        ctx.strokeStyle = "#7c3f20";
        ctx.lineWidth = size * 0.26;
        ctx.beginPath();
        ctx.moveTo(x * width, y * height + size);
        ctx.quadraticCurveTo(x * width + size * 0.15, y * height, x * width, y * height - size * 0.75);
        ctx.stroke();
        ctx.strokeStyle = "#53d68a";
        ctx.lineWidth = size * 0.2;
        for (let frond = 0; frond < 5; frond += 1) {
          const angle = frond / 5 * TAU;
          ctx.beginPath();
          ctx.moveTo(x * width, y * height - size * 0.75);
          ctx.quadraticCurveTo(
            x * width + Math.cos(angle) * size * 0.65,
            y * height - size * 1.2,
            x * width + Math.cos(angle) * size * 1.25,
            y * height - size * 0.55 + Math.sin(angle) * size * 0.48
          );
          ctx.stroke();
        }
        ctx.restore();
      }
    },

    drawRuins(ctx, width, height) {
      ctx.save();
      ctx.fillStyle = "rgba(221, 193, 128, 0.36)";
      ctx.strokeStyle = "rgba(255, 228, 163, 0.34)";
      ctx.lineWidth = Math.max(2, width * 0.003);
      for (let index = 0; index < 3; index += 1) {
        const x = width * (0.36 + index * 0.12);
        const y = height * (0.42 + Math.sin(index * 2) * 0.02);
        roundedRect(ctx, x, y, width * 0.075, height * 0.1, 8);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "rgba(10, 30, 43, 0.55)";
        ctx.fillRect(x + width * 0.026, y + height * 0.035, width * 0.023, height * 0.065);
        ctx.fillStyle = "rgba(221, 193, 128, 0.36)";
      }
      ctx.restore();
    },

    drawMaze(ctx, width, height) {
      ctx.save();
      ctx.strokeStyle = "rgba(255, 230, 163, 0.24)";
      ctx.lineWidth = Math.max(3, width * 0.006);
      for (let row = 0; row < 3; row += 1) {
        for (let col = 0; col < 4; col += 1) {
          if ((row + col) % 2 === 0) continue;
          const x = width * (0.27 + col * 0.12);
          const y = height * (0.38 + row * 0.1);
          ctx.strokeRect(x, y, width * 0.1, height * 0.07);
        }
      }
      ctx.restore();
    },

    drawBubbles(ctx, width, height, color) {
      for (let index = 0; index < 20; index += 1) {
        const x = ((index * 167 + 41) % 997) / 997 * width;
        const y = (index * 127 + this.elapsed * (0.008 + (index % 4) * 0.002)) % height;
        const radius = 2 + index % 4;
        ctx.globalAlpha = 0.26 + Math.sin(this.elapsed / 350 + index) * 0.12;
        ctx.strokeStyle = color;
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, TAU);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    },

    drawTreasure(ctx, width, height, points) {
      if (this.stage === 10 && this.boss && this.boss.hp > 0) return;
      if (this.treasure.opened) {
        const openedGlow = ctx.createRadialGradient(
          this.treasure.x * width, this.treasure.y * height, 0,
          this.treasure.x * width, this.treasure.y * height, Math.min(width, height) * 0.14
        );
        openedGlow.addColorStop(0, "rgba(250, 204, 21, 0.24)");
        openedGlow.addColorStop(1, "rgba(250, 204, 21, 0)");
        ctx.fillStyle = openedGlow;
        ctx.fillRect(0, 0, width, height);
        return;
      }
      const closest = points.reduce((gap, point) =>
        Math.min(gap, distance(this.treasure, point, width, height) / Math.min(width, height)), Infinity);
      const color = closest < 0.09 ? "#facc15"
        : closest < 0.17 ? "#fb923c"
          : closest < 0.29 ? "#fde047"
            : closest < 0.43 ? "#4ade80"
              : "#60a5fa";
      const x = this.treasure.x * width;
      const y = this.treasure.y * height;
      const radius = Math.min(width, height) * (0.045 + Math.sin(this.elapsed / 220) * 0.004);
      const glow = ctx.createRadialGradient(x, y, 0, x, y, radius * 2.3);
      glow.addColorStop(0, `${color}66`);
      glow.addColorStop(1, `${color}00`);
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(x, y, radius * 2.3, 0, TAU);
      ctx.fill();
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(3, radius * 0.14);
      ctx.beginPath();
      ctx.arc(x, y, radius * (1.3 + Math.sin(this.elapsed / 170) * 0.1), 0, TAU);
      ctx.stroke();
      const labels = closest < 0.09 ? "TREASURE HERE!" : closest < 0.2 ? "VERY WARM!" : closest < 0.34 ? "WARMER!" : closest < 0.48 ? "GETTING CLOSER" : "SEARCH THE ISLAND";
      drawText(ctx, labels, x, y - radius * 1.8, Math.max(13, radius * 0.35), color, { glow: color });
      if (closest < 0.3 || this.elapsed < (this.powerups.radar || 0) || this.elapsed < (this.powerups.compass || 0)) {
        ctx.save();
        ctx.setLineDash([9, 12]);
        ctx.strokeStyle = `${color}99`;
        ctx.lineWidth = Math.max(2, radius * 0.08);
        ctx.beginPath();
        ctx.moveTo(width * 0.5, height * 0.5);
        ctx.lineTo(x, y);
        ctx.stroke();
        ctx.restore();
      }
    },

    drawItems(ctx, width, height) {
      const icons = { coin: "🪙", gem: "💎", heart: "💖", power: "✨" };
      for (const item of [...this.items, ...this.heartCrystals]) {
        if (item.collected || item.expiresAt && this.elapsed >= item.expiresAt) continue;
        const x = item.x * width;
        const y = item.y * height + Math.sin(this.elapsed / 230 + (item.phase || 0)) * 6;
        const size = Math.min(width, height) * (item.type === "heart" ? 0.048 : 0.039);
        ctx.save();
        ctx.shadowColor = item.type === "gem" ? "#67e8f9" : item.type === "heart" ? "#f9a8d4" : "#facc15";
        ctx.shadowBlur = 20;
        drawText(ctx, item.type === "heart" && item.expiresAt ? "💗" : icons[item.type] || "🪙", x, y, size, "#fff", { glow: ctx.shadowColor });
        ctx.restore();
      }
    },

    drawEnemies(ctx, width, height) {
      for (const enemy of this.enemies) {
        const style = ENEMIES[enemy.type] || ENEMIES.ghost;
        drawText(ctx, style.icon, enemy.x * width, enemy.y * height + Math.sin(this.elapsed / 190 + enemy.phase) * 7, Math.min(width, height) * 0.07, style.color, { glow: style.color });
      }
      if (this.miniBoss && this.miniBoss.hp > 0) {
        drawText(ctx, `👻 ${this.miniBoss.hp}/${this.miniBoss.maxHp}`, this.miniBoss.x * width, this.miniBoss.y * height, Math.min(width, height) * 0.11, "#ddd6fe", { glow: "#c4b5fd", stroke: true });
      }
    },

    drawHazards(ctx, width, height) {
      for (const hazard of this.hazards) {
        const x = hazard.x * width;
        const y = hazard.y * height;
        const radius = Math.min(width, height) * (hazard.type === "web" ? 0.068 : 0.052);
        const pulse = 0.82 + Math.sin(this.elapsed / 130 + hazard.phase) * 0.12;
        ctx.save();
        ctx.globalAlpha = hazard.age < 0.7 ? 0.35 + hazard.age * 0.7 : 0.78;
        ctx.fillStyle = hazard.type === "web" ? "rgba(216, 180, 254, 0.25)" : "rgba(239, 68, 68, 0.27)";
        ctx.strokeStyle = hazard.type === "web" ? "#d8b4fe" : "#fb7185";
        ctx.lineWidth = Math.max(3, radius * 0.12);
        if (hazard.type === "lavaTile") {
          roundedRect(ctx, x - radius * 1.5, y - radius * 0.8, radius * 3, radius * 1.6, radius * 0.2);
          ctx.fill();
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.arc(x, y, radius * pulse, 0, TAU);
          ctx.fill();
          ctx.stroke();
        }
        const icon = hazard.type === "web" ? "🕸️" : hazard.type === "bomb" ? "💣" : hazard.type === "quicksand" ? "🌀" : hazard.type === "fireball" ? "☄️" : "🔥";
        drawText(ctx, icon, x, y, radius * 0.85, "#fff", { glow: "#fb7185" });
        ctx.restore();
      }
      for (const crystal of this.heartCrystals) {
        if (this.elapsed < crystal.expiresAt) {
          ctx.strokeStyle = "rgba(249, 168, 212, 0.7)";
          ctx.beginPath();
          ctx.arc(crystal.x * width, crystal.y * height, Math.min(width, height) * 0.05, 0, TAU);
          ctx.stroke();
        }
      }
    },

    drawBoss(ctx, width, height) {
      const boss = this.boss;
      if (boss && boss.hp > 0) {
        const x = boss.x * width;
        const y = boss.y * height + Math.sin(this.elapsed / 260) * 6;
        const radius = Math.min(width, height) * 0.13;
        ctx.save();
        const glow = ctx.createRadialGradient(x, y, radius * 0.1, x, y, radius * 2);
        glow.addColorStop(0, "rgba(248, 113, 113, 0.65)");
        glow.addColorStop(1, "rgba(248, 113, 113, 0)");
        ctx.fillStyle = glow;
        ctx.beginPath();
        ctx.arc(x, y, radius * 2, 0, TAU);
        ctx.fill();
        drawText(ctx, "👑", x, y - radius * 1.3, radius * 0.62, "#fde68a", { glow: "#facc15" });
        drawText(ctx, "👹", x, y, radius * 1.48, "#fb7185", { glow: "#ef4444" });
        roundedRect(ctx, width * 0.31, height * 0.23, width * 0.38, height * 0.022, height * 0.02);
        ctx.fillStyle = "rgba(15, 23, 42, 0.8)";
        ctx.fill();
        roundedRect(ctx, width * 0.31, height * 0.23, width * 0.38 * (boss.hp / boss.maxHp), height * 0.022, height * 0.02);
        ctx.fillStyle = boss.phase === 3 ? "#ef4444" : boss.phase === 2 ? "#fb923c" : "#facc15";
        ctx.fill();
        drawText(ctx, `LAVA KING · PHASE ${boss.phase}`, width * 0.5, height * 0.195, Math.max(15, height * 0.028), "#fff", { glow: "#fb7185" });
        ctx.restore();
      }
      const activeBoss = boss || this.miniBoss;
      if (activeBoss && activeBoss.warning) {
        const warning = activeBoss.warning;
        const x = warning.x * width;
        const y = warning.y * height;
        const radius = Math.min(width, height) * (0.07 + warning.elapsed * 0.025);
        ctx.save();
        ctx.strokeStyle = `rgba(255, 80, 50, ${0.4 + Math.sin(this.elapsed / 90) * 0.35})`;
        ctx.lineWidth = Math.max(4, width * 0.006);
        ctx.beginPath();
        ctx.arc(x, y, radius, 0, TAU);
        ctx.stroke();
        drawText(ctx, "MOVE TO SAFETY!", x, y - radius * 1.35, Math.max(14, height * 0.025), "#fff", { glow: "#ef4444" });
        ctx.restore();
      }
    },

    drawHud(ctx, width, height) {
      const margin = Math.max(12, width * 0.025);
      const topHeight = Math.max(64, height * 0.11);
      ctx.save();
      ctx.fillStyle = "rgba(7, 18, 33, 0.78)";
      roundedRect(ctx, margin, margin, width - margin * 2, topHeight, Math.max(12, topHeight * 0.22));
      ctx.fill();
      drawText(ctx, `${"❤️".repeat(this.hearts)}${"🖤".repeat(3 - this.hearts)}`, margin + width * 0.12, margin + topHeight * 0.5, Math.max(21, height * 0.048), "#fff");
      drawText(ctx, `LEVEL ${Math.min(this.stage, 10)} · ${STAGES[Math.min(this.stage, 10) - 1]}`, width * 0.5, margin + topHeight * 0.34, Math.max(14, height * 0.027), "#fde68a", { glow: "#fb923c" });
      drawText(ctx, this.score.toLocaleString(), width - margin - width * 0.11, margin + topHeight * 0.39, Math.max(23, height * 0.052), "#fff", { align: "center" });
      drawText(ctx, "SCORE", width - margin - width * 0.11, margin + topHeight * 0.76, Math.max(10, height * 0.018), "#cbd5e1");

      const missionY = height - margin - Math.max(22, height * 0.04);
      ctx.fillStyle = "rgba(7, 18, 33, 0.78)";
      roundedRect(ctx, width * 0.29, missionY - height * 0.04, width * 0.42, height * 0.065, 12);
      ctx.fill();
      const progress = this.mission.type === "avoid"
        ? this.stageDamage === 0 ? 1 : 0
        : this.mission.type === "treasure" ? Math.min(1, this.stageTreasures / this.mission.target)
          : this.mission.type === "boss" ? this.boss && this.boss.hp <= 0 ? 1 : 0
            : this.missionProgress / this.mission.target;
      drawText(ctx, `MISSION: ${this.mission.label}  ${Math.round(progress * 100)}%`, width * 0.5, missionY - height * 0.008, Math.max(10, height * 0.02), "#f8fafc");
      const xp = this.currentXpProgress();
      const xpWidth = width * 0.2;
      const xpLeft = margin;
      drawText(ctx, `XP LV ${xp.level} · ${LEVEL_NAMES[xp.level - 1]}`, xpLeft + xpWidth / 2, missionY - height * 0.025, Math.max(10, height * 0.018), "#bae6fd");
      roundedRect(ctx, xpLeft, missionY + height * 0.018, xpWidth, Math.max(6, height * 0.012), 6);
      ctx.fillStyle = "rgba(255,255,255,0.22)";
      ctx.fill();
      roundedRect(ctx, xpLeft, missionY + height * 0.018, xpWidth * (xp.current / xp.needed), Math.max(6, height * 0.012), 6);
      ctx.fillStyle = "#67e8f9";
      ctx.fill();
      drawText(ctx, `🪙 ${this.runCoins}`, width - margin - width * 0.1, missionY, Math.max(15, height * 0.032), "#facc15");
      if (this.combo >= 5) drawText(ctx, `${this.combo} COMBO!`, width * 0.5, height * 0.22, Math.max(20, height * 0.05), "#facc15", { glow: "#f97316" });
      const activePowers = Object.entries(this.powerups).filter(([, expiresAt]) => this.elapsed < expiresAt).map(([name]) => name);
      if (this.shieldCharges) activePowers.unshift(`shield×${this.shieldCharges}`);
      if (activePowers.length) drawText(ctx, `✨ ${activePowers.join(" · ").toUpperCase()}`, width * 0.5, height * 0.16, Math.max(11, height * 0.021), "#67e8f9");
      ctx.restore();
    },

    drawFloaters(ctx, width, height) {
      this.floaters = this.floaters.filter(floater => this.elapsed - floater.startedAt < floater.duration);
      for (const floater of this.floaters) {
        const progress = (this.elapsed - floater.startedAt) / floater.duration;
        ctx.globalAlpha = 1 - progress;
        drawText(ctx, floater.text, floater.x * width, (floater.y - progress * 0.09) * height, Math.max(14, height * 0.03), floater.color, { glow: floater.color });
      }
      ctx.globalAlpha = 1;
    },

    drawBanner(ctx, width, height) {
      if (!this.banner || this.elapsed >= this.bannerUntil) return;
      const age = this.elapsed - this.banner.at;
      const opacity = Math.min(1, age / 220) * Math.min(1, (this.bannerUntil - this.elapsed) / 300);
      ctx.save();
      ctx.globalAlpha = opacity;
      ctx.fillStyle = "rgba(10, 18, 31, 0.72)";
      roundedRect(ctx, width * 0.18, height * 0.36, width * 0.64, height * 0.2, height * 0.04);
      ctx.fill();
      drawText(ctx, this.banner.text, width * 0.5, height * 0.46, Math.max(22, height * 0.062), this.banner.color, { glow: this.banner.color, stroke: true });
      ctx.restore();
    },

    drawEruptionWarning(ctx, width, height) {
      if (!this.eruption) return;
      ctx.save();
      ctx.fillStyle = "rgba(239, 68, 68, 0.16)";
      ctx.fillRect(0, 0, width, height);
      drawText(ctx, "VOLCANO ERUPTION · FIND A SAFE ZONE!", width * 0.5, height * 0.3, Math.max(16, height * 0.035), "#fff", { glow: "#ef4444" });
      ctx.restore();
    },

    updateParticles(delta) {
      this.particles = this.particles.filter(particle => particle.life > 0);
      for (const particle of this.particles) {
        particle.x += particle.vx * delta;
        particle.y += particle.vy * delta;
        particle.life -= delta;
      }
    },

    drawParticles(ctx, width, height) {
      for (const particle of this.particles) {
        ctx.globalAlpha = clamp(particle.life, 0, 1);
        ctx.fillStyle = particle.color;
        ctx.beginPath();
        ctx.arc(particle.x * width, particle.y * height, particle.size, 0, TAU);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    },

    getLeaderboardStats() {
      const elapsedSeconds = Math.max(0, Math.round((Date.now() - this.startedAt) / 1000));
      const accuracy = this.actions === 0 ? 100 : Math.min(100, Math.round(this.successfulActions / Math.max(this.actions, this.successfulActions) * 100));
      return {
        coins: this.runCoins,
        xp: this.runXp,
        highest_combo: this.highestCombo,
        time_played: elapsedSeconds,
        accuracy,
        levels_cleared: this.levelsCleared
      };
    }
  };

  return game;
})();
