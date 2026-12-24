// Canvas renderers for the Hub (Antichambre de la Mort) and interactive World Map.

const REF_W = 480;
const REF_H = 270;

export function spriteDims(spr, targetH) {
  const sw = spr?.naturalWidth || spr?.width || 1;
  const sh = spr?.naturalHeight || spr?.height || 1;
  const ratio = sw / Math.max(1, sh);
  return [targetH * ratio, targetH];
}

export function drawHub(client, ctx, w, h) {
  const bg = client.assets.background("hub_bg");
  if (bg) {
    ctx.drawImage(bg, 0, 0, w, h);
  } else {
    ctx.fillStyle = "#0c0a16";
    ctx.fillRect(0, 0, w, h);
    const grad = ctx.createRadialGradient(w / 2, h * 0.38, 40, w / 2, h * 0.38, h * 0.65);
    grad.addColorStop(0, "#2f244d");
    grad.addColorStop(1, "#0c0a16");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
    const fy = h * 0.56;
    ctx.fillStyle = "#1b182c";
    ctx.fillRect(0, fy, w, h - fy);
    ctx.strokeStyle = "#5e508c";
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(0, fy); ctx.lineTo(w, fy); ctx.stroke();
  }

  // La Mort sprite anchored on the central altar landing
  const deathFootY = h * 0.675;
  const bob = Math.sin(client.timeS * 1.8) * 6;
  const deathFrame = Math.floor(client.timeS * 3) % 2;
  const deathSpr = client.assets.sprite("death", 168, 196, "#facc15", deathFrame);
  const dh = Math.max(180, Math.round(h * 0.285));
  const [dw] = spriteDims(deathSpr, dh);
  const dx = w / 2 - dw / 2;
  const dy = deathFootY - dh + bob;
  ctx.save();
  ctx.fillStyle = "rgba(8, 12, 24, 0.52)";
  ctx.beginPath(); ctx.ellipse(w / 2, deathFootY - 4, dw * 0.34, 15, 0, 0, Math.PI * 2); ctx.fill();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(deathSpr, dx, dy, dw, dh);
  ctx.restore();
  ctx.font = "800 54px 'Segoe UI', sans-serif";
  ctx.textAlign = "center";
  ctx.fillStyle = "#fde047";
  ctx.fillText("SOUL TOUR", w / 2, Math.max(76, h * 0.1));
  ctx.font = "600 18px 'Segoe UI', sans-serif";
  ctx.fillStyle = "#c4b5fd";
  ctx.fillText("Antichambre de la Mort", w / 2, Math.max(108, h * 0.14));

  // Preview of the currently selected class sprite standing in front of the left benches
  const classesMap = client.boot?.classes?.classes || {};
  const youClass = client.state?.you_class || "archer";
  const classCfg = classesMap[youClass] || classesMap.archer;
  const spriteName = classCfg?.sprite || `player_${youClass}`;
  const accent = classCfg?.color || "#7dd3fc";
  const frameIdx = Math.floor(client.timeS * 4) % 2;
  const previewSpr = client.assets.sprite(spriteName, 96, 112, accent, frameIdx);
  const ph = Math.max(130, Math.round(h * 0.21));
  const [pw] = spriteDims(previewSpr, ph);
  const heroFootY = h * 0.875;
  const px = Math.max(36, w * 0.175 - pw / 2);
  const py = heroFootY - ph;
  ctx.save();
  ctx.fillStyle = "rgba(8, 12, 24, 0.58)";
  ctx.beginPath(); ctx.ellipse(px + pw / 2, heroFootY - 6, pw * 0.36, 13, 0, 0, Math.PI * 2); ctx.fill();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(previewSpr, px, py, pw, ph);
  if (classCfg?.name) {
    ctx.font = "700 14px 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    ctx.fillStyle = accent;
    ctx.fillText(classCfg.name.toUpperCase(), px + pw / 2, py - 8);
  }
  ctx.restore();
}

