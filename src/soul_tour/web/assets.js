// PNG asset library with minimalist NO PNG placeholders matching our Python spec.

function makePlaceholder(label, w, h, accent = "#e879f9", shape = "rect") {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");

  ctx.save();
  if (shape === "circle" || shape === "ellipse") {
    ctx.beginPath();
    ctx.ellipse(w / 2, h / 2, w / 2 - 2, h / 2 - 2, 0, 0, Math.PI * 2);
    ctx.clip();
  }

  const cell = Math.max(8, Math.floor(Math.min(w, h) / 6));
  for (let y = 0; y < h; y += cell) {
    for (let x = 0; x < w; x += cell) {
      const alt = ((Math.floor(x / cell) + Math.floor(y / cell)) % 2) === 0;
      ctx.fillStyle = alt ? "rgba(32,24,38,0.9)" : "rgba(162,28,175,0.75)";
      ctx.fillRect(x, y, cell, cell);
    }
  }
  ctx.strokeStyle = "rgba(255,255,255,0.35)";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(2, 2);
  ctx.lineTo(w - 2, h - 2);
  ctx.moveTo(w - 2, 2);
  ctx.lineTo(2, h - 2);
  ctx.stroke();
  ctx.restore();

  ctx.strokeStyle = accent;
  ctx.lineWidth = Math.max(2, Math.min(w, h) / 18);
  if (shape === "circle" || shape === "ellipse") {
    ctx.beginPath();
    ctx.ellipse(w / 2, h / 2, w / 2 - 2, h / 2 - 2, 0, 0, Math.PI * 2);
    ctx.stroke();
  } else {
    ctx.strokeRect(1, 1, w - 2, h - 2);
  }

  const fontSize = Math.max(10, Math.min(18, Math.floor(Math.min(w, h) / 5)));
  ctx.font = `bold ${fontSize}px Consolas, monospace`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  const short = label.length > 10 ? label.slice(0, 9) + "…" : label;
  const bw = Math.min(w - 6, Math.max(52, fontSize * 6));
  const bh = fontSize * 2.5;
  ctx.fillStyle = "rgba(10,10,18,0.88)";
  ctx.fillRect((w - bw) / 2, (h - bh) / 2, bw, bh);
  ctx.fillStyle = "#ffffff";
  ctx.fillText("NO PNG", w / 2, h / 2 - fontSize * 0.52);
  ctx.fillStyle = "#fef08a";
  ctx.fillText(short, w / 2, h / 2 + fontSize * 0.52);
  return c;
}

export class AssetBank {
  constructor() {
    this.cache = new Map();
    this.pending = new Set();
  }

  _loadImage(url, fallbackFactory) {
    if (this.cache.has(url)) return this.cache.get(url);
    const ph = fallbackFactory ? fallbackFactory() : null;
    this.cache.set(url, ph);
    if (!this.pending.has(url)) {
      this.pending.add(url);
      const img = new Image();
      img.onload = () => {
        this.cache.set(url, img);
        this.pending.delete(url);
      };
      img.onerror = () => {
        this.pending.delete(url);
      };
      img.src = url;
    }
    return ph;
  }

  sprite(name, w = 96, h = 96, accent = "#7dd3fc") {
    return this._loadImage(`/assets/sprites/${name}.png`, () =>
      makePlaceholder(name, w, h, accent, "rect")
    );
  }

  obstacle(name, shape = "rect", w = 96, h = 96, accent = "#94a3b8") {
    const key = `/assets/obstacles/${name}.png`;
    return this._loadImage(key, () => makePlaceholder(name, w, h, accent, shape));
  }

  background(name) {
    return this._loadImage(`/assets/backgrounds/${name}.png`, null);
  }

  frame(name) {
    return this._loadImage(`/assets/frames/${name}.png`, null);
  }

  iconUrl(itemId) {
    return `/assets/icons/${itemId}.png`;
  }

  iconCanvas(itemId, accent = "#5eead4") {
    return this._loadImage(`/assets/icons/${itemId}.png`, () =>
      makePlaceholder(itemId, 64, 64, accent, "rect")
    );
  }
}
