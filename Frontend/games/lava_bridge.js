window.FLOOR_GAMES = window.FLOOR_GAMES || {};

window.FLOOR_GAMES.lava_bridge = {
  id: "lava_bridge",
  title: "Lava Bridge",
  icon: "🌋",
  desc: "Memorize the safe slabs and cross the lava bridge",
  selfManaged: true,
  requiresPlayerSetup: true,

  init() {
    const floorContainer = document.getElementById("floor-container");
    if (!floorContainer) {
      throw new Error("Cannot start Lava Bridge without the floor container.");
    }

    const source = document.getElementById("lava-bridge-document");
    if (!source) {
      throw new Error("Cannot start Lava Bridge without its embedded game document.");
    }

    const frame = document.createElement("iframe");
    frame.title = "Lava Bridge";
    frame.srcdoc = source.textContent.replace(/<\\\/script>/gi, "</script>");
    frame.allow = "autoplay; fullscreen";
    frame.style.position = "absolute";
    frame.style.inset = "0";
    frame.style.width = "100%";
    frame.style.height = "100%";
    frame.style.border = "0";
    frame.style.zIndex = "5";

    this.frame = frame;
    this.floorContainer = floorContainer;
    floorContainer.appendChild(frame);
  },

  update(_ctx, _width, _height, inputs) {
    const frame = this.frame;
    const frameWindow = frame?.contentWindow;
    if (!frameWindow || typeof frameWindow.setFloorPoints !== "function") return;

    const frameDocument = frameWindow.document;
    const stage = frameDocument.getElementById("stage");
    if (!stage) return;

    const floorRect = this.floorContainer.getBoundingClientRect();
    const frameRect = frame.getBoundingClientRect();
    const stageRect = stage.getBoundingClientRect();
    // The supplied game letterboxes its stage, so convert inputs into stage-local CSS pixels.
    const points = (inputs || [])
      .filter(point => Number.isFinite(point.x) && Number.isFinite(point.y))
      .map(point => ({
        x: floorRect.left + point.x * floorRect.width - frameRect.left - stageRect.left,
        y: floorRect.top + point.y * floorRect.height - frameRect.top - stageRect.top,
        radius: (Number(point.hitRadius) || 0) * Math.min(floorRect.width, floorRect.height)
      }));

    frameWindow.setFloorPoints(points);
  },

  stop() {
    this.frame?.remove();
    this.frame = null;
    this.floorContainer = null;
  }
};
