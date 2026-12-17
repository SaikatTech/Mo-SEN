window.FLOOR_GAMES = window.FLOOR_GAMES || {};

window.FLOOR_GAMES.road_racing = (() => {
  const W = 1280;
  const H = 800;
  const ROAD_W = 564;
  const ROAD_L = (W - ROAD_W) / 2;
  const ROAD_R = ROAD_L + ROAD_W;
  const LANE_W = ROAD_W / 3;
  const SHOULDER = 26;
  const PLAYER_Y = 610;
  const CAR_W = 78;
  const CAR_H = 150;
  const HALF_PLAYER_W = 32;
  const HALF_PLAYER_H = 62;
  const BASE_SPEED = 9;
  const SPEED_STEP = 1.2;
  const MAX_SPEED = 21;
  const LEVEL_DISTANCE = 350;
  const TAU = Math.PI * 2;
  const FONT = '"Luckiest Guy", "Bangers", Impact, "Arial Black", sans-serif';
  const CAR_COLORS = [
    "#eb3232", "#ff8c14", "#a046dc", "#ebebeb",
    "#23be6e", "#facd1e", "#1ebedc"
  ];
  const THEMES = [
    { name: "SUNNY DAY", tint: [0, 0, 0], alpha: 0, glow: 0, rain: 0 },
    { name: "SUNSET", tint: [255, 120, 40], alpha: 46, glow: 0.4, rain: 0 },
    { name: "NIGHT RUN", tint: [8, 14, 62], alpha: 120, glow: 1, rain: 0 },
    { name: "STORM", tint: [30, 44, 70], alpha: 84, glow: 0.7, rain: 1 }
  ];
  const sceneryKinds = [
    "pine", "pine", "pine", "round", "round", "round",
    "bush", "bush", "rock", "house"
  ];

  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const random = (min, max) => min + Math.random() * (max - min);
  const lerp = (a, b, amount) => a + (b - a) * amount;
  const laneCenter = lane => ROAD_L + (lane + 0.5) * LANE_W;
  const smooth = value => {
    const x = clamp(value, 0, 1);
    return x * x * (3 - 2 * x);
  };

  function mixColor(a, b, amount) {
    return `rgb(${a.map((value, index) => Math.round(lerp(value, b[index], amount))).join(",")})`;
  }

  function seededRandom(seed) {
    let value = seed >>> 0;
    return () => {
      value = (value * 1664525 + 1013904223) >>> 0;
      return value / 4294967296;
    };
  }

  function canvasOf(width, height) {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    return canvas;
  }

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

  function drawText(ctx, text, x, y, size, color, alpha = 1, shadow = true) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.font = `${size}px ${FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    ctx.lineWidth = Math.max(2, size * 0.16);
    ctx.strokeStyle = "#160f18";
    ctx.shadowColor = shadow ? "rgba(0,0,0,0.7)" : "transparent";
    ctx.shadowBlur = shadow ? size * 0.18 : 0;
    ctx.shadowOffsetY = shadow ? size * 0.08 : 0;
    ctx.strokeText(text, x, y);
    ctx.fillStyle = color;
    ctx.fillText(text, x, y);
    ctx.restore();
  }

  function createMusicBuffer(audioContext) {
    const sampleRate = 22050;
    const beat = 60 / 126;
    const bars = 8;
    const length = Math.floor(beat * 4 * bars * sampleRate);
    const buffer = audioContext.createBuffer(1, length, sampleRate);
    const samples = buffer.getChannelData(0);
    let noiseSeed = 1;
    const noise = () => {
      noiseSeed = (noiseSeed * 16807) % 2147483647;
      return noiseSeed / 1073741823.5 - 1;
    };
    const addVoice = (startTime, duration, frequency, kind, volume, decay) => {
      const start = Math.floor(startTime * sampleRate);
      const count = Math.floor(duration * sampleRate);
      for (let i = 0; i < count && start + i < samples.length; i++) {
        const time = i / sampleRate;
        const attack = Math.min(1, i / 40);
        const release = Math.min(1, (count - i) / 120);
        const envelope = Math.exp(-time * decay) * attack * release;
        let value;
        if (kind === "kick") {
          const phase = TAU * (45 * time + 110 * (1 - Math.exp(-30 * time)) / 30);
          value = Math.sin(phase);
        } else if (kind === "hat") {
          value = noise() * 0.5;
        } else if (kind === "bass") {
          const phase = (frequency * time) % 1;
          value = 0.6 * Math.sin(TAU * frequency * time) + 0.3 * (2 * phase - 1);
        } else {
          value = 2 * ((frequency * time) % 1) - 1;
        }
        samples[start + i] += value * volume * envelope;
      }
    };
    const roots = [33, 29, 36, 31];
    const arp = [0, 4, 7, 12, 7, 4, 7, 4];
    const midiHz = note => 440 * Math.pow(2, (note - 69) / 12);

    for (let bar = 0; bar < bars; bar++) {
      const root = roots[bar % roots.length];
      const start = bar * beat * 4;
      for (let step = 0; step < 4; step++) {
        addVoice(start + step * beat, 0.22, 45, "kick", 0.8, 12);
        addVoice(start + step * beat + beat / 2, 0.04, 0, "hat", 0.3, 90);
      }
      for (let step = 0; step < 8; step++) {
        const note = root + (step % 3 === 2 ? 12 : 0);
        addVoice(start + step * beat / 2, beat / 2, midiHz(note), "bass", 0.5, 3);
      }
      if (bar >= 2) {
        for (let step = 0; step < 16; step++) {
          const note = root + 36 + arp[step % arp.length];
          addVoice(start + step * beat / 4, beat / 4, midiHz(note), "pluck", 0.16, 14);
        }
      }
    }

    let peak = 0;
    for (let i = 0; i < samples.length; i++) peak = Math.max(peak, Math.abs(samples[i]));
    const scale = 0.85 / Math.max(peak, 0.000001);
    for (let i = 0; i < samples.length; i++) samples[i] *= scale;
    return buffer;
  }

  const game = {
    id: "road_racing",
    title: "Road Racing",
    icon: "🏎️",
    desc: "Steer with mouse, touch, LiDAR or arrows; dodge traffic and earn near misses",
    singlePlayerOnly: true,

    init() {
      this.stop();
      this.stage = "PLAYING";
      this.active = true;
      this.finished = false;
      this.lastFrame = performance.now();
      this.elapsed = 0;
      this.lowFx = false;
      this.debug = false;
      this.keys = new Set();
      this.resetRun();
      this.buildTextures();
      this.buildSprites();
      this.buildScenerySprites();
      this.buildVignette();
      this.prefillScenery();
      this.makeWeather();
      this.highScore = 0;
      try {
        this.highScore = Number(localStorage.getItem("road_racing_best")) || 0;
      } catch (error) {
        console.warn("Could not read the Road Racing best score:", error);
      }
      this.installKeys();
      this.startMusic();
    },

    resetRun() {
      this.playerX = W / 2;
      this.pointerTargetX = W / 2;
      this.mouseActive = true;
      this.steer = 0;
      this.world = 0;
      this.score = 0;
      this.distance = 0;
      this.level = 1;
      this.speed = BASE_SPEED;
      this.traffic = [];
      this.scenery = [];
      this.skids = [];
      this.particles = [];
      this.popups = [];
      this.spawnAccumulator = 0;
      this.sceneryAccumulator = 0;
      this.lives = 3;
      this.invincible = 0;
      this.spinTime = 0;
      this.shake = 0;
      this.flash = 0;
      this.banner = 1800;
      this.puffTimer = 0;
      this.lampPhase = 0;
      this.themeCurrent = 0;
      this.themePrevious = 0;
      this.themeMix = 1;
      this.gameOverTime = 0;
      this.reportedScore = 0;
      this.scoreCallback = null;
      this.endCallback = null;
    },

    installKeys() {
      if (this.keysInstalled) return;
      this.keyDown = event => {
        if (!this.active) return;
        const key = event.key.toLowerCase();
        if (["arrowleft", "arrowright", "a", "d", "g", "n"].includes(key)) {
          event.preventDefault();
        }
        if (["arrowleft", "arrowright", "a", "d"].includes(key)) this.keys.add(key);
        if (this.active && !event.repeat && key === "g") this.lowFx = !this.lowFx;
        if (this.active && !event.repeat && key === "d") this.debug = !this.debug;
        if (this.active && !event.repeat && key === "n") {
          this.musicOn = !this.musicOn;
          this.syncAudio();
        }
      };
      this.keyUp = event => this.keys.delete(event.key.toLowerCase());
      this.clearKeys = () => this.keys.clear();
      window.addEventListener("keydown", this.keyDown);
      window.addEventListener("keyup", this.keyUp);
      window.addEventListener("blur", this.clearKeys);
      this.keysInstalled = true;
    },

    startMusic() {
      this.musicOn = true;
      try {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        if (!AudioContext) return;
        const sharedContext = window.SFX && window.SFX.ctx;
        this.audio = sharedContext || new AudioContext();
        if (this.audio.state === "suspended") this.audio.resume();
        this.musicGain = this.audio.createGain();
        this.lastMusicVolume = null;
        this.musicSource = this.audio.createBufferSource();
        this.musicSource.buffer = createMusicBuffer(this.audio);
        this.musicSource.loop = true;
        this.musicSource.connect(this.musicGain);
        this.musicGain.connect(this.audio.destination);
        this.musicSource.start();
        this.syncAudio();
      } catch (error) {
        console.warn("Road Racing music could not start:", error);
      }
    },

    syncAudio() {
      if (!this.musicGain || !this.audio) return;
      const muted = Boolean(window.SFX && window.SFX.muted);
      const volume = this.musicOn && !muted ? (this.stage === "GAME_OVER" ? 0.25 : 0.5) : 0;
      if (volume === this.lastMusicVolume) return;
      this.lastMusicVolume = volume;
      this.musicGain.gain.setTargetAtTime(volume, this.audio.currentTime, 0.04);
    },

    playEffect(name) {
      if (!window.SFX) return;
      if (name === "near") window.SFX.pop();
      if (name === "level") window.SFX.levelUp();
      if (name === "crash") {
        window.SFX.kick();
        window.SFX.laserHit();
      }
      if (name === "over") window.SFX.gameOver();
    },

    stop() {
      this.active = false;
      if (this.musicSource) {
        try {
          this.musicSource.stop();
        } catch (error) {
          console.warn("Could not stop Road Racing music:", error);
        }
        this.musicSource.disconnect();
        this.musicSource = null;
      }
      this.musicGain = null;
      const score = Math.floor(this.score || 0);
      if (score > (this.highScore || 0)) {
        this.highScore = score;
        try {
          localStorage.setItem("road_racing_best", String(this.highScore));
        } catch (error) {
          console.warn("Could not save the Road Racing best score:", error);
        }
      }
    },

    buildTextures() {
      const randGrass = seededRandom(4);
      this.grassTexture = canvasOf(W, H);
      const grass = this.grassTexture.getContext("2d");
      for (let y = 0; y < H; y += 100) {
        grass.fillStyle = (y / 100) % 2 === 0 ? "#3aa046" : "#349640";
        grass.fillRect(0, y, W, 100);
      }
      const grassColors = ["#48b654", "#287e34", "#42aa4c", "#2e8a3a"];
      for (let i = 0; i < 5200; i++) {
        const x = randGrass() * W;
        const y = randGrass() * H;
        grass.strokeStyle = grassColors[Math.floor(randGrass() * grassColors.length)];
        grass.beginPath();
        grass.moveTo(x, y);
        grass.lineTo(x + (randGrass() - 0.5) * 4, y - 3 - randGrass() * 5);
        grass.stroke();
      }
      for (let i = 0; i < 90; i++) {
        grass.fillStyle = ["#faf078", "#ffffff", "#fa96be"][Math.floor(randGrass() * 3)];
        grass.beginPath();
        grass.arc(randGrass() * W, randGrass() * H, 2, 0, TAU);
        grass.fill();
      }

      const roadWidth = ROAD_W + 2 * SHOULDER;
      const randRoad = seededRandom(8);
      this.roadTexture = canvasOf(roadWidth, H);
      const road = this.roadTexture.getContext("2d");
      road.fillStyle = "#3a3c44";
      road.fillRect(0, 0, roadWidth, H);
      for (let i = 0; i < 9000; i++) {
        const x = Math.floor(randRoad() * roadWidth);
        const y = Math.floor(randRoad() * H);
        const shade = Math.floor(48 + randRoad() * 28);
        road.fillStyle = `rgb(${shade},${shade},${shade + 8})`;
        road.fillRect(x, y, 1, 1);
      }
      for (let i = 0; i < 14; i++) {
        road.fillStyle = "#36383f";
        road.beginPath();
        road.ellipse(randRoad() * roadWidth, randRoad() * H, 20 + randRoad() * 50, 15 + randRoad() * 30, 0, 0, TAU);
        road.fill();
      }
      road.strokeStyle = "#24262c";
      road.lineWidth = 2;
      for (let i = 0; i < 7; i++) {
        let x = randRoad() * roadWidth;
        let y = 60 + randRoad() * (H - 120);
        road.beginPath();
        road.moveTo(x, y);
        for (let j = 0; j < 5; j++) {
          x += (randRoad() - 0.5) * 28;
          y += 8 + randRoad() * 14;
          road.lineTo(x, y);
        }
        road.stroke();
      }
      for (let lane = 0; lane < 3; lane++) {
        const center = SHOULDER + (lane + 0.5) * LANE_W;
        for (const dx of [-34, 34]) {
          road.fillStyle = "#32343b";
          road.fillRect(center + dx - 10, 0, 20, H);
        }
      }
      for (const lane of [1, 2]) {
        const x = SHOULDER + lane * LANE_W;
        for (let y = 0; y < H; y += 100) {
          road.fillStyle = "#ecece8";
          roundedRect(road, x - 3, y, 6, 56, 2);
          road.fill();
        }
      }
      road.fillStyle = "#f6f6f2";
      road.fillRect(SHOULDER + 8, 0, 6, H);
      road.fillRect(roadWidth - SHOULDER - 14, 0, 6, H);
      for (let y = 0; y < H; y += 50) {
        road.fillStyle = (y / 50) % 2 === 0 ? "#d2282c" : "#f0f0f0";
        road.fillRect(0, y, SHOULDER - 6, 50);
        road.fillRect(roadWidth - SHOULDER + 6, y, SHOULDER - 6, 50);
      }
      road.fillStyle = "#1e1e22";
      road.fillRect(SHOULDER - 6, 0, 3, H);
      road.fillRect(roadWidth - SHOULDER + 3, 0, 3, H);
    },

    buildSprites() {
      this.carSprites = { player: this.makeCarSprite("#198cff", true, false) };
      CAR_COLORS.forEach((color, index) => {
        this.carSprites[`car${index}`] = this.makeCarSprite(color, false, false);
      });
      CAR_COLORS.slice(0, 4).forEach((color, index) => {
        this.carSprites[`truck${index}`] = this.makeCarSprite(color, false, true);
      });
    },

    makeCarSprite(body, player, truck) {
      const width = truck ? 90 : CAR_W;
      const height = truck ? 250 : CAR_H;
      const canvas = canvasOf(width + 16, height + 16);
      const ctx = canvas.getContext("2d");
      ctx.translate(8, 8);
      const cx = width / 2;
      const gradient = ctx.createLinearGradient(0, 0, width, 0);
      gradient.addColorStop(0, "#111318");
      gradient.addColorStop(0.18, body);
      gradient.addColorStop(0.5, body);
      gradient.addColorStop(1, "#17191e");
      if (truck) {
        ctx.fillStyle = "#101014";
        for (const y of [16, 120, 170, 210]) {
          roundedRect(ctx, 1, y, 12, 30, 4); ctx.fill();
          roundedRect(ctx, width - 13, y, 12, 30, 4); ctx.fill();
        }
        ctx.fillStyle = "#464a54";
        roundedRect(ctx, 10, 76, width - 20, 168, 6); ctx.fill();
        ctx.fillStyle = "#eceef2";
        roundedRect(ctx, 8, 80, width - 16, 164, 6); ctx.fill();
        ctx.strokeStyle = "#c4c8d0";
        ctx.lineWidth = 2;
        for (let y = 92; y < 240; y += 18) {
          ctx.beginPath(); ctx.moveTo(10, y); ctx.lineTo(width - 10, y); ctx.stroke();
        }
        ctx.fillStyle = body;
        ctx.fillRect(8, 120, width - 16, 18);
        roundedRect(ctx, 10, 4, width - 20, 76, 14); ctx.fill();
        ctx.fillStyle = "#141e2e";
        ctx.beginPath();
        ctx.moveTo(cx - 26, 30); ctx.lineTo(cx + 26, 30); ctx.lineTo(cx + 30, 54); ctx.lineTo(cx - 30, 54);
        ctx.closePath(); ctx.fill();
      } else {
        for (const x of [2, width - 14]) {
          ctx.fillStyle = "#101014";
          roundedRect(ctx, x, 20, 12, 30, 4); ctx.fill();
          roundedRect(ctx, x, 100, 12, 30, 4); ctx.fill();
        }
        ctx.fillStyle = gradient;
        roundedRect(ctx, 8, 4, width - 16, height - 8, 24); ctx.fill();
        ctx.fillStyle = body;
        roundedRect(ctx, 10, 6, width - 20, height - 12, 22); ctx.fill();
        ctx.fillStyle = "#ffffff";
        if (player) {
          ctx.fillRect(cx - 9, 8, 6, height - 16);
          ctx.fillRect(cx + 3, 8, 6, height - 16);
        }
        ctx.fillStyle = "#141e2e";
        ctx.beginPath();
        ctx.moveTo(cx - 22, 48); ctx.lineTo(cx + 22, 48); ctx.lineTo(cx + 29, 74); ctx.lineTo(cx - 29, 74);
        ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#78afd8";
        ctx.beginPath();
        ctx.moveTo(cx - 18, 51); ctx.lineTo(cx - 2, 51); ctx.lineTo(cx - 12, 72); ctx.lineTo(cx - 25, 72);
        ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#17191e";
        roundedRect(ctx, cx - 28, 74, 56, 34, 8); ctx.fill();
        if (player) {
          ctx.fillStyle = "#f5f5fa";
          ctx.fillRect(cx - 9, 76, 6, 30);
          ctx.fillRect(cx + 3, 76, 6, 30);
        }
        ctx.fillStyle = "#141e2e";
        ctx.beginPath();
        ctx.moveTo(cx - 29, 108); ctx.lineTo(cx + 29, 108); ctx.lineTo(cx + 22, 126); ctx.lineTo(cx - 22, 126);
        ctx.closePath(); ctx.fill();
        ctx.fillStyle = body;
        roundedRect(ctx, cx - 24, 126, 48, 14, 5); ctx.fill();
      }
      ctx.fillStyle = "#fff8c8";
      roundedRect(ctx, cx - 30, 8, 14, 7, 3); ctx.fill();
      roundedRect(ctx, cx + 16, 8, 14, 7, 3); ctx.fill();
      ctx.fillStyle = "#ff3232";
      roundedRect(ctx, cx - 32, height - 14, 18, 7, 3); ctx.fill();
      roundedRect(ctx, cx + 14, height - 14, 18, 7, 3); ctx.fill();
      ctx.fillStyle = body;
      roundedRect(ctx, 2, 56, 10, 8, 3); ctx.fill();
      roundedRect(ctx, width - 12, 56, 10, 8, 3); ctx.fill();
      return canvas;
    },

    buildScenerySprites() {
      this.scenerySprites = {
        pine: [0.8, 1, 1.2].map(scale => this.makeScenerySprite("pine", scale)),
        round: [0.8, 1, 1.2].map(scale => this.makeScenerySprite("round", scale)),
        bush: [this.makeScenerySprite("bush", 1)],
        rock: [this.makeScenerySprite("rock", 1)],
        house: [this.makeScenerySprite("house", 1)]
      };
    },

    makeScenerySprite(kind, scale) {
      const base = kind === "pine" ? 124 : kind === "round" ? 116 : kind === "house" ? 190 : 70;
      const width = Math.ceil(base * scale + 40);
      const height = Math.ceil((kind === "house" ? 150 : kind === "pine" || kind === "round" ? base : 70) * scale + 40);
      const canvas = canvasOf(width, height);
      const ctx = canvas.getContext("2d");
      const cx = width / 2;
      const cy = height / 2;
      ctx.fillStyle = "rgba(0,0,0,0.35)";
      ctx.beginPath();
      ctx.ellipse(cx + 12, cy + 14, base * 0.42, base * 0.17, 0, 0, TAU);
      ctx.fill();
      ctx.save();
      ctx.translate(cx - base / 2, cy - base / 2);
      ctx.scale(scale, scale);
      if (kind === "pine") {
        ctx.fillStyle = "#5b3e28";
        ctx.fillRect(base / 2 - 7, base * 0.55, 14, base * 0.38);
        const colors = ["#124e2c", "#186034", "#1e743e", "#288848", "#3aa058", "#5aba70"];
        for (let layer = 0; layer < colors.length; layer++) {
          const radius = base * 0.48 * (1 - layer * 0.13);
          for (let point = 0; point < 10; point++) {
            const angle = point * TAU / 10 + layer * 0.3;
            ctx.fillStyle = colors[layer];
            ctx.beginPath();
            ctx.arc(base / 2 + Math.cos(angle) * radius * 0.55,
              base / 2 + Math.sin(angle) * radius * 0.55, radius * 0.48, 0, TAU);
            ctx.fill();
          }
        }
        ctx.fillStyle = "#78d686";
        ctx.beginPath(); ctx.arc(base / 2 - 6, base / 2 - 6, 8, 0, TAU); ctx.fill();
      } else if (kind === "round") {
        for (const leaf of [
          [0, 0, 0.56, "#186432"], [-0.28, 0.15, 0.36, "#1e7038"],
          [0.3, 0.2, 0.34, "#1c6a36"], [-0.1, -0.24, 0.31, "#2c8c46"],
          [0.2, -0.05, 0.23, "#3ca056"], [-0.28, -0.22, 0.16, "#6ec878"]
        ]) {
          ctx.fillStyle = leaf[3];
          ctx.beginPath();
          ctx.arc(base / 2 + leaf[0] * base * 0.55, base / 2 + leaf[1] * base * 0.55, leaf[2] * base * 0.45, 0, TAU);
          ctx.fill();
        }
      } else if (kind === "bush") {
        for (const leaf of [[22, 34, 18], [42, 32, 20], [32, 22, 15], [46, 40, 14]]) {
          ctx.fillStyle = "#287c40";
          ctx.beginPath(); ctx.arc(leaf[0], leaf[1], leaf[2], 0, TAU); ctx.fill();
        }
        ctx.fillStyle = "#f05a78";
        for (const flower of [[24, 24], [40, 34], [34, 18]]) {
          ctx.beginPath(); ctx.arc(flower[0], flower[1], 3, 0, TAU); ctx.fill();
        }
      } else if (kind === "rock") {
        ctx.fillStyle = "#6e7076";
        ctx.beginPath();
        ctx.moveTo(6, 32); ctx.lineTo(16, 10); ctx.lineTo(38, 4); ctx.lineTo(58, 18);
        ctx.lineTo(60, 38); ctx.lineTo(36, 48); ctx.lineTo(14, 46); ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#96989e";
        ctx.beginPath();
        ctx.moveTo(16, 10); ctx.lineTo(38, 4); ctx.lineTo(46, 20); ctx.lineTo(28, 26); ctx.lineTo(10, 28);
        ctx.closePath(); ctx.fill();
      } else {
        ctx.fillStyle = "#963c32";
        roundedRect(ctx, 0, 0, 190, 150, 6); ctx.fill();
        ctx.fillStyle = "#be5040";
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(190, 0); ctx.lineTo(95, 75); ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#782e28";
        ctx.beginPath(); ctx.moveTo(0, 150); ctx.lineTo(190, 150); ctx.lineTo(95, 75); ctx.closePath(); ctx.fill();
        ctx.strokeStyle = "#6e2824";
        for (let y = 19; y < 150; y += 19) {
          ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(190, y); ctx.stroke();
        }
        ctx.fillStyle = "#28282c";
        ctx.fillRect(140, 22, 22, 22);
      }
      ctx.restore();
      return canvas;
    },

    buildVignette() {
      this.vignette = canvasOf(W, H);
      const ctx = this.vignette.getContext("2d");
      const gradient = ctx.createRadialGradient(W / 2, H / 2, H * 0.2, W / 2, H / 2, H * 0.8);
      gradient.addColorStop(0, "rgba(0,0,0,0)");
      gradient.addColorStop(0.55, "rgba(0,0,0,0.02)");
      gradient.addColorStop(1, "rgba(0,0,0,0.58)");
      ctx.fillStyle = gradient;
      ctx.fillRect(0, 0, W, H);
    },

    makeWeather() {
      this.rain = Array.from({ length: 130 }, () => ({
        x: random(0, W), y: random(0, H), speed: random(14, 26)
      }));
      this.speedLines = Array.from({ length: 20 }, () => ({
        x: this.randomSideX(), y: random(0, H), length: random(40, 120)
      }));
      this.ash = Array.from({ length: 60 }, () => ({
        x: random(0, W), y: random(0, H), speed: random(0.4, 1.2),
        phase: random(0, TAU), size: random(1.5, 4)
      }));
      this.gameOverDrops = Array.from({ length: 40 }, () => ({
        x: random(0, W), y: random(0, H), speed: random(9, 14)
      }));
    },

    randomSideX() {
      return Math.random() < 0.5
        ? random(20, ROAD_L - 30)
        : random(ROAD_R + 30, W - 20);
    },

    prefillScenery() {
      for (let y = -160; y < H + 160; y += 120) this.addScenery(y);
    },

    addScenery(y) {
      for (const side of [-1, 1]) {
        if (Math.random() >= 0.65) continue;
        const kind = sceneryKinds[Math.floor(Math.random() * sceneryKinds.length)];
        const sprites = this.scenerySprites[kind];
        const sprite = sprites[Math.floor(Math.random() * sprites.length)];
        const half = sprite.width / 2;
        const zoneLeft = side < 0 ? 10 + half : ROAD_R + SHOULDER + 14 + half;
        const zoneRight = side < 0 ? ROAD_L - SHOULDER - 14 - half : W - 10 - half;
        if (zoneRight <= zoneLeft) continue;
        this.scenery.push({
          x: random(zoneLeft, zoneRight), y: y + random(-30, 30),
          sprite, phase: random(0, TAU)
        });
      }
    },

    spawnTraffic() {
      const recent = new Set(this.traffic.filter(car => car.y < 380).map(car => car.lane));
      let lanes = [0, 1, 2];
      if (recent.size >= 2) lanes = [...recent];
      const lane = lanes[Math.floor(Math.random() * lanes.length)];
      const truck = this.level >= 2 && Math.random() < 0.16;
      const name = truck
        ? `truck${Math.floor(Math.random() * 4)}`
        : `car${Math.floor(Math.random() * CAR_COLORS.length)}`;
      const width = truck ? 90 : CAR_W;
      const height = truck ? 250 : CAR_H;
      this.traffic.push({
        lane, x: laneCenter(lane), y: -height,
        speed: truck ? random(3, 5) : random(3.5, 7),
        name, width, height, passed: false,
        weaver: !truck && this.level >= 3 && Math.random() < 0.3,
        blink: 0, targetX: laneCenter(lane), tilt: 0, wait: random(700, 1800)
      });
    },

    updateWorld(dt, step, playing, spawnTraffic = true) {
      const frame = dt / 16.667;
      this.world += step;
      this.lampPhase = (this.lampPhase + step) % 320;
      if (this.themeMix < 1) this.themeMix = Math.min(1, this.themeMix + dt / 2500);
      this.sceneryAccumulator += step;
      if (this.sceneryAccumulator >= 120) {
        this.sceneryAccumulator = 0;
        this.addScenery(-150);
      }
      for (const item of this.scenery) item.y += step;
      this.scenery = this.scenery.filter(item => item.y < H + 200);

      if (spawnTraffic) {
        this.spawnAccumulator += step;
        const gap = playing ? Math.max(430, 950 - this.level * 55) : 700;
        if (this.spawnAccumulator >= gap) {
          this.spawnAccumulator = 0;
          this.spawnTraffic();
        }
      }

      for (const car of this.traffic) {
        car.y += (this.speed - car.speed) * frame;
        car.tilt *= 0.9;
        if (car.weaver && car.y > 60) {
          car.wait -= dt;
          if (car.blink > 0) {
            car.blink -= dt;
            if (car.blink <= 0) car.targetX = laneCenter(car.lane);
          } else if (Math.abs(car.x - car.targetX) < 2 && car.wait <= 0 && car.y < 360) {
            const nextLane = car.lane + (Math.random() < 0.5 ? -1 : 1);
            const blocked = this.traffic.some(other =>
              other !== car && other.lane === nextLane && Math.abs(other.y - car.y) < 330
            );
            if (nextLane >= 0 && nextLane <= 2 && !blocked) {
              car.lane = nextLane;
              car.blink = 800;
              car.wait = random(1800, 3200);
              car.targetX = car.x;
            }
          }
        }
        if (car.blink <= 0 && Math.abs(car.x - laneCenter(car.lane)) > 1) {
          car.targetX = laneCenter(car.lane);
        }
        if (car.targetX !== car.x) {
          const oldX = car.x;
          car.x += clamp(car.targetX - car.x, -3.2 * frame, 3.2 * frame);
          car.tilt = clamp((oldX - car.x) * 5, -9, 9);
        }
      }
      this.traffic = this.traffic.filter(car => car.y < H + 300);
      for (const skid of this.skids) skid.y += step;
      this.skids = this.skids.filter(skid => skid.y < H + 20);
    },

    spawnParticles(x, y, count, colors, options = {}) {
      const speed = options.speed || [2, 8];
      const life = options.life || [400, 900];
      const size = options.size || [3, 8];
      for (let i = 0; i < count; i++) {
        const angle = random(0, TAU);
        const velocity = random(speed[0], speed[1]);
        const duration = random(life[0], life[1]);
        this.particles.push({
          x, y, vx: Math.cos(angle) * velocity, vy: Math.sin(angle) * velocity,
          life: duration, total: duration,
          color: colors[Math.floor(Math.random() * colors.length)],
          size: random(size[0], size[1]), gravity: options.gravity || 0,
          kind: options.kind || 0
        });
      }
      if (this.particles.length > 260) this.particles.splice(0, this.particles.length - 260);
    },

    updateParticles(dt, scroll) {
      const frame = dt / 16.667;
      for (const particle of this.particles) {
        particle.x += particle.vx * frame;
        particle.y += (particle.vy + scroll * (particle.kind === 1 ? 0.6 : 0)) * frame;
        particle.vy += particle.gravity * frame;
        particle.life -= dt;
      }
      this.particles = this.particles.filter(particle => particle.life > 0);
      for (const popup of this.popups) {
        popup.y -= 0.9 * frame;
        popup.life -= dt;
      }
      this.popups = this.popups.filter(popup => popup.life > 0);
    },

    reportScore(points, hitX = 0.49) {
      if (points > 0 && this.scoreCallback) this.scoreCallback(points, hitX);
    },

    updatePlaying(dt, inputs) {
      const frame = dt / 16.667;
      const pointerPoints = (inputs || []).filter(point => Number.isFinite(point.x));
      const oldX = this.playerX;
      const direction =
        (this.keys.has("arrowright") || this.keys.has("d") ? 1 : 0) -
        (this.keys.has("arrowleft") || this.keys.has("a") ? 1 : 0);
      if (pointerPoints.length) {
        const meanX = pointerPoints.reduce((sum, point) => sum + point.x, 0) / pointerPoints.length;
        this.pointerTargetX = clamp((meanX * this.viewportWidth - this.offsetX) / this.scale, 0, W);
        this.mouseActive = true;
      }
      if (direction) {
        this.mouseActive = false;
        this.playerX += direction * 13 * frame;
      } else if (this.mouseActive) {
        this.playerX += (this.pointerTargetX - this.playerX) * (1 - Math.pow(1 - 0.3, frame));
      }
      this.playerX = clamp(this.playerX, ROAD_L + 38, ROAD_R - 38);
      const velocity = (this.playerX - oldX) / Math.max(frame, 0.01);
      this.steer += (clamp(-velocity * 1.1, -14, 14) - this.steer) * 0.25;

      const oldLevel = this.level;
      this.level = 1 + Math.floor(this.distance / LEVEL_DISTANCE);
      this.speed = Math.min(MAX_SPEED, BASE_SPEED + (this.level - 1) * SPEED_STEP);
      if (this.level > oldLevel) {
        this.banner = 2200;
        this.playEffect("level");
        const nextTheme = Math.floor((this.level - 1) / 2) % THEMES.length;
        if (nextTheme !== this.themeCurrent) {
          this.themePrevious = this.themeCurrent;
          this.themeCurrent = nextTheme;
          this.themeMix = 0;
        }
      }

      const step = this.speed * frame;
      this.distance += step / 12;
      const oldScore = Math.floor(this.score);
      this.score += step / 24;
      const earned = Math.floor(this.score) - oldScore;
      if (earned > 0) this.reportScore(earned);
      this.updateWorld(dt, step, true);
      this.invincible = Math.max(0, this.invincible - dt);
      this.spinTime = Math.max(0, this.spinTime - dt);
      this.flash = Math.max(0, this.flash - dt / 500);
      this.banner = Math.max(0, this.banner - dt);

      for (const car of [...this.traffic]) {
        const dx = Math.abs(car.x - this.playerX);
        const dy = Math.abs(car.y - PLAYER_Y);
        if (this.invincible <= 0 &&
            dx < car.width / 2 + HALF_PLAYER_W - 8 &&
            dy < car.height / 2 + HALF_PLAYER_H - 10) {
          this.traffic = this.traffic.filter(other => other !== car);
          this.hit();
          if (this.stage !== "PLAYING") return;
          continue;
        }
        if (!car.passed && car.y > PLAYER_Y + car.height / 2) {
          car.passed = true;
          if (dx < 125 && this.invincible <= 0) {
            this.score += 25;
            this.reportScore(25);
            this.playEffect("near");
            this.popups.push({ text: "NEAR MISS +25", x: this.playerX, y: PLAYER_Y - 110, life: 1100, color: "#3cdcffff" });
            this.spawnParticles(this.playerX + (car.x - this.playerX) * 0.4, PLAYER_Y - 10, 10,
              ["#3cdcffff", "#ffffff"], { speed: [1, 5], life: [250, 500], size: [2, 4], kind: 2 });
          }
        }
      }

      this.puffTimer -= dt;
      if (this.puffTimer <= 0) {
        this.puffTimer = 70;
        const hardSteer = Math.abs(velocity) > 6;
        for (const offset of [-22, 22]) {
          this.spawnParticles(this.playerX + offset, PLAYER_Y + 68, 1, ["#d6d8e0", "#b4b8c4"],
            { speed: [0.1, 0.6], life: [350, hardSteer ? 750 : 520], size: [8, 14], kind: 1 });
          if (hardSteer && !this.lowFx) this.skids.push({ x: this.playerX + offset, y: PLAYER_Y + 52 });
        }
      }
      if (this.skids.length > 160) this.skids.splice(0, this.skids.length - 160);
    },

    hit() {
      this.lives--;
      this.shake = 24;
      this.flash = 1;
      this.spinTime = 700;
      this.playEffect("crash");
      this.spawnParticles(this.playerX, PLAYER_Y - 20, 26, ["#ff8c14", "#ffdc14", "#f53737"],
        { speed: [2, 10], life: [400, 900], size: [5, 11], gravity: 0.05, kind: 2 });
      this.spawnParticles(this.playerX, PLAYER_Y - 20, 18, ["#46464e", "#787882", "#ffffff"],
        { speed: [2, 9], life: [500, 1100], size: [3, 7], gravity: 0.22 });
      this.spawnParticles(this.playerX, PLAYER_Y - 20, 8, ["#3c3c42", "#96969e"],
        { speed: [0.5, 2.5], life: [700, 1400], size: [14, 26], kind: 1 });
      if (this.lives <= 0) {
        this.stage = "GAME_OVER";
        this.gameOverTime = 0;
        const score = Math.floor(this.score);
        this.newBest = score > this.highScore;
        this.highScore = Math.max(this.highScore, score);
        this.syncAudio();
      } else {
        this.invincible = 2000;
      }
    },

    update(ctx, width, height, inputs, addScore, level, endGame) {
      if (!this.active) return;
      const now = performance.now();
      const dt = Math.min(50, Math.max(0, now - this.lastFrame));
      this.lastFrame = now;
      this.elapsed += dt;
      this.viewportWidth = width;
      const scale = Math.min(width / W, height / H);
      const offsetX = (width - W * scale) / 2;
      const offsetY = (height - H * scale) / 2;
      this.scale = scale;
      this.offsetX = offsetX;
      this.offsetY = offsetY;
      this.scoreCallback = addScore;
      this.endCallback = endGame;
      this.updateAudioMute();
      this.shake = Math.max(0, this.shake - dt * 0.05);

      if (this.stage === "PLAYING") {
        this.updateParticles(dt, this.speed);
        this.updatePlaying(dt, inputs);
        if (this.stage === "PLAYING") {
          this.drawFrame(ctx, width, height, offsetX, offsetY, scale, now, true);
          this.drawHud(ctx, width, height, offsetX, offsetY, scale);
        }
      }
      if (this.stage === "GAME_OVER") {
        const overTime = this.gameOverTime;
        const slow = Math.pow(clamp(1 - overTime / 1800, 0, 1), 2) * 0.5;
        this.updateParticles(dt * slow, this.speed * slow);
        this.updateWorld(dt * slow, this.speed * slow * dt / 16.667, false, false);
        this.drawFrame(ctx, width, height, offsetX, offsetY, scale, now, false);
        this.drawGameOver(ctx, width, height, offsetX, offsetY, scale, dt, now);
        this.gameOverTime += dt;
        if (this.gameOverTime >= 4400 && !this.finished) {
          this.finished = true;
          if (this.endCallback) this.endCallback();
        }
      }
    },

    updateAudioMute() {
      if (this.musicGain && this.audio) this.syncAudio();
    },

    drawFrame(ctx, width, height, offsetX, offsetY, scale, now, showPlayer) {
      ctx.save();
      ctx.fillStyle = "#246b36";
      ctx.fillRect(0, 0, width, height);
      ctx.translate(offsetX, offsetY);
      ctx.scale(scale, scale);
      if (this.shake > 0.5) {
        const amount = Math.floor(this.shake);
        ctx.translate(random(-amount, amount), random(-amount, amount));
      }
      this.drawScene(ctx, now, showPlayer);
      ctx.restore();
    },

    drawScene(ctx, now, showPlayer) {
      const themeA = THEMES[this.themePrevious];
      const themeB = THEMES[this.themeCurrent];
      const tint = themeA.tint.map((value, index) => lerp(value, themeB.tint[index], this.themeMix));
      const tintAlpha = lerp(themeA.alpha, themeB.alpha, this.themeMix);
      const glow = lerp(themeA.glow, themeB.glow, this.themeMix);
      const rain = lerp(themeA.rain, themeB.rain, this.themeMix);
      const offset = Math.floor(this.world) % H;

      ctx.drawImage(this.grassTexture, 0, offset - H);
      ctx.drawImage(this.grassTexture, 0, offset);
      const roadX = ROAD_L - SHOULDER;
      ctx.drawImage(this.roadTexture, roadX, offset - H);
      ctx.drawImage(this.roadTexture, roadX, offset);

      for (const skid of this.skids) {
        ctx.fillStyle = "#1c1c20";
        ctx.beginPath(); ctx.arc(skid.x, skid.y, 4, 0, TAU); ctx.fill();
      }
      for (const item of this.scenery) {
        const sway = Math.sin(now / 1000 * 1.3 + item.phase) * 1.2;
        ctx.drawImage(item.sprite, item.x - item.sprite.width / 2 + sway, item.y - item.sprite.height / 2);
      }
      this.drawLamps(ctx, glow > 0.3);
      for (const car of this.traffic) this.drawCar(ctx, car.name, car.x, car.y, car.tilt, 0, car.blink);
      if (showPlayer) {
        const blinking = this.invincible > 0 && Math.floor(now / 1000 * 12) % 2 === 0;
        if (!blinking) {
          const spin = this.spinTime > 0 ? this.spinTime / 700 * 360 : 0;
          this.drawCar(ctx, "player", this.playerX, PLAYER_Y, this.steer, spin, 0);
        }
      }
      this.drawParticles(ctx);

      if (tintAlpha > 3 && !this.lowFx) {
        ctx.fillStyle = `rgba(${Math.round(tint[0])},${Math.round(tint[1])},${Math.round(tint[2])},${tintAlpha / 255})`;
        ctx.fillRect(0, 0, W, H);
      }
      if (glow > 0.3) this.drawLights(ctx, glow, showPlayer);
      if (!this.lowFx) {
        const speedRatio = this.speed / MAX_SPEED;
        if (this.stage === "PLAYING" && speedRatio > 0.5) {
          for (const line of this.speedLines) {
            line.y += this.speed * 2.2;
            if (line.y > H + 140) {
              line.y = -140;
              line.x = this.randomSideX();
            }
            ctx.strokeStyle = "rgba(200,215,200,0.8)";
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(line.x, line.y);
            ctx.lineTo(line.x, line.y + line.length * speedRatio);
            ctx.stroke();
          }
        }
        if (rain > 0.05) this.drawRain(ctx, rain);
      }
      this.drawPopups(ctx);
      if (!this.lowFx) ctx.drawImage(this.vignette, 0, 0);
    },

    drawLamps(ctx, night) {
      ctx.lineWidth = 4;
      for (let index = -1; index < 4; index++) {
        const y = index * 320 + this.lampPhase;
        for (const [x, side] of [[ROAD_L - SHOULDER - 20, 1], [ROAD_R + SHOULDER + 20, -1]]) {
          ctx.strokeStyle = "#3c404a";
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + side * 18, y); ctx.stroke();
          ctx.fillStyle = "#5a5e68";
          ctx.beginPath(); ctx.arc(x, y, 7, 0, TAU); ctx.fill();
          ctx.fillStyle = night ? "#ffedaa" : "#bebeb4";
          ctx.beginPath(); ctx.arc(x + side * 18, y, 7, 0, TAU); ctx.fill();
        }
      }
    },

    drawCar(ctx, name, x, y, tilt = 0, spin = 0, blink = 0) {
      const sprite = this.carSprites[name];
      if (!sprite) return;
      const car = this.traffic.find(item => item.name === name && item.x === x && item.y === y);
      const side = car && laneCenter(car.lane) > car.x ? 1 : -1;
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate((tilt + spin) * Math.PI / 180);
      ctx.shadowColor = "rgba(0,0,0,0.48)";
      ctx.shadowBlur = 12;
      ctx.shadowOffsetX = 9;
      ctx.shadowOffsetY = 12;
      ctx.drawImage(sprite, -sprite.width / 2, -sprite.height / 2);
      ctx.restore();
      if (blink > 0 && Math.floor(blink / 120) % 2 === 0) {
        ctx.save();
        ctx.globalCompositeOperation = "lighter";
        for (const dy of [-sprite.height / 2 + 12, sprite.height / 2 - 12]) {
          const lx = x + side * (sprite.width / 2 - 6);
          ctx.fillStyle = "#ffaa14";
          ctx.shadowColor = "#ff960a";
          ctx.shadowBlur = 18;
          ctx.beginPath(); ctx.arc(lx, y + dy, 6, 0, TAU); ctx.fill();
        }
        ctx.restore();
      }
    },

    drawLights(ctx, glow, showPlayer) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      if (showPlayer) {
        const gradient = ctx.createLinearGradient(this.playerX, PLAYER_Y - 70, this.playerX, 20);
        gradient.addColorStop(0, `rgba(255,235,170,${0.04 * glow})`);
        gradient.addColorStop(1, `rgba(255,240,190,${0.28 * glow})`);
        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.moveTo(this.playerX - 160, 20);
        ctx.lineTo(this.playerX - 32, PLAYER_Y - 75);
        ctx.lineTo(this.playerX + 32, PLAYER_Y - 75);
        ctx.lineTo(this.playerX + 160, 20);
        ctx.closePath(); ctx.fill();
      }
      for (let index = -1; index < 4; index++) {
        const y = index * 320 + this.lampPhase;
        for (const [x, side] of [[ROAD_L - SHOULDER - 20, 1], [ROAD_R + SHOULDER + 20, -1]]) {
          const light = ctx.createRadialGradient(x + side * 18, y, 0, x + side * 18, y, 45);
          light.addColorStop(0, `rgba(255,210,110,${0.28 * glow})`);
          light.addColorStop(1, "rgba(255,210,110,0)");
          ctx.fillStyle = light; ctx.fillRect(x - 55, y - 55, 110, 110);
        }
      }
      for (const car of this.traffic) {
        for (const dx of [-22, 22]) {
          ctx.fillStyle = "rgba(180,35,28,0.4)";
          ctx.shadowColor = "#ff3228"; ctx.shadowBlur = 18;
          ctx.beginPath(); ctx.arc(car.x + dx, car.y + car.height / 2 - 6, 5, 0, TAU); ctx.fill();
          ctx.fillStyle = "rgba(210,190,130,0.25)";
          ctx.beginPath(); ctx.arc(car.x + dx, car.y - car.height / 2 + 6, 7, 0, TAU); ctx.fill();
        }
      }
      ctx.restore();
    },

    drawRain(ctx, strength) {
      const count = Math.floor(this.rain.length * strength);
      ctx.strokeStyle = "rgba(170,190,225,0.72)";
      ctx.lineWidth = 1;
      for (let index = 0; index < count; index++) {
        const drop = this.rain[index];
        drop.x -= 4;
        drop.y += drop.speed;
        if (drop.y > H || drop.x < 0) {
          drop.x = random(0, W + 100);
          drop.y = random(-80, 0);
        }
        ctx.beginPath(); ctx.moveTo(drop.x, drop.y); ctx.lineTo(drop.x + 4, drop.y - drop.speed * 0.9); ctx.stroke();
      }
    },

    drawParticles(ctx) {
      for (const particle of this.particles) {
        const life = particle.life / particle.total;
        ctx.save();
        ctx.globalAlpha = clamp(life, 0, 1);
        if (particle.kind === 1) {
          const radius = particle.size * (1.6 - 0.6 * life);
          const gradient = ctx.createRadialGradient(particle.x, particle.y, 0, particle.x, particle.y, radius);
          gradient.addColorStop(0, particle.color);
          gradient.addColorStop(1, "rgba(120,120,120,0)");
          ctx.fillStyle = gradient;
          ctx.beginPath(); ctx.arc(particle.x, particle.y, radius, 0, TAU); ctx.fill();
        } else {
          ctx.fillStyle = particle.color;
          if (particle.kind === 2) {
            ctx.shadowColor = particle.color;
            ctx.shadowBlur = 15;
          }
          ctx.beginPath(); ctx.arc(particle.x, particle.y, Math.max(1, particle.size * life), 0, TAU); ctx.fill();
        }
        ctx.restore();
      }
    },

    drawPopups(ctx) {
      for (const popup of this.popups) {
        drawText(ctx, popup.text, popup.x, popup.y, 22, popup.color,
          clamp(popup.life / 400, 0, 1));
      }
    },

    drawHud(ctx, width, height, offsetX, offsetY, scale) {
      ctx.save();
      ctx.translate(offsetX, offsetY);
      ctx.scale(scale, scale);
      const centerX = W - 120;
      const centerY = H - 110;
      const radius = 78;
      ctx.fillStyle = "#080e1e";
      ctx.beginPath(); ctx.arc(centerX, centerY, radius + 12, 0, TAU); ctx.fill();
      ctx.strokeStyle = "#286edc";
      ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(centerX, centerY, radius + 12, 0, TAU); ctx.stroke();
      const fraction = clamp((this.speed - BASE_SPEED + 2) / (MAX_SPEED - BASE_SPEED + 2), 0, 1);
      for (let index = 0; index < 28; index++) {
        const amount = index / 27;
        const angle = (225 - amount * 270) * Math.PI / 180;
        const on = amount <= fraction;
        ctx.strokeStyle = on ? mixColor([60, 220, 120], [255, 70, 60], amount) : "#323a50";
        ctx.lineWidth = 5;
        ctx.beginPath();
        ctx.moveTo(centerX + Math.cos(angle) * (radius - 14), centerY - Math.sin(angle) * (radius - 14));
        ctx.lineTo(centerX + Math.cos(angle) * radius, centerY - Math.sin(angle) * radius);
        ctx.stroke();
      }
      drawText(ctx, String(Math.floor(this.speed * 9)), centerX, centerY - 6, 34, "#ffffff");
      drawText(ctx, "km/h", centerX, centerY + 20, 15, "#8ca5cd", 1, false);
      if (this.banner > 0) {
        const alpha = clamp(Math.min(
          this.banner / 400,
          this.banner > 1800 ? (2200 - this.banner) / 300 : 1
        ), 0, 1);
        const bounce = Math.max(0, this.banner - 1900) * 0.08;
        drawText(ctx, `LEVEL ${this.level}`, W / 2, 235 - bounce, 78, "#ffffff", alpha);
        drawText(ctx, THEMES[this.themeCurrent].name, W / 2, 290, 40, "#ffdc14", alpha);
      }
      if (!this.musicOn) drawText(ctx, "MUSIC OFF  (N)", 105, H - 20, 16, "#aab9d2");
      if (this.flash > 0) {
        ctx.fillStyle = `rgba(120,10,10,${clamp(this.flash * 0.45, 0, 0.45)})`;
        ctx.fillRect(0, 0, W, H);
      }
      if (this.debug) {
        ctx.textAlign = "left";
        ctx.font = `16px ${FONT}`;
        ctx.fillStyle = "#ffffff";
        ctx.fillText(`SPEED ${this.speed.toFixed(1)}  LEVEL ${this.level}  CARS ${this.traffic.length}  FX ${this.particles.length}`, 24, 28);
      }
      ctx.restore();
    },

    drawGameOver(ctx, width, height, offsetX, offsetY, scale, dt, now) {
      const time = this.gameOverTime;
      ctx.save();
      ctx.translate(offsetX, offsetY);
      ctx.scale(scale, scale);
      const tintAlpha = Math.floor(175 * smooth((time - 300) / 2000));
      if (tintAlpha > 0) {
        ctx.fillStyle = `rgba(6,12,44,${tintAlpha / 255})`;
        ctx.fillRect(0, 0, W, H);
      }
      this.drawGloom(smooth((time - 800) / 2000), dt, now, ctx);
      this.drawDroopTitle(ctx, "GAME OVER", 640, 250, smooth((time - 1000) / 2600),
        now, 255 * clamp((time - 900) / 900, 0, 1));
      const scoreAlpha = clamp((time - 3000) / 800, 0, 1);
      const levelAlpha = clamp((time - 3400) / 800, 0, 1);
      const bestAlpha = clamp((time - 3800) / 800, 0, 1);
      if (scoreAlpha) drawText(ctx, `YOUR SCORE: ${Math.floor(this.score)}`, 640, 360, 48, "#ffdc14", scoreAlpha);
      if (levelAlpha) drawText(ctx, `LEVEL: ${this.level}`, 640, 435, 48, "#ffffff", levelAlpha);
      if (bestAlpha) {
        const label = this.newBest ? `NEW BEST SCORE: ${this.highScore}` : `BEST SCORE: ${this.highScore}`;
        drawText(ctx, label, 640, 510, 48, this.newBest ? "#3ccd5f" : "#ff8c14", bestAlpha);
      }
      ctx.restore();
    },

    drawGloom(strength, dt, now, ctx) {
      if (strength <= 0.01) return;
      const ashColor = mixColor([20, 30, 70], [205, 208, 220], strength);
      const rainColor = mixColor([20, 30, 70], [150, 175, 220], strength);
      for (const ash of this.ash) {
        ash.y += ash.speed * dt / 16.667;
        ash.x += Math.sin(now / 1000 * 0.8 + ash.phase) * 0.35;
        if (ash.y > H + 6) {
          ash.y = -6;
          ash.x = random(0, W);
        }
        ctx.fillStyle = ashColor;
        ctx.beginPath(); ctx.arc(ash.x, ash.y, Math.max(1, ash.size * 0.7), 0, TAU); ctx.fill();
      }
      ctx.strokeStyle = rainColor;
      ctx.lineWidth = 1;
      for (const drop of this.gameOverDrops) {
        drop.y += drop.speed * dt / 16.667;
        drop.x -= 1.2;
        if (drop.y > H || drop.x < 0) {
          drop.x = random(0, W + 60);
          drop.y = random(-60, 0);
        }
        ctx.beginPath(); ctx.moveTo(drop.x, drop.y); ctx.lineTo(drop.x + 1.5, drop.y - 14); ctx.stroke();
      }
    },

    drawDroopTitle(ctx, text, centerX, centerY, progress, now, alpha) {
      ctx.save();
      const size = 96;
      ctx.font = `${size}px ${FONT}`;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      const total = ctx.measureText(text).width;
      const angle = -8 * progress * Math.PI / 180;
      let x = centerX - total / 2;
      const color = mixColor([245, 55, 55], [120, 70, 92], progress * 0.7);
      for (let index = 0; index < text.length; index++) {
        const character = text[index];
        const width = ctx.measureText(character).width;
        if (character !== " ") {
          const dx = (x + width / 2 - centerX) * (1 + 0.05 * progress);
          const sag = progress * (6 + 16 * (((index * 37) % 7) / 6)) +
            Math.sin(now / 1000 * 1.1 + index) * 1.2 * progress;
          const jitter = progress < 0.35 ? random(-2, 2) * (1 - progress) : 0;
          const px = centerX + dx * Math.cos(angle) + jitter;
          const py = centerY + sag - dx * Math.sin(angle);
          const tilt = angle + progress * (((index * 53) % 11) - 5) * 1.6 * Math.PI / 180;
          ctx.save();
          ctx.translate(px, py);
          ctx.rotate(tilt);
          ctx.globalAlpha = Math.min(150, alpha) / 255;
          ctx.fillStyle = "#000000";
          ctx.fillText(character, 3, 4);
          ctx.globalAlpha = alpha / 255;
          ctx.fillStyle = color;
          ctx.fillText(character, 0, 0);
          ctx.restore();
        }
        x += width;
      }
      ctx.restore();
    }
  };

  return game;
})();
