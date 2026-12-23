// Smooth Canvas screen transitions: fade, map_zoom onto a city, and circular iris wipe.

function easeInOut(t) {
  const c = Math.max(0, Math.min(1, t));
  return c * c * (3 - 2 * c);
}

function easeInQuad(t) {
  const c = Math.max(0, Math.min(1, t));
  return c * c;
}

export class TransitionManager {
  constructor() {
    this.active = false;
    this.kind = "fade";
    this.phase = "idle"; // "idle" | "out" | "in"
    this._timer = 0;
    this._outDur = 0.22;
    this._inDur = 0.22;
    this._onMidpoint = null;
    this._focus = null;
    this._snapshot = null;
  }

  get blocking() {
    return this.active && this.phase === "out";
  }

  start(kind, onMidpoint, { focus = null, sourceCanvas = null } = {}) {
    if (this.phase === "out") return;
    this.kind = kind;
    this.phase = "out";
    this.active = true;
    this._timer = 0;
    this._onMidpoint = onMidpoint;
    this._focus = focus;
    this._snapshot = null;

    if (kind === "map_zoom" && sourceCanvas) {
      const snap = document.createElement("canvas");
      snap.width = sourceCanvas.width;
      snap.height = sourceCanvas.height;
      snap.getContext("2d").drawImage(sourceCanvas, 0, 0);
      this._snapshot = snap;
    }

    if (kind === "map_zoom") {
      this._outDur = 0.5;
      this._inDur = 0.35;
    } else if (kind === "iris") {
      this._outDur = 0.44;
      this._inDur = 0.34;
    } else {
      this._outDur = 0.2;
      this._inDur = 0.22;
    }
  }

  update(dt) {
    if (!this.active) return;
    this._timer += Math.max(0, dt);
    if (this.phase === "out" && this._timer >= this._outDur) {
      this._timer = 0;
      this.phase = "in";
      const cb = this._onMidpoint;
      this._onMidpoint = null;
      if (cb) cb();
    } else if (this.phase === "in" && this._timer >= this._inDur) {
      this.active = false;
      this.phase = "idle";
      this._snapshot = null;
    }
  }

  draw(ctx, w, h) {
    if (!this.active) return;
    const fx = this._focus ? this._focus.x : w / 2;
    const fy = this._focus ? this._focus.y : h / 2;
    const p = this.phase === "out"
      ? Math.min(1, this._timer / Math.max(0.01, this._outDur))
      : Math.min(1, this._timer / Math.max(0.01, this._inDur));

    if (this.kind === "map_zoom" && this.phase === "out" && this._snapshot) {
      const e = easeInQuad(p);
      const zoom = 1 + e * 2.0;
      const cw = w / zoom;
      const ch = h / zoom;
      const cx = w / 2 + (fx - w / 2) * Math.min(1, e * 1.4);
      const cy = h / 2 + (fy - h / 2) * Math.min(1, e * 1.4);
      const sx = Math.max(0, Math.min(w - cw, cx - cw / 2)) * (this._snapshot.width / w);
      const sy = Math.max(0, Math.min(h - ch, cy - ch / 2)) * (this._snapshot.height / h);
      const sw = cw * (this._snapshot.width / w);
      const sh = ch * (this._snapshot.height / h);
      ctx.drawImage(this._snapshot, sx, sy, sw, sh, 0, 0, w, h);
      const alpha = Math.max(0, (p - 0.15) / 0.85);
      if (alpha > 0) {
        ctx.fillStyle = `rgba(8,10,18,${alpha})`;
        ctx.fillRect(0, 0, w, h);
      }
      return;
    }

    if (this.kind === "iris") {
      const maxR = Math.hypot(Math.max(fx, w - fx), Math.max(fy, h - fy)) + 20;
      const radius = this.phase === "out"
        ? maxR * (1 - easeInOut(p))
        : maxR * easeInOut(p);
      ctx.save();
      ctx.fillStyle = "#080a12";
      ctx.beginPath();
      ctx.rect(0, 0, w, h);
      if (radius > 0) {
        ctx.arc(fx, fy, radius, 0, Math.PI * 2, true);
      }
      ctx.fill("evenodd");
      ctx.restore();
      return;
    }

    const alpha = this.phase === "out" ? easeInOut(p) : 1 - easeInOut(p);
    if (alpha > 0) {
      ctx.fillStyle = `rgba(8,10,18,${alpha})`;
      ctx.fillRect(0, 0, w, h);
    }
  }
}
