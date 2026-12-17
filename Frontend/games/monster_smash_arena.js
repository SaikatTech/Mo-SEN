const MONSTER_SMASH_THEMES = {
  mystic: {
    background: ["#080b20", "#151033", "#07182b"],
    glow: "rgba(88, 28, 135, 0.34)",
    edgeGlow: "rgba(30, 64, 175, 0.12)",
    portal: "#67e8f9",
    secondary: "#c084fc",
    star: "#facc15"
  },
  ice: {
    background: ["#061a37", "#0f4164", "#081e3a"],
    glow: "rgba(34, 211, 238, 0.3)",
    edgeGlow: "rgba(59, 130, 246, 0.14)",
    portal: "#a5f3fc",
    secondary: "#60a5fa",
    star: "#e0f2fe"
  },
  lava: {
    background: ["#250c12", "#50191d", "#1a0b1c"],
    glow: "rgba(249, 115, 22, 0.32)",
    edgeGlow: "rgba(220, 38, 38, 0.15)",
    portal: "#fb923c",
    secondary: "#f87171",
    star: "#fde047"
  },
  candy: {
    background: ["#28113b", "#4a1f61", "#20133c"],
    glow: "rgba(236, 72, 153, 0.29)",
    edgeGlow: "rgba(168, 85, 247, 0.15)",
    portal: "#f9a8d4",
    secondary: "#c4b5fd",
    star: "#fde68a"
  },
  space: {
    background: ["#070821", "#10113d", "#061a2d"],
    glow: "rgba(99, 102, 241, 0.3)",
    edgeGlow: "rgba(14, 165, 233, 0.14)",
    portal: "#818cf8",
    secondary: "#22d3ee",
    star: "#f0abfc"
  }
};

