window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.football_kick = {
  id: "football_kick",
  title: "Football Kick",
  icon: "⚽",
  desc: "Kick the ball into the glowing goal!",
  ball: null,
  footTracks: [],
  trail: [],
  particles: [],
  lastUpdate: 0,
  elapsed: 0,
  lastTouchX: null,
  kickCooldown: 0,
  goalTimer: 0,
  goalFlash: 0,
  goalText: "",
  goalColor: "#38bdf8",
  kickFlash: 0,

  init() {
    this.ball = null;
    this.footTracks = [];
    this.trail = [];
    this.particles = [];
    this.lastUpdate = 0;
    this.elapsed = 0;
    this.lastTouchX = null;
    this.kickCooldown = 0;
    this.goalTimer = 0;
    this.goalFlash = 0;
    this.goalText = "";
    this.goalColor = "#38bdf8";
    this.kickFlash = 0;
  },

  update(ctx, w, h, inputs, addScore, level = 1) {
    const now = performance.now() / 1000;
    const dt = this.lastUpdate
      ? Math.min(0.05, Math.max(1 / 240, now - this.lastUpdate))
      : 1 / 60;
    this.lastUpdate = now;
    this.elapsed += dt;
    this.kickCooldown = Math.max(0, this.kickCooldown - dt);

    const field = this.getField(w, h, level);
    if (!this.ball) this.resetBall(field);
    this.ball.r = field.ballRadius;
    this.drawPitch(ctx, w, h, field);

    if (this.goalTimer > 0) {
      this.goalTimer = Math.max(0, this.goalTimer - dt);
      this.stepPhysics(field, dt, 3);
      if (this.goalTimer === 0) this.resetBall(field);
    } else {
      const tracks = this.updateFootTracks(inputs, field, dt, w, h);
      this.kickBall(tracks, field, dt);
      this.stepPhysics(field, dt);

      const side = this.goalSide(field);
      if (side) this.scoreGoal(side, field, addScore);
    }

    this.updateEffects(dt, field);
    this.drawTrail(ctx, field);
    this.drawBall(ctx, field);
    this.drawParticles(ctx);
    this.drawGoalCelebration(ctx, w, h);
  },

  getField(w, h, level) {
    const scale = h / 1000;
    const pitch = {
      left: w * 0.0625,
      right: w * 0.9375,
      top: h * 0.105,
      bottom: h * 0.965
    };
    pitch.width = pitch.right - pitch.left;
    pitch.height = pitch.bottom - pitch.top;
    pitch.centerX = (pitch.left + pitch.right) / 2;
    pitch.centerY = (pitch.top + pitch.bottom) / 2;
    pitch.goalHeight = pitch.height * Math.max(0.15, 0.22 - (level - 1) * 0.008);
    pitch.goalTop = pitch.centerY - pitch.goalHeight / 2;
    pitch.goalBottom = pitch.centerY + pitch.goalHeight / 2;
    pitch.goalDepth = 90 * scale;
    pitch.ballRadius = 36 * scale;
    pitch.footRadius = 30 * scale;
    pitch.postRadius = 8 * scale;
    pitch.kickReach = pitch.ballRadius + pitch.footRadius;
    pitch.interactPadding = 70 * scale;
    pitch.maxFootSpeed = 3600 * scale;
    pitch.minKickSpeed = 420 * scale;
    pitch.maxBallSpeed = 2300 * scale;
    pitch.lineWidth = Math.max(1.5, 5 * scale);
    pitch.scale = scale;
    return pitch;
  },

  resetBall(field) {
    this.ball = {
      x: field.centerX,
      y: field.centerY,
      vx: 0,
      vy: 0,
      angle: 0,
      r: field.ballRadius
    };
    this.footTracks = [];
    this.trail = [];
    this.lastTouchX = null;
  },

  updateFootTracks(inputs, field, dt, w, h) {
    const ball = this.ball;
    const candidateRange = field.kickReach + field.interactPadding +
      field.maxFootSpeed * dt;
    const candidates = (Array.isArray(inputs) ? inputs : [])
      .filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y))
      .map((point) => ({
        x: point.x * w,
        y: point.y * h,
        ratioX: point.x,
        hitRadiusPx: window.FLOOR_TOUCH?.radiusPx(point, w, h) || 0
      }))
      .map((point) => ({
        ...point,
        distance: Math.hypot(ball.x - point.x, ball.y - point.y)
      }))
      .filter((point) => point.distance <= candidateRange + point.hitRadiusPx)
      .sort((a, b) => a.distance - b.distance)
      .slice(0, 32);

    const matched = new Set();
    const nextTracks = [];
    const maxTrackStep = Math.max(field.scale * 120, field.maxFootSpeed * dt * 1.5);

    for (const point of candidates) {
      let nearest = null;
      let nearestDistance = maxTrackStep;
      for (const track of this.footTracks) {
        if (matched.has(track)) continue;
        const distance = Math.hypot(point.x - track.x, point.y - track.y);
        if (distance < nearestDistance) {
          nearest = track;
          nearestDistance = distance;
        }
      }

      let vx = 0;
      let vy = 0;
      if (nearest) {
        matched.add(nearest);
        const rawVx = (point.x - nearest.x) / dt;
        const rawVy = (point.y - nearest.y) / dt;
        vx = nearest.vx * 0.25 + rawVx * 0.75;
        vy = nearest.vy * 0.25 + rawVy * 0.75;
      }

      const speed = Math.hypot(vx, vy);
      if (speed > field.maxFootSpeed) {
        const ratio = field.maxFootSpeed / speed;
        vx *= ratio;
        vy *= ratio;
      }
      nextTracks.push({
        x: point.x,
        y: point.y,
        ratioX: point.ratioX,
        vx,
        vy,
        cooldown: nearest ? nearest.cooldown : 0,
        hitRadiusPx: point.hitRadiusPx
      });
    }

    this.footTracks = nextTracks;
    return nextTracks;
  },

  kickBall(tracks, field, dt) {
    const ball = this.ball;
    for (const foot of tracks) {
      foot.cooldown = Math.max(0, foot.cooldown - dt);
      const dx = ball.x - foot.x;
      const dy = ball.y - foot.y;
      const distance = Math.hypot(dx, dy);
      const touchReach = field.kickReach + (foot.hitRadiusPx || 0);
      if (distance > touchReach + field.interactPadding) continue;

      const speed = Math.hypot(foot.vx, foot.vy);
      let nx;
      let ny;
      if (distance > 1e-3) {
        nx = dx / distance;
        ny = dy / distance;
      } else if (speed > 1) {
        nx = foot.vx / speed;
        ny = foot.vy / speed;
      } else {
        nx = foot.ratioX < 0.5 ? 1 : -1;
        ny = 0;
      }

      const approach = foot.vx * nx + foot.vy * ny;
      if (
        distance < touchReach &&
        speed >= field.minKickSpeed &&
        approach >= speed * 0.45 &&
        foot.cooldown === 0 &&
        this.kickCooldown === 0
      ) {
        let directionX = (foot.vx / speed) * 0.75 + nx * 0.25;
        let directionY = (foot.vy / speed) * 0.75 + ny * 0.25;
        const directionLength = Math.hypot(directionX, directionY) || 1;
        directionX /= directionLength;
        directionY /= directionLength;

        const power = Math.max(
          300 * field.scale,
          Math.min(field.maxBallSpeed, speed * 0.95 + 120 * field.scale)
        );
        ball.vx = directionX * power;
        ball.vy = directionY * power;
        ball.x = foot.x + nx * (field.kickReach + 1);
        ball.y = foot.y + ny * (field.kickReach + 1);
        foot.cooldown = 0.2;
        this.kickCooldown = 0.08;
        this.lastTouchX = foot.ratioX;
        this.kickFlash = 1;
        this.spawnParticles(
          foot.x + nx * field.footRadius,
          foot.y + ny * field.footRadius,
          foot.ratioX < 0.5 ? "#fb923c" : "#38bdf8",
          14,
          directionX,
          directionY
        );
        if (window.SFX && typeof window.SFX.kick === "function") {
          window.SFX.kick();
        }
        break;
      }

      if (distance < field.kickReach) {
        ball.x = foot.x + nx * field.kickReach;
        ball.y = foot.y + ny * field.kickReach;
        const relativeVelocity = ball.vx * nx + ball.vy * ny -
          foot.vx * nx - foot.vy * ny;
        if (relativeVelocity < 0) {
          ball.vx -= nx * relativeVelocity * 1.45;
          ball.vy -= ny * relativeVelocity * 1.45;
          this.lastTouchX = foot.ratioX;
        }
      }
    }
  },

  stepPhysics(field, dt, dragMultiplier = 1) {
    const ball = this.ball;
    const substeps = 4;
    const step = dt / substeps;
    for (let i = 0; i < substeps; i++) {
      ball.x += ball.vx * step;
      ball.y += ball.vy * step;
      this.resolvePosts(field);
      this.resolveBounds(field);
    }

    const speed = Math.hypot(ball.vx, ball.vy);
    if (speed > 0) {
      const nextSpeed = Math.max(0, speed - 90 * field.scale * dragMultiplier * dt) *
        Math.exp(-0.55 * dragMultiplier * dt);
      if (nextSpeed < 6 * field.scale) {
        ball.vx = 0;
        ball.vy = 0;
      } else {
        ball.vx *= nextSpeed / speed;
        ball.vy *= nextSpeed / speed;
      }
      const cappedSpeed = Math.hypot(ball.vx, ball.vy);
      if (cappedSpeed > field.maxBallSpeed) {
        const ratio = field.maxBallSpeed / cappedSpeed;
        ball.vx *= ratio;
        ball.vy *= ratio;
      }
    }

    ball.angle += ((ball.vx * 0.9 + ball.vy * 0.35) / ball.r) * 0.45 * dt;
  },

  resolvePosts(field) {
    const posts = [
      [field.left, field.goalTop],
      [field.left, field.goalBottom],
      [field.right, field.goalTop],
      [field.right, field.goalBottom]
    ];
    const ball = this.ball;
    const minimumDistance = field.ballRadius + field.postRadius;
    for (const [x, y] of posts) {
      let dx = ball.x - x;
      let dy = ball.y - y;
      const distance = Math.hypot(dx, dy);
      if (distance >= minimumDistance) continue;
      if (distance < 1e-3) {
        dx = 1;
        dy = 0;
      }
      const length = Math.hypot(dx, dy);
      const nx = dx / length;
      const ny = dy / length;
      ball.x = x + nx * minimumDistance;
      ball.y = y + ny * minimumDistance;
      const normalVelocity = ball.vx * nx + ball.vy * ny;
      if (normalVelocity < 0) {
        ball.vx -= nx * 1.6 * normalVelocity;
        ball.vy -= ny * 1.6 * normalVelocity;
      }
    }
  },

  resolveBounds(field) {
    const ball = this.ball;
    const radius = field.ballRadius;

    if (ball.y < field.top + radius) {
      ball.y = field.top + radius;
      if (ball.vy < 0) ball.vy = -ball.vy * 0.72;
    } else if (ball.y > field.bottom - radius) {
      ball.y = field.bottom - radius;
      if (ball.vy > 0) ball.vy = -ball.vy * 0.72;
    }

    this.resolveGoalEnd(field, true);
    this.resolveGoalEnd(field, false);
  },

  resolveGoalEnd(field, leftSide) {
    const ball = this.ball;
    const line = leftSide ? field.left : field.right;
    const direction = leftSide ? -1 : 1;
    const outsideDepth = (ball.x - line) * direction;
    const insideMouth = ball.y >= field.goalTop + ball.r &&
      ball.y <= field.goalBottom - ball.r;

    if (outsideDepth > 0 && insideMouth) {
      ball.vx *= 0.975;
      ball.vy *= 0.975;

      const netTop = field.goalTop + ball.r;
      const netBottom = field.goalBottom - ball.r;
      if (ball.y < netTop) {
        ball.y = netTop;
        if (ball.vy < 0) ball.vy = -ball.vy * 0.1;
      } else if (ball.y > netBottom) {
        ball.y = netBottom;
        if (ball.vy > 0) ball.vy = -ball.vy * 0.1;
      }

      const backWall = field.goalDepth - ball.r;
      if (outsideDepth > backWall) {
        ball.x = line + direction * backWall;
        if (ball.vx * direction > 0) ball.vx = -ball.vx * 0.1;
      }
      return;
    }

    if (!insideMouth && outsideDepth > -ball.r) {
      ball.x = line - direction * ball.r;
      if (ball.vx * direction > 0) ball.vx = -ball.vx * 0.72;
    }
  },

  goalSide(field) {
    const ball = this.ball;
    const insideMouth = ball.y >= field.goalTop + ball.r &&
      ball.y <= field.goalBottom - ball.r;
    if (!insideMouth) return null;
    if (ball.x + ball.r < field.left) return "left";
    if (ball.x - ball.r > field.right) return "right";
    return null;
  },

  scoreGoal(side, field, addScore) {
    const scorer = side === "left" ? 2 : 1;
    const ownGoal = this.lastTouchX !== null &&
      (side === "left" ? this.lastTouchX < 0.5 : this.lastTouchX >= 0.5);
    const color = side === "left" ? "#fb923c" : "#38bdf8";
    addScore(50, side === "left" ? 0.8 : 0.2);
    this.goalText = ownGoal
      ? `OWN GOAL - PLAYER ${scorer} SCORES!`
      : `PLAYER ${scorer} SCORES!`;
    this.goalColor = color;
    this.goalTimer = 2.2;
    this.goalFlash = 1;
    this.spawnParticles(
      side === "left" ? field.left - field.goalDepth / 2 : field.right + field.goalDepth / 2,
      field.centerY,
      color,
      64
    );
    if (window.SFX && typeof window.SFX.goal === "function") {
      window.SFX.goal();
    }
  },

  updateEffects(dt, field) {
    this.kickFlash = Math.max(0, this.kickFlash - dt * 3);
    this.goalFlash = Math.max(0, this.goalFlash - dt * 1.8);

    if (Math.hypot(this.ball.vx, this.ball.vy) > 80 * field.scale) {
      this.trail.unshift({ x: this.ball.x, y: this.ball.y, age: 0 });
      if (this.trail.length > 12) this.trail.pop();
    }
    for (const point of this.trail) point.age += dt * 1.8;
    this.trail = this.trail.filter((point) => point.age < 1);

    for (const particle of this.particles) {
      particle.age += dt;
      particle.x += particle.vx * dt;
      particle.y += particle.vy * dt;
      particle.vy += 260 * field.scale * dt;
    }
    this.particles = this.particles.filter((particle) => particle.age < particle.life);
  },

  drawPitch(ctx, w, h, field) {
    ctx.save();
    ctx.fillStyle = "#07150e";
    ctx.fillRect(0, 0, w, h);

    const grass = ctx.createLinearGradient(0, field.top, 0, field.bottom);
    grass.addColorStop(0, "#17623b");
    grass.addColorStop(0.5, "#23804a");
    grass.addColorStop(1, "#145a35");
    ctx.fillStyle = grass;
    ctx.fillRect(field.left, field.top, field.width, field.height);

    const stripeHeight = field.height / 12;
    for (let i = 0; i < 12; i += 1) {
      ctx.fillStyle = i % 2 === 0
        ? "rgba(190, 255, 195, 0.055)"
        : "rgba(0, 28, 12, 0.055)";
      ctx.fillRect(field.left, field.top + i * stripeHeight, field.width, stripeHeight);
    }

    this.drawGoalNet(ctx, field, true);
    this.drawGoalNet(ctx, field, false);

    const line = `rgba(239, 255, 242, 0.82)`;
    ctx.strokeStyle = line;
    ctx.fillStyle = line;
    ctx.lineWidth = field.lineWidth;
    ctx.shadowColor = "rgba(0, 15, 8, 0.6)";
    ctx.shadowBlur = 8 * field.scale;
    ctx.beginPath();
    ctx.moveTo(field.left, field.top);
    ctx.lineTo(field.right, field.top);
    ctx.moveTo(field.left, field.bottom);
    ctx.lineTo(field.right, field.bottom);
    ctx.moveTo(field.left, field.top);
    ctx.lineTo(field.left, field.goalTop);
    ctx.moveTo(field.left, field.goalBottom);
    ctx.lineTo(field.left, field.bottom);
    ctx.moveTo(field.right, field.top);
    ctx.lineTo(field.right, field.goalTop);
    ctx.moveTo(field.right, field.goalBottom);
    ctx.lineTo(field.right, field.bottom);
    ctx.moveTo(field.centerX, field.top);
    ctx.lineTo(field.centerX, field.bottom);
    ctx.stroke();
    ctx.shadowBlur = 0;

    ctx.beginPath();
    ctx.arc(field.centerX, field.centerY, field.height * 0.105, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(field.centerX, field.centerY, 5 * field.scale, 0, Math.PI * 2);
    ctx.fill();

    const penaltyDepth = field.width * 0.16;
    const penaltyHeight = field.height * 0.52;
    const goalAreaDepth = field.width * 0.055;
    const goalAreaHeight = field.height * 0.22;
    ctx.strokeRect(field.left, field.centerY - penaltyHeight / 2, penaltyDepth, penaltyHeight);
    ctx.strokeRect(field.right - penaltyDepth, field.centerY - penaltyHeight / 2, penaltyDepth, penaltyHeight);
    ctx.strokeRect(field.left, field.centerY - goalAreaHeight / 2, goalAreaDepth, goalAreaHeight);
    ctx.strokeRect(field.right - goalAreaDepth, field.centerY - goalAreaHeight / 2, goalAreaDepth, goalAreaHeight);

    ctx.beginPath();
    ctx.arc(field.left + field.width * 0.105, field.centerY, 5 * field.scale, 0, Math.PI * 2);
    ctx.arc(field.right - field.width * 0.105, field.centerY, 5 * field.scale, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  },

  drawGoalNet(ctx, field, leftSide) {
    const depth = field.goalDepth;
    const x = leftSide ? field.left - depth : field.right;
    const color = leftSide ? "#fb923c" : "#38bdf8";
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, field.goalTop, depth, field.goalHeight);
    ctx.clip();

    const net = ctx.createLinearGradient(x, field.goalTop, x + depth, field.goalBottom);
    net.addColorStop(0, "rgba(245, 255, 247, 0.13)");
    net.addColorStop(1, "rgba(4, 20, 12, 0.55)");
    ctx.fillStyle = net;
    ctx.fillRect(x, field.goalTop, depth, field.goalHeight);
    ctx.strokeStyle = "rgba(230, 255, 236, 0.45)";
    ctx.lineWidth = Math.max(1, field.scale * 2);
    for (let i = 1; i < 6; i += 1) {
      const nx = x + depth * i / 6;
      ctx.beginPath();
      ctx.moveTo(nx, field.goalTop);
      ctx.lineTo(nx, field.goalBottom);
      ctx.stroke();
    }
    for (let i = 1; i < 8; i += 1) {
      const ny = field.goalTop + field.goalHeight * i / 8;
      ctx.beginPath();
      ctx.moveTo(x, ny);
      ctx.lineTo(x + depth, ny);
      ctx.stroke();
    }
    ctx.restore();

    ctx.save();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = Math.max(3, field.scale * 8);
    ctx.shadowColor = color;
    ctx.shadowBlur = 18 * field.scale;
    const backX = leftSide ? x : x + depth;
    ctx.beginPath();
    ctx.moveTo(x, field.goalTop);
    ctx.lineTo(backX, field.goalTop);
    ctx.lineTo(backX, field.goalBottom);
    ctx.lineTo(x, field.goalBottom);
    ctx.stroke();
    for (const y of [field.goalTop, field.goalBottom]) {
      ctx.beginPath();
      ctx.arc(leftSide ? field.left : field.right, y, field.postRadius, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  },

  drawTrail(ctx, field) {
    ctx.save();
    for (let i = this.trail.length - 1; i >= 0; i -= 1) {
      const point = this.trail[i];
      const alpha = (1 - point.age) * 0.12;
      if (alpha <= 0) continue;
      ctx.globalAlpha = alpha;
      ctx.fillStyle = "#f4fff5";
      ctx.beginPath();
      ctx.arc(
        point.x,
        point.y,
        field.ballRadius * (1 - point.age * 0.65),
        0,
        Math.PI * 2
      );
      ctx.fill();
    }
    ctx.restore();
  },

  drawBall(ctx, field) {
    const ball = this.ball;
    const radius = ball.r;
    ctx.save();
    ctx.translate(ball.x, ball.y);
    ctx.rotate(ball.angle);

    ctx.fillStyle = "rgba(0, 14, 8, 0.45)";
    ctx.beginPath();
    ctx.ellipse(radius * 0.12, radius * 0.82, radius * 0.94, radius * 0.3, 0, 0, Math.PI * 2);
    ctx.fill();

    const gradient = ctx.createRadialGradient(
      -radius * 0.35, -radius * 0.38, radius * 0.1,
      0, 0, radius
    );
    gradient.addColorStop(0, "#ffffff");
    gradient.addColorStop(0.62, "#edf2ed");
    gradient.addColorStop(1, "#8b9990");
    ctx.fillStyle = gradient;
    ctx.beginPath();
    ctx.arc(0, 0, radius, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "#26352d";
    ctx.lineWidth = Math.max(2, field.scale * 3);
    ctx.stroke();

    ctx.fillStyle = "#17221c";
    for (let i = 0; i < 5; i += 1) {
      const angle = -Math.PI / 2 + i * Math.PI * 2 / 5;
      const x = Math.cos(angle) * radius * 0.34;
      const y = Math.sin(angle) * radius * 0.34;
      ctx.beginPath();
      ctx.arc(x, y, radius * 0.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(Math.cos(angle) * radius * 0.78, Math.sin(angle) * radius * 0.78);
      ctx.stroke();
    }

    ctx.fillStyle = "rgba(255,255,255,0.82)";
    ctx.beginPath();
    ctx.ellipse(-radius * 0.38, -radius * 0.42, radius * 0.2, radius * 0.11, -0.7, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    if (this.kickFlash > 0) {
      ctx.save();
      ctx.globalAlpha = this.kickFlash * 0.5;
      ctx.strokeStyle = "#fff4b8";
      ctx.lineWidth = 3 * field.scale;
      ctx.beginPath();
      ctx.arc(ball.x, ball.y, radius + (1 - this.kickFlash) * 22 * field.scale, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  },

  spawnParticles(x, y, color, count, directionX = 0, directionY = 0) {
    for (let i = 0; i < count; i += 1) {
      const angle = Math.random() * Math.PI * 2;
      const speed = 80 + Math.random() * 300;
      this.particles.push({
        x,
        y,
        vx: Math.cos(angle) * speed + directionX * 100,
        vy: Math.sin(angle) * speed + directionY * 100,
        age: 0,
        life: 0.45 + Math.random() * 0.8,
        color,
        size: 3 + Math.random() * 5
      });
    }
    if (this.particles.length > 180) this.particles.splice(0, this.particles.length - 180);
  },

  drawParticles(ctx) {
    ctx.save();
    for (const particle of this.particles) {
      ctx.globalAlpha = Math.max(0, 1 - particle.age / particle.life);
      ctx.fillStyle = particle.color;
      ctx.beginPath();
      ctx.arc(particle.x, particle.y, particle.size, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  },

  drawGoalCelebration(ctx, w, h) {
    if (this.goalTimer <= 0) return;
    const progress = 1 - this.goalTimer / 2.2;
    ctx.save();
    ctx.globalAlpha = this.goalFlash * 0.18;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, w, h);
    ctx.restore();

    ctx.save();
    window.FLOOR_GAMES_UI.drawDisplayText(
      ctx,
      "GOAL!",
      w / 2,
      h * 0.43,
      Math.min(w, h) * 0.12,
      this.goalColor
    );
    window.FLOOR_GAMES_UI.drawDisplayText(
      ctx,
      this.goalText,
      w / 2,
      h * 0.54,
      Math.min(w, h) * 0.035,
      this.goalColor
    );
    ctx.restore();
    this.goalFlash = Math.max(0, 1 - progress * 3);
  }
};
