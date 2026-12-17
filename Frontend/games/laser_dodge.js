window.FLOOR_GAMES = window.FLOOR_GAMES || {};
window.FLOOR_GAMES.laser_dodge = {
  id: "laser_dodge",
  title: "Laser Dodge",
  icon: "⚡",
  desc: "Avoid the sweeping red laser beams!",
  lasers: [],
  frame: 0,
  hitCooldown: 0,
  init() {
    this.lasers = [
      { pos: 0.2, dir: 1, speed: 0.0035, horizontal: true },
      { pos: 0.75, dir: -1, speed: 0.003, horizontal: false }
    ];
    this.frame = 0;
    this.hitCooldown = 0;
  },
  update(ctx, w, h, inputs, addScore, level) {
    this.frame++;
    if (this.hitCooldown > 0) this.hitCooldown--;

    // Survival points every half-second
    if (this.frame % 30 === 0 && inputs.length > 0) {
      for (const p of inputs) addScore(5, p.x);
    }

    const speedMult = 1 + (level - 1) * 0.25;

    for (const l of this.lasers) {
      l.pos += l.dir * l.speed * speedMult;
      if (l.pos > 0.92 || l.pos < 0.08) l.dir *= -1;

      ctx.strokeStyle = "#ef4444";
      ctx.shadowBlur = 15;
      ctx.shadowColor = "#ef4444";
      ctx.lineWidth = 8;
      ctx.beginPath();

      if (l.horizontal) {
        const y = l.pos * h;
        ctx.moveTo(0, y); ctx.lineTo(w, y);
        const hitP = inputs.find(p => Math.abs(p.y * h - y) < 22 + (window.FLOOR_TOUCH?.radiusPx(p, w, h) || 0));
        if (hitP && this.hitCooldown === 0) {
          window.SFX.laserHit();
          addScore(-15, hitP.x);
          this.hitCooldown = 25;
        }
      } else {
        const x = l.pos * w;
        ctx.moveTo(x, 0); ctx.lineTo(x, h);
        const hitP = inputs.find(p => Math.abs(p.x * w - x) < 22 + (window.FLOOR_TOUCH?.radiusPx(p, w, h) || 0));
        if (hitP && this.hitCooldown === 0) {
          window.SFX.laserHit();
          addScore(-15, hitP.x);
          this.hitCooldown = 25;
        }
      }
      ctx.stroke();
      ctx.shadowBlur = 0;
    }
  }
};