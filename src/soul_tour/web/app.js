import { AssetBank } from "/static/assets.js";
import { AudioManager } from "/static/audio.js";
import { drawHub, drawWorldMap } from "/static/render_menus.js";
import { drawRun } from "/static/render_run.js";
import { StoryController } from "/static/story_ui.js";
import { TransitionManager } from "/static/transitions.js";

const DEFAULT_KEYS = { up: "z", down: "s", left: "q", right: "d", mute: "m", fullscreen: "f11" };
const KEY_LABELS = [
  ["up", "Monter"],
  ["down", "Descendre"],
  ["left", "Gauche"],
  ["right", "Droite"],
  ["mute", "Couper / activer son"],
  ["fullscreen", "Plein écran"],
];
const DIFF_NAMES = { easy: "FACILE", medium: "NORMAL", hard: "DIFFICILE" };
const REF_W = 480;
const REF_H = 270;

function normalizeKeyValue(val) {
  if (!val || typeof val !== "string") return "";
  if (val.startsWith("Key") && val.length === 4) return val.slice(3).toLowerCase();
  if (val.startsWith("Digit") && val.length === 6) return val.slice(5).toLowerCase();
  return val.toLowerCase();
}

function prettyKey(key) {
  if (!key) return "?";
  const norm = normalizeKeyValue(key);
  if (norm === " ") return "Espace";
  return norm.toUpperCase();
}

class SoulTourClient {
  constructor() {
    this.canvas = document.getElementById("game-canvas");
    this.ctx = this.canvas.getContext("2d");
    this.assets = new AssetBank();
    this.audio = new AudioManager();
    this.transition = new TransitionManager();
    this.story = new StoryController(this);

    this.boot = null;
    this.ws = null;
    this.state = null;
    this.localScreen = "HUB";
    this.lastScreen = null;

    this.keysDown = new Set();
    this.mouseX = 0;
    this.mouseY = 0;
    this.selectedLockedWorld = null;
    this.pauseModalOpen = false;
    this.classModalOpen = false;
    this.listeningAction = null;
    this.lastRenderedCardsKey = "";
    this.lastRenderedClassKey = "";
    this.showHitboxes = false;

    this.bossDeathAnim = null;
    this.victoryParticles = [];
    this.screenShake = 0;
    this._seenBossDeathKey = "";

    this.camX = 0;
    this.camY = 0;
    this.zoom = 3;
    this.userZoomFactor = 1.0;
    this.mapZoom = 1.0;
    this.mapPanX = 0;
    this.mapPanY = 0;
    this._mapDrag = null;
    this._suppressNextMapClick = false;
    this.timeS = 0;
    this.lastFrame = performance.now();
    this.inputTimer = 0;

    const saved = this._loadLocalPrefs();
    const migratedKeys = {};
    if (saved.keybinds && typeof saved.keybinds === "object") {
      for (const [k, v] of Object.entries(saved.keybinds)) {
        migratedKeys[k] = normalizeKeyValue(v) || DEFAULT_KEYS[k];
      }
    }
    this.keybinds = { ...DEFAULT_KEYS, ...migratedKeys };
    this.audio.setMusicVolume(saved.musicVolume ?? 0.4);
    this.audio.setSfxVolume(saved.sfxVolume ?? 0.65);

    this._bindDom();
    this._resize();
    this._init();
  }

  get storyBeatId() {
    return this.story.beatId;
  }

  _loadLocalPrefs() {
    try { return JSON.parse(localStorage.getItem("soul_tour_prefs") || "{}"); } catch { return {}; }
  }

  _saveLocalPrefs() {
    try {
      localStorage.setItem("soul_tour_prefs", JSON.stringify({
        musicVolume: this.audio.musicVolume,
        sfxVolume: this.audio.sfxVolume,
        keybinds: this.keybinds,
      }));
    } catch {}
  }

  async _init() {
    const res = await fetch("/api/bootstrap");
    this.boot = await res.json();
    if (this.boot?.asset_manifest) {
      this.assets.setManifest(this.boot.asset_manifest);
    }
    this._renderKeybinds();
    this._syncVolumeUi();
    this._connectWs();
    this.audio.playMusic("hub");
    requestAnimationFrame((t) => this._loop(t));
  }

