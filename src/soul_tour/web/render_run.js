// In-run Canvas renderer (arena, obstacles, entities, projectiles, boss death FX, hitbox debug).

import { drawRunHud } from "/static/render_hud.js";
import { spriteDims } from "/static/render_menus.js";

const CIRCLE_VISUAL_MULTS = {
  palm_tree: 8.8,
  street_lamp: 9.2,
  obelisk: 9.6,
  cherry_blossom: 7.4,
  bamboo_grove: 7.2,
  olive_tree: 7.2,
  marble_column: 7.6,
  cypress: 7.8,
  minaret_base: 16.5,
};

function drawBossDeathCinematic(client, ctx, w, h, zoom, toS, deathAnim) {
  const [bx, by] = toS(deathAnim.x, deathAnim.y);
  const t = deathAnim.t;
  const isOss = deathAnim.worldId === "mirror_ossuary";

  const rayAlpha = t < 2.05
    ? Math.min(0.85, (t / 1.4) * 0.85)
    : Math.max(0, 0.85 * (1 - (t - 2.05) / 0.55));
  if (rayAlpha > 0.01) {
    ctx.save();
    ctx.translate(bx, by);
    ctx.rotate(t * 0.9);
    const rayLen = Math.max(w, h) * 0.9;
    for (let i = 0; i < 10; i++) {
      ctx.save();
      ctx.rotate((Math.PI * 2 * i) / 10);
      const halfAng = 0.045 + 0.025 * Math.sin(t * 6 + i);
      ctx.fillStyle = i % 2 === 0
        ? `rgba(254, 240, 138, ${rayAlpha * 0.65})`
        : `rgba(125, 211, 252, ${rayAlpha * 0.48})`;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(Math.cos(-halfAng) * rayLen, Math.sin(-halfAng) * rayLen);
      ctx.lineTo(Math.cos(halfAng) * rayLen, Math.sin(halfAng) * rayLen);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }
    ctx.restore();
  }

  for (let i = 0; i < 4; i++) {
    const ringT = t - i * 0.42;
    if (ringT > 0 && ringT < 1.15) {
      const rp = ringT / 1.15;
      const rr = (22 + rp * 260) * zoom;
      ctx.save();
      ctx.strokeStyle = i % 2 === 0 ? "#fde047" : "#7dd3fc";
      ctx.globalAlpha = Math.max(0, 1 - rp);
      ctx.lineWidth = Math.max(2, 9 * (1 - rp));
      ctx.beginPath();
      ctx.arc(bx, by, rr, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
  }

  if (t < 2.05) {
    const vib = (2 + 12 * (t / 2.05)) * zoom * 0.35;
    const jx = (Math.random() - 0.5) * 2 * vib;
    const jy = (Math.random() - 0.5) * 2 * vib;
    const bossPhase = deathAnim.phase || 1;
    let sprName = `boss_${deathAnim.worldId}`;
    if (isOss) {
      if (bossPhase === 1) sprName = "death";
      else if (bossPhase === 2) sprName = "boss_mirror_ossuary_p2";
      else sprName = "boss_mirror_ossuary_p3";
    }
    const bossDim = (isOss ? (128 + (bossPhase - 1) * 14) : 68) * zoom * (1 + 0.18 * (t / 2.05));
    const bSpr = client.assets.sprite(sprName, 160, 160, "#fde047", Math.floor(t * 14) % 2);
    const [bw, bh] = spriteDims(bSpr, bossDim);
    ctx.save();
    ctx.globalAlpha = t > 1.3 ? Math.max(0.12, 1 - (t - 1.3) / 0.78) : (0.72 + 0.28 * Math.sin(t * 48));
    ctx.drawImage(bSpr, bx + jx - bw / 2, by + jy - bh / 2, bw, bh);
    ctx.restore();
  }

  for (const pt of deathAnim.particles) {
    if (t < pt.delay || pt.age > pt.life) continue;
    const [px, py] = toS(pt.x, pt.y);
    const alpha = Math.max(0, 1 - pt.age / pt.life);
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.fillStyle = pt.col;
    ctx.beginPath();
    ctx.arc(px, py, Math.max(2, pt.r * zoom * 0.55), 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
}

export function drawRun(client, ctx, w, h, run) {
  const deathAnim = client.bossDeathAnim && !client.bossDeathAnim.done ? client.bossDeathAnim : null;
  const baseZoom = Math.max(1.4, h / 340);
  let zoom = Math.max(0.7, baseZoom * (client.userZoomFactor || 1.0));
  if (deathAnim) {
    const pZoom = Math.min(1, deathAnim.t / 1.85);
    const ease = 1 - Math.pow(1 - pZoom, 3);
    zoom *= 1 + 0.34 * ease;
  }
  client.zoom = zoom;
  const viewW = w / zoom;
  const viewH = h / zoom;

  const me = run.players.find((p) => p.id === client.state.you_id) || run.players[0];
  const focus = (me && me.alive) ? me : (run.players.find((p) => p.alive) || me);
  const tileSize = Number(run.tile_size || 80);
  const margin = Number(run.border_margin ?? tileSize * 3);
  const totalMinX = -margin;
  const totalMaxX = run.arena_w + margin;
  const totalMinY = -margin;
  const totalMaxY = run.arena_h + margin;
  const totalW = totalMaxX - totalMinX;
  const totalH = totalMaxY - totalMinY;

  let focusX = focus.x;
  let focusY = focus.y;
  if (deathAnim) {
    const blend = Math.min(1, deathAnim.t / 0.75);
    focusX = focus.x + (deathAnim.x - focus.x) * blend;
    focusY = focus.y + (deathAnim.y - focus.y) * blend;
  }

  const camX = viewW >= totalW
    ? totalMinX + (totalW - viewW) / 2
    : Math.max(totalMinX, Math.min(totalMaxX - viewW, focusX - viewW / 2));
  const camY = viewH >= totalH
    ? totalMinY + (totalH - viewH) / 2
    : Math.max(totalMinY, Math.min(totalMaxY - viewH, focusY - viewH / 2));
  client.camX = camX;
  client.camY = camY;

  const toS = (wx, wy) => [(wx - camX) * zoom, (wy - camY) * zoom];

  let shakeX = 0, shakeY = 0;
  if (client.screenShake > 0) {
    const amp = Math.min(18, client.screenShake * 16);
    shakeX = (Math.random() - 0.5) * 2 * amp;
    shakeY = (Math.random() - 0.5) * 2 * amp;
  }
  ctx.save();
  ctx.translate(shakeX, shakeY);

  // Arena background
  const pal = run.palette || ["#224434", "#5ad49a", "#3a4250", "#fde68a"];
  ctx.fillStyle = run.world_id === "mirror_ossuary" ? "#030306" : "#0b1116";
  ctx.fillRect(0, 0, w, h);
  const arenaBg = client.assets.background(`${run.world_id}_arena`);
  if (arenaBg) {
    const [ox0, oy0] = toS(totalMinX, totalMinY);
    ctx.drawImage(arenaBg, ox0, oy0, totalW * zoom, totalH * zoom);
  } else {
    if (margin > 0) {
      const [ox0, oy0] = toS(totalMinX, totalMinY);
      ctx.fillStyle = run.world_id === "mirror_ossuary" ? "#0a0812" : "#121a20";
      ctx.fillRect(ox0, oy0, totalW * zoom, totalH * zoom);
      ctx.strokeStyle = "rgba(202, 166, 86, 0.16)";
      ctx.lineWidth = 1;
      for (let gx = totalMinX; gx <= totalMaxX; gx += tileSize) {
        const [sx] = toS(gx, 0);
        ctx.beginPath(); ctx.moveTo(sx, oy0); ctx.lineTo(sx, oy0 + totalH * zoom); ctx.stroke();
      }
      for (let gy = totalMinY; gy <= totalMaxY; gy += tileSize) {
        const [, sy] = toS(0, gy);
        ctx.beginPath(); ctx.moveTo(ox0, sy); ctx.lineTo(ox0 + totalW * zoom, sy); ctx.stroke();
      }
    }
    const [ax, ay] = toS(0, 0);
    ctx.fillStyle = pal[0] || "#224434";
    ctx.fillRect(ax, ay, run.arena_w * zoom, run.arena_h * zoom);
    ctx.strokeStyle = run.world_id === "mirror_ossuary" ? "rgba(226,232,240,0.18)" : "rgba(255,255,255,0.08)";
    ctx.lineWidth = 1;
    for (let gx = 0; gx <= run.arena_w; gx += tileSize) {
      const [sx] = toS(gx, 0);
      ctx.beginPath(); ctx.moveTo(sx, ay); ctx.lineTo(sx, ay + run.arena_h * zoom); ctx.stroke();
    }
    for (let gy = 0; gy <= run.arena_h; gy += tileSize) {
      const [, sy] = toS(0, gy);
      ctx.beginPath(); ctx.moveTo(ax, sy); ctx.lineTo(ax + run.arena_w * zoom, sy); ctx.stroke();
    }
    if (run.world_id === "mirror_ossuary") {
      for (const [lx, ly] of [[420, 360], [1180, 360], [420, 840], [1180, 840], [800, 600]]) {
        const [px, py] = toS(lx, ly);
        const g = ctx.createRadialGradient(px, py, 6, px, py, 95 * zoom);
        g.addColorStop(0, "rgba(255, 59, 92, 0.22)");
        g.addColorStop(0.5, "rgba(226, 232, 240, 0.08)");
        g.addColorStop(1, "rgba(7, 7, 12, 0)");
        ctx.fillStyle = g;
        ctx.beginPath(); ctx.arc(px, py, 95 * zoom, 0, Math.PI * 2); ctx.fill();
      }
    } else {
      ctx.fillStyle = pal[2] || "#3a4250";
      const [, ry] = toS(0, 598);
      ctx.fillRect(ax, ry, run.arena_w * zoom, 44 * zoom);
      const [rx] = toS(492, 0);
      ctx.fillRect(rx, ay, 44 * zoom, run.arena_h * zoom);
    }
    const hasLakeObs = (run.obstacles || []).some((o) => o.sprite === "lake");
    if (run.lake && !hasLakeObs) {
      const [lx, ly] = toS(run.lake.x, run.lake.y);
      ctx.strokeStyle = "#705c44";
      ctx.lineWidth = 14 * zoom;
      ctx.beginPath(); ctx.ellipse(lx, ly, (run.lake.rx + 28) * zoom, (run.lake.ry + 24) * zoom, 0, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#286c98";
      ctx.strokeStyle = "#7dd3fc";
      ctx.lineWidth = 3;
      ctx.beginPath(); ctx.ellipse(lx, ly, run.lake.rx * zoom, run.lake.ry * zoom, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    }
  }

  // LoL-style arena border
  const borderFrame = client.assets.frame(`${run.world_id}_border`) || client.assets.frame("arena_border");
  const [bx0, by0] = toS(0, 0);
  if (borderFrame) {
    ctx.drawImage(borderFrame, bx0, by0, run.arena_w * zoom, run.arena_h * zoom);
  } else {
    const bw = run.arena_w * zoom, bh = run.arena_h * zoom;
    ctx.strokeStyle = "#141a24"; ctx.lineWidth = 14; ctx.strokeRect(bx0, by0, bw, bh);
    ctx.strokeStyle = "#caa656"; ctx.lineWidth = 3; ctx.strokeRect(bx0 + 6, by0 + 6, bw - 12, bh - 12);
  }

  const drawObs = (o) => {
    if (o.sprite === "water_blocker") return;
    const vx = o.vis_w ? o.vis_x : o.x;
    const vy = o.vis_h ? o.vis_y : o.y;
    const vw = o.vis_w || o.w;
    const vh = o.vis_h || o.h;
    const vrx = o.vis_rx || o.rx;
    const vry = o.vis_ry || o.ry;
    const baseW = o.shape === "circle" ? o.r * 4 : o.shape === "ellipse" ? vrx * 4 : vw * 2;
    const baseH = o.shape === "circle" ? o.r * 4 : o.shape === "ellipse" ? vry * 4 : vh * 2;
    const spr = client.assets.obstacle(o.sprite, o.shape, baseW, baseH, o.color);
    const sw = spr?.naturalWidth || spr?.width || 1;
    const sh = spr?.naturalHeight || spr?.height || 1;
    const natRatio = sw / Math.max(1, sh);

    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    if (o.shape === "circle") {
      const [cx, cy] = toS(o.x, o.y);
      const mult = CIRCLE_VISUAL_MULTS[o.sprite] || 4.8;
      const targetH = o.r * mult * zoom;
      const [dw, dh] = spriteDims(spr, targetH);
      ctx.drawImage(spr, cx - dw / 2, cy + o.r * zoom - dh, dw, dh);
    } else if (o.shape === "ellipse") {
      const [cx, cy] = toS(o.vis_rx ? o.vis_x : o.x, o.vis_ry ? o.vis_y : o.y);
      const drawW = vrx * 2 * zoom;
      const drawH = vry * 2 * zoom;
      ctx.drawImage(spr, cx - drawW / 2, cy - drawH / 2, drawW, drawH);
    } else {
      const [ox, oy] = toS(vx, vy);
      const ow = vw * zoom, oh = vh * zoom;
      const boxRatio = ow / Math.max(1, oh);
      if (o.blocks_projectiles) {
        const minTileW = 190 * zoom;
        const minTileH = 175 * zoom;
        if (vw > 260 && boxRatio > natRatio * 1.55 && ow > minTileW * 1.45) {
          const cols = Math.max(2, Math.round(ow / Math.max(minTileW, oh * natRatio)));
          const tileW = ow / cols;
          const tileH = tileW / natRatio;
          const drawY = oy + oh - tileH;
          for (let i = 0; i < cols; i++) ctx.drawImage(spr, ox + i * tileW, drawY, tileW, tileH);
        } else if (vh > 250 && boxRatio < natRatio * 0.65 && oh > minTileH * 1.45) {
          const rows = Math.max(2, Math.round(oh / Math.max(minTileH, ow / natRatio)));
          const tileH = oh / rows;
          const tileW = tileH * natRatio;
          const drawX = ox + (ow - tileW) / 2;
          for (let i = 0; i < rows; i++) ctx.drawImage(spr, drawX, oy + i * tileH, tileW, tileH);
        } else {
          const drawW = ow;
          const drawH = drawW / natRatio;
          ctx.drawImage(spr, ox, oy + oh - drawH, drawW, drawH);
        }
      } else if (boxRatio > natRatio * 1.5) {
        const cols = Math.max(2, Math.round(boxRatio / natRatio));
        const tileW = ow / cols;
        for (let i = 0; i < cols; i++) ctx.drawImage(spr, ox + i * tileW, oy, tileW, oh);
      } else {
        ctx.drawImage(spr, ox, oy, ow, oh);
      }
    }
    ctx.restore();
  };

  for (const o of run.obstacles) if (!o.blocks_projectiles) drawObs(o);

  for (const dec of (run.decorations || [])) {
    const dw = Number(dec.w || tileSize);
    const dh = Number(dec.h || tileSize);
    const [dx, dy] = toS(dec.x, dec.y);
    const spr = client.assets.obstacle(dec.sprite || "tree", dec.shape || "rect", dw * 2, dh * 2, dec.color || "#64748b");
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    const rot = Number(dec.rotate || 0);
    if (rot) {
      ctx.translate(dx + (dw * zoom) / 2, dy + (dh * zoom) / 2);
      ctx.rotate((rot * Math.PI) / 180);
      const rw = (Math.abs(rot) % 180 === 90) ? dh * zoom : dw * zoom;
      const rh = (Math.abs(rot) % 180 === 90) ? dw * zoom : dh * zoom;
      ctx.drawImage(spr, -rw / 2, -rh / 2, rw, rh);
    } else {
      ctx.drawImage(spr, dx, dy, dw * zoom, dh * zoom);
    }
    ctx.restore();
  }

  for (const hz of (run.hazards || [])) {
    const [hx, hy] = toS(hz.x, hz.y);
    const r = Math.max(8, hz.radius * zoom);
    const p = Math.max(0, Math.min(1, hz.progress || 0));
    const isStun = hz.kind === "shockwave_stun";
    ctx.save();
    if (isStun) {
      ctx.fillStyle = `rgba(192, 132, 252, ${0.14 + 0.28 * p})`;
      ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#e879f9"; ctx.lineWidth = 2.5; ctx.setLineDash([8, 6]);
      ctx.beginPath(); ctx.arc(hx, hy, Math.max(4, r * (1 - 0.55 * (1 - p))), 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = p > 0.78 ? "#fef08a" : "#c084fc"; ctx.lineWidth = p > 0.78 ? 4 : 2.5;
      ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.stroke();
      ctx.font = "800 12px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#f5d0fe";
      ctx.fillText("STUN", hx, hy + 4);
    } else {
      ctx.fillStyle = `rgba(255, 93, 56, ${0.14 + 0.28 * p})`;
      ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = `rgba(253, 224, 71, ${0.24 + 0.36 * p})`;
      ctx.beginPath(); ctx.arc(hx, hy, Math.max(3, r * p), 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = p > 0.78 ? "#fef08a" : (hz.color || "#ff5d38"); ctx.lineWidth = p > 0.78 ? 3.5 : 2;
      ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  for (const fx of run.effects) {
    const [fxX, fxY] = toS(fx.x, fx.y);
    const spellImg = (fx.weapon_id && client.assets.spell(fx.weapon_id)) || client.assets.spell(fx.kind);
    ctx.save();
    if (spellImg) {
      const d = Math.max(12, fx.radius * 2 * zoom);
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      ctx.drawImage(spellImg, fxX - d / 2, fxY - d / 2, d, d);
    } else if (fx.kind === "dash") {
      ctx.strokeStyle = "#7dd3fc"; ctx.lineWidth = 4; ctx.globalAlpha = 0.85;
      ctx.beginPath(); ctx.arc(fxX, fxY, Math.max(3, fx.radius * zoom), 0, Math.PI * 2); ctx.stroke();
    } else {
      ctx.strokeStyle = fx.color; ctx.lineWidth = fx.kind === "explosion" ? 5 : 3;
      ctx.beginPath(); ctx.arc(fxX, fxY, Math.max(3, fx.radius * zoom), 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  const chestSpr = client.assets.sprite("chest", 84, 84, "#fde047");
  for (const ch of run.chests) {
    const [cx, cy] = toS(ch.x, ch.y);
    const pulse = (13 + Math.sin(client.timeS * 4 + ch.id) * 3) * zoom;
    ctx.strokeStyle = "#fde047"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(cx, cy, pulse, 0, Math.PI * 2); ctx.stroke();
    const sz = 36 * zoom;
    ctx.drawImage(chestSpr, cx - sz / 2, cy - sz / 2, sz, sz);
  }

  if (run.corpse) {
    const [cx, cy] = toS(run.corpse.x, run.corpse.y);
    const pulse = (18 + Math.sin(client.timeS * 5) * 4) * zoom;
    ctx.strokeStyle = "#c4b5fd"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.arc(cx, cy, pulse, 0, Math.PI * 2); ctx.stroke();
    const spr = client.assets.sprite("corpse", 96, 112, "#c4b5fd");
    ctx.drawImage(spr, cx - 18 * zoom, cy - 28 * zoom, 36 * zoom, 42 * zoom);
  }

  const soulSpr = client.assets.sprite("soul", 48, 48, "#5eead4");
  const osz = 15 * zoom;
  for (const s of run.souls) {
    const [ox, oy] = toS(s.x, s.y + Math.sin(s.age * 5) * 1.5);
    if (ox < -osz || ox > w + osz || oy < -osz || oy > h + osz) continue;
    ctx.drawImage(soulSpr, ox - osz / 2, oy - osz / 2, osz, osz);
  }

  const isOssuary = run.world_id === "mirror_ossuary";
  for (const e of run.enemies) {
    const [ex, ey] = toS(e.x, e.y);
    if (ex < -280 || ex > w + 280 || ey < -280 || ey > h + 280) continue;
    const bossPhase = e.phase || 1;
    const bossScale = isOssuary ? (128 + (bossPhase - 1) * 14) : 68;
    const mobMult = isOssuary ? 5.2 : 3.6;
    const dim = e.is_boss ? bossScale * zoom : Math.max(24, e.radius * mobMult) * zoom;
    const frameIdx = Math.floor((e.anim_time || 0) * 6) % 2;
    let name = e.is_boss ? `boss_${run.world_id}` : e.type;
    if (e.is_boss && isOssuary) {
      if (bossPhase === 1) name = "death";
      else if (bossPhase === 2) name = "boss_mirror_ossuary_p2";
      else name = "boss_mirror_ossuary_p3";
    }
    const spr = client.assets.sprite(name, e.is_boss ? 160 : 96, e.is_boss ? 160 : 96, e.is_boss ? "#ff5d73" : "#a78bfa", frameIdx);
    const [ew, eh] = spriteDims(spr, dim);
    ctx.save();
    if (e.hit_flash) ctx.globalAlpha = 0.55;
    ctx.drawImage(spr, ex - ew / 2, ey - eh / 2, ew, eh);
    ctx.restore();

    if (!e.is_boss && e.max_hp > 0 && e.hp < e.max_hp) {
      const ratio = Math.max(0, Math.min(1, e.hp / e.max_hp));
      const bw = Math.max(28, Math.min(64, dim * 0.9));
      const bx = ex - bw / 2, by = ey - dim / 2 - 9;
      ctx.fillStyle = "rgba(15, 23, 42, 0.88)"; ctx.fillRect(bx - 1, by - 1, bw + 2, 7);
      ctx.fillStyle = e.type === "mirror_elite" ? "#e2e8f0" : "#ef4444"; ctx.fillRect(bx, by, bw * ratio, 5);
    }
  }

  for (const p of run.players) {
    const frameIdx = Math.floor((p.walk_time || 0) * 8) % 2;
    const pSpr = client.assets.sprite(`player_${p.class_id || "archer"}`, 96, 112, p.color || "#7dd3fc", frameIdx);
    const [px, py] = toS(p.x, p.y);
    const drawY = py - (p.knockup_arc || 0) * 28 * zoom;
    const [pw, ph] = spriteDims(pSpr, (isOssuary ? 78 : 42) * zoom);
    ctx.save();
    if (!p.alive) ctx.globalAlpha = 0.3;
    else if (p.hurt_flash) ctx.globalAlpha = 0.55;
    else if (p.dashing) {
      ctx.fillStyle = "rgba(56, 189, 248, 0.35)"; ctx.strokeStyle = "#7dd3fc"; ctx.lineWidth = 3.5;
      ctx.beginPath(); ctx.arc(px, drawY, 16 * zoom, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    }
    ctx.strokeStyle = p.color; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.ellipse(px, py + 7 * zoom, 10 * zoom, 5 * zoom, 0, 0, Math.PI * 2); ctx.stroke();
    if (p.facing_x < -0.1) {
      ctx.translate(px, drawY); ctx.scale(-1, 1); ctx.drawImage(pSpr, -pw / 2, -ph / 2, pw, ph);
    } else {
      ctx.drawImage(pSpr, px - pw / 2, drawY - ph / 2, pw, ph);
    }
    ctx.restore();
    if (p.stunned) {
      ctx.save(); ctx.font = "800 12px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#fde047";
      ctx.fillText("★ ÉTOURDI ★", px, drawY - ph / 2 - 14); ctx.restore();
    }
    if (run.is_multi || p.id !== client.state.you_id) {
      ctx.font = "700 13px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = p.color;
      ctx.fillText(p.alive ? p.name : `${p.name} (${Math.ceil(p.respawn_timer)}s)`, px, py - ph / 2 - 12);
      ctx.fillStyle = "#2d1018"; ctx.fillRect(px - 21, py - ph / 2 - 8, 42, 5);
      ctx.fillStyle = p.color; ctx.fillRect(px - 21, py - ph / 2 - 8, 42 * Math.max(0, p.hp / Math.max(1, p.max_hp)), 5);
    }
  }

  const fallbackSlashImg = client.assets.spell("slash");
  for (const sl of run.slashes) {
    const [sx, sy] = toS(sl.x, sl.y);
    const r = sl.range * zoom;
    const slashImg = (sl.weapon_id && client.assets.spell(sl.weapon_id)) || fallbackSlashImg;
    if (slashImg) {
      ctx.save(); ctx.translate(sx, sy); ctx.rotate(sl.angle);
      const [sw, sh] = spriteDims(slashImg, r * 1.65);
      ctx.drawImage(slashImg, -sw * 0.28, -sh / 2, sw, sh);
      ctx.restore();
    } else {
      const ri = Math.max(10 * zoom, (sl.range - 14) * zoom);
      ctx.fillStyle = sl.color;
      ctx.beginPath();
      ctx.arc(sx, sy, r, sl.angle - sl.arc_rad / 2, sl.angle + sl.arc_rad / 2, false);
      ctx.arc(sx, sy, ri, sl.angle + sl.arc_rad / 2, sl.angle - sl.arc_rad / 2, true);
      ctx.closePath(); ctx.fill();
    }
  }

  for (const pr of run.projectiles) {
    const [qx, qy] = toS(pr.x, pr.y);
    const isOssuaryOrb = isOssuary && pr.kind === "enemy_orb";
    const pImg = (pr.weapon_id && client.assets.spell(pr.weapon_id)) || client.assets.spell(pr.kind);
    if (pImg) {
      const targetH = (isOssuaryOrb ? Math.max(40, pr.radius * 5.2) : Math.max(16, pr.radius * 3.8)) * zoom;
      const [pw, ph] = spriteDims(pImg, targetH);
      ctx.save(); ctx.translate(qx, qy); ctx.rotate(Math.atan2(pr.vy, pr.vx));
      ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
      ctx.drawImage(pImg, -pw / 2, -ph / 2, pw, ph);
      ctx.restore();
      continue;
    }
    if (pr.kind === "arrow") {
      const ang = Math.atan2(pr.vy, pr.vx);
      const hl = 11 * zoom * 0.7;
      const tx = qx + Math.cos(ang) * hl, ty = qy + Math.sin(ang) * hl;
      ctx.strokeStyle = pr.color; ctx.lineWidth = Math.max(2, zoom * 0.8);
      ctx.beginPath(); ctx.moveTo(qx - Math.cos(ang) * hl, qy - Math.sin(ang) * hl); ctx.lineTo(tx, ty); ctx.stroke();
      ctx.fillStyle = "#f0fdff";
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx - Math.cos(ang - 0.55) * hl * 0.55, ty - Math.sin(ang - 0.55) * hl * 0.55);
      ctx.lineTo(tx - Math.cos(ang + 0.55) * hl * 0.55, ty - Math.sin(ang + 0.55) * hl * 0.55);
      ctx.closePath(); ctx.fill();
    } else if (pr.kind === "ofuda") {
      ctx.save(); ctx.translate(qx, qy); ctx.rotate(Math.atan2(pr.vy, pr.vx) + Math.PI / 2);
      const rw = 8 * zoom * 0.9, rh = 12 * zoom * 0.9;
      ctx.fillStyle = pr.color; ctx.fillRect(-rw / 2, -rh / 2, rw, rh);
      ctx.fillStyle = "#dc2626"; ctx.fillRect(-1.5, -rh / 3, 3, rh * 0.66);
      ctx.restore();
    } else {
      ctx.fillStyle = pr.color;
      ctx.beginPath(); ctx.arc(qx, qy, Math.max(4, pr.radius * (isOssuaryOrb ? 1.5 : 1.0) * zoom), 0, Math.PI * 2); ctx.fill();
    }
  }

  for (const o of run.obstacles) if (o.blocks_projectiles) drawObs(o);

  if (deathAnim) {
    drawBossDeathCinematic(client, ctx, w, h, zoom, toS, deathAnim);
  }

  if (client.showHitboxes) {
    ctx.save();
    for (const o of run.obstacles) {
      ctx.strokeStyle = o.blocks_projectiles ? "rgba(74, 222, 128, 0.9)" : "rgba(56, 189, 248, 0.9)";
      ctx.fillStyle = o.blocks_projectiles ? "rgba(74, 222, 128, 0.16)" : "rgba(56, 189, 248, 0.16)";
      ctx.lineWidth = 2;
      if (o.shape === "circle") {
        const [cx, cy] = toS(o.x, o.y);
        ctx.beginPath(); ctx.arc(cx, cy, o.r * zoom, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else if (o.shape === "ellipse") {
        const [cx, cy] = toS(o.x, o.y);
        ctx.beginPath(); ctx.ellipse(cx, cy, o.rx * zoom, o.ry * zoom, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else {
        const [ox, oy] = toS(o.x, o.y);
        ctx.fillRect(ox, oy, o.w * zoom, o.h * zoom);
        ctx.strokeRect(ox, oy, o.w * zoom, o.h * zoom);
      }
    }
    ctx.strokeStyle = "#facc15"; ctx.lineWidth = 2;
    for (const p of run.players) {
      const [px, py] = toS(p.x, p.y);
      ctx.beginPath(); ctx.arc(px, py, p.radius * zoom, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.strokeStyle = "#ff5d73";
    for (const e of run.enemies) {
      const [ex, ey] = toS(e.x, e.y);
      ctx.beginPath(); ctx.arc(ex, ey, e.radius * zoom, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.font = "800 13px Consolas, monospace"; ctx.textAlign = "left"; ctx.fillStyle = "#4ade80";
    ctx.fillText("DEBUG HITBOX [H] ACTIF", 18, h - 82);
    ctx.restore();
  }

  ctx.restore();

  if (deathAnim) {
    let flashAlpha = 0;
    if (deathAnim.t >= 1.75 && deathAnim.t < 2.05) flashAlpha = ((deathAnim.t - 1.75) / 0.30) * 0.92;
    else if (deathAnim.t >= 2.05 && deathAnim.t < 2.6) flashAlpha = 0.92 * (1 - (deathAnim.t - 2.05) / 0.55);
    if (flashAlpha > 0.01) {
      ctx.save(); ctx.fillStyle = `rgba(255, 248, 214, ${flashAlpha})`; ctx.fillRect(0, 0, w, h); ctx.restore();
    }
  }

  if (run.status === "VICTORY" && !deathAnim && client.victoryParticles.length > 0) {
    ctx.save();
    for (const pt of client.victoryParticles) {
      ctx.globalAlpha = Math.min(0.85, Math.max(0.15, pt.y / Math.max(1, h) + 0.15));
      ctx.fillStyle = pt.col;
      ctx.beginPath(); ctx.arc(pt.x, pt.y, pt.r, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  const hudFrame = client.assets.frame("hud_frame");
  if (hudFrame) ctx.drawImage(hudFrame, 0, 0, w, h);
  else { ctx.strokeStyle = "#c4a256"; ctx.lineWidth = 3; ctx.strokeRect(4, 4, w - 8, h - 8); }

  drawRunHud(client, ctx, w, h, run, me, camX, camY, zoom);

  const showCrosshair = run.status === "PLAYING" && !client.pauseModalOpen && !deathAnim && !client.storyBeatId && !(run.you_cards?.length > 0 && !run.is_multi);
  document.body.style.cursor = showCrosshair ? "none" : "default";
  if (showCrosshair) {
    ctx.strokeStyle = "#bae6fd"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(client.mouseX, client.mouseY, 12, 0, Math.PI * 2); ctx.stroke();
    ctx.fillStyle = "#fef9c3";
    ctx.beginPath(); ctx.arc(client.mouseX, client.mouseY, 2.5, 0, Math.PI * 2); ctx.fill();
  }
}