window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.whack_a_mole = {
  id: "whack_a_mole",
  title: "Monster Smash Arena",
  icon: "👾",
  desc: "Smash portal monsters, dodge traps, and defeat the Monster King",
  duration: 90,
  holes: [],
  init() {
    this.holes = [];
    for (let row = 0; row < 3; row++) {
      for (let col = 0; col < 4; col++) {
        this.holes.push({
          x: (col + 0.5) / 4,
          y: (row + 0.5) / 3,
          id: row * 4 + col
        });
      }
    }

    this.elapsedMs = 0;
    this.lastUpdateAt = Date.now();
    this.activeMole = null;
    this.nextSpawnAt = 850;
    this.recentHoles = [];
    this.nextGoldenAt = (15 + Math.random() * 5) * 1000;
    this.combo = 0;
    this.comboMessage = "";
    this.comboMessageAt = 0;
    this.effects = [];
    this.score = 0;
    this.boss = null;
    this.hearts = 3;
    this.heartLoss = null;
    this.heartCrystals = [];
    this.victoryCelebration = null;
    this.pendingReward = null;
    this.egg = null;
    this.nextEggAt = (12 + Math.random() * 6) * 1000;
    this.floorTheme = "mystic";
    this.themePalette = MONSTER_SMASH_THEMES.mystic;
    this.nextThemeAt = (30 + Math.random() * 15) * 1000;
    this.themeTransition = null;
    this.playerTrails = [[], []];
    this.lastTrailPoints = [null, null];
    this.teamComboCelebration = null;
    this.coinRain = null;
    window.MonsterSmashAudio.startMusic();
  },
  stop() {
    window.MonsterSmashAudio.stopMusic();
  },
  update(ctx, w, h, inputs, addScore, level, endGame) {
    const now = Date.now();
    const delta = Math.min(100, Math.max(0, now - this.lastUpdateAt));
    this.elapsedMs += delta;
    this.lastUpdateAt = now;
    const gameTime = this.elapsedMs;
    const playerPoints = inputs.filter(
      point => Number.isFinite(point.x) && Number.isFinite(point.y)
    );
    const holeRadius = Math.max(26, Math.min(64, w / 16, h / 7));
    if (gameTime >= this.nextThemeAt) this.transformFloor(w, h, gameTime);
    this.drawArena(ctx, w, h, gameTime);
    this.updatePlayerTrails(playerPoints, w, h, gameTime);
    this.drawPlayerTrails(ctx, w, h, gameTime);

    if (
      !this.boss &&
      gameTime >= 60_000 &&
      this.pendingReward !== "miniBoss" &&
      !(this.activeMole && this.activeMole.type === "miniBoss")
    ) {
      this.activeMole = null;
      this.egg = null;
      this.boss = {
        hp: 500,
        x: 0.5,
        y: 0.53,
        startedAt: gameTime,
        hitReadyAt: gameTime,
        nextActionAt: gameTime + 6000,
        actionStartedAt: -Infinity,
        resolvedActionAt: -Infinity,
        shieldActive: window.gameMode === "multi",
        shieldCharge: 0,
        shieldContacts: [false, false],
        shieldCircles: [
          { x: 0.29, y: 0.78, color: "#38bdf8" },
          { x: 0.71, y: 0.78, color: "#fb923c" }
        ],
        shieldBrokenAt: null,
        defeated: false
      };
    }

    if (this.victoryCelebration) {
      this.drawBoss(ctx, w, h, holeRadius, gameTime);
      this.drawVictory(ctx, w, h, gameTime);
      if (gameTime - this.victoryCelebration.startedAt >= 2600) {
        this.victoryCelebration = null;
        if (typeof endGame === "function") endGame({ victory: true });
      }
    } else if (this.boss) {
      if (!this.boss.defeated && this.boss.shieldActive) {
        this.updateBossShield(playerPoints, delta, w, h, gameTime, addScore);
      }
      this.drawBoss(ctx, w, h, holeRadius, gameTime);
      this.resolveBossAttack(ctx, w, h, playerPoints, gameTime, endGame);
      if (!this.boss.defeated && !this.boss.shieldActive && this.hearts > 0 && gameTime >= this.boss.hitReadyAt) {
        const hit = playerPoints.find(point =>
          Math.hypot(
            this.boss.x * w - point.x * w,
            this.boss.y * h - point.y * h
          ) < (this.boss.hitRadius || holeRadius * 1.65) + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
        );
        if (hit) {
          this.boss.hp = Math.max(0, this.boss.hp - 10);
          this.boss.hitReadyAt = gameTime + 450;
          window.MonsterSmashAudio.hit("boss");
          this.registerHit(20, hit.x, addScore, gameTime);
          this.addEffect(this.boss.x * w, this.boss.y * h, "#fb7185", gameTime, Math.min(w, h));
          if (this.boss.hp === 0) {
            this.boss.defeated = true;
            this.comboMessage = "BOSS DEFEATED!";
            this.comboMessageAt = gameTime;
            this.victoryCelebration = { startedAt: gameTime };
            window.MonsterSmashAudio.bossDefeat();
          }
        }
      }
    } else {
      if (this.activeMole && gameTime >= this.activeMole.hideAt) {
        this.activeMole = null;
        this.combo = 0;
        this.loseHeart(ctx, w, h, gameTime, "escaped", endGame);
        this.comboMessage = "MONSTER ESCAPED! -1 HEART";
        this.comboColor = "#f87171";
        this.comboMessageAt = gameTime;
        this.nextSpawnAt = gameTime + 750;
      }

      if (this.hearts > 0 && !this.activeMole && gameTime >= this.nextSpawnAt) {
        this.spawnMole(gameTime, playerPoints, w, h);
      }

      if (this.hearts > 0 && this.activeMole) {
        const mole = this.activeMole;
        const motion = gameTime / 1000;
        mole.x = mole.hole.x + Math.cos(motion / 2.4 + mole.hole.id) * 0.006;
        mole.y = mole.hole.y + Math.sin(motion / 2.8 + mole.hole.id) * 0.004;
        this.drawMole(ctx, w, h, holeRadius, mole, gameTime);

        const hit = gameTime >= (mole.hitReadyAt || 0) && playerPoints.find(point =>
          Math.hypot(mole.x * w - point.x * w, mole.y * h - point.y * h) < holeRadius * 1.35 + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
        );
        if (hit) {
          if (mole.type === "miniBoss") {
            mole.hp -= 1;
            mole.hitReadyAt = gameTime + 450;
            this.registerHit(10, hit.x, addScore, gameTime);
            window.MonsterSmashAudio.hit("boss");
            if (mole.hp <= 0) {
              this.registerHit(50, hit.x, addScore, gameTime);
              this.comboMessage = "MINI BOSS DEFEATED! +50";
              this.comboColor = "#facc15";
              this.comboMessageAt = gameTime;
              this.activeMole = null;
              this.nextSpawnAt = gameTime + 750;
            } else {
              this.comboMessage = `MINI BOSS ${mole.hp}/${mole.maxHp}`;
              this.comboColor = "#facc15";
              this.comboMessageAt = gameTime;
            }
          } else if (mole.type === "trap") {
            this.combo = 0;
            this.loseHeart(ctx, w, h, gameTime, "trap", endGame);
            this.comboMessage = "TRAP HIT! -1 HEART";
            this.comboColor = "#f87171";
            this.comboMessageAt = gameTime;
          } else {
            const rewards = { slime: 10, stone: 15, lava: 20, ice: 15, golden: 50 };
            this.registerHit(rewards[mole.skin] || 10, hit.x, addScore, gameTime);
            window.MonsterSmashAudio.hit(mole.skin);
          }
          this.addEffect(
            mole.x * w,
            mole.y * h,
            mole.type === "golden"
              ? "#facc15"
              : mole.type === "trap"
                ? "#ef4444"
                : "#fb923c",
            gameTime,
            Math.min(w, h)
          );
          if (mole.type !== "miniBoss" || mole.hp <= 0) {
            this.activeMole = null;
            this.nextSpawnAt = gameTime + 750;
          }
        }
      } else {
        this.drawHoles(ctx, w, h, holeRadius, gameTime);
      }
    }

    if (!this.boss) this.updateMysteryEgg(ctx, w, h, holeRadius, playerPoints, addScore, gameTime);
    this.updateHeartCrystals(ctx, w, h, playerPoints, gameTime);
    this.drawHeartLoss(ctx, w, h, gameTime);
    this.drawEffects(ctx, gameTime);
    this.drawCoinRain(ctx, w, h, gameTime);
    this.drawTeamCombo(ctx, w, h, gameTime);
    this.drawHearts(ctx, w, h, gameTime);
    this.drawCombo(ctx, w, gameTime);
  },
  spawnMole(gameTime, playerPoints, w, h) {
    const occupiedByCrystal = new Set(
      this.heartCrystals.filter(crystal => crystal.hole).map(crystal => crystal.hole.id)
    );
    if (this.egg) occupiedByCrystal.add(this.egg.hole.id);
    let candidates = this.holes.filter(hole =>
      !this.recentHoles.includes(hole.id) && !occupiedByCrystal.has(hole.id)
    );
    if (!candidates.length) candidates = [...this.holes];

    if (playerPoints.length) {
      const minimumDistance = Math.min(w, h) * 0.22;
      const awayFromPlayers = candidates.filter(hole =>
        playerPoints.every(point =>
          Math.hypot((hole.x - point.x) * w, (hole.y - point.y) * h) >= minimumDistance
        )
      );
      if (awayFromPlayers.length) candidates = awayFromPlayers;
      candidates.sort((a, b) => this.distanceFromPlayers(b, playerPoints, w, h) - this.distanceFromPlayers(a, playerPoints, w, h));
      candidates = candidates.slice(0, Math.min(4, candidates.length));
    }

    const hole = candidates[Math.floor(Math.random() * candidates.length)];
    this.recentHoles.push(hole.id);
    if (this.recentHoles.length > 3) this.recentHoles.shift();

    let type = "normal";
    if (this.pendingReward) {
      type = this.pendingReward === "miniBoss" ? "miniBoss" : "golden";
      this.pendingReward = null;
      this.nextGoldenAt = gameTime + (15 + Math.random() * 5) * 1000;
    } else if (gameTime >= this.nextGoldenAt) {
      type = "golden";
      this.nextGoldenAt = gameTime + (15 + Math.random() * 5) * 1000;
    } else {
      const specialRoll = Math.random();
      if (specialRoll < 0.08) type = "trap";
    }
    const visibleDuration = this.score > 350 ? 3000 : this.score > 200 ? 3600 : this.score > 100 ? 4200 : 5000;
    this.activeMole = {
      hole,
      x: hole.x,
      y: hole.y,
      type,
      skin: type === "golden" || type === "miniBoss"
        ? "golden"
        : type === "trap"
          ? "lava"
            : ["slime", "stone", "lava", "ice"][Math.floor(Math.random() * 4)],
      spawnedAt: gameTime,
      hideAt: gameTime + (type === "miniBoss" ? 9000 : visibleDuration),
      hp: type === "miniBoss" ? 3 : undefined,
      maxHp: type === "miniBoss" ? 3 : undefined,
      hitReadyAt: 0
    };
    window.MonsterSmashAudio.spawn();
    if (type === "miniBoss") window.MonsterSmashAudio.miniBoss();
  },
  distanceFromPlayers(hole, playerPoints, w, h) {
    return Math.min(...playerPoints.map(point =>
      Math.hypot((hole.x - point.x) * w, (hole.y - point.y) * h)
    ));
  },
  updateMysteryEgg(ctx, w, h, radius, playerPoints, addScore, gameTime) {
    if (!this.egg && gameTime >= this.nextEggAt) {
      const occupied = new Set(this.heartCrystals.filter(crystal => crystal.hole).map(crystal => crystal.hole.id));
      if (this.activeMole) occupied.add(this.activeMole.hole.id);
      const available = this.holes.filter(hole => !occupied.has(hole.id));
      const safeDistance = radius * 1.8;
      const awayFromPlayers = available.filter(hole =>
        playerPoints.every(point =>
          Math.hypot((hole.x - point.x) * w, (hole.y - point.y) * h) >= safeDistance
        )
      );
      const choices = awayFromPlayers.length ? awayFromPlayers : available;
      if (!choices.length) {
        this.nextEggAt = gameTime + 3000;
        return;
      }
      const hole = choices[Math.floor(Math.random() * choices.length)];
      this.egg = { hole, spawnedAt: gameTime, hideAt: gameTime + 8000 };
      window.MonsterSmashAudio.eggSpawn();
    }

    if (!this.egg) return;
    if (gameTime >= this.egg.hideAt) {
      this.egg = null;
      this.nextEggAt = gameTime + (20 + Math.random() * 10) * 1000;
      return;
    }

    const egg = this.egg;
    const x = egg.hole.x * w;
    const y = egg.hole.y * h;
    this.drawMysteryEgg(ctx, x, y, radius, egg, gameTime);
    const hit = playerPoints.find(point =>
      Math.hypot(x - point.x * w, y - point.y * h) < radius * 1.15 + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
    );
    if (!hit) return;

    this.egg = null;
    this.nextEggAt = gameTime + (20 + Math.random() * 10) * 1000;
    this.addEffect(x, y, "#facc15", gameTime, Math.min(w, h));
    window.MonsterSmashAudio.eggCrack();
    this.resolveEggReward(ctx, w, h, egg.hole, hit.x, addScore, gameTime);
  },
  resolveEggReward(ctx, w, h, hole, hitX, addScore, gameTime) {
    const rewards = ["heart", "golden", "coins", "combo", "miniBoss"];
    const reward = rewards[Math.floor(Math.random() * rewards.length)];
    const x = hole.x * w;
    const y = hole.y * h;

    if (reward === "heart") {
      if (this.hearts < 3) {
        this.heartCrystals.push({
          appearsAt: gameTime + 250,
          expiresAt: gameTime + 15000,
          hole: null
        });
        this.comboMessage = "HEART CRYSTAL!";
        this.comboColor = "#f9a8d4";
      } else {
        this.registerHit(25, hitX, addScore, gameTime);
        this.comboMessage = "HEART BONUS! +25";
        this.comboColor = "#f9a8d4";
      }
      this.comboMessageAt = gameTime;
    } else if (reward === "golden") {
      this.pendingReward = "golden";
      this.comboMessage = "GOLDEN MONSTER REVEALED!";
      this.comboColor = "#facc15";
      this.comboMessageAt = gameTime;
      window.MonsterSmashAudio.hit("golden");
    } else if (reward === "coins") {
      this.registerHit(100, hitX, addScore, gameTime);
      this.comboMessage = "COIN RAIN! +100";
      this.comboColor = "#facc15";
      this.comboMessageAt = gameTime;
      this.coinRain = {
        startedAt: gameTime,
        coins: Array.from({ length: 28 }, () => ({
          x: Math.random(),
          delay: Math.random() * 500,
          size: 5 + Math.random() * 6
        }))
      };
      window.MonsterSmashAudio.coinRain();
    } else if (reward === "combo") {
      this.combo = Math.min(9, this.combo + 2);
      this.score += 25;
      addScore(25, hitX);
      this.comboMessage = "COMBO BOOST! +2 HITS";
      this.comboColor = "#38bdf8";
      this.comboMessageAt = gameTime;
      window.MonsterSmashAudio.combo();
    } else {
      this.pendingReward = "miniBoss";
      this.comboMessage = "MINI BOSS PORTAL!";
      this.comboColor = "#c084fc";
      this.comboMessageAt = gameTime;
      window.MonsterSmashAudio.miniBoss();
    }

    if (reward === "golden" || reward === "miniBoss") {
      this.addEffect(x, y, reward === "golden" ? "#facc15" : "#c084fc", gameTime, Math.min(w, h));
    }
  },
  drawMysteryEgg(ctx, x, y, radius, egg, gameTime) {
    const age = gameTime - egg.spawnedAt;
    const pulse = 1 + Math.sin(gameTime / 180) * 0.08;
    const eggRadius = radius * 0.72 * pulse;
    const glow = ctx.createRadialGradient(x, y, 0, x, y, eggRadius * 2.2);
    glow.addColorStop(0, "rgba(250, 204, 21, 0.32)");
    glow.addColorStop(0.5, "rgba(192, 132, 252, 0.2)");
    glow.addColorStop(1, "rgba(192, 132, 252, 0)");
    ctx.save();
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.ellipse(x, y, eggRadius * 1.9, eggRadius * 1.45, 0, 0, Math.PI * 2);
    ctx.fill();

    const shell = ctx.createRadialGradient(
      x - eggRadius * 0.3,
      y - eggRadius * 0.4,
      eggRadius * 0.08,
      x,
      y,
      eggRadius
    );
    shell.addColorStop(0, "#fff7ae");
    shell.addColorStop(0.5, "#facc15");
    shell.addColorStop(1, "#a855f7");
    ctx.beginPath();
    ctx.ellipse(x, y, eggRadius * 0.78, eggRadius, Math.sin(age / 700) * 0.08, 0, Math.PI * 2);
    ctx.fillStyle = shell;
    ctx.strokeStyle = "#fef3c7";
    ctx.lineWidth = Math.max(3, radius * 0.08);
    ctx.shadowColor = "#facc15";
    ctx.shadowBlur = radius * 0.55;
    ctx.fill();
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.beginPath();
    ctx.moveTo(x - eggRadius * 0.18, y - eggRadius * 0.52);
    ctx.lineTo(x + eggRadius * 0.1, y - eggRadius * 0.16);
    ctx.lineTo(x - eggRadius * 0.08, y + eggRadius * 0.13);
    ctx.lineTo(x + eggRadius * 0.2, y + eggRadius * 0.48);
    ctx.strokeStyle = "rgba(255,255,255,0.9)";
    ctx.lineWidth = Math.max(2, radius * 0.055);
    ctx.stroke();

    for (let sparkle = 0; sparkle < 5; sparkle++) {
      const angle = gameTime / 420 + sparkle * Math.PI * 2 / 5;
      ctx.beginPath();
      ctx.arc(x + Math.cos(angle) * eggRadius * 1.3, y + Math.sin(angle) * eggRadius * 1.3, Math.max(2, radius * 0.07), 0, Math.PI * 2);
      ctx.fillStyle = sparkle % 2 ? "#f0abfc" : "#fff7ae";
      ctx.fill();
    }
    ctx.restore();
  },
  transformFloor(w, h, gameTime) {
    const themes = Object.keys(MONSTER_SMASH_THEMES).filter(theme => theme !== this.floorTheme);
    this.floorTheme = themes[Math.floor(Math.random() * themes.length)];
    this.themeTransition = { startedAt: gameTime };
    this.nextThemeAt = gameTime + (30 + Math.random() * 15) * 1000;
    this.addEffect(w / 2, h / 2, MONSTER_SMASH_THEMES[this.floorTheme].portal, gameTime, Math.min(w, h));
    window.MonsterSmashAudio.transform();
  },
  updatePlayerTrails(playerPoints, w, h, gameTime) {
    playerPoints.forEach(point => {
      const index = window.gameMode === "multi" && point.x >= 0.5 ? 1 : 0;
      const previous = this.lastTrailPoints[index];
      if (
        !previous ||
        Math.hypot((point.x - previous.x) * w, (point.y - previous.y) * h) > Math.min(w, h) * 0.025
      ) {
        const trail = this.playerTrails[index];
        trail.push({ x: point.x, y: point.y, createdAt: gameTime });
        this.lastTrailPoints[index] = { x: point.x, y: point.y };
        if (trail.length > 18) trail.shift();
      }
    });
    this.playerTrails.forEach(trail => {
      while (trail.length && gameTime - trail[0].createdAt > 700) trail.shift();
    });
  },
  drawPlayerTrails(ctx, w, h, gameTime) {
    const colors = ["#38bdf8", "#fb923c"];
    this.playerTrails.forEach((trail, index) => {
      for (const point of trail) {
        const age = (gameTime - point.createdAt) / 700;
        const radius = Math.min(w, h) * (0.008 + age * 0.012);
        ctx.save();
        ctx.globalAlpha = (1 - age) * 0.45;
        ctx.beginPath();
        ctx.ellipse(point.x * w, point.y * h, radius * 1.25, radius * 0.7, 0, 0, Math.PI * 2);
        ctx.strokeStyle = colors[index];
        ctx.lineWidth = Math.max(2, radius * 0.18);
        ctx.shadowColor = colors[index];
        ctx.shadowBlur = radius;
        ctx.stroke();
        ctx.restore();
      }
    });
  },
  updateBossShield(playerPoints, delta, w, h, gameTime, addScore) {
    const boss = this.boss;
    const radius = Math.min(w, h) * 0.09;
    boss.shieldContacts = boss.shieldCircles.map((circle, index) =>
      playerPoints.some(point =>
        (index === 0 ? point.x < 0.5 : point.x >= 0.5) &&
        Math.hypot((point.x - circle.x) * w, (point.y - circle.y) * h) <= radius + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
      )
    );
    if (boss.shieldContacts[0] && boss.shieldContacts[1]) {
      boss.shieldCharge = Math.min(1200, boss.shieldCharge + delta);
    } else {
      boss.shieldCharge = Math.max(0, boss.shieldCharge - delta * 1.5);
    }
    if (boss.shieldCharge < 1200) return;

    boss.shieldActive = false;
    boss.shieldBrokenAt = gameTime;
    this.score += 100;
    addScore(50, 0.25);
    addScore(50, 0.75);
    this.teamComboCelebration = { startedAt: gameTime };
    this.comboMessage = "TEAM COMBO BLAST! +100";
    this.comboColor = "#a5f3fc";
    this.comboMessageAt = gameTime;
    boss.shieldCircles.forEach((circle, index) =>
      this.addEffect(circle.x * w, circle.y * h, index ? "#fb923c" : "#38bdf8", gameTime, Math.min(w, h))
    );
    this.addEffect(boss.x * w, boss.y * h, "#f0abfc", gameTime, Math.min(w, h));
    window.MonsterSmashAudio.teamCombo();
  },
  drawTeamCombo(ctx, w, h, gameTime) {
    if (!this.teamComboCelebration) return;
    const age = gameTime - this.teamComboCelebration.startedAt;
    if (age > 2200) {
      this.teamComboCelebration = null;
      return;
    }
    const progress = age / 2200;
    const colors = ["#38bdf8", "#fb923c", "#f472b6", "#a78bfa", "#facc15"];
    ctx.save();
    ctx.globalAlpha = 1 - progress;
    for (let ring = 0; ring < colors.length; ring++) {
      const ringProgress = (progress + ring / colors.length) % 1;
      ctx.beginPath();
      ctx.ellipse(w / 2, h / 2, Math.max(w, h) * ringProgress * 0.65, Math.min(w, h) * ringProgress * 0.55, 0, 0, Math.PI * 2);
      ctx.strokeStyle = colors[ring];
      ctx.lineWidth = Math.max(3, Math.min(w, h) * 0.014 * (1 - ringProgress));
      ctx.shadowColor = colors[ring];
      ctx.shadowBlur = 16;
      ctx.stroke();
    }
    ctx.restore();
  },
  drawCoinRain(ctx, w, h, gameTime) {
    if (!this.coinRain) return;
    const age = gameTime - this.coinRain.startedAt;
    if (age > 1800) {
      this.coinRain = null;
      return;
    }
    ctx.save();
    this.coinRain.coins.forEach(coin => {
      const fall = Math.max(0, age - coin.delay);
      const x = coin.x * w + Math.sin(fall / 90 + coin.x * 20) * 12;
      const y = -24 + fall * (0.16 + coin.size * 0.012);
      if (y > h + 24) return;
      ctx.beginPath();
      ctx.arc(x, y, coin.size, 0, Math.PI * 2);
      ctx.fillStyle = "#facc15";
      ctx.shadowColor = "#fde68a";
      ctx.shadowBlur = 10;
      ctx.fill();
      ctx.strokeStyle = "#fff7ae";
      ctx.lineWidth = 2;
      ctx.stroke();
    });
    ctx.restore();
  },
  registerHit(points, hitX, addScore, gameTime) {
    this.combo += 1;
    this.score += points;
    addScore(points, hitX);

    const combos = {
      3: { label: "COMBO BURST x3!", bonus: 50, color: "#fb923c" },
      5: { label: "SUPER COMBO x5!", bonus: 100, color: "#38bdf8" },
      10: { label: "MEGA COMBO x10!", bonus: 250, color: "#facc15" }
    };
    const combo = combos[this.combo];
    if (combo) {
      this.score += combo.bonus;
      addScore(combo.bonus, hitX);
      this.comboMessage = `${combo.label} +${combo.bonus}`;
      this.comboMessageAt = gameTime;
      this.comboColor = combo.color;
      window.MonsterSmashAudio.combo();
    } else if (this.combo >= 2) {
      this.comboMessage = `COMBO x${this.combo}`;
      this.comboMessageAt = gameTime;
      this.comboColor = "#f8fafc";
    }
  },
  loseHeart(ctx, w, h, gameTime, reason, endGame) {
    if (this.hearts <= 0) return;
    this.hearts -= 1;
    this.combo = 0;
    this.heartLoss = { at: gameTime, index: this.hearts, reason };
    this.addEffect(w / 2, h / 2, "#ef4444", gameTime, Math.min(w, h));
    window.MonsterSmashAudio.heartLost();

    if (this.hearts > 0) {
      this.heartCrystals.push({
        appearsAt: gameTime + 5000,
        expiresAt: gameTime + 20000,
        hole: null
      });
    } else {
      this.heartCrystals = [];
      if (typeof endGame === "function") endGame({ outOfHearts: true, reason });
    }
  },
  resolveBossAttack(ctx, w, h, playerPoints, gameTime, endGame) {
    const boss = this.boss;
    if (
      !Number.isFinite(boss.actionStartedAt) ||
      gameTime - boss.actionStartedAt < 1600 ||
      boss.resolvedActionAt === boss.actionStartedAt
    ) return;

    boss.resolvedActionAt = boss.actionStartedAt;
    window.MonsterSmashAudio.bossAttack();
    const horizontalRadius = (boss.hitRadius || 0) * 1.78;
    const verticalRadius = (boss.hitRadius || 0) * 1.04;
    const hit = playerPoints.some(point => {
      const extra = window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0;
      return ((boss.x * w - point.x * w) / (horizontalRadius + extra)) ** 2 +
        ((boss.y * h - point.y * h) / (verticalRadius + extra)) ** 2 <= 1;
    });
    this.addEffect(boss.x * w, boss.y * h, "#67e8f9", gameTime, Math.min(w, h));
    if (hit) this.loseHeart(ctx, w, h, gameTime, "boss", endGame);
  },
  updateHeartCrystals(ctx, w, h, playerPoints, gameTime) {
    if (this.hearts <= 0 || !this.heartCrystals.length) return;
    const pickupRadius = Math.max(30, Math.min(w, h) * 0.065);
    this.heartCrystals = this.heartCrystals.filter(crystal => {
      if (this.hearts >= 3 || gameTime >= crystal.expiresAt) return false;
      if (gameTime < crystal.appearsAt) return true;

      if (!crystal.hole) {
        const occupied = new Set(
          this.heartCrystals.filter(item => item.hole).map(item => item.hole.id)
        );
        if (this.activeMole) occupied.add(this.activeMole.hole.id);
        const choices = this.holes.filter(hole => !occupied.has(hole.id));
        const candidates = choices.length ? choices : this.holes;
        crystal.hole = candidates[Math.floor(Math.random() * candidates.length)];
      }

      const x = crystal.hole.x * w;
      const y = crystal.hole.y * h;
      this.drawHeartCrystal(ctx, x, y, pickupRadius, gameTime, crystal.expiresAt - gameTime);
      const collected = playerPoints.some(point =>
        Math.hypot(x - point.x * w, y - point.y * h) <= pickupRadius * 1.8 + (window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0)
      );
      if (!collected) return true;

      this.hearts = Math.min(3, this.hearts + 1);
      this.addEffect(x, y, "#f472b6", gameTime, Math.min(w, h));
      this.comboMessage = "HEART RESTORED!";
      this.comboColor = "#f9a8d4";
      this.comboMessageAt = gameTime;
      window.MonsterSmashAudio.heartRestore();
      return false;
    });
  },
  drawHeartCrystal(ctx, x, y, radius, gameTime, remaining) {
    const pulse = 1 + Math.sin(gameTime / 160) * 0.08;
    const size = radius * pulse;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(Math.sin(gameTime / 650) * 0.08);
    ctx.shadowColor = "#f472b6";
    ctx.shadowBlur = radius * (0.9 + Math.sin(gameTime / 220) * 0.2);
    ctx.fillStyle = "#fbcfe8";
    ctx.strokeStyle = "#fff1f2";
    ctx.lineWidth = Math.max(3, radius * 0.1);
    ctx.beginPath();
    ctx.moveTo(0, -size);
    ctx.lineTo(size * 0.72, -size * 0.28);
    ctx.lineTo(size * 0.55, size * 0.72);
    ctx.lineTo(0, size);
    ctx.lineTo(-size * 0.55, size * 0.72);
    ctx.lineTo(-size * 0.72, -size * 0.28);
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.fillStyle = "#ec4899";
    ctx.font = `bold ${Math.max(20, radius * 1.15)}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("♥", 0, 0);

    for (let sparkle = 0; sparkle < 4; sparkle++) {
      const angle = gameTime / 500 + sparkle * Math.PI / 2;
      ctx.beginPath();
      ctx.arc(Math.cos(angle) * size * 1.35, Math.sin(angle) * size * 1.35, Math.max(2, radius * 0.09), 0, Math.PI * 2);
      ctx.fillStyle = "#fce7f3";
      ctx.fill();
    }
    if (remaining < 4000) {
      ctx.globalAlpha = 0.6 + Math.sin(gameTime / 120) * 0.25;
      ctx.strokeStyle = "#f9a8d4";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(0, 0, size * 1.55, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * remaining / 4000);
      ctx.stroke();
    }
    ctx.restore();
  },
  drawHeartLoss(ctx, w, h, gameTime) {
    if (!this.heartLoss) return;
    const age = gameTime - this.heartLoss.at;
    if (age < 0 || age > 850) return;
    const progress = age / 850;
    ctx.save();
    ctx.fillStyle = `rgba(239, 68, 68, ${(1 - progress) * 0.12})`;
    ctx.fillRect(0, 0, w, h);
    ctx.beginPath();
    ctx.ellipse(w / 2, h / 2, Math.max(w, h) * progress * 0.72, Math.min(w, h) * progress * 0.55, 0, 0, Math.PI * 2);
    ctx.strokeStyle = `rgba(248, 113, 113, ${1 - progress})`;
    ctx.lineWidth = Math.max(3, Math.min(w, h) * (0.025 * (1 - progress) + 0.004));
    ctx.stroke();
    ctx.restore();
  },
  drawHearts(ctx, w, h, gameTime) {
    const radius = Math.max(15, Math.min(25, h * 0.028));
    const spacing = radius * 2.5;
    const startX = w / 2 - spacing;
    const y = h - Math.max(34, radius * 1.65);
    const lossAge = this.heartLoss ? gameTime - this.heartLoss.at : Infinity;
    ctx.save();
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (let index = 0; index < 3; index++) {
      const x = startX + index * spacing;
      const isBreaking = this.heartLoss?.index === index && lossAge < 700;
      const shake = isBreaking ? Math.sin(lossAge / 24) * (1 - lossAge / 700) * radius * 0.18 : 0;
      const fill = index < this.hearts ? "#fb7185" : "#334155";
      this.drawHeartIcon(ctx, x + shake, y, radius, fill, isBreaking, lossAge);
    }
    ctx.restore();
  },
  drawHeartIcon(ctx, x, y, radius, color, breaking, lossAge) {
    ctx.save();
    if (breaking) {
      ctx.rotate(Math.sin(lossAge / 30) * 0.18);
      ctx.shadowColor = "#fb7185";
      ctx.shadowBlur = radius * 0.7;
    }
    ctx.beginPath();
    ctx.moveTo(x, y + radius * 0.82);
    ctx.bezierCurveTo(x - radius * 1.45, y + radius * 0.05, x - radius * 1.18, y - radius * 0.9, x - radius * 0.48, y - radius * 0.88);
    ctx.bezierCurveTo(x - radius * 0.12, y - radius * 0.88, x, y - radius * 0.56, x, y - radius * 0.42);
    ctx.bezierCurveTo(x, y - radius * 0.56, x + radius * 0.12, y - radius * 0.88, x + radius * 0.48, y - radius * 0.88);
    ctx.bezierCurveTo(x + radius * 1.18, y - radius * 0.9, x + radius * 1.45, y + radius * 0.05, x, y + radius * 0.82);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.strokeStyle = breaking ? "#fff1f2" : "#fecdd3";
    ctx.lineWidth = Math.max(2, radius * 0.11);
    ctx.fill();
    ctx.stroke();
    if (breaking) {
      ctx.beginPath();
      ctx.moveTo(x, y - radius * 0.48);
      ctx.lineTo(x - radius * 0.12, y - radius * 0.04);
      ctx.lineTo(x + radius * 0.12, y + radius * 0.14);
      ctx.lineTo(x, y + radius * 0.55);
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = Math.max(2, radius * 0.1);
      ctx.stroke();
      for (let particle = 0; particle < 8; particle++) {
        const angle = particle * Math.PI / 4 + lossAge / 140;
        const distance = radius * (0.5 + lossAge / 700);
        ctx.beginPath();
        ctx.arc(x + Math.cos(angle) * distance, y + Math.sin(angle) * distance, Math.max(1.5, radius * 0.07), 0, Math.PI * 2);
        ctx.fillStyle = particle % 2 ? "#fb7185" : "#fff1f2";
        ctx.fill();
      }
    }
    ctx.restore();
  },
  drawVictory(ctx, w, h, gameTime) {
    const age = gameTime - this.victoryCelebration.startedAt;
    const progress = Math.min(1, age / 2600);
    const colors = ["#facc15", "#fb7185", "#38bdf8", "#a78bfa", "#4ade80"];
    ctx.save();
    ctx.globalAlpha = 1 - progress * 0.35;
    for (let wave = 0; wave < 3; wave++) {
      const waveProgress = ((age / 900 + wave / 3) % 1);
      ctx.beginPath();
      ctx.ellipse(w / 2, h / 2, Math.max(w, h) * waveProgress * 0.68, Math.min(w, h) * waveProgress * 0.58, 0, 0, Math.PI * 2);
      ctx.strokeStyle = colors[wave];
      ctx.lineWidth = Math.max(3, Math.min(w, h) * 0.012 * (1 - waveProgress));
      ctx.stroke();
    }
    for (let index = 0; index < 70; index++) {
      const xSeed = (index * 173 + 41) % 997 / 997;
      const ySeed = (index * 311 + 17) % 991 / 991;
      const x = xSeed * w + Math.sin(age / 180 + index) * 18;
      const y = ((ySeed * h + age * (0.09 + index % 5 * 0.018)) % h);
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(age / 200 + index);
      ctx.fillStyle = colors[index % colors.length];
      ctx.fillRect(-4, -8, 8, 16);
      ctx.restore();
    }
    ctx.fillStyle = "#fff7ed";
    ctx.font = `900 ${Math.max(28, Math.min(72, w * 0.07))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.shadowColor = "#facc15";
    ctx.shadowBlur = 28;
    ctx.fillText("MONSTER KING DEFEATED!", w / 2, h * 0.28);
    ctx.restore();
  },
  stop() {
    window.MonsterSmashAudio.stopMusic();
  },
  drawArena(ctx, w, h, gameTime) {
    const palette = MONSTER_SMASH_THEMES[this.floorTheme] || MONSTER_SMASH_THEMES.mystic;
    this.themePalette = palette;
    const background = ctx.createLinearGradient(0, 0, w, h);
    background.addColorStop(0, palette.background[0]);
    background.addColorStop(0.52, palette.background[1]);
    background.addColorStop(1, palette.background[2]);
    ctx.fillStyle = background;
    ctx.fillRect(0, 0, w, h);

    const centerGlow = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.62);
    centerGlow.addColorStop(0, palette.glow);
    centerGlow.addColorStop(0.65, palette.edgeGlow);
    centerGlow.addColorStop(1, "rgba(8, 11, 32, 0)");
    ctx.fillStyle = centerGlow;
    ctx.fillRect(0, 0, w, h);

    this.drawThemeTransition(ctx, w, h, gameTime, palette);

    for (let i = 0; i < 64; i++) {
      const x = ((i * 193 + 47) % 997) / 997 * w;
      const y = ((i * 317 + 91) % 991) / 991 * h;
      const twinkle = 0.22 + (Math.sin(gameTime / 1000 + i * 1.7) + 1) * 0.18;
      ctx.globalAlpha = twinkle;
      ctx.fillStyle = i % 4 === 0 ? palette.star : i % 3 === 0 ? palette.secondary : palette.portal;
      ctx.beginPath();
      ctx.arc(x, y, i % 5 === 0 ? 2.8 : 1.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    ctx.save();
    ctx.translate(w / 2, h / 2);
    for (let ring = 0; ring < 4; ring++) {
      ctx.beginPath();
      ctx.ellipse(0, 0, w * (0.13 + ring * 0.105), h * (0.12 + ring * 0.105), 0, 0, Math.PI * 2);
      ctx.strokeStyle = ring % 2 === 0 ? palette.portal : palette.secondary;
      ctx.globalAlpha = ring % 2 === 0 ? 0.14 : 0.11;
      ctx.lineWidth = ring === 3 ? 5 : 2;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (let spoke = 0; spoke < 16; spoke++) {
      const angle = (Math.PI * 2 * spoke) / 16;
      ctx.beginPath();
      ctx.moveTo(Math.cos(angle) * w * 0.14, Math.sin(angle) * h * 0.13);
      ctx.lineTo(Math.cos(angle) * w * 0.46, Math.sin(angle) * h * 0.42);
      ctx.strokeStyle = palette.portal;
      ctx.globalAlpha = 0.08;
      ctx.lineWidth = 2;
      ctx.stroke();

      const runeX = Math.cos(angle) * w * 0.43;
      const runeY = Math.sin(angle) * h * 0.4;
      ctx.beginPath();
      ctx.arc(runeX, runeY, Math.max(4, Math.min(w, h) * 0.008), 0, Math.PI * 2);
      ctx.globalAlpha = 1;
      ctx.fillStyle = spoke % 2 === 0 ? palette.portal : palette.secondary;
      ctx.shadowColor = ctx.fillStyle;
      ctx.shadowBlur = 12;
      ctx.fill();
      ctx.shadowBlur = 0;
    }
    ctx.restore();

    ctx.globalAlpha = 1;
    if (window.gameMode === "multi") {
      ctx.save();
      ctx.setLineDash([14, 14]);
      ctx.strokeStyle = "rgba(226, 232, 240, 0.3)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(w / 2, 0);
      ctx.lineTo(w / 2, h);
      ctx.stroke();
      ctx.restore();
    }
  },
  drawThemeTransition(ctx, w, h, gameTime, palette) {
    if (!this.themeTransition) return;
    const age = gameTime - this.themeTransition.startedAt;
    const duration = 2200;
    if (age >= duration) {
      this.themeTransition = null;
      return;
    }

    const progress = age / duration;
    const stripeWidth = Math.min(w, h) * 0.3;
    const centerX = -stripeWidth + (w + stripeWidth * 2) * progress;
    const wave = ctx.createLinearGradient(centerX - stripeWidth, 0, centerX + stripeWidth, 0);
    wave.addColorStop(0, "rgba(255,255,255,0)");
    wave.addColorStop(0.42, `${palette.portal}22`);
    wave.addColorStop(0.5, "rgba(255,255,255,0.82)");
    wave.addColorStop(0.58, `${palette.secondary}44`);
    wave.addColorStop(1, "rgba(255,255,255,0)");
    ctx.save();
    ctx.globalAlpha = Math.sin(progress * Math.PI) * 0.9;
    ctx.fillStyle = wave;
    ctx.fillRect(centerX - stripeWidth, 0, stripeWidth * 2, h);
    ctx.restore();
  },
  drawPortal(ctx, x, y, radius, gameTime, holeId, active) {
    const palette = this.themePalette || MONSTER_SMASH_THEMES.mystic;
    const pulse = 0.78 + (Math.sin(gameTime / 1100 + holeId) + 1) * 0.11;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(gameTime / 1500 + holeId * 0.3);
    ctx.globalAlpha = active ? pulse : pulse * 0.48;

    ctx.beginPath();
    ctx.ellipse(0, 0, radius * 1.35, radius * 0.72, 0, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(8, 47, 73, 0.78)";
    ctx.fill();
    ctx.strokeStyle = active ? palette.portal : palette.secondary;
    ctx.lineWidth = Math.max(2, radius * 0.11);
    ctx.shadowColor = active ? palette.portal : palette.secondary;
    ctx.shadowBlur = active ? radius * 0.75 : radius * 0.32;
    ctx.stroke();
    ctx.shadowBlur = 0;

    ctx.beginPath();
    ctx.ellipse(0, 0, radius * 0.91, radius * 0.44, 0, 0, Math.PI * 2);
    ctx.strokeStyle = palette.secondary;
    ctx.globalAlpha *= 0.82;
    ctx.lineWidth = Math.max(1.5, radius * 0.045);
    ctx.stroke();
    for (let spark = 0; spark < 4; spark++) {
      const angle = (Math.PI * 2 * spark) / 4;
      ctx.beginPath();
      ctx.arc(Math.cos(angle) * radius * 1.12, Math.sin(angle) * radius * 0.59, Math.max(2, radius * 0.08), 0, Math.PI * 2);
      ctx.fillStyle = spark % 2 === 0 ? palette.portal : palette.secondary;
      ctx.fill();
    }
    ctx.restore();
  },
  drawSpawnPortal(ctx, x, y, radius, age) {
    const palette = this.themePalette || MONSTER_SMASH_THEMES.mystic;
    const progress = Math.min(1, age / 900);
    const glow = ctx.createRadialGradient(x, y, 0, x, y, radius * (1.2 + progress));
    glow.addColorStop(0, `${palette.portal}61`);
    glow.addColorStop(0.45, `${palette.secondary}3d`);
    glow.addColorStop(1, `${palette.secondary}00`);
    ctx.save();
    ctx.globalAlpha = 1 - progress * 0.55;
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.ellipse(x, y, radius * (1.2 + progress), radius * (0.65 + progress * 0.45), 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = palette.portal;
    ctx.lineWidth = Math.max(2, radius * 0.08);
    ctx.beginPath();
    ctx.ellipse(x, y, radius * (0.55 + progress * 0.55), radius * (0.28 + progress * 0.25), 0, 0, Math.PI * 2);
    ctx.stroke();
    for (let beam = 0; beam < 8; beam++) {
      const angle = (Math.PI * 2 * beam) / 8 + age / 1200;
      const inner = radius * 0.6;
      const outer = radius * (1.1 + progress * 0.8);
      ctx.beginPath();
      ctx.moveTo(x + Math.cos(angle) * inner, y + Math.sin(angle) * inner);
      ctx.lineTo(x + Math.cos(angle) * outer, y + Math.sin(angle) * outer);
      ctx.strokeStyle = beam % 2 === 0 ? palette.portal : palette.secondary;
      ctx.lineWidth = Math.max(1, radius * 0.035);
      ctx.stroke();
    }
    ctx.restore();
  },
  drawHoles(ctx, w, h, radius, gameTime, activeHoleId = -1) {
    for (const hole of this.holes) {
      this.drawPortal(
        ctx,
        hole.x * w,
        hole.y * h,
        radius,
        gameTime,
        hole.id,
        hole.id === activeHoleId
      );
    }
  },
  drawMole(ctx, w, h, radius, mole, gameTime) {
    this.drawHoles(ctx, w, h, radius, gameTime, mole.hole.id);
    const x = mole.x * w;
    const emergence = Math.min(1, Math.max(0.35, (gameTime - mole.spawnedAt) / 900));
    const breathing = 1 + Math.sin(gameTime / 1000 + mole.hole.id) * 0.025;
    const y = mole.y * h + radius * (1 - emergence) * 0.45
      - Math.sin(gameTime / 900 + mole.hole.id) * radius * 0.05;
    const monsterRadius = radius * 0.94 * breathing * emergence;
    const golden = mole.type === "golden" || mole.type === "miniBoss";
    const trap = mole.type === "trap";
    const skins = {
      slime: ["#16a34a", "#86efac", "#14532d", "#d9f99d"],
      stone: ["#64748b", "#e2e8f0", "#334155", "#facc15"],
      lava: ["#dc2626", "#fb923c", "#7f1d1d", "#fde047"],
      ice: ["#0891b2", "#a5f3fc", "#164e63", "#e0f2fe"],
      golden: ["#ca8a04", "#fde68a", "#713f12", "#fff7ae"]
    };
    const skin = skins[golden ? "golden" : trap ? "lava" : mole.skin] || skins.slime;
    const [bodyColor, highlightColor, shadowColor, accentColor] = skin;
    this.drawSpawnPortal(ctx, x, y, monsterRadius, gameTime - mole.spawnedAt);
    const body = ctx.createRadialGradient(
      x - monsterRadius * 0.3,
      y - monsterRadius * 0.42,
      monsterRadius * 0.08,
      x,
      y,
      monsterRadius * 1.2
    );
    body.addColorStop(0, highlightColor);
    body.addColorStop(0.52, bodyColor);
    body.addColorStop(1, shadowColor);

    if (golden || trap) {
      ctx.beginPath();
      ctx.ellipse(x, y, monsterRadius * 1.45, monsterRadius * 1.12, 0, 0, Math.PI * 2);
      ctx.fillStyle = golden
        ? "rgba(250, 204, 21, 0.2)"
        : "rgba(239, 68, 68, 0.18)";
      ctx.fill();
    }

    const wave = Math.sin(gameTime / 1400 + mole.hole.id) * 0.22;
    ctx.fillStyle = shadowColor;
    ctx.save();
    ctx.translate(x - monsterRadius * 0.72, y + monsterRadius * 0.14);
    ctx.rotate(-0.2 - wave);
    ctx.beginPath();
    ctx.ellipse(0, 0, monsterRadius * 0.3, monsterRadius * 0.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
    ctx.save();
    ctx.translate(x + monsterRadius * 0.72, y + monsterRadius * 0.14);
    ctx.rotate(0.2 + wave);
    ctx.beginPath();
    ctx.ellipse(0, 0, monsterRadius * 0.3, monsterRadius * 0.2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    for (let spike = -1; spike <= 1; spike++) {
      const spikeX = x + spike * monsterRadius * 0.52;
      const height = mole.skin === "ice" || mole.skin === "stone" ? 0.64 : 0.4;
      ctx.beginPath();
      ctx.moveTo(spikeX - monsterRadius * 0.23, y - monsterRadius * 0.42);
      ctx.lineTo(spikeX, y - monsterRadius * (0.78 + height * (spike === 0 ? 0.35 : 0)));
      ctx.lineTo(spikeX + monsterRadius * 0.23, y - monsterRadius * 0.38);
      ctx.closePath();
      ctx.fillStyle = mole.skin === "ice"
        ? "#cffafe"
        : mole.skin === "stone"
          ? "#cbd5e1"
          : shadowColor;
      ctx.strokeStyle = highlightColor;
      ctx.lineWidth = Math.max(1.5, radius * 0.04);
      ctx.fill();
      ctx.stroke();
    }

    ctx.beginPath();
    ctx.ellipse(x, y, monsterRadius * 0.9, monsterRadius, 0, 0, Math.PI * 2);
    ctx.fillStyle = trap ? "#dc2626" : body;
    ctx.strokeStyle = highlightColor;
    ctx.lineWidth = Math.max(2, radius * 0.09);
    ctx.fill();
    ctx.stroke();

    if (mole.skin === "lava" || trap) {
      ctx.save();
      ctx.beginPath();
      ctx.ellipse(x, y, monsterRadius * 0.88, monsterRadius * 0.97, 0, 0, Math.PI * 2);
      ctx.clip();
      ctx.strokeStyle = "#fde047";
      ctx.lineWidth = Math.max(2, radius * 0.045);
      for (let crack = -1; crack <= 1; crack++) {
        ctx.beginPath();
        ctx.moveTo(x + crack * monsterRadius * 0.42, y - monsterRadius * 0.75);
        ctx.lineTo(x + crack * monsterRadius * 0.2, y - monsterRadius * 0.2);
        ctx.lineTo(x + crack * monsterRadius * 0.45, y + monsterRadius * 0.1);
        ctx.lineTo(x + crack * monsterRadius * 0.1, y + monsterRadius * 0.67);
        ctx.stroke();
      }
      ctx.restore();
    }

    const blinkPhase = (gameTime + mole.hole.id * 530) % 3600;
    const eyeHeight = monsterRadius * (blinkPhase < 140 ? 0.035 : 0.2);
    const glance = Math.sin(gameTime / 1700 + mole.hole.id) * monsterRadius * 0.045;
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.ellipse(x - monsterRadius * 0.31, y - monsterRadius * 0.1, monsterRadius * 0.2, eyeHeight, -0.12, 0, Math.PI * 2);
    ctx.ellipse(x + monsterRadius * 0.31, y - monsterRadius * 0.1, monsterRadius * 0.2, eyeHeight, 0.12, 0, Math.PI * 2);
    ctx.fill();
    if (blinkPhase >= 140) {
      ctx.fillStyle = "#111827";
      ctx.beginPath();
      ctx.arc(x - monsterRadius * 0.27 + glance, y - monsterRadius * 0.08, monsterRadius * 0.09, 0, Math.PI * 2);
      ctx.arc(x + monsterRadius * 0.27 + glance, y - monsterRadius * 0.08, monsterRadius * 0.09, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.beginPath();
    ctx.arc(x, y + monsterRadius * 0.55, monsterRadius * 0.11, 0, Math.PI * 2);
    ctx.fillStyle = accentColor;
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x, y + monsterRadius * 0.27, monsterRadius * 0.14, 0, Math.PI);
    ctx.strokeStyle = shadowColor;
    ctx.lineWidth = Math.max(2, radius * 0.055);
    ctx.stroke();

    if (mole.skin === "stone") {
      ctx.fillStyle = shadowColor;
      ctx.strokeStyle = highlightColor;
      ctx.lineWidth = Math.max(1.5, radius * 0.035);
      for (let plate = -1; plate <= 1; plate++) {
        ctx.beginPath();
        ctx.ellipse(
          x + plate * monsterRadius * 0.42,
          y + monsterRadius * 0.43,
          monsterRadius * 0.18,
          monsterRadius * 0.14,
          0,
          0,
          Math.PI * 2
        );
        ctx.fill();
        ctx.stroke();
      }
    } else if (mole.skin === "ice") {
      ctx.fillStyle = "#ecfeff";
      ctx.beginPath();
      ctx.arc(x - monsterRadius * 0.63, y - monsterRadius * 0.43, radius * 0.1, 0, Math.PI * 2);
      ctx.arc(x + monsterRadius * 0.63, y - monsterRadius * 0.43, radius * 0.1, 0, Math.PI * 2);
      ctx.fill();
    } else if (mole.skin === "slime") {
      ctx.fillStyle = "rgba(220, 252, 231, 0.8)";
      ctx.beginPath();
      ctx.arc(x - monsterRadius * 0.42, y + monsterRadius * 0.2, radius * 0.07, 0, Math.PI * 2);
      ctx.arc(x + monsterRadius * 0.45, y + monsterRadius * 0.31, radius * 0.05, 0, Math.PI * 2);
      ctx.fill();
    }

    if (golden || trap) {
      ctx.fillStyle = golden ? "#fef08a" : "#fecaca";
      ctx.font = `bold ${Math.max(14, radius * 0.48)}px sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText(
        mole.type === "miniBoss" ? `MINI BOSS ${mole.hp}/${mole.maxHp}` : golden ? "+50" : "!",
        x,
        y - monsterRadius * 1.25
      );
    }
  },
  drawBoss(ctx, w, h, radius, gameTime) {
    const boss = this.boss;
    if (!boss.defeated && gameTime >= boss.nextActionAt) {
      boss.actionStartedAt = gameTime;
      boss.nextActionAt = gameTime + 7500;
      window.MonsterSmashAudio.bossWarning();
    }
    boss.x = 0.5 + Math.sin(gameTime / 4500) * 0.12;
    boss.y = 0.54 + Math.cos(gameTime / 3200) * 0.025;
    this.drawHoles(ctx, w, h, radius, gameTime);
    const x = boss.x * w;
    const y = boss.y * h;
    const entrance = Math.min(1, Math.max(0.12, (gameTime - boss.startedAt) / 850));
    const breath = 1 + Math.sin(gameTime / 1800) * 0.035;
    const bossRadius = Math.min(Math.min(w, h) * 0.18, radius * 2.25) * entrance * breath;
    boss.hitRadius = bossRadius * 1.12;
    this.drawPortal(ctx, x, y, bossRadius * 1.35, gameTime, -1, true);

    const aura = ctx.createRadialGradient(x, y, bossRadius * 0.15, x, y, bossRadius * 1.9);
    aura.addColorStop(0, "rgba(251, 146, 60, 0.45)");
    aura.addColorStop(0.52, "rgba(168, 85, 247, 0.3)");
    aura.addColorStop(1, "rgba(126, 34, 206, 0)");
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(x, y, bossRadius * 1.9, 0, Math.PI * 2);
    ctx.fill();

    this.drawBossAction(ctx, w, h, x, y, bossRadius, boss, gameTime);

    for (let spike = 0; spike < 10; spike++) {
      const angle = (Math.PI * 2 * spike) / 10 - Math.PI / 2;
      const inner = bossRadius * 0.7;
      const outer = bossRadius * (spike % 2 === 0 ? 1.3 : 1.15);
      ctx.beginPath();
      ctx.moveTo(x + Math.cos(angle - 0.22) * inner, y + Math.sin(angle - 0.22) * inner);
      ctx.lineTo(x + Math.cos(angle) * outer, y + Math.sin(angle) * outer);
      ctx.lineTo(x + Math.cos(angle + 0.22) * inner, y + Math.sin(angle + 0.22) * inner);
      ctx.closePath();
      ctx.fillStyle = spike % 2 === 0 ? "#a78bfa" : "#fbbf24";
      ctx.strokeStyle = "#e9d5ff";
      ctx.lineWidth = Math.max(2, radius * 0.06);
      ctx.fill();
      ctx.stroke();
    }

    ctx.fillStyle = "#581c87";
    ctx.beginPath();
    ctx.ellipse(x - bossRadius * 0.72, y + bossRadius * 0.12, bossRadius * 0.42, bossRadius * 0.48, -0.25, 0, Math.PI * 2);
    ctx.ellipse(x + bossRadius * 0.72, y + bossRadius * 0.12, bossRadius * 0.42, bossRadius * 0.48, 0.25, 0, Math.PI * 2);
    ctx.fill();

    ctx.beginPath();
    ctx.ellipse(x, y, bossRadius * 0.88, bossRadius, 0, 0, Math.PI * 2);
    const bossBody = ctx.createRadialGradient(
      x - bossRadius * 0.25,
      y - bossRadius * 0.32,
      bossRadius * 0.08,
      x,
      y,
      bossRadius * 1.25
    );
    bossBody.addColorStop(0, "#c4b5fd");
    bossBody.addColorStop(0.42, "#6d28d9");
    bossBody.addColorStop(1, "#2e1065");
    ctx.fillStyle = bossBody;
    ctx.strokeStyle = "#fbbf24";
    ctx.lineWidth = Math.max(3, radius * 0.11);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#312e81";
    ctx.beginPath();
    ctx.ellipse(x - bossRadius * 0.58, y - bossRadius * 0.35, bossRadius * 0.22, bossRadius * 0.32, -0.5, 0, Math.PI * 2);
    ctx.ellipse(x + bossRadius * 0.58, y - bossRadius * 0.35, bossRadius * 0.22, bossRadius * 0.32, 0.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#fbbf24";
    ctx.lineWidth = Math.max(2, radius * 0.05);
    ctx.stroke();

    const core = ctx.createRadialGradient(x, y + bossRadius * 0.28, 1, x, y + bossRadius * 0.28, bossRadius * 0.4);
    core.addColorStop(0, "#fff7ae");
    core.addColorStop(0.32, "#fb923c");
    core.addColorStop(1, "rgba(249, 115, 22, 0)");
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(x, y + bossRadius * 0.28, bossRadius * 0.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x, y + bossRadius * 0.28, bossRadius * 0.22, 0, Math.PI * 2);
    ctx.fillStyle = "#fef3c7";
    ctx.fill();

    const bossGlance = Math.sin(gameTime / 1900) * bossRadius * 0.035;
    ctx.fillStyle = "#fff7ed";
    ctx.beginPath();
    ctx.ellipse(x - bossRadius * 0.32, y - bossRadius * 0.22, bossRadius * 0.2, bossRadius * 0.17, -0.08, 0, Math.PI * 2);
    ctx.ellipse(x + bossRadius * 0.32, y - bossRadius * 0.22, bossRadius * 0.2, bossRadius * 0.17, 0.08, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#f97316";
    ctx.beginPath();
    ctx.arc(x - bossRadius * 0.32 + bossGlance, y - bossRadius * 0.22, bossRadius * 0.105, 0, Math.PI * 2);
    ctx.arc(x + bossRadius * 0.32 + bossGlance, y - bossRadius * 0.22, bossRadius * 0.105, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#312e81";
    ctx.beginPath();
    ctx.arc(x - bossRadius * 0.32 + bossGlance, y - bossRadius * 0.22, bossRadius * 0.045, 0, Math.PI * 2);
    ctx.arc(x + bossRadius * 0.32 + bossGlance, y - bossRadius * 0.22, bossRadius * 0.045, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.arc(x - bossRadius * 0.36 + bossGlance, y - bossRadius * 0.27, bossRadius * 0.035, 0, Math.PI * 2);
    ctx.arc(x + bossRadius * 0.28 + bossGlance, y - bossRadius * 0.27, bossRadius * 0.035, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(251, 113, 133, 0.75)";
    ctx.beginPath();
    ctx.ellipse(x - bossRadius * 0.55, y + bossRadius * 0.04, bossRadius * 0.1, bossRadius * 0.055, 0, 0, Math.PI * 2);
    ctx.ellipse(x + bossRadius * 0.55, y + bossRadius * 0.04, bossRadius * 0.1, bossRadius * 0.055, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x, y + bossRadius * 0.02, bossRadius * 0.2, 0.12 * Math.PI, 0.88 * Math.PI);
    ctx.strokeStyle = "#2e1065";
    ctx.lineWidth = Math.max(2, radius * 0.06);
    ctx.stroke();

    this.drawBossShield(ctx, w, h, x, y, bossRadius, boss, gameTime);

    ctx.fillStyle = "#fef3c7";
    ctx.font = `bold ${Math.max(18, radius * 0.7)}px sans-serif`;
    ctx.textAlign = "center";
    ctx.shadowColor = "#c084fc";
    ctx.shadowBlur = 16;
    ctx.fillText("MONSTER KING", w / 2, h * 0.1);
    ctx.shadowBlur = 0;

    const barWidth = w * 0.56;
    const barHeight = Math.max(10, radius * 0.35);
    const barX = (w - barWidth) / 2;
    const barY = h * 0.13;
    ctx.fillStyle = "#450a0a";
    ctx.fillRect(barX, barY, barWidth, barHeight);
    ctx.fillStyle = "#ef4444";
    ctx.fillRect(barX, barY, barWidth * (boss.hp / 500), barHeight);
    ctx.strokeStyle = "#fecaca";
    ctx.lineWidth = 2;
    ctx.strokeRect(barX, barY, barWidth, barHeight);
    ctx.fillStyle = "#fff";
    ctx.font = `bold ${Math.max(13, radius * 0.42)}px sans-serif`;
    ctx.fillText(`${boss.hp} HP`, w / 2, barY + barHeight + radius * 0.48);
  },
  drawBossShield(ctx, w, h, x, y, radius, boss, gameTime) {
    if (!boss.shieldActive) return;
    const pulse = 1 + Math.sin(gameTime / 180) * 0.035;
    ctx.save();
    ctx.beginPath();
    ctx.ellipse(x, y, radius * 1.36 * pulse, radius * 1.22 * pulse, 0, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(56, 189, 248, 0.12)";
    ctx.strokeStyle = "rgba(165, 243, 252, 0.9)";
    ctx.lineWidth = Math.max(4, radius * 0.075);
    ctx.shadowColor = "#38bdf8";
    ctx.shadowBlur = radius * 0.65;
    ctx.fill();
    ctx.stroke();
    ctx.shadowBlur = 0;

    const circleRadius = Math.min(w, h) * 0.09;
    boss.shieldCircles.forEach((circle, index) => {
      const circleX = circle.x * w;
      const circleY = circle.y * h;
      const occupied = boss.shieldContacts[index];
      ctx.beginPath();
      ctx.ellipse(circleX, circleY, circleRadius * 1.25, circleRadius * 0.75, 0, 0, Math.PI * 2);
      ctx.fillStyle = occupied ? `${circle.color}55` : "rgba(15, 23, 42, 0.75)";
      ctx.strokeStyle = circle.color;
      ctx.lineWidth = Math.max(4, circleRadius * 0.12);
      ctx.shadowColor = circle.color;
      ctx.shadowBlur = occupied ? circleRadius * 0.8 : circleRadius * 0.35;
      ctx.fill();
      ctx.stroke();
      ctx.shadowBlur = 0;

      ctx.beginPath();
      ctx.arc(circleX, circleY, circleRadius * 0.55, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * boss.shieldCharge / 1200);
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = Math.max(3, circleRadius * 0.08);
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.font = `bold ${Math.max(16, circleRadius * 0.48)}px sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(index === 0 ? "P1" : "P2", circleX, circleY);
    });

    ctx.fillStyle = "#e0f2fe";
    ctx.font = `bold ${Math.max(16, Math.min(26, w * 0.026))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.shadowColor = "#38bdf8";
    ctx.shadowBlur = 12;
    ctx.fillText("SHIELD ACTIVE · TEAM UP!", w / 2, h * 0.29);
    ctx.restore();
  },
  drawBossAction(ctx, w, h, x, y, radius, boss, gameTime) {
    if (!Number.isFinite(boss.actionStartedAt)) return;
    const actionAge = gameTime - boss.actionStartedAt;
    const floorSize = Math.min(w, h);

    if (actionAge >= 0 && actionAge < 1600) {
      const progress = actionAge / 1600;
      const warningRadius = radius * (1.45 + progress * 0.55);
      ctx.save();
      ctx.globalAlpha = 0.55 + Math.sin(gameTime / 130) * 0.2;
      ctx.beginPath();
      ctx.ellipse(x, y, warningRadius, warningRadius * 0.58, 0, 0, Math.PI * 2);
      ctx.strokeStyle = "#fde68a";
      ctx.lineWidth = Math.max(4, radius * 0.09);
      ctx.setLineDash([12, 10]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#fef3c7";
      ctx.font = `bold ${Math.max(16, Math.min(28, w * 0.03))}px sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText("MAGIC WAVE SOON!", w / 2, h * 0.22);
      ctx.restore();
    } else if (actionAge >= 1600 && actionAge < 3200) {
      const progress = (actionAge - 1600) / 1600;
      ctx.save();
      ctx.globalAlpha = 1 - progress;
      ctx.beginPath();
      ctx.ellipse(
        x,
        y,
        radius * (1.7 + progress * floorSize * 0.002),
        radius * (0.95 + progress * floorSize * 0.001),
        0,
        0,
        Math.PI * 2
      );
      ctx.strokeStyle = "#67e8f9";
      ctx.lineWidth = Math.max(3, radius * 0.075);
      ctx.shadowColor = "#22d3ee";
      ctx.shadowBlur = 18;
      ctx.stroke();
      ctx.restore();
    }
  },
  addEffect(x, y, color, gameTime, canvasSize) {
    const palette = [color, "#ffffff", "#38bdf8", "#facc15", "#fb7185"];
    this.effects.push({
      x,
      y,
      color,
      createdAt: gameTime,
      duration: 780,
      size: Math.max(22, Math.min(52, canvasSize * 0.06)),
      cracks: Array.from({ length: 8 }, (_, index) => ({
        angle: (Math.PI * 2 * index) / 8 + (Math.random() - 0.5) * 0.25,
        length: 0.65 + Math.random() * 0.55,
        bend: (Math.random() - 0.5) * 0.5
      })),
      particles: Array.from({ length: 16 }, () => ({
        angle: Math.random() * Math.PI * 2,
        speed: 28 + Math.random() * 70,
        radius: 2 + Math.random() * 3,
        color: palette[Math.floor(Math.random() * palette.length)]
      })),
      dust: Array.from({ length: 9 }, (_, index) => ({
        angle: (Math.PI * 2 * index) / 9 + (Math.random() - 0.5) * 0.4,
        speed: 18 + Math.random() * 28,
        radius: 5 + Math.random() * 8
      }))
    });
    if (this.effects.length > 16) this.effects.shift();
  },
  drawEffects(ctx, gameTime) {
    this.effects = this.effects.filter(effect => gameTime - effect.createdAt < effect.duration);
    for (const effect of this.effects) {
      const age = (gameTime - effect.createdAt) / effect.duration;
      const { x, y, size } = effect;
      ctx.save();
      ctx.globalAlpha = 1 - age;

      ctx.beginPath();
      ctx.arc(x, y, size * (0.25 + age * 1.5), 0, Math.PI * 2);
      ctx.strokeStyle = effect.color;
      ctx.lineWidth = Math.max(1.5, 5 * (1 - age));
      ctx.stroke();

      for (let ripple = 0; ripple < 2; ripple++) {
        const rippleAge = Math.max(0, age - ripple * 0.12);
        ctx.beginPath();
        ctx.ellipse(
          x,
          y,
          size * rippleAge * 1.9,
          size * rippleAge * 0.58,
          0,
          0,
          Math.PI * 2
        );
        ctx.strokeStyle = ripple === 0 ? "#e0f2fe" : effect.color;
        ctx.lineWidth = Math.max(1, 3 * (1 - age));
        ctx.stroke();
      }

      if (age < 0.72) {
        ctx.save();
        ctx.globalAlpha *= 1 - age / 0.72;
        for (const crack of effect.cracks) {
          const endX = x + Math.cos(crack.angle) * size * crack.length;
          const endY = y + Math.sin(crack.angle) * size * crack.length;
          const middleX = x + Math.cos(crack.angle + crack.bend) * size * crack.length * 0.48;
          const middleY = y + Math.sin(crack.angle + crack.bend) * size * crack.length * 0.48;
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.lineTo(middleX, middleY);
          ctx.lineTo(endX, endY);
          ctx.strokeStyle = "#1e293b";
          ctx.lineWidth = Math.max(3, size * 0.075);
          ctx.stroke();
          ctx.strokeStyle = "#cbd5e1";
          ctx.lineWidth = Math.max(1, size * 0.025);
          ctx.stroke();
        }
        ctx.restore();
      }

      const dustProgress = Math.min(1, age / 0.58);
      if (dustProgress < 1) {
        ctx.save();
        ctx.globalAlpha *= 1 - dustProgress;
        for (const puff of effect.dust) {
          const distance = size * 0.25 + puff.speed * dustProgress;
          ctx.beginPath();
          ctx.arc(
            x + Math.cos(puff.angle) * distance,
            y + Math.sin(puff.angle) * distance - dustProgress * size * 0.2,
            puff.radius * (1 - dustProgress * 0.55),
            0,
            Math.PI * 2
          );
          ctx.fillStyle = "#cbd5e1";
          ctx.fill();
        }
        ctx.restore();
      }

      for (const particle of effect.particles) {
        const distance = particle.speed * age;
        const particleX = x + Math.cos(particle.angle) * distance;
        const particleY = y + Math.sin(particle.angle) * distance - age * size * 0.28;
        ctx.beginPath();
        ctx.moveTo(x + Math.cos(particle.angle) * distance * 0.7, y + Math.sin(particle.angle) * distance * 0.7);
        ctx.lineTo(particleX, particleY);
        ctx.strokeStyle = particle.color;
        ctx.lineWidth = particle.radius;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(particleX, particleY, particle.radius * (1 - age * 0.45), 0, Math.PI * 2);
        ctx.fillStyle = particle.color;
        ctx.fill();
      }

      if (age < 0.65) {
        ctx.save();
        ctx.globalAlpha *= 1 - age / 0.65;
        for (const splash of effect.dust) {
          const distance = size * (0.35 + age * 1.1) + splash.speed * age;
          const splashX = x + Math.cos(splash.angle) * distance;
          const splashY = y + Math.sin(splash.angle) * distance;
          const colorIndex =
            ((Math.floor(splash.angle * 10) % effect.particles.length) + effect.particles.length) %
            effect.particles.length;
          ctx.beginPath();
          ctx.ellipse(
            splashX,
            splashY,
            splash.radius * 0.55,
            splash.radius * 1.15,
            splash.angle,
            0,
            Math.PI * 2
          );
          ctx.fillStyle = effect.particles[colorIndex].color;
          ctx.fill();
        }
        ctx.restore();
      }
      ctx.restore();
    }
  },
  drawCombo(ctx, w, gameTime) {
    if (!this.comboMessage || gameTime - this.comboMessageAt > 1300) return;
    const age = (gameTime - this.comboMessageAt) / 1300;
    ctx.save();
    ctx.globalAlpha = 1 - age;
    ctx.fillStyle = this.comboColor || "#fef3c7";
    ctx.font = `800 ${Math.max(20, Math.min(44, w * 0.045))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.shadowColor = this.comboColor || "#fb923c";
    ctx.shadowBlur = 18;
    ctx.fillText(this.comboMessage, w / 2, 70 - age * 24);
    ctx.restore();
  }
};