  _connectWs() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    this.ws = new WebSocket(`${proto}://${location.host}/ws`);
    this.ws.onmessage = (ev) => {
      try {
        const pkt = JSON.parse(ev.data);
        if (pkt.type === "error") {
          alert(pkt.message);
          return;
        }
        this._onServerState(pkt);
      } catch {}
    };
    this.ws.onclose = () => {
      setTimeout(() => this._connectWs(), 1500);
    };
  }

  _send(obj) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(obj));
    }
  }

  _onServerState(pkt) {
    const prevScreen = this.lastScreen;
    this.state = pkt;

    if (Array.isArray(pkt.events)) {
      for (const evt of pkt.events) {
        this.audio.playSfx(evt);
        if (evt === "boss_phase_2" || evt === "boss_phase_3") {
          this.screenShake = 0.55;
        }
      }
    }

    if (pkt.screen !== "RUN" || !pkt.run || pkt.run.status === "PLAYING") {
      this.bossDeathAnim = null;
      this.victoryParticles = [];
      this._seenBossDeathKey = "";
    } else if (pkt.run.status === "VICTORY" && pkt.run.boss_death) {
      const bd = pkt.run.boss_death;
      const bdKey = `${pkt.run.world_id}:${bd.name}:${Math.round(bd.x)}:${Math.round(bd.y)}`;
      if (this._seenBossDeathKey !== bdKey) {
        this._seenBossDeathKey = bdKey;
        this._startBossDeathAnim(pkt.run.world_id, bd);
      }
    }

    if (prevScreen !== null && prevScreen !== pkt.screen) {
      const targetMusic = pkt.screen === "RUN" ? (pkt.run?.world_id || "lyon") : "hub";
      this.audio.playMusic(targetMusic);

      if (prevScreen === "WORLD_MAP" && pkt.screen === "RUN") {
        document.activeElement?.blur?.();
        const focus = this._worldNodeScreenPos(pkt.run?.world_id || "lyon");
        this.transition.start("map_zoom", () => { this.localScreen = pkt.screen; this._updateOverlays(); }, { focus, sourceCanvas: this.canvas });
      } else if (prevScreen === "RUN" && pkt.screen !== "RUN") {
        const focus = this._myPlayerScreenPos();
        this.transition.start("iris", () => { this.localScreen = pkt.screen; this._updateOverlays(); }, { focus });
      } else {
        if (pkt.screen === "RUN") document.activeElement?.blur?.();
        this.transition.start("fade", () => { this.localScreen = pkt.screen; this._updateOverlays(); });
      }
    } else {
      this.localScreen = pkt.screen;
      this._updateOverlays();
    }
    this.lastScreen = pkt.screen;

    document.getElementById("lan-bar").classList.remove("hidden");
    document.getElementById("lobby-count").textContent = `${pkt.lobby.length}/${pkt.max_players}`;
    document.getElementById("role-badge").textContent = pkt.is_host ? "Hôte" : "Invité";
    document.getElementById("btn-copy-lan").dataset.url = pkt.lan_url || location.origin;
    document.getElementById("btn-dev-unlock").classList.toggle("hidden", !(pkt.save.dev_mode && pkt.is_host));
    const godBtn = document.getElementById("btn-dev-god");
    godBtn.classList.toggle("hidden", !(pkt.save.dev_mode && pkt.is_host));
    const godOn = Boolean(pkt.save.dev_god_mode);
    godBtn.textContent = godOn ? "[DEV] Mode Dieu : ON" : "[DEV] Mode Dieu : OFF";
    godBtn.style.borderColor = godOn ? "#4ade80" : "#fb7185";
    godBtn.style.color = godOn ? "#86efac" : "#fda4af";

    document.getElementById("hub-souls").textContent = pkt.save.lantern_souls;
    document.getElementById("map-souls").textContent = pkt.save.lantern_souls;
    const diff = pkt.save.settings?.difficulty || "medium";
    document.getElementById("map-diff").textContent = DIFF_NAMES[diff] || "NORMAL";
    document.querySelectorAll(".diff-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.diff === diff);
      b.disabled = !pkt.is_host;
    });
    document.getElementById("diff-host-note").textContent = pkt.is_host ? "" : "(géré par l'hôte)";
    const cityCount = Math.max(5, Math.min(20, Number(pkt.save.settings?.city_count || 20)));
    const cSlider = document.getElementById("cities-slider");
    const cVal = document.getElementById("cities-val");
    const cMinus = document.getElementById("cities-minus");
    const cPlus = document.getElementById("cities-plus");
    if (cSlider) { cSlider.value = String(cityCount); cSlider.disabled = !pkt.is_host; }
    if (cVal) cVal.textContent = `${cityCount}`;
    if (cMinus) cMinus.disabled = !pkt.is_host;
    if (cPlus) cPlus.disabled = !pkt.is_host;
    const cNote = document.getElementById("cities-host-note");
    if (cNote) cNote.textContent = pkt.is_host ? "" : "(géré par l'hôte)";
    const rBtn = document.getElementById("btn-reset-save");
    const rNote = document.getElementById("reset-host-note");
    if (rBtn) rBtn.disabled = !pkt.is_host;
    if (rNote) rNote.textContent = pkt.is_host ? "" : "(géré par l'hôte)";

    document.getElementById("btn-open-map").disabled = !pkt.is_host;
    document.getElementById("btn-map-back").disabled = !pkt.is_host;
    document.getElementById("btn-end-replay").disabled = !pkt.is_host;
    document.getElementById("btn-end-map").disabled = !pkt.is_host;
    document.getElementById("hub-guest-wait").classList.toggle("hidden", pkt.is_host);
    document.getElementById("end-guest-note").classList.toggle("hidden", pkt.is_host);

    this._updateCardsOverlay();
    this._updateEndOverlay();
    this._updateRespawnBanner();
    this._updateClassUi();
    this.story.sync();
  }

  _updateClassUi() {
    const classesMap = this.boot?.classes?.classes || {};
    const youClass = this.state?.you_class || null;
    const hubBtn = document.getElementById("btn-hub-class");
    if (hubBtn) {
      const activeCfg = classesMap[youClass] || classesMap.archer;
      if (activeCfg) {
        hubBtn.textContent = `CLASSE : ${activeCfg.name.toUpperCase()}`;
        hubBtn.style.borderColor = activeCfg.color || "#5a7294";
        hubBtn.style.color = activeCfg.color || "#e2e8f0";
      }
    }

    const modal = document.getElementById("ui-class-modal");
    const closeBtn = document.getElementById("btn-class-close");
    if (!modal) return;
    const mustPick = Boolean(this.state && !youClass);
    const shouldShow = mustPick || (this.classModalOpen && this.localScreen === "HUB");
    modal.classList.toggle("hidden", !shouldShow);
    if (closeBtn) closeBtn.classList.toggle("hidden", mustPick);
    if (!shouldShow) {
      this.lastRenderedClassKey = "";
      return;
    }

    const key = JSON.stringify({ youClass, ids: Object.keys(classesMap) });
    if (key === this.lastRenderedClassKey) return;
    this.lastRenderedClassKey = key;

    const grid = document.getElementById("class-cards");
    if (!grid) return;
    const weaponsMap = this.boot?.weapons?.weapons || {};
    grid.innerHTML = "";
    for (const [cid, cfg] of Object.entries(classesMap)) {
      const card = document.createElement("div");
      card.className = "class-card" + (youClass === cid ? " selected" : "");
      card.style.borderColor = cfg.color || "#5a7294";
      const { primaryUrl, singleUrl, fallbackDataUrl } = this.assets.spriteSrcWithFallback(cfg.sprite || `player_${cid}`, 96, 112, cfg.color || "#7dd3fc");
      const starterName = weaponsMap[cfg.starter_weapon]?.name || cfg.starter_weapon;
      const unlockNames = (cfg.weapons || []).filter((wid) => wid !== cfg.starter_weapon).map((wid) => weaponsMap[wid]?.name || wid);
      card.innerHTML = `
        <div class="class-sprite-box" style="border-color:${cfg.color || "#5a7294"}66">
          <img class="class-sprite" src="${primaryUrl}" alt="${cfg.name}" />
        </div>
        <div class="class-card-name" style="color:${cfg.color}">${cfg.name}</div>
        <div class="class-card-title" style="color:${cfg.color}">${cfg.title || ""}</div>
        <div class="class-card-desc">${cfg.description || ""}</div>
        <div class="class-stats">
          <span class="class-stat-pill">${Math.round(cfg.base_max_hp)} PV</span>
          <span class="class-stat-pill">VIT ${Math.round(cfg.base_speed)}</span>
          <span class="class-stat-pill">ZONE ×${Number(cfg.base_area_mult || 1).toFixed(2)}</span>
          <span class="class-stat-pill">DASH ${Number(cfg.dash_cooldown_max || 4).toFixed(1)}s</span>
        </div>
        <div class="class-weapons">
          <div><strong style="color:${cfg.color}">Départ :</strong> ${starterName}</div>
          <div><strong>Déblocables :</strong> ${unlockNames.join(", ")}</div>
        </div>
      `;
      const imgEl = card.querySelector(".class-sprite");
      if (imgEl) {
        let stage = 0;
        imgEl.onerror = () => {
          stage++;
          if (stage === 1) imgEl.src = singleUrl;
          else { imgEl.onerror = null; imgEl.src = fallbackDataUrl; }
        };
      }
      card.addEventListener("click", (e) => {
        e.currentTarget.blur?.();
        this.classModalOpen = false;
        this.lastRenderedClassKey = "";
        this._send({ type: "select_class", class_id: cid });
        modal.classList.add("hidden");
      });
      grid.appendChild(card);
    }
  }

  _updateOverlays() {
    const s = this.localScreen;
    document.getElementById("ui-hub").classList.toggle("hidden", s !== "HUB");
    document.getElementById("ui-map").classList.toggle("hidden", s !== "WORLD_MAP");
    document.getElementById("ui-settings").classList.toggle("hidden", s !== "SETTINGS");
    if (s !== "RUN") {
      this.pauseModalOpen = false;
      document.getElementById("ui-pause").classList.add("hidden");
      document.getElementById("ui-cards").classList.add("hidden");
      document.getElementById("ui-end").classList.add("hidden");
      document.getElementById("ui-respawn").classList.add("hidden");
      document.body.style.cursor = "default";
    }
  }

  _setPauseModal(open) {
    this.pauseModalOpen = Boolean(open);
    document.getElementById("ui-pause").classList.toggle("hidden", !this.pauseModalOpen);
    const isHost = Boolean(this.state?.is_host);
    document.getElementById("btn-pause-quit").disabled = !isHost;
    document.getElementById("pause-guest-note").classList.toggle("hidden", isHost);
    if (isHost) this._send({ type: "action", action: "set_pause", paused: this.pauseModalOpen });
  }

  _updateCardsOverlay() {
    const el = document.getElementById("ui-cards");
    const run = this.state?.run;
    if (this.localScreen !== "RUN" || !run || !run.you_cards || run.you_cards.length === 0 || run.status === "VICTORY" || run.status === "DEFEAT") {
      el.classList.add("hidden");
      this.lastRenderedCardsKey = "";
      return;
    }
    el.classList.remove("hidden");
    el.classList.toggle("solo-modal", !run.is_multi);
    el.classList.toggle("coop-dock", run.is_multi);

    const key = JSON.stringify(run.you_cards.map((c) => `${c.kind}:${c.item_id}:${c.target_level}`));
    if (key === this.lastRenderedCardsKey) return;
    this.lastRenderedCardsKey = key;

    const list = document.getElementById("cards-list");
    list.innerHTML = "";
    run.you_cards.forEach((card, idx) => {
      const div = document.createElement("div");
      div.className = "card";
      div.style.borderColor = card.color || "#5a7294";
      const isWeapon = card.kind === "new_weapon" || card.kind === "weapon_upgrade";
      const { url, fallbackDataUrl } = this.assets.iconSrcWithFallback(card.item_id, card.color);
      const genericSealUrl = this.assets.iconUrl("seal");
      div.innerHTML = `
        <div class="card-key">[${idx + 1}]</div>
        <img class="card-icon" src="${url}" alt="" />
        <div class="card-title">${card.title}</div>
        <div class="card-sub" style="color:${card.color}">${card.subtitle}</div>
        <div class="card-desc">${card.description}</div>
      `;
      const iconImg = div.querySelector(".card-icon");
      if (iconImg) {
        let stage = 0;
        iconImg.onerror = () => {
          stage++;
          if (!isWeapon && stage === 1) iconImg.src = genericSealUrl;
          else { iconImg.onerror = null; iconImg.src = fallbackDataUrl; }
        };
      }
      div.onclick = () => this._send({ type: "select_card", index: idx });
      list.appendChild(div);
    });
  }

  _worldDisplayName(worldId) {
    const wld = (this.boot?.worlds?.worlds || []).find((x) => x.id === worldId);
    return wld?.short_name || wld?.name || worldId;
  }

  _startBossDeathAnim(worldId, bd) {
    const burst = [];
    const palette = ["#fef08a", "#fde047", "#7dd3fc", "#5eead4", "#fb923c", "#ffffff"];
    for (let i = 0; i < 96; i++) {
      const ang = (Math.PI * 2 * i) / 96 + (Math.random() - 0.5) * 0.25;
      const spd = 45 + Math.random() * 210;
      burst.push({
        x: bd.x, y: bd.y,
        vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd - (Math.random() * 35),
        r: 2.5 + Math.random() * 5.5, col: palette[i % palette.length],
        delay: Math.random() * 0.45, life: 0.9 + Math.random() * 1.4, age: 0,
        rise: Math.random() > 0.38,
      });
    }
    this.bossDeathAnim = {
      worldId, x: bd.x, y: bd.y, name: bd.name || "Boss", phase: bd.phase || 1,
      t: 0, duration: 2.6, done: false, flashPlayed: false, particles: burst,
    };
    this.screenShake = 0.85;
    this.victoryParticles = [];
  }

  _spawnVictoryParticle() {
    const w = window.innerWidth, h = window.innerHeight;
    this.victoryParticles.push({
      x: Math.random() * w, y: h + 16,
      vx: (Math.random() - 0.5) * 32, vy: 42 + Math.random() * 88,
      r: 2 + Math.random() * 4.5,
      col: Math.random() > 0.45 ? "#fde047" : (Math.random() > 0.5 ? "#7dd3fc" : "#4ade80"),
      phase: Math.random() * Math.PI * 2,
    });
  }

  _updateBossEffects(dt) {
    if (this.screenShake > 0) this.screenShake = Math.max(0, this.screenShake - dt);
    const anim = this.bossDeathAnim;
    if (anim && !anim.done) {
      anim.t += dt;
      if (anim.t < 2.05) {
        this.screenShake = Math.max(this.screenShake, 0.25 + 0.55 * (anim.t / 2.05));
      } else if (!anim.flashPlayed) {
        anim.flashPlayed = true;
        this.screenShake = 0.95;
        this.audio.playSfx("boss_spawn");
      }
      for (const pt of anim.particles) {
        if (anim.t < pt.delay) continue;
        pt.age += dt;
        pt.x += pt.vx * dt; pt.y += pt.vy * dt;
        pt.vx *= Math.pow(0.28, dt); pt.vy *= Math.pow(0.28, dt);
        if (pt.rise) pt.vy -= 52 * dt;
      }
      if (anim.t >= anim.duration) {
        anim.done = true;
        for (let i = 0; i < 42; i++) {
          this._spawnVictoryParticle();
          this.victoryParticles[this.victoryParticles.length - 1].y = Math.random() * window.innerHeight;
        }
        this.story.sync();
        this._updateEndOverlay();
      }
    }

    const run = this.state?.run;
    if (this.localScreen === "RUN" && run?.status === "VICTORY" && (!anim || anim.done)) {
      if (this.victoryParticles.length < 72 && Math.random() < 0.65) this._spawnVictoryParticle();
      const next = [];
      for (const pt of this.victoryParticles) {
        pt.y -= pt.vy * dt;
        pt.x += (pt.vx + Math.sin(this.timeS * 2.2 + pt.phase) * 20) * dt;
        if (pt.y > -24) next.push(pt);
      }
      this.victoryParticles = next;
    }
  }

  _updateEndOverlay() {
    const el = document.getElementById("ui-end");
    const run = this.state?.run;
    const animBlocking = Boolean(this.bossDeathAnim && !this.bossDeathAnim.done);
    if (
      this.localScreen !== "RUN" || !run ||
      (run.status !== "VICTORY" && run.status !== "DEFEAT") ||
      animBlocking || Boolean(this.storyBeatId)
    ) {
      el.classList.add("hidden");
      return;
    }
    const wasHidden = el.classList.contains("hidden");
    el.classList.remove("hidden");
    if (this.pauseModalOpen) this._setPauseModal(false);
    const victory = run.status === "VICTORY";
    const cityName = this._worldDisplayName(run.world_id);
    const panel = document.getElementById("end-panel");
    panel.classList.toggle("victory", victory);
    panel.classList.toggle("defeat", !victory);
    if (wasHidden) {
      panel.style.animation = "none";
      void panel.offsetWidth;
      panel.style.animation = "";
    }
    document.getElementById("end-title").textContent = victory ? `VICTOIRE — ${cityName.toUpperCase()} PURIFIÉ` : "ÉQUIPE TOMBÉE";
    document.getElementById("end-title").style.color = victory ? "#4ade80" : "#ff5d73";
    document.getElementById("btn-end-replay").textContent = `Rejouer ${cityName}`;
    const mm = String(Math.floor(run.elapsed / 60)).padStart(2, "0");
    const ss = String(Math.floor(run.elapsed % 60)).padStart(2, "0");
    document.getElementById("end-stats").innerHTML =
      `Temps : <strong>${mm}:${ss}</strong> &nbsp;•&nbsp; Niveau : <strong>${run.team_level}</strong><br>` +
      `Ennemis vaincus : <strong>${run.team_kills}</strong> &nbsp;•&nbsp; Âmes : <strong>${run.team_souls}</strong><br>` +
      (victory
        ? `+${run.victory_souls_reward} âmes ajoutées à la Lanterne !`
        : `Votre dépouille attend sur ${cityName} (1–2 objets récupérables).`);
  }

  _updateRespawnBanner() {
    const banner = document.getElementById("ui-respawn");
    const run = this.state?.run;
    if (this.localScreen !== "RUN" || !run || run.status !== "PLAYING") {
      banner.classList.add("hidden");
      return;
    }
    const me = run.players.find((p) => p.id === this.state.you_id);
    if (me && !me.alive) {
      banner.classList.remove("hidden");
      document.getElementById("respawn-sec").textContent = Math.max(0, Math.ceil(me.respawn_timer));
    } else {
      banner.classList.add("hidden");
    }
  }

  _renderKeybinds() {
    const grid = document.getElementById("keybind-grid");
    grid.innerHTML = "";
    for (const [action, label] of KEY_LABELS) {
      const row = document.createElement("div");
      row.className = "kb-row";
      const span = document.createElement("span");
      span.textContent = label;
      const btn = document.createElement("button");
      btn.className = "kb-btn" + (this.listeningAction === action ? " listening" : "");
      btn.textContent = this.listeningAction === action ? "Touche..." : prettyKey(this.keybinds[action]);
      btn.onclick = () => {
        this.listeningAction = this.listeningAction === action ? null : action;
        this._renderKeybinds();
      };
      row.append(span, btn);
      grid.appendChild(row);
    }
  }

  _syncVolumeUi() {
    const mp = Math.round(this.audio.musicVolume * 100);
    const sp = Math.round(this.audio.sfxVolume * 100);
    document.getElementById("music-slider").value = mp;
    document.getElementById("music-pct").textContent = `${mp}%`;
    document.getElementById("sfx-slider").value = sp;
    document.getElementById("sfx-pct").textContent = `${sp}%`;
  }

  _bindDom() {
    window.addEventListener("resize", () => this._resize());
    window.addEventListener("pointerdown", () => this.audio.unlock(), { once: false });

    window.addEventListener("keydown", (e) => {
      this.audio.unlock();
      const key = (e.key || "").toLowerCase();
      if (this.listeningAction) {
        e.preventDefault();
        if (e.key === "Escape") this.listeningAction = null;
        else if (!["Shift", "Control", "Alt", "Meta", "AltGraph"].includes(e.key)) {
          this.keybinds[this.listeningAction] = key;
          this._saveLocalPrefs();
          this.listeningAction = null;
        }
        this._renderKeybinds();
        return;
      }
      if (key === this.keybinds.fullscreen || e.code === "F11") {
        e.preventDefault();
        if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {});
        else document.exitFullscreen?.().catch(() => {});
        return;
      }
      if (key === this.keybinds.mute) { this.audio.toggleMute(); return; }
      this.keysDown.add(key);
      if (this.transition.blocking) return;

      if (this.storyBeatId) {
        if (e.code === "Space" || e.code === "Enter") { e.preventDefault(); this.story.advance(); }
        return;
      }
      if (this.localScreen === "HUB") {
        if (this.classModalOpen || (this.state && !this.state.you_class)) {
          if (e.code === "Escape" && this.state?.you_class) { this.classModalOpen = false; this._updateClassUi(); }
          return;
        }
        if (e.code === "Enter" && this.state?.is_host) {
          const seen = this.state?.save?.seen_story_beats || [];
          this._send({ type: "action", action: seen.includes("intro") ? "set_screen" : "play_intro", screen: "WORLD_MAP" });
        }
      } else if (this.localScreen === "WORLD_MAP") {
        if (e.code === "Enter" && this.state?.is_host) this._send({ type: "action", action: "start_run", world_id: "lyon" });
        else if (e.code === "Escape" && this.state?.is_host) this._send({ type: "action", action: "set_screen", screen: "HUB" });
      } else if (this.localScreen === "SETTINGS") {
        if (e.code === "Escape" && this.state?.is_host) this._send({ type: "action", action: "set_screen", screen: this._settingsReturn || "HUB" });
      } else if (this.localScreen === "RUN" && this.state?.run) {
        const cards = this.state.run.you_cards || [];
        const isEnd = this.state.run.status === "VICTORY" || this.state.run.status === "DEFEAT";
        if (e.code === "Escape" && !isEnd && !(cards.length > 0 && !this.state.run.is_multi)) {
          this._setPauseModal(!this.pauseModalOpen);
          return;
        }
        if (this.pauseModalOpen) return;
        if (key === "h" && !isEnd) { this.showHitboxes = !this.showHitboxes; return; }
        if ((e.code === "Space" || e.key === " ") && !isEnd && this.state.run.status === "PLAYING") {
          e.preventDefault();
          this.dashQueued = true;
          this._send({ type: "dash" });
          return;
        }
        if (cards.length > 0) {
          if (e.code === "Digit1" || e.code === "Numpad1") this._send({ type: "select_card", index: 0 });
          if (e.code === "Digit2" || e.code === "Numpad2") this._send({ type: "select_card", index: 1 });
          if (e.code === "Digit3" || e.code === "Numpad3") this._send({ type: "select_card", index: 2 });
        }
      }
    });

    window.addEventListener("keyup", (e) => { this.keysDown.delete((e.key || "").toLowerCase()); });
    window.addEventListener("blur", () => { this.keysDown.clear(); });
    window.addEventListener("mousemove", (e) => {
      this.mouseX = e.clientX; this.mouseY = e.clientY;
      if (this._mapDrag && this.localScreen === "WORLD_MAP") {
        const dx = e.clientX - this._mapDrag.startX, dy = e.clientY - this._mapDrag.startY;
        if (Math.hypot(dx, dy) > 5) this._mapDrag.moved = true;
        this.mapPanX = this._mapDrag.origPanX + dx;
        this.mapPanY = this._mapDrag.origPanY + dy;
        this._clampMapPan();
      }
    });
    this.canvas.addEventListener("mousedown", (e) => {
      if (this.localScreen === "WORLD_MAP" && e.button === 0 && this.mapZoom > 1.01 && !this.transition.blocking && !this.storyBeatId) {
        this._mapDrag = { startX: e.clientX, startY: e.clientY, origPanX: this.mapPanX, origPanY: this.mapPanY, moved: false };
      }
    });
    window.addEventListener("mouseup", () => {
      if (this._mapDrag) {
        if (this._mapDrag.moved) this._suppressNextMapClick = true;
        this._mapDrag = null;
      }
    });
    this.canvas.addEventListener("wheel", (e) => {
      if (this.pauseModalOpen || this.storyBeatId || this.transition.blocking) return;
      if (this.localScreen === "RUN") {
        e.preventDefault();
        this.userZoomFactor = Math.max(0.5, Math.min(2.2, this.userZoomFactor * (e.deltaY < 0 ? 1.12 : 1 / 1.12)));
      } else if (this.localScreen === "WORLD_MAP") {
        e.preventDefault();
        const oldZ = this.mapZoom;
        const newZ = Math.max(1.0, Math.min(3.5, oldZ * (e.deltaY < 0 ? 1.18 : 1 / 1.18)));
        this.mapPanX = e.clientX - ((e.clientX - this.mapPanX) / oldZ) * newZ;
        this.mapPanY = e.clientY - ((e.clientY - this.mapPanY) / oldZ) * newZ;
        this.mapZoom = newZ;
        this._clampMapPan();
      }
    }, { passive: false });

    this.canvas.addEventListener("click", (e) => {
      if (this._suppressNextMapClick) { this._suppressNextMapClick = false; return; }
      if (this.localScreen !== "WORLD_MAP" || this.transition.blocking) return;
      const { worlds } = this._visibleMapWorlds();
      for (const wld of worlds) {
        const pos = this._worldNodeScreenPos(wld.id);
        if (Math.hypot(e.clientX - pos.x, e.clientY - pos.y) <= 26) {
          const unlocked = this.state?.save?.unlocked_worlds?.includes(wld.id);
          if (wld.playable && unlocked) {
            this.selectedLockedWorld = null;
            if (this.state?.is_host) this._send({ type: "action", action: "start_run", world_id: wld.id });
          } else {
            this.selectedLockedWorld = wld;
          }
          return;
        }
      }
      this.selectedLockedWorld = null;
    });

    document.getElementById("btn-open-map").onclick = () => {
      const seen = this.state?.save?.seen_story_beats || [];
      this._send({ type: "action", action: seen.includes("intro") ? "set_screen" : "play_intro", screen: "WORLD_MAP" });
    };
    const storyBox = document.getElementById("story-box");
    if (storyBox) storyBox.onclick = () => this.story.advance();
    const storySkip = document.getElementById("btn-story-skip");
    if (storySkip) {
      storySkip.onclick = (e) => {
        e.stopPropagation();
        if (this.state?.is_host && this.storyBeatId) {
          this._send({ type: "action", action: "complete_story_beat", beat_id: this.storyBeatId });
        }
      };
    }
    document.getElementById("btn-hub-class").onclick = () => { this.classModalOpen = true; this._updateClassUi(); };
    document.getElementById("btn-class-close").onclick = () => { this.classModalOpen = false; this._updateClassUi(); };
    document.getElementById("btn-hub-settings").onclick = () => {
      this._settingsReturn = "HUB";
      if (this.state?.is_host) this._send({ type: "action", action: "set_screen", screen: "SETTINGS" });
      else { this.localScreen = "SETTINGS"; this._updateOverlays(); }
    };
    document.getElementById("btn-map-back").onclick = () => this._send({ type: "action", action: "set_screen", screen: "HUB" });
    document.getElementById("btn-map-settings").onclick = () => {
      this._settingsReturn = "WORLD_MAP";
      if (this.state?.is_host) this._send({ type: "action", action: "set_screen", screen: "SETTINGS" });
      else { this.localScreen = "SETTINGS"; this._updateOverlays(); }
    };
    document.getElementById("btn-settings-back").onclick = () => {
      this.listeningAction = null;
      const target = this._settingsReturn || "HUB";
      if (this.state?.is_host) this._send({ type: "action", action: "set_screen", screen: target });
      else { this.localScreen = target; this._updateOverlays(); }
    };
    document.getElementById("btn-end-replay").onclick = () => this._send({ type: "action", action: "replay" });
    document.getElementById("btn-end-map").onclick = () => this._send({ type: "action", action: "exit_run" });
    document.getElementById("btn-pause-resume").onclick = () => this._setPauseModal(false);
    document.getElementById("btn-pause-quit").onclick = () => {
      if (!this.state?.is_host) return;
      this._setPauseModal(false);
      this._send({ type: "action", action: "exit_run" });
    };
    document.getElementById("btn-buy-world").onclick = () => {
      if (!this.selectedLockedWorld || !this.state?.is_host) return;
      this._send({ type: "action", action: "buy_world", world_id: this.selectedLockedWorld.id });
      this.selectedLockedWorld = null;
    };
    document.getElementById("btn-copy-lan").onclick = (e) => {
      navigator.clipboard?.writeText(e.target.dataset.url || location.origin).catch(() => {});
      e.target.textContent = "Copié !";
      setTimeout(() => { e.target.textContent = "Copier lien LAN"; }, 1400);
    };
    document.getElementById("btn-dev-unlock").onclick = (e) => { e.target.blur(); this._send({ type: "action", action: "dev_unlock_all" }); };
    document.getElementById("btn-dev-god").onclick = (e) => { e.target.blur(); this._send({ type: "action", action: "dev_toggle_god" }); };
    document.getElementById("player-name-input").onchange = (e) => this._send({ type: "join", name: e.target.value });

    const updateMusic = (v) => {
      this.audio.setMusicVolume(v); this._syncVolumeUi(); this._saveLocalPrefs();
      if (this.state?.is_host) this._send({ type: "action", action: "update_settings", music_volume: this.audio.musicVolume });
    };
    const updateSfx = (v) => {
      this.audio.setSfxVolume(v); this._syncVolumeUi(); this._saveLocalPrefs();
      if (this.state?.is_host) this._send({ type: "action", action: "update_settings", sfx_volume: this.audio.sfxVolume });
    };
    document.getElementById("music-slider").oninput = (e) => updateMusic(e.target.value / 100);
    document.getElementById("music-minus").onclick = () => updateMusic(this.audio.musicVolume - 0.1);
    document.getElementById("music-plus").onclick = () => updateMusic(this.audio.musicVolume + 0.1);
    document.getElementById("sfx-slider").oninput = (e) => updateSfx(e.target.value / 100);
    document.getElementById("sfx-minus").onclick = () => updateSfx(this.audio.sfxVolume - 0.1);
    document.getElementById("sfx-plus").onclick = () => updateSfx(this.audio.sfxVolume + 0.1);
    document.querySelectorAll(".diff-btn").forEach((b) => {
      b.onclick = () => { if (this.state?.is_host) this._send({ type: "action", action: "update_settings", difficulty: b.dataset.diff }); };
    });
    const updateCityCount = (n) => {
      if (!this.state?.is_host) return;
      const clamped = Math.max(5, Math.min(20, Math.round(Number(n) || 20)));
      this.selectedLockedWorld = null;
      document.getElementById("cities-val").textContent = `${clamped}`;
      document.getElementById("cities-slider").value = String(clamped);
      this._send({ type: "action", action: "update_settings", city_count: clamped });
    };
    document.getElementById("cities-slider").oninput = (e) => updateCityCount(e.target.value);
    document.getElementById("cities-minus").onclick = () => updateCityCount((Number(this.state?.save?.settings?.city_count) || 20) - 1);
    document.getElementById("cities-plus").onclick = () => updateCityCount((Number(this.state?.save?.settings?.city_count) || 20) + 1);
    document.getElementById("btn-reset-keys").onclick = () => {
      this.keybinds = { ...DEFAULT_KEYS }; this._saveLocalPrefs(); this.listeningAction = null; this._renderKeybinds();
    };
    const resetSaveBtn = document.getElementById("btn-reset-save");
    if (resetSaveBtn) {
      let confirmTimer = null, armed = false;
      const disarm = () => {
        armed = false;
        if (confirmTimer) { clearTimeout(confirmTimer); confirmTimer = null; }
        resetSaveBtn.classList.remove("confirm");
        resetSaveBtn.textContent = "Tout réinitialiser";
      };
      resetSaveBtn.onclick = () => {
        if (!this.state?.is_host) return;
        if (!armed) {
          armed = true;
          resetSaveBtn.classList.add("confirm");
          resetSaveBtn.textContent = "Cliquer encore pour confirmer !";
          confirmTimer = setTimeout(disarm, 4500);
          return;
        }
        disarm();
        try { localStorage.removeItem("soul_tour_prefs"); } catch {}
        this.keybinds = { ...DEFAULT_KEYS };
        this._renderKeybinds();
        this.classModalOpen = false;
        this.lastRenderedClassKey = "";
        this._send({ type: "action", action: "reset_save" });
      };
    }
  }

  _resize() {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = window.innerWidth, h = window.innerHeight;
    this.canvas.width = Math.floor(w * dpr);
    this.canvas.height = Math.floor(h * dpr);
    this.canvas.style.width = `${w}px`;
    this.canvas.style.height = `${h}px`;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  _visibleMapWorlds() {
    const allWorlds = this.boot?.worlds?.worlds || [];
    const unlockedSet = new Set(this.state?.save?.unlocked_worlds || []);
    const activeIds = this.state?.save?.active_city_ids;
    let route;
    if (Array.isArray(activeIds) && activeIds.length > 0) {
      const byId = new Map(allWorlds.map((w) => [w.id, w]));
      route = activeIds.map((id) => byId.get(id)).filter(Boolean);
    } else {
      route = allWorlds
        .filter((x) => !(x.hidden || x.off_map))
        .sort((a, b) => Number(a.unlock_cost || 0) - Number(b.unlock_cost || 0));
    }
    const secrets = allWorlds.filter((x) => (x.hidden || x.off_map) && unlockedSet.has(x.id));
    return { route, worlds: [...route, ...secrets] };
  }

  _clampMapPan() {
    const w = window.innerWidth, h = window.innerHeight;
    if (this.mapZoom <= 1.001) {
      this.mapZoom = 1.0; this.mapPanX = 0; this.mapPanY = 0; return;
    }
    this.mapPanX = Math.max(w - w * this.mapZoom, Math.min(0, this.mapPanX));
    this.mapPanY = Math.max(h - h * this.mapZoom, Math.min(0, this.mapPanY));
  }

  _worldNodeScreenPos(worldId) {
    const worlds = this.boot?.worlds?.worlds || [];
    const wld = worlds.find((x) => x.id === worldId) || worlds[0];
    let bx, by;
    if (wld && Array.isArray(wld.map_coords) && wld.map_coords.length === 2) {
      bx = wld.map_coords[0] * window.innerWidth;
      by = wld.map_coords[1] * window.innerHeight;
    } else {
      const [mx, my] = wld?.map_pos || [248, 108];
      bx = mx * window.innerWidth / REF_W;
      by = my * window.innerHeight / REF_H;
    }
    return { x: bx * this.mapZoom + this.mapPanX, y: by * this.mapZoom + this.mapPanY };
  }

  _myPlayerScreenPos() {
    const run = this.state?.run;
    if (!run) return { x: window.innerWidth / 2, y: window.innerHeight / 2 };
    const me = run.players.find((p) => p.id === this.state.you_id) || run.players[0];
    return { x: (me.x - this.camX) * this.zoom, y: (me.y - this.camY) * this.zoom };
  }

  _sendInput(dt) {
    if (this.localScreen !== "RUN" || !this.state?.run) return;
    this.inputTimer += dt;
    if (this.inputTimer < 1 / 60) return;
    this.inputTimer = 0;
    let mx = 0, my = 0;
    if (this.keysDown.has(this.keybinds.right) || this.keysDown.has("arrowright")) mx += 1;
    if (this.keysDown.has(this.keybinds.left) || this.keysDown.has("arrowleft")) mx -= 1;
    if (this.keysDown.has(this.keybinds.down) || this.keysDown.has("arrowdown")) my += 1;
    if (this.keysDown.has(this.keybinds.up) || this.keysDown.has("arrowup")) my -= 1;
    const aimX = this.camX + this.mouseX / Math.max(0.5, this.zoom);
    const aimY = this.camY + this.mouseY / Math.max(0.5, this.zoom);
    const dash = Boolean(this.dashQueued);
    this.dashQueued = false;
    this._send({ type: "input", move_x: mx, move_y: my, aim_x: aimX, aim_y: aimY, dash });
  }

  _loop(now) {
    const dt = Math.min(0.05, (now - this.lastFrame) / 1000);
    this.lastFrame = now;
    this.timeS += dt;
    this.audio.update(dt);
    this.transition.update(dt);
    this.story.update(dt);
    this._updateBossEffects(dt);
    this._sendInput(dt);

    const w = window.innerWidth, h = window.innerHeight, ctx = this.ctx;
    ctx.clearRect(0, 0, w, h);
    if (this.localScreen === "HUB" || this.localScreen === "SETTINGS") drawHub(this, ctx, w, h);
    else if (this.localScreen === "WORLD_MAP") drawWorldMap(this, ctx, w, h);
    else if (this.localScreen === "RUN" && this.state?.run) drawRun(this, ctx, w, h, this.state.run);

    this.transition.draw(ctx, w, h);
    requestAnimationFrame((t) => this._loop(t));
  }
}

window.addEventListener("DOMContentLoaded", () => { new SoulTourClient(); });
