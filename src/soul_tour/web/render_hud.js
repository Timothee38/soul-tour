// In-run Canvas HUD renderer (XP bar, HP/dash/seals, timer, boss bars, weapon chips, toast).

export function drawRunHud(client, ctx, w, h, run, me, camX, camY, zoom) {
  // Top XP bar
  const xpRatio = Math.min(1, run.team_xp / Math.max(1, run.team_xp_next));
  ctx.fillStyle = "#0c1222"; ctx.fillRect(0, 0, w, 12);
  ctx.fillStyle = "#38bdf8"; ctx.fillRect(1, 1, (w - 2) * xpRatio, 10);

  // Left status card
  ctx.fillStyle = "rgba(14,20,38,0.88)"; ctx.strokeStyle = "#52627e"; ctx.lineWidth = 2;
  ctx.fillRect(16, 56, 260, 56); ctx.strokeRect(16, 56, 260, 56);
  ctx.font = "800 18px 'Segoe UI', sans-serif"; ctx.textAlign = "left"; ctx.fillStyle = "#7dd3fc";
  ctx.fillText(`NIV. ${run.team_level}`, 28, 90);
  const hpRatio = me ? Math.max(0, Math.min(1, me.hp / Math.max(1, me.max_hp))) : 0;
  ctx.fillStyle = "#30101a"; ctx.fillRect(108, 68, 152, 16);
  ctx.fillStyle = "#ef4444"; ctx.fillRect(108, 68, 152 * hpRatio, 16);
  ctx.font = "600 12px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#fff0f0";
  ctx.fillText(`${Math.ceil(me?.hp || 0)} / ${Math.round(me?.max_hp || 100)} PV`, 184, 102);

  // Dash cooldown bar [ESPACE]
  const dashCd = Math.max(0, me?.dash_cd || 0);
  const dashMax = Math.max(0.1, me?.dash_cd_max || 4.0);
  const dashReady = dashCd <= 0.01;
  const dashRatio = dashReady ? 1 : Math.max(0, 1 - dashCd / dashMax);
  ctx.fillStyle = "rgba(14,20,38,0.88)"; ctx.strokeStyle = dashReady ? "#38bdf8" : "#475569"; ctx.lineWidth = 1.5;
  ctx.fillRect(16, 118, 260, 24); ctx.strokeRect(16, 118, 260, 24);
  ctx.fillStyle = dashReady ? "rgba(56,189,248,0.32)" : "rgba(148,163,184,0.22)";
  ctx.fillRect(18, 120, 256 * dashRatio, 20);
  ctx.font = "700 12px 'Segoe UI', sans-serif"; ctx.textAlign = "left";
  ctx.fillStyle = dashReady ? "#7dd3fc" : "#cbd5e1";
  ctx.fillText("DASH [ESPACE]", 26, 134);
  ctx.textAlign = "right";
  ctx.fillStyle = dashReady ? "#4ade80" : "#fde68a";
  ctx.fillText(dashReady ? "PRÊT" : `${dashCd.toFixed(1)}s`, 266, 134);

  // Compact stacked seals / god mode pill
  const totalSeals = me?.passives ? Object.values(me.passives).reduce((a, b) => a + b, 0) : 0;
  if (totalSeals > 0 || me?.god_mode) {
    ctx.fillStyle = "rgba(14,20,38,0.86)";
    ctx.strokeStyle = me?.god_mode ? "#4ade80" : "#52627e";
    ctx.lineWidth = 1.5;
    ctx.fillRect(16, 148, 260, 22);
    ctx.strokeRect(16, 148, 260, 22);
    ctx.font = "700 11px 'Segoe UI', sans-serif";
    ctx.textAlign = "center";
    ctx.fillStyle = me?.god_mode ? "#86efac" : "#fde68a";
    const dmgMult = (me?.damage_mult || 1).toFixed(2);
    const label = me?.god_mode
      ? `⚡ MODE DIEU • ATQ ×${dmgMult} • SCEAUX : ${totalSeals}`
      : `SCEAUX : ${totalSeals} • ATQ ×${dmgMult}`;
    ctx.fillText(label, 146, 163);
  }

  // Center timer / Boss level target
  const mm = String(Math.floor(run.elapsed / 60)).padStart(2, "0");
  const ss = String(Math.floor(run.elapsed % 60)).padStart(2, "0");
  ctx.font = "800 22px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#f8fafc";
  ctx.fillText(`${mm}:${ss}`, w / 2, 42);
  ctx.font = "700 13px 'Segoe UI', sans-serif";
  ctx.fillStyle = run.boss_spawned ? "#ff5d73" : ((run.boss_level - run.team_level) <= 2 ? "#fde047" : "#a8b6cc");
  ctx.fillText(run.boss_spawned ? "BOSS ACTIF" : `BOSS NIV. ${run.boss_level}`, w / 2, 60);

  // Right counters
  ctx.fillStyle = "rgba(14,20,38,0.88)"; ctx.strokeStyle = "#52627e";
  ctx.fillRect(w - 220, 22, 204, 44); ctx.strokeRect(w - 220, 22, 204, 44);
  ctx.font = "700 15px 'Segoe UI', sans-serif"; ctx.textAlign = "left"; ctx.fillStyle = "#5eead4";
  ctx.fillText(`ÂMES ${run.team_souls}`, w - 204, 49);
  ctx.textAlign = "right"; ctx.fillStyle = "#fde68a";
  ctx.fillText(`KO ${run.team_kills}`, w - 32, 49);

  // Boss HP bar (supports multi-phase 3-bar bosses)
  if (run.boss) {
    const bw = Math.min(540, w * 0.5), bx = w / 2 - bw / 2, by = 74;
    const curPhase = run.boss.phase || 1;
    const maxPhases = run.boss.max_phases || 1;
    const phaseColors = ["#ff5d73", "#fb923c", "#facc15"];
    const barCol = phaseColors[Math.min(phaseColors.length - 1, curPhase - 1)];
    ctx.fillStyle = "#1c0a12"; ctx.fillRect(bx - 2, by - 2, bw + 4, 20);
    ctx.fillStyle = barCol; ctx.fillRect(bx, by, bw * Math.max(0, run.boss.hp / Math.max(1, run.boss.max_hp)), 16);
    ctx.strokeStyle = "#fde047"; ctx.lineWidth = 2; ctx.strokeRect(bx - 2, by - 2, bw + 4, 20);

    if (maxPhases > 1) {
      const remaining = maxPhases - curPhase + 1;
      for (let i = 0; i < maxPhases; i++) {
        const px = bx + bw + 12 + i * 16;
        ctx.fillStyle = i < remaining ? phaseColors[Math.min(2, maxPhases - 1 - i)] : "rgba(100,116,139,0.28)";
        ctx.fillRect(px, by + 2, 12, 12);
        ctx.strokeStyle = "#fde047";
        ctx.lineWidth = 1;
        ctx.strokeRect(px, by + 2, 12, 12);
      }
    }

    ctx.font = "700 13px 'Segoe UI', sans-serif"; ctx.textAlign = "center"; ctx.fillStyle = "#fef08a";
    const phaseTag = maxPhases > 1 ? ` — PHASE ${curPhase}/${maxPhases}` : (curPhase > 1 ? ` — PHASE ${curPhase}` : "");
    ctx.fillText(`${run.boss.name.toUpperCase()}${phaseTag}`, w / 2, by + 32);
  }

  // Bottom-left weapon & passive seal chips (large HD icons)
  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  let wx = 16;
  if (me?.weapons) {
    for (const [wid, lv] of Object.entries(me.weapons)) {
      ctx.fillStyle = "rgba(14,20,38,0.92)"; ctx.strokeStyle = "#7dd3fc"; ctx.lineWidth = 1.5;
      ctx.fillRect(wx, h - 82, 74, 66); ctx.strokeRect(wx, h - 82, 74, 66);
      const ic = client.assets.iconCanvas(wid, "#7dd3fc");
      ctx.drawImage(ic, wx + 6, h - 78, 54, 54);
      ctx.font = "800 15px 'Segoe UI', sans-serif"; ctx.textAlign = "right"; ctx.fillStyle = "#f8fafc";
      ctx.fillText(String(lv), wx + 70, h - 22);
      wx += 82;
    }
  }
  if (me?.passives) {
    wx += 6;
    for (const [pid, lv] of Object.entries(me.passives)) {
      if (!lv) continue;
      ctx.fillStyle = "rgba(14,20,38,0.90)"; ctx.strokeStyle = "#5eead4"; ctx.lineWidth = 1.5;
      ctx.fillRect(wx, h - 74, 64, 58); ctx.strokeRect(wx, h - 74, 64, 58);
      const ic = client.assets.iconCanvas(pid, "#5eead4");
      ctx.drawImage(ic, wx + 5, h - 70, 46, 46);
      ctx.font = "800 14px 'Segoe UI', sans-serif"; ctx.textAlign = "right"; ctx.fillStyle = "#fde68a";
      ctx.fillText(String(lv), wx + 60, h - 22);
      wx += 70;
    }
  }
  ctx.restore();

  // Off-screen corpse arrow
  if (run.corpse) {
    const sx = (run.corpse.x - camX) * zoom, sy = (run.corpse.y - camY) * zoom;
    if (sx < 24 || sx > w - 24 || sy < 24 || sy > h - 24) {
      const ang = Math.atan2(sy - h / 2, sx - w / 2);
      const ix = Math.max(50, Math.min(w - 50, w / 2 + Math.cos(ang) * w * 0.42));
      const iy = Math.max(90, Math.min(h - 60, h / 2 + Math.sin(ang) * h * 0.38));
      ctx.fillStyle = "#c4b5fd";
      ctx.beginPath();
      ctx.moveTo(ix + Math.cos(ang) * 16, iy + Math.sin(ang) * 16);
      ctx.lineTo(ix + Math.cos(ang + 2.4) * 12, iy + Math.sin(ang + 2.4) * 12);
      ctx.lineTo(ix + Math.cos(ang - 2.4) * 12, iy + Math.sin(ang - 2.4) * 12);
      ctx.closePath(); ctx.fill();
      ctx.font = "700 12px 'Segoe UI', sans-serif"; ctx.textAlign = "center";
      ctx.fillText("CORPS", ix, iy + 22);
    }
  }

  // Toast
  if (run.toast) {
    ctx.font = "700 15px 'Segoe UI', sans-serif"; ctx.textAlign = "center";
    const tw = ctx.measureText(run.toast).width + 32;
    ctx.fillStyle = "rgba(14,20,38,0.92)"; ctx.strokeStyle = "#facc15"; ctx.lineWidth = 2;
    ctx.fillRect(w / 2 - tw / 2, h - 78, tw, 34); ctx.strokeRect(w / 2 - tw / 2, h - 78, tw, 34);
    ctx.fillStyle = "#fef9c3"; ctx.fillText(run.toast, w / 2, h - 56);
  }

  // Controls hint
  ctx.font = "600 12px 'Segoe UI', sans-serif"; ctx.textAlign = "right"; ctx.fillStyle = "#bac6d8";
  ctx.fillText("ZQSD : bouger • Souris : viser • M : son • F11 : plein écran", w - 16, h - 18);
}