export function drawWorldMap(client, ctx, w, h) {
  client._clampMapPan();
  ctx.save();
  ctx.translate(client.mapPanX, client.mapPanY);
  ctx.scale(client.mapZoom, client.mapZoom);
  const bg = client.assets.background("world_map_bg");
  if (bg) {
    ctx.drawImage(bg, 0, 0, w, h);
  } else {
    ctx.fillStyle = "#122c44";
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = "#183a58";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += w / 15) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += h / 9) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }

    const polys = [
      [[48,84],[92,68],[156,76],[168,108],[144,134],[118,144],[94,132],[62,116]],
      [[104,146],[126,154],[138,174],[168,186],[158,224],[132,240],[120,206],[104,168]],
      [[222,84],[258,72],[288,84],[282,112],[256,122],[228,116]],
      [[224,128],[272,128],[296,154],[282,204],[254,218],[236,182],[218,150]],
      [[282,72],[366,68],[416,86],[420,126],[392,154],[350,158],[314,134],[286,112]],
      [[402,114],[412,116],[410,134],[400,132]],
      [[356,168],[382,168],[392,178],[364,180]],
      [[376,194],[418,192],[426,220],[390,226],[374,212]],
    ];
    for (const poly of polys) {
      ctx.fillStyle = "#366c56";
      ctx.strokeStyle = "#569876";
      ctx.lineWidth = 4;
      ctx.beginPath();
      poly.forEach(([px, py], i) => {
        const sx = px * w / REF_W, sy = py * h / REF_H;
        if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
      });
      ctx.closePath(); ctx.fill(); ctx.stroke();
    }
  }
  ctx.restore();

  const allWorlds = client.boot?.worlds?.worlds || [];
  const unlockedSet = new Set(client.state?.save?.unlocked_worlds || []);
  const nextUnlockId = client.state?.save?.next_unlock_world || null;
  const reqClearId = client.state?.save?.next_unlock_requires_clear || null;
  const reqClearWorld = reqClearId ? allWorlds.find((x) => x.id === reqClearId) : null;
  const nextUnlockWorld = nextUnlockId ? allWorlds.find((x) => x.id === nextUnlockId) : null;

  const { route, worlds } = client._visibleMapWorlds();

  // Draw sequential journey segments
  ctx.save();
  for (let i = 0; i < route.length - 1; i++) {
    const a = route[i];
    const b = route[i + 1];
    const pa = client._worldNodeScreenPos(a.id);
    const pb = client._worldNodeScreenPos(b.id);
    const bothUnlocked = unlockedSet.has(a.id) && unlockedSet.has(b.id);
    const isNextLeg = b.id === nextUnlockId;

    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    if (bothUnlocked) {
      ctx.setLineDash([]);
      ctx.strokeStyle = "#5ad49a";
      ctx.lineWidth = 3;
    } else if (isNextLeg) {
      ctx.setLineDash([8, 6]);
      ctx.lineDashOffset = -client.timeS * 26;
      ctx.strokeStyle = "#facc15";
      ctx.lineWidth = 2.5;
    } else {
      ctx.setLineDash([4, 6]);
      ctx.lineDashOffset = 0;
      ctx.strokeStyle = "rgba(148,163,184,0.30)";
      ctx.lineWidth = 1.5;
    }
    ctx.stroke();
  }

  if (unlockedSet.has("mirror_ossuary") && route.length > 0) {
    const pLast = client._worldNodeScreenPos(route[route.length - 1].id);
    const pSec = client._worldNodeScreenPos("mirror_ossuary");
    ctx.setLineDash([6, 4]);
    ctx.lineDashOffset = -client.timeS * 20;
    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(pLast.x, pLast.y); ctx.lineTo(pSec.x, pSec.y); ctx.stroke();
  }
  ctx.restore();

  let hovered = null;
  for (const wld of worlds) {
    const p = client._worldNodeScreenPos(wld.id);
    const isHov = Math.hypot(client.mouseX - p.x, client.mouseY - p.y) <= 26;
    if (isHov) hovered = wld;
    const unlocked = unlockedSet.has(wld.id);
    const isNext = wld.id === nextUnlockId;
    const completed = client.state?.save?.completed_worlds?.includes(wld.id);
    const hasCorpse = client.state?.save?.corpses?.includes(wld.id);
    const active = wld.playable && unlocked;
    const isSecret = Boolean(wld.off_map || wld.hidden);

    if (active) {
      const pulse = 18 + Math.sin(client.timeS * 4.5) * 5;
      ctx.strokeStyle = isHov ? "#ffffff" : (isSecret ? "#ff3b5c" : (wld.theme_color || "#5ad49a"));
      ctx.lineWidth = isSecret ? 3.5 : 2.5;
      ctx.beginPath(); ctx.arc(p.x, p.y, pulse, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = isSecret ? "#e2e8f0" : (wld.theme_color || "#5ad49a");
      ctx.beginPath(); ctx.arc(p.x, p.y, 11, 0, Math.PI * 2); ctx.fill();
      if (completed) {
        ctx.fillStyle = "#fde047";
        ctx.beginPath(); ctx.arc(p.x + 14, p.y - 14, 5, 0, Math.PI * 2); ctx.fill();
      }
      if (hasCorpse) {
        ctx.fillStyle = "#c4b5fd";
        ctx.fillRect(p.x - 19, p.y - 19, 9, 9);
      }
    } else if (isNext) {
      const pulse = 16 + Math.sin(client.timeS * 5.0) * 5;
      ctx.strokeStyle = isHov ? "#ffffff" : "#facc15";
      ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(p.x, p.y, pulse, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#facc15";
      ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.fillStyle = isHov ? (wld.theme_color || "#cbd5e1") : "#475569";
      ctx.beginPath(); ctx.arc(p.x, p.y, isHov ? 8 : 5.5, 0, Math.PI * 2); ctx.fill();
    }
    if (active || isNext || isHov) {
      ctx.font = "700 13px 'Segoe UI', sans-serif";
      ctx.textAlign = "center";
      ctx.fillStyle = isNext ? "#fde047" : (active || isHov ? "#f8fafc" : "#94a3b8");
      ctx.fillText(wld.short_name || wld.id, p.x, p.y + 28);
    }
  }

  const buyBtn = document.getElementById("btn-buy-world");
  if (client.selectedLockedWorld && unlockedSet.has(client.selectedLockedWorld.id)) {
    client.selectedLockedWorld = null;
  }
  const focusWorld = hovered || client.selectedLockedWorld;
  const info = document.getElementById("map-info");
  if (focusWorld) {
    const actTag = focusWorld.act ? `Acte ${focusWorld.act}` : "";
    const country = focusWorld.country ? `${focusWorld.country} — ` : "";
    if (focusWorld.playable && unlockedSet.has(focusWorld.id)) {
      const extra = client.state?.save?.corpses?.includes(focusWorld.id) ? " • Dépouille présente !" : "";
      info.textContent = `${actTag} • ${country}${focusWorld.name}${extra} — Cliquer pour jouer`;
    } else if (focusWorld.id === nextUnlockId) {
      const cost = Number(focusWorld.unlock_cost || 0);
      if (reqClearWorld) {
        info.textContent = `Bats d'abord ${reqClearWorld.short_name || reqClearWorld.name} pour débloquer ${focusWorld.short_name || focusWorld.name} (${cost} âmes)`;
      } else {
        const biome = focusWorld.biome_hint ? ` • ${focusWorld.biome_hint}` : "";
        info.textContent = `Prochaine étape : ${country}${focusWorld.name} (${cost} âmes)${biome}`;
      }
    } else if (nextUnlockWorld) {
      info.textContent = `${actTag} • ${country}${focusWorld.name} — Débloque d'abord ${nextUnlockWorld.short_name || nextUnlockWorld.name} (${nextUnlockWorld.unlock_cost} âmes)`;
    } else {
      info.textContent = `${actTag} • ${country}${focusWorld.name}`;
    }
  } else if (nextUnlockWorld) {
    info.textContent = client.state?.is_host
      ? (reqClearWorld
          ? `Bats d'abord ${reqClearWorld.short_name || reqClearWorld.name} pour ouvrir ${nextUnlockWorld.short_name || nextUnlockWorld.name}.`
          : `Prochaine étape du périple : ${nextUnlockWorld.short_name || nextUnlockWorld.name} (${nextUnlockWorld.unlock_cost} âmes). Clique dessus pour la débloquer.`)
      : "En attente de l'hôte pour lancer la partie…";
  } else {
    info.textContent = client.state?.is_host
      ? "Toutes les villes sont ouvertes ! Clique sur une ville (ou l'Ossuaire) pour jouer."
      : "En attente de l'hôte pour lancer la partie…";
  }

  const canBuySelected = client.selectedLockedWorld && client.selectedLockedWorld.id === nextUnlockId;
  if (canBuySelected) {
    const cost = Number(client.selectedLockedWorld.unlock_cost || 0);
    const canAfford = (client.state?.save?.lantern_souls || 0) >= cost;
    buyBtn.classList.remove("hidden");
    buyBtn.textContent = reqClearWorld
      ? `Battez ${reqClearWorld.short_name || reqClearWorld.name}`
      : `Débloquer (${cost} âmes)`;
    buyBtn.disabled = !client.state?.is_host || !canAfford || Boolean(reqClearWorld);
  } else {
    buyBtn.classList.add("hidden");
  }
}
