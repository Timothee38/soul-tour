import { AssetBank } from "/static/assets.js";
import { AudioManager } from "/static/audio.js";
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

    this.boot = null;
    this.ws = null;
    this.state = null;
    this.localScreen = "HUB";
    this.lastScreen = null;
    this.dialogueIdx = 0;

    this.keysDown = new Set();
    this.mouseX = 0;
    this.mouseY = 0;
    this.hoverWorld = null;
    this.selectedLockedWorld = null;
    this.pauseModalOpen = false;
    this.classModalOpen = false;
    this.listeningAction = null;
    this.lastRenderedCardsKey = "";
    this.lastRenderedClassKey = "";
    this.showHitboxes = false;
    this.storyBeatId = null;
    this.storyQueue = [];
    this.storyHubLine = null;
    this.storyCurrentLine = null;
    this.storyFullText = "";
    this.storyCharIdx = 0;
    this.storyCharTimer = 0;
    this.storyEffect = null;
    this.storyParticles = [];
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

    // Local preferences (persisted per browser, migrate legacy e.code values to e.key)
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

    // Trigger SFX events
    if (Array.isArray(pkt.events)) {
      for (const evt of pkt.events) {
        this.audio.playSfx(evt);
        if (evt === "boss_phase_2" || evt === "boss_phase_3") {
          this.screenShake = 0.55;
        }
      }
    }

    // Track epic boss death sequence lifecycle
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

    // Smooth screen transition when server switches screen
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

    // Update LAN bar
    const lanBar = document.getElementById("lan-bar");
    lanBar.classList.remove("hidden");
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

    // Update save counters & difficulty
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

    // Guest hints
    document.getElementById("btn-open-map").disabled = !pkt.is_host;
    document.getElementById("btn-map-back").disabled = !pkt.is_host;
    document.getElementById("btn-end-replay").disabled = !pkt.is_host;
    document.getElementById("btn-end-map").disabled = !pkt.is_host;
    document.getElementById("hub-guest-wait").classList.toggle("hidden", pkt.is_host);
    document.getElementById("end-guest-note").classList.toggle("hidden", pkt.is_host);

    // Update cards & end panel
    this._updateCardsOverlay();
    this._updateEndOverlay();
    this._updateRespawnBanner();
    this._updateClassUi();
    this._syncStoryBeat();
  }

  _makeDeathPortraitDataUrl() {
    const c = document.createElement("canvas");
    c.width = 168; c.height = 196;
    const ctx = c.getContext("2d");
    // Stylized spectral Death silhouette with hooded cloak, glowing cyan eyes & golden lantern
    ctx.fillStyle = "rgba(18, 12, 34, 0.96)";
    ctx.beginPath();
    ctx.moveTo(22, 192);
    ctx.quadraticCurveTo(32, 68, 84, 18);
    ctx.quadraticCurveTo(136, 68, 146, 192);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = "#5e508c";
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.fillStyle = "#080612";
    ctx.beginPath();
    ctx.ellipse(84, 68, 30, 34, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#7dd3fc";
    ctx.shadowColor = "#38bdf8";
    ctx.shadowBlur = 12;
    ctx.beginPath();
    ctx.arc(71, 66, 6, 0, Math.PI * 2);
    ctx.arc(97, 66, 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 16;
    ctx.shadowColor = "#facc15";
    ctx.fillStyle = "#fde047";
    ctx.beginPath();
    ctx.arc(138, 122, 16, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = "#92400e";
    ctx.lineWidth = 3;
    ctx.strokeRect(126, 108, 24, 28);
    return c.toDataURL();
  }

  _formatStoryText(raw) {
    const souls = Math.max(this.state?.save?.total_kills || 0, this.state?.save?.lantern_souls || 0);
    const isMulti = (this.state?.lobby?.length || 1) > 1;
    let txt = String(raw || "").replace(/\{souls\}/g, String(souls));
    if (isMulti) {
      txt = txt.replace(/\bLe Passeur\b/g, "Les Passeurs");
    }
    return txt;
  }

  _syncStoryBeat() {
    const seen = this.state?.save?.seen_story_beats || [];
    const introSeen = seen.includes("intro");
    const openMapBtn = document.getElementById("btn-open-map");
    if (openMapBtn) {
      openMapBtn.textContent = introSeen ? "OUVRIR LA CARTE" : "JOUER";
    }

    const activeId = this.state?.save?.active_story_beat || null;
    const modal = document.getElementById("ui-story");
    if (!modal) return;

    // Defer Ossuary epilogue until the epic boss death sequence finishes
    if (activeId === "epilogue_paradise" && this.bossDeathAnim && !this.bossDeathAnim.done) {
      return;
    }

    if (!activeId || (this.state && !this.state.you_class)) {
      if (this.storyBeatId !== null && !activeId) {
        this.storyBeatId = null;
        this.storyCurrentLine = null;
        this.storyQueue = [];
        this.storyHubLine = null;
        this.storyEffect = null;
        modal.classList.add("hidden");
      }
      return;
    }

    if (activeId === this.storyBeatId) return;

    const beat = this.boot?.story?.beats?.[activeId];
    if (!beat) {
      if (this.state?.is_host) {
        this._send({ type: "action", action: "complete_story_beat", beat_id: activeId });
      }
      return;
    }

    this.storyBeatId = activeId;
    this.storyQueue = Array.isArray(beat.lines) ? beat.lines.map((l) => ({ ...l })) : [];
    this.storyHubLine = null;
    this.storyEffect = null;
    this.storyParticles = [];

    // Mood styling + optional custom PNG background (story_<mood>.png -> story_bg.png -> CSS gradient)
    modal.className = "overlay";
    modal.classList.add(`mood-${beat.mood || "sanctuary"}`);
    modal.style.backgroundImage = "";
    const bgName = beat.background || `story_${beat.mood || "sanctuary"}`;
    const tryStoryBg = (candidates) => {
      if (candidates.length === 0 || this.storyBeatId !== activeId) return;
      const url = `/assets/backgrounds/${candidates[0]}.png?v=${this.assets.version}`;
      const img = new Image();
      img.onload = () => {
        if (this.storyBeatId === activeId) {
          modal.style.backgroundImage = `linear-gradient(rgba(6,8,18,0.42), rgba(6,8,18,0.68)), url('${url}')`;
        }
      };
      img.onerror = () => tryStoryBg(candidates.slice(1));
      img.src = url;
    };
    tryStoryBg(bgName === "story_bg" ? [bgName] : [bgName, "story_bg"]);

    // Portraits
    const youClass = this.state?.you_class || "archer";
    const classCfg = this.boot?.classes?.classes?.[youClass] || {};
    const heroImg = document.getElementById("story-hero-img");
    if (heroImg) {
      const sp = this.assets.spriteSrcWithFallback(classCfg.sprite || `player_${youClass}`, 96, 112, classCfg.color || "#7dd3fc");
      let stage = 0;
      heroImg.onerror = () => {
        stage++;
        if (stage === 1) heroImg.src = sp.singleUrl;
        else { heroImg.onerror = null; heroImg.src = sp.fallbackDataUrl; }
      };
      heroImg.src = sp.primaryUrl;
    }
    const isMulti = (this.state?.lobby?.length || 1) > 1;
    const heroName = document.getElementById("story-hero-name");
    if (heroName) heroName.textContent = isMulti ? "Les Passeurs" : (classCfg.name || "Le Passeur");

    const deathPort = document.getElementById("story-portrait-right");
    if (deathPort) deathPort.classList.toggle("hidden", !beat.show_death);
    const deathImg = document.getElementById("story-death-img");
    if (deathImg && beat.show_death) {
      const deathSpriteName = beat.death_sprite || "death";
      const dsp = this.assets.spriteSrcWithFallback(deathSpriteName, 168, 196, "#facc15");
      let dStage = 0;
      deathImg.onerror = () => {
        dStage++;
        if (dStage === 1) deathImg.src = dsp.singleUrl;
        else { deathImg.onerror = null; deathImg.src = dsp.fallbackDataUrl; }
      };
      deathImg.src = dsp.primaryUrl;
    }

    const skipBtn = document.getElementById("btn-story-skip");
    if (skipBtn) skipBtn.classList.toggle("hidden", !this.state?.is_host);

    modal.classList.remove("hidden");
    this._nextStoryLine();
  }

  _nextStoryLine() {
    if (this.storyQueue.length === 0) {
      if (this.storyHubLine) {
        this._showStoryLine(this.storyHubLine);
        return;
      }
      if (this.state?.is_host) {
        this._send({ type: "action", action: "complete_story_beat", beat_id: this.storyBeatId });
      }
      return;
    }
    const line = this.storyQueue.shift();
    this._showStoryLine(line);
  }

  _showStoryLine(line) {
    this.storyCurrentLine = line;
    this.storyFullText = this._formatStoryText(line.text);
    this.storyCharIdx = 0;
    this.storyCharTimer = 0;
    if (line.effect) {
      this.storyEffect = line.effect;
      if (line.effect === "souls_to_paradise") {
        this._spawnParadiseParticles(85);
      }
    }

    const speakerEl = document.getElementById("story-speaker");
    const isMulti = (this.state?.lobby?.length || 1) > 1;
    let name = line.name || (line.speaker === "death" ? "La Mort" : "Le Passeur");
    if (line.speaker === "hero" && isMulti) name = "Les Passeurs";
    if (speakerEl) {
      speakerEl.textContent = name;
      speakerEl.style.color = line.speaker === "death" ? "#facc15" : (line.speaker === "narrator" ? "#a5f3fc" : "#7dd3fc");
    }

    const leftP = document.getElementById("story-portrait-left");
    const rightP = document.getElementById("story-portrait-right");
    if (leftP) leftP.classList.toggle("speaking", line.speaker === "hero");
    if (rightP) rightP.classList.toggle("speaking", line.speaker === "death");

    const textEl = document.getElementById("story-text");
    if (textEl) textEl.textContent = "";
    const choicesEl = document.getElementById("story-choices");
    if (choicesEl) {
      choicesEl.innerHTML = "";
      choicesEl.classList.add("hidden");
    }
    const hintEl = document.getElementById("story-hint");
    if (hintEl) hintEl.textContent = "";
  }

  _renderStoryChoices(choices) {
    const choicesEl = document.getElementById("story-choices");
    if (!choicesEl || !Array.isArray(choices) || choices.length === 0) return;
    choicesEl.innerHTML = "";
    choicesEl.classList.remove("hidden");
    for (const ch of choices) {
      const btn = document.createElement("button");
      btn.className = "story-choice-btn";
      btn.textContent = `▸ ${ch.label}`;
      btn.onclick = (e) => {
        e.stopPropagation();
        const replyLines = Array.isArray(ch.reply) ? ch.reply.map((l) => ({ ...l })) : [];
        if (ch.return_to_choices) {
          this.storyHubLine = this.storyCurrentLine;
        } else {
          this.storyHubLine = null;
        }
        this.storyQueue = [...replyLines, ...this.storyQueue];
        choicesEl.classList.add("hidden");
        this._nextStoryLine();
      };
      choicesEl.appendChild(btn);
    }
    const hintEl = document.getElementById("story-hint");
    if (hintEl) hintEl.textContent = "Choisis une réponse";
  }

  _advanceStory() {
    if (!this.storyBeatId || !this.storyCurrentLine) return;
    if (this.storyCharIdx < this.storyFullText.length) {
      this.storyCharIdx = this.storyFullText.length;
      const textEl = document.getElementById("story-text");
      if (textEl) textEl.textContent = this.storyFullText;
      if (this.storyCurrentLine.choices) {
        this._renderStoryChoices(this.storyCurrentLine.choices);
      } else {
        const hintEl = document.getElementById("story-hint");
        if (hintEl) hintEl.textContent = "Espace / Clic : suite ▶";
      }
      return;
    }
    if (this.storyCurrentLine.choices) return;
    this._nextStoryLine();
  }

  _spawnParadiseParticles(count = 60) {
    const w = window.innerWidth;
    const h = window.innerHeight;
    for (let i = 0; i < count; i++) {
      this.storyParticles.push({
        x: Math.random() * w,
        y: h * 0.55 + Math.random() * h * 0.55,
        vy: 55 + Math.random() * 120,
        vx: (Math.random() - 0.5) * 28,
        r: 2.5 + Math.random() * 5.5,
        col: Math.random() > 0.45 ? "#fef08a" : "#7dd3fc",
        phase: Math.random() * Math.PI * 2,
      });
    }
  }

  _updateStory(dt) {
    if (!this.storyBeatId) return;
    if (this.storyCurrentLine && this.storyCharIdx < this.storyFullText.length) {
      this.storyCharTimer += dt;
      const speed = 44; // chars per second
      while (this.storyCharTimer >= 1 / speed && this.storyCharIdx < this.storyFullText.length) {
        this.storyCharTimer -= 1 / speed;
        const ch = this.storyFullText[this.storyCharIdx];
        this.storyCharIdx++;
        if (ch && ch.trim()) {
          this.audio.playTextBlip(this.storyCurrentLine.speaker || "hero");
        }
      }
      const textEl = document.getElementById("story-text");
      if (textEl) textEl.textContent = this.storyFullText.slice(0, this.storyCharIdx);
      if (this.storyCharIdx >= this.storyFullText.length) {
        if (this.storyCurrentLine.choices) {
          this._renderStoryChoices(this.storyCurrentLine.choices);
        } else {
          const hintEl = document.getElementById("story-hint");
          if (hintEl) hintEl.textContent = "Espace / Clic : suite ▶";
        }
      }
    }

    // FX canvas (portal rings or paradise soul ascension)
    const fxCanvas = document.getElementById("story-fx-canvas");
    if (!fxCanvas) return;
    const w = window.innerWidth;
    const h = window.innerHeight;
    if (fxCanvas.width !== w || fxCanvas.height !== h) {
      fxCanvas.width = w;
      fxCanvas.height = h;
    }
    const fctx = fxCanvas.getContext("2d");
    fctx.clearRect(0, 0, w, h);

    if (this.storyEffect === "portal_map") {
      const cx = w / 2, cy = h * 0.42;
      for (let i = 0; i < 4; i++) {
        const r = ((this.timeS * 80 + i * 55) % 220) + 24;
        const alpha = Math.max(0, 1 - r / 244);
        fctx.strokeStyle = i % 2 === 0 ? `rgba(125,211,252,${alpha})` : `rgba(250,204,21,${alpha})`;
        fctx.lineWidth = 4;
        fctx.beginPath();
        fctx.ellipse(cx, cy, r * 1.15, r * 0.65, 0, 0, Math.PI * 2);
        fctx.stroke();
      }
    } else if (this.storyEffect === "souls_to_paradise") {
      if (this.storyParticles.length < 95 && Math.random() < 0.7) {
        this._spawnParadiseParticles(2);
      }
      const next = [];
      for (const pt of this.storyParticles) {
        pt.y -= pt.vy * dt;
        pt.x += (pt.vx + Math.sin(this.timeS * 2 + pt.phase) * 18) * dt;
        if (pt.y > -20) {
          fctx.save();
          fctx.globalAlpha = Math.min(1, Math.max(0.15, (pt.y / h) + 0.2));
          fctx.fillStyle = pt.col;
          fctx.shadowColor = pt.col;
          fctx.shadowBlur = 14;
          fctx.beginPath();
          fctx.arc(pt.x, pt.y, pt.r, 0, Math.PI * 2);
          fctx.fill();
          fctx.restore();
          next.push(pt);
        }
      }
      this.storyParticles = next;
    }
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
      const spriteName = cfg.sprite || `player_${cid}`;
      const { primaryUrl, singleUrl, fallbackDataUrl } = this.assets.spriteSrcWithFallback(spriteName, 96, 112, cfg.color || "#7dd3fc");
      const starterName = weaponsMap[cfg.starter_weapon]?.name || cfg.starter_weapon;
      const unlockNames = (cfg.weapons || [])
        .filter((wid) => wid !== cfg.starter_weapon)
        .map((wid) => weaponsMap[wid]?.name || wid);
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
          if (stage === 1) {
            imgEl.src = singleUrl;
          } else {
            imgEl.onerror = null;
            imgEl.src = fallbackDataUrl;
          }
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
    const modal = document.getElementById("ui-pause");
    modal.classList.toggle("hidden", !this.pauseModalOpen);
    const isHost = Boolean(this.state?.is_host);
    document.getElementById("btn-pause-quit").disabled = !isHost;
    document.getElementById("pause-guest-note").classList.toggle("hidden", isHost);
    if (isHost) {
      this._send({ type: "action", action: "set_pause", paused: this.pauseModalOpen });
    }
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
          if (!isWeapon && stage === 1) {
            iconImg.src = genericSealUrl;
          } else {
            iconImg.onerror = null;
            iconImg.src = fallbackDataUrl;
          }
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
        x: bd.x,
        y: bd.y,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - (Math.random() * 35),
        r: 2.5 + Math.random() * 5.5,
        col: palette[i % palette.length],
        delay: Math.random() * 0.45,
        life: 0.9 + Math.random() * 1.4,
        age: 0,
        rise: Math.random() > 0.38,
      });
    }
    this.bossDeathAnim = {
      worldId,
      x: bd.x,
      y: bd.y,
      name: bd.name || "Boss",
      phase: bd.phase || 1,
      t: 0,
      duration: 2.6,
      done: false,
      flashPlayed: false,
      particles: burst,
    };
    this.screenShake = 0.85;
    this.victoryParticles = [];
  }

  _spawnVictoryParticle() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.victoryParticles.push({
      x: Math.random() * w,
      y: h + 16,
      vx: (Math.random() - 0.5) * 32,
      vy: 42 + Math.random() * 88,
      r: 2 + Math.random() * 4.5,
      col: Math.random() > 0.45 ? "#fde047" : (Math.random() > 0.5 ? "#7dd3fc" : "#4ade80"),
      phase: Math.random() * Math.PI * 2,
    });
  }

  _updateBossEffects(dt) {
    if (this.screenShake > 0) {
      this.screenShake = Math.max(0, this.screenShake - dt);
    }

    const anim = this.bossDeathAnim;
    if (anim && !anim.done) {
      anim.t += dt;
      // Sustain dramatic shake up through the white-gold climax at t=2.05s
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
        pt.x += pt.vx * dt;
        pt.y += pt.vy * dt;
        pt.vx *= Math.pow(0.28, dt);
        pt.vy *= Math.pow(0.28, dt);
        if (pt.rise) pt.vy -= 52 * dt;
      }
      if (anim.t >= anim.duration) {
        anim.done = true;
        for (let i = 0; i < 42; i++) {
          this._spawnVictoryParticle();
          this.victoryParticles[this.victoryParticles.length - 1].y = Math.random() * window.innerHeight;
        }
        this._syncStoryBeat();
        this._updateEndOverlay();
      }
    }

    // Gentle celebratory rising soul particles behind the Victory panel
    const run = this.state?.run;
    if (this.localScreen === "RUN" && run?.status === "VICTORY" && (!anim || anim.done)) {
      if (this.victoryParticles.length < 72 && Math.random() < 0.65) {
        this._spawnVictoryParticle();
      }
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
      this.localScreen !== "RUN" ||
      !run ||
      (run.status !== "VICTORY" && run.status !== "DEFEAT") ||
      animBlocking ||
      Boolean(this.storyBeatId)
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
      // Restart victoryPop keyframe cleanly each time panel appears
      panel.style.animation = "none";
      void panel.offsetWidth;
      panel.style.animation = "";
    }
    document.getElementById("end-title").textContent = victory
      ? `VICTOIRE — ${cityName.toUpperCase()} PURIFIÉ`
      : "ÉQUIPE TOMBÉE";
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

  _renderDialogue() {
    const hub = this.boot?.worlds?.hub;
    if (!hub) return;
    document.getElementById("hub-speaker").textContent = hub.speaker || "La Mort";
    const lines = hub.intro_lines || [""];
    document.getElementById("hub-line").textContent = lines[Math.min(this.dialogueIdx, lines.length - 1)];
    document.getElementById("hub-next-hint").classList.toggle("hidden", this.dialogueIdx + 1 >= lines.length);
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
        if (e.key === "Escape") {
          this.listeningAction = null;
        } else if (!["Shift", "Control", "Alt", "Meta", "AltGraph"].includes(e.key)) {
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
      if (key === this.keybinds.mute) {
        this.audio.toggleMute();
        return;
      }

      this.keysDown.add(key);

      if (this.transition.blocking) return;

      if (this.storyBeatId) {
        if (e.code === "Space" || e.code === "Enter") {
          e.preventDefault();
          this._advanceStory();
        }
        return;
      }

      if (this.localScreen === "HUB") {
        if (this.classModalOpen || (this.state && !this.state.you_class)) {
          if (e.code === "Escape" && this.state?.you_class) {
            this.classModalOpen = false;
            this._updateClassUi();
          }
          return;
        }
        if (e.code === "Enter" && this.state?.is_host) {
          const seen = this.state?.save?.seen_story_beats || [];
          this._send({ type: "action", action: seen.includes("intro") ? "set_screen" : "play_intro", screen: "WORLD_MAP" });
        }
      } else if (this.localScreen === "WORLD_MAP") {
        if (e.code === "Enter" && this.state?.is_host) {
          this._send({ type: "action", action: "start_run", world_id: "lyon" });
        } else if (e.code === "Escape" && this.state?.is_host) {
          this._send({ type: "action", action: "set_screen", screen: "HUB" });
        }
      } else if (this.localScreen === "SETTINGS") {
        if (e.code === "Escape" && this.state?.is_host) {
          this._send({ type: "action", action: "set_screen", screen: this._settingsReturn || "HUB" });
        }
      } else if (this.localScreen === "RUN" && this.state?.run) {
        const cards = this.state.run.you_cards || [];
        const isEnd = this.state.run.status === "VICTORY" || this.state.run.status === "DEFEAT";
        if (e.code === "Escape" && !isEnd && !(cards.length > 0 && !this.state.run.is_multi)) {
          this._setPauseModal(!this.pauseModalOpen);
          return;
        }
        if (this.pauseModalOpen) return;
        if (key === "h" && !isEnd) {
          this.showHitboxes = !this.showHitboxes;
          return;
        }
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
      this.mouseX = e.clientX;
      this.mouseY = e.clientY;
      if (this._mapDrag && this.localScreen === "WORLD_MAP") {
        const dx = e.clientX - this._mapDrag.startX;
        const dy = e.clientY - this._mapDrag.startY;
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
        const factor = e.deltaY < 0 ? 1.12 : (1 / 1.12);
        this.userZoomFactor = Math.max(0.5, Math.min(2.2, this.userZoomFactor * factor));
      } else if (this.localScreen === "WORLD_MAP") {
        e.preventDefault();
        const oldZ = this.mapZoom;
        const factor = e.deltaY < 0 ? 1.18 : (1 / 1.18);
        const newZ = Math.max(1.0, Math.min(3.5, oldZ * factor));
        const mx = e.clientX;
        const my = e.clientY;
        // Anchor zoom under the mouse cursor
        this.mapPanX = mx - ((mx - this.mapPanX) / oldZ) * newZ;
        this.mapPanY = my - ((my - this.mapPanY) / oldZ) * newZ;
        this.mapZoom = newZ;
        this._clampMapPan();
      }
    }, { passive: false });

    this.canvas.addEventListener("click", (e) => {
      if (this._suppressNextMapClick) {
        this._suppressNextMapClick = false;
        return;
      }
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

    // Buttons
    document.getElementById("btn-open-map").onclick = () => {
      const seen = this.state?.save?.seen_story_beats || [];
      if (seen.includes("intro")) {
        this._send({ type: "action", action: "set_screen", screen: "WORLD_MAP" });
      } else {
        this._send({ type: "action", action: "play_intro" });
      }
    };
    const storyBox = document.getElementById("story-box");
    if (storyBox) storyBox.onclick = () => this._advanceStory();
    const storySkip = document.getElementById("btn-story-skip");
    if (storySkip) {
      storySkip.onclick = (e) => {
        e.stopPropagation();
        if (this.state?.is_host && this.storyBeatId) {
          this._send({ type: "action", action: "complete_story_beat", beat_id: this.storyBeatId });
        }
      };
    }
    document.getElementById("btn-hub-class").onclick = () => {
      this.classModalOpen = true;
      this._updateClassUi();
    };
    document.getElementById("btn-class-close").onclick = () => {
      this.classModalOpen = false;
      this._updateClassUi();
    };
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
      const target = this.selectedLockedWorld;
      if (!target || !this.state?.is_host) return;
      this._send({ type: "action", action: "buy_world", world_id: target.id });
      this.selectedLockedWorld = null;
    };

    document.getElementById("btn-copy-lan").onclick = (e) => {
      const url = e.target.dataset.url || location.origin;
      navigator.clipboard?.writeText(url).catch(() => {});
      e.target.textContent = "Copié !";
      setTimeout(() => { e.target.textContent = "Copier lien LAN"; }, 1400);
    };
    document.getElementById("btn-dev-unlock").onclick = (e) => {
      e.target.blur();
      this._send({ type: "action", action: "dev_unlock_all" });
    };
    document.getElementById("btn-dev-god").onclick = (e) => {
      e.target.blur();
      this._send({ type: "action", action: "dev_toggle_god" });
    };

    document.getElementById("player-name-input").onchange = (e) => {
      this._send({ type: "join", name: e.target.value });
    };

    // Audio sliders
    const updateMusic = (v) => {
      this.audio.setMusicVolume(v);
      this._syncVolumeUi();
      this._saveLocalPrefs();
      if (this.state?.is_host) this._send({ type: "action", action: "update_settings", music_volume: this.audio.musicVolume });
    };
    const updateSfx = (v) => {
      this.audio.setSfxVolume(v);
      this._syncVolumeUi();
      this._saveLocalPrefs();
      if (this.state?.is_host) this._send({ type: "action", action: "update_settings", sfx_volume: this.audio.sfxVolume });
    };
    document.getElementById("music-slider").oninput = (e) => updateMusic(e.target.value / 100);
    document.getElementById("music-minus").onclick = () => updateMusic(this.audio.musicVolume - 0.1);
    document.getElementById("music-plus").onclick = () => updateMusic(this.audio.musicVolume + 0.1);
    document.getElementById("sfx-slider").oninput = (e) => updateSfx(e.target.value / 100);
    document.getElementById("sfx-minus").onclick = () => updateSfx(this.audio.sfxVolume - 0.1);
    document.getElementById("sfx-plus").onclick = () => updateSfx(this.audio.sfxVolume + 0.1);

    document.querySelectorAll(".diff-btn").forEach((b) => {
      b.onclick = () => {
        if (this.state?.is_host) this._send({ type: "action", action: "update_settings", difficulty: b.dataset.diff });
      };
    });
    const updateCityCount = (n) => {
      if (!this.state?.is_host) return;
      const clamped = Math.max(5, Math.min(20, Math.round(Number(n) || 20)));
      this.selectedLockedWorld = null;
      const cVal = document.getElementById("cities-val");
      const cSlider = document.getElementById("cities-slider");
      if (cVal) cVal.textContent = `${clamped}`;
      if (cSlider) cSlider.value = String(clamped);
      this._send({ type: "action", action: "update_settings", city_count: clamped });
    };
    document.getElementById("cities-slider").oninput = (e) => updateCityCount(e.target.value);
    document.getElementById("cities-minus").onclick = () => updateCityCount((Number(this.state?.save?.settings?.city_count) || 20) - 1);
    document.getElementById("cities-plus").onclick = () => updateCityCount((Number(this.state?.save?.settings?.city_count) || 20) + 1);
    document.getElementById("btn-reset-keys").onclick = () => {
      this.keybinds = { ...DEFAULT_KEYS };
      this._saveLocalPrefs();
      this.listeningAction = null;
      this._renderKeybinds();
    };
    const resetSaveBtn = document.getElementById("btn-reset-save");
    if (resetSaveBtn) {
      let confirmTimer = null;
      let armed = false;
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
    const w = window.innerWidth;
    const h = window.innerHeight;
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
    const w = window.innerWidth;
    const h = window.innerHeight;
    if (this.mapZoom <= 1.001) {
      this.mapZoom = 1.0;
      this.mapPanX = 0;
      this.mapPanY = 0;
      return;
    }
    const minX = w - w * this.mapZoom;
    const minY = h - h * this.mapZoom;
    this.mapPanX = Math.max(minX, Math.min(0, this.mapPanX));
    this.mapPanY = Math.max(minY, Math.min(0, this.mapPanY));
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
    return {
      x: bx * this.mapZoom + this.mapPanX,
      y: by * this.mapZoom + this.mapPanY,
    };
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
    this._updateStory(dt);
    this._updateBossEffects(dt);
    this._sendInput(dt);

    const w = window.innerWidth;
    const h = window.innerHeight;
    const ctx = this.ctx;
    ctx.clearRect(0, 0, w, h);

    if (this.localScreen === "HUB" || this.localScreen === "SETTINGS") {
      this._drawHub(ctx, w, h);
    } else if (this.localScreen === "WORLD_MAP") {
      this._drawWorldMap(ctx, w, h);
    } else if (this.localScreen === "RUN" && this.state?.run) {
      this._drawRun(ctx, w, h, this.state.run);
    }

    this.transition.draw(ctx, w, h);
    requestAnimationFrame((t) => this._loop(t));
  }

  _spriteDims(spr, targetH) {
    const sw = spr?.naturalWidth || spr?.width || 1;
    const sh = spr?.naturalHeight || spr?.height || 1;
    const ratio = sw / Math.max(1, sh);
    return [targetH * ratio, targetH];
  }

  _drawHub(ctx, w, h) {
    const bg = this.assets.background("hub_bg");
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

    // La Mort sprite anchored on the central altar landing (uses assets/sprites/death.png or death_0/_1.png)
    const deathFootY = h * 0.675;
    const bob = Math.sin(this.timeS * 1.8) * 6;
    const deathFrame = Math.floor(this.timeS * 3) % 2;
    const deathSpr = this.assets.sprite("death", 168, 196, "#facc15", deathFrame);
    const dh = Math.max(180, Math.round(h * 0.285));
    const [dw] = this._spriteDims(deathSpr, dh);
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
    const classesMap = this.boot?.classes?.classes || {};
    const youClass = this.state?.you_class || "archer";
    const classCfg = classesMap[youClass] || classesMap.archer;
    const spriteName = classCfg?.sprite || `player_${youClass}`;
    const accent = classCfg?.color || "#7dd3fc";
    const frameIdx = Math.floor(this.timeS * 4) % 2;
    const previewSpr = this.assets.sprite(spriteName, 96, 112, accent, frameIdx);
    const ph = Math.max(130, Math.round(h * 0.21));
    const [pw] = this._spriteDims(previewSpr, ph);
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

  _drawWorldMap(ctx, w, h) {
    this._clampMapPan();
    ctx.save();
    ctx.translate(this.mapPanX, this.mapPanY);
    ctx.scale(this.mapZoom, this.mapZoom);
    const bg = this.assets.background("world_map_bg");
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

    const allWorlds = this.boot?.worlds?.worlds || [];
    const unlockedSet = new Set(this.state?.save?.unlocked_worlds || []);
    const nextUnlockId = this.state?.save?.next_unlock_world || null;
    const reqClearId = this.state?.save?.next_unlock_requires_clear || null;
    const reqClearWorld = reqClearId ? allWorlds.find((x) => x.id === reqClearId) : null;
    const nextUnlockWorld = nextUnlockId ? allWorlds.find((x) => x.id === nextUnlockId) : null;

    // Ordered journey path across the active cities (5 to 20)
    const { route, worlds } = this._visibleMapWorlds();

    // Draw sequential journey segments
    ctx.save();
    for (let i = 0; i < route.length - 1; i++) {
      const a = route[i];
      const b = route[i + 1];
      const pa = this._worldNodeScreenPos(a.id);
      const pb = this._worldNodeScreenPos(b.id);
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
        ctx.lineDashOffset = -this.timeS * 26;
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

    // Secret finale link from last city to L'Ossuaire des Miroirs once unlocked
    if (unlockedSet.has("mirror_ossuary") && route.length > 0) {
      const pLast = this._worldNodeScreenPos(route[route.length - 1].id);
      const pSec = this._worldNodeScreenPos("mirror_ossuary");
      ctx.setLineDash([6, 4]);
      ctx.lineDashOffset = -this.timeS * 20;
      ctx.strokeStyle = "#e2e8f0";
      ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.moveTo(pLast.x, pLast.y); ctx.lineTo(pSec.x, pSec.y); ctx.stroke();
    }
    ctx.restore();

    let hovered = null;
    for (const wld of worlds) {
      const p = this._worldNodeScreenPos(wld.id);
      const isHov = Math.hypot(this.mouseX - p.x, this.mouseY - p.y) <= 26;
      if (isHov) hovered = wld;
      const unlocked = unlockedSet.has(wld.id);
      const isNext = wld.id === nextUnlockId;
      const completed = this.state?.save?.completed_worlds?.includes(wld.id);
      const hasCorpse = this.state?.save?.corpses?.includes(wld.id);
      const active = wld.playable && unlocked;
      const isSecret = Boolean(wld.off_map || wld.hidden);

      if (active) {
        const pulse = 18 + Math.sin(this.timeS * 4.5) * 5;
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
        const pulse = 16 + Math.sin(this.timeS * 5.0) * 5;
        ctx.strokeStyle = isHov ? "#ffffff" : "#facc15";
        ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.arc(p.x, p.y, pulse, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = "#facc15";
        ctx.beginPath(); ctx.arc(p.x, p.y, 8, 0, Math.PI * 2); ctx.fill();
      } else {
        const dotCol = isHov ? (wld.theme_color || "#cbd5e1") : "#475569";
        ctx.fillStyle = dotCol;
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
    if (this.selectedLockedWorld && unlockedSet.has(this.selectedLockedWorld.id)) {
      this.selectedLockedWorld = null;
    }
    const focusWorld = hovered || this.selectedLockedWorld;
    const info = document.getElementById("map-info");
    if (focusWorld) {
      const actTag = focusWorld.act ? `Acte ${focusWorld.act}` : "";
      const country = focusWorld.country ? `${focusWorld.country} — ` : "";
      if (focusWorld.playable && unlockedSet.has(focusWorld.id)) {
        const extra = this.state?.save?.corpses?.includes(focusWorld.id) ? " • Dépouille présente !" : "";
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
      info.textContent = this.state?.is_host
        ? (reqClearWorld
            ? `Bats d'abord ${reqClearWorld.short_name || reqClearWorld.name} pour ouvrir ${nextUnlockWorld.short_name || nextUnlockWorld.name}.`
            : `Prochaine étape du périple : ${nextUnlockWorld.short_name || nextUnlockWorld.name} (${nextUnlockWorld.unlock_cost} âmes). Clique dessus pour la débloquer.`)
        : "En attente de l'hôte pour lancer la partie…";
    } else {
      info.textContent = this.state?.is_host
        ? "Toutes les villes sont ouvertes ! Clique sur une ville (ou l'Ossuaire) pour jouer."
        : "En attente de l'hôte pour lancer la partie…";
    }

    const canBuySelected = this.selectedLockedWorld && this.selectedLockedWorld.id === nextUnlockId;
    if (canBuySelected) {
      const cost = Number(this.selectedLockedWorld.unlock_cost || 0);
      const canAfford = (this.state?.save?.lantern_souls || 0) >= cost;
      buyBtn.classList.remove("hidden");
      buyBtn.textContent = reqClearWorld
        ? `Battez ${reqClearWorld.short_name || reqClearWorld.name}`
        : `Débloquer (${cost} âmes)`;
      buyBtn.disabled = !this.state?.is_host || !canAfford || Boolean(reqClearWorld);
    } else {
      buyBtn.classList.add("hidden");
    }
  }

  _drawRun(ctx, w, h, run) {
    const deathAnim = this.bossDeathAnim && !this.bossDeathAnim.done ? this.bossDeathAnim : null;
    const baseZoom = Math.max(1.4, h / 340);
    let zoom = Math.max(0.7, baseZoom * (this.userZoomFactor || 1.0));
    if (deathAnim) {
      const pZoom = Math.min(1, deathAnim.t / 1.85);
      const ease = 1 - Math.pow(1 - pZoom, 3);
      zoom *= 1 + 0.34 * ease;
    }
    this.zoom = zoom;
    const viewW = w / zoom;
    const viewH = h / zoom;

    const me = run.players.find((p) => p.id === this.state.you_id) || run.players[0];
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
    this.camX = camX;
    this.camY = camY;

    const toS = (wx, wy) => [(wx - camX) * zoom, (wy - camY) * zoom];

    let shakeX = 0, shakeY = 0;
    if (this.screenShake > 0) {
      const amp = Math.min(18, this.screenShake * 16);
      shakeX = (Math.random() - 0.5) * 2 * amp;
      shakeY = (Math.random() - 0.5) * 2 * amp;
    }
    ctx.save();
    ctx.translate(shakeX, shakeY);

    // Arena background (uses per-world palette fallback when PNG absent)
    const pal = run.palette || ["#224434", "#5ad49a", "#3a4250", "#fde68a"];
    ctx.fillStyle = run.world_id === "mirror_ossuary" ? "#030306" : "#0b1116";
    ctx.fillRect(0, 0, w, h);
    const arenaBg = this.assets.background(`${run.world_id}_arena`);
    if (arenaBg) {
      // Full background covers playable_area + decorative outer tiles
      const [ox0, oy0] = toS(totalMinX, totalMinY);
      ctx.drawImage(arenaBg, ox0, oy0, totalW * zoom, totalH * zoom);
    } else {
      // Outer decorative band (border_tiles around playable_area)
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
        // Black-glass reflective lantern pools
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
    const borderFrame = this.assets.frame(`${run.world_id}_border`) || this.assets.frame("arena_border");
    const [bx0, by0] = toS(0, 0);
    if (borderFrame) {
      ctx.drawImage(borderFrame, bx0, by0, run.arena_w * zoom, run.arena_h * zoom);
    } else {
      const bw = run.arena_w * zoom, bh = run.arena_h * zoom;
      ctx.strokeStyle = "#141a24"; ctx.lineWidth = 14; ctx.strokeRect(bx0, by0, bw, bh);
      ctx.strokeStyle = "#caa656"; ctx.lineWidth = 3; ctx.strokeRect(bx0 + 6, by0 + 6, bw - 12, bh - 12);
    }

    // Helper for obstacles (uses vis_* anchors so alpha-tightened hitboxes don't shrink sprites)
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
      const spr = this.assets.obstacle(o.sprite, o.shape, baseW, baseH, o.color);
      const sw = spr?.naturalWidth || spr?.width || 1;
      const sh = spr?.naturalHeight || spr?.height || 1;
      const natRatio = sw / Math.max(1, sh);

      ctx.save();
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      if (o.shape === "circle") {
        // Tall trees, columns, lamps, obelisks & minarets towering above slim base hitboxes
        const [cx, cy] = toS(o.x, o.y);
        const circleMults = {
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
        const mult = circleMults[o.sprite] || 4.8;
        const targetH = o.r * mult * zoom;
        const [dw, dh] = this._spriteDims(spr, targetH);
        ctx.drawImage(spr, cx - dw / 2, cy + o.r * zoom - dh, dw, dh);
      } else if (o.shape === "ellipse") {
        // Single giant central lake aligned 1:1 with its ellipse collision box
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
            for (let i = 0; i < cols; i++) {
              ctx.drawImage(spr, ox + i * tileW, drawY, tileW, tileH);
            }
          } else if (vh > 250 && boxRatio < natRatio * 0.65 && oh > minTileH * 1.45) {
            const rows = Math.max(2, Math.round(oh / Math.max(minTileH, ow / natRatio)));
            const tileH = oh / rows;
            const tileW = tileH * natRatio;
            const drawX = ox + (ow - tileW) / 2;
            for (let i = 0; i < rows; i++) {
              ctx.drawImage(spr, drawX, oy + i * tileH, tileW, tileH);
            }
          } else {
            // Single unstretched building matching [vis_x .. vis_x + vis_w] 1:1
            const drawW = ow;
            const drawH = drawW / natRatio;
            ctx.drawImage(spr, ox, oy + oh - drawH, drawW, drawH);
          }
        } else if (boxRatio > natRatio * 1.5) {
          // Wide flat river/canal: tile unstretched segments horizontally
          const cols = Math.max(2, Math.round(boxRatio / natRatio));
          const tileW = ow / cols;
          for (let i = 0; i < cols; i++) {
            ctx.drawImage(spr, ox + i * tileW, oy, tileW, oh);
          }
        } else {
          ctx.drawImage(spr, ox, oy, ow, oh);
        }
      }
      ctx.restore();
    };

    for (const o of run.obstacles) if (!o.blocks_projectiles) drawObs(o);

    // Non-colliding decorations (bridges over rivers, outer-border props) drawn above flat water
    for (const dec of (run.decorations || [])) {
      const dw = Number(dec.w || tileSize);
      const dh = Number(dec.h || tileSize);
      const [dx, dy] = toS(dec.x, dec.y);
      const spr = this.assets.obstacle(dec.sprite || "tree", dec.shape || "rect", dw * 2, dh * 2, dec.color || "#64748b");
      ctx.save();
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
      const rot = Number(dec.rotate || 0);
      if (rot) {
        const cx = dx + (dw * zoom) / 2;
        const cy = dy + (dh * zoom) / 2;
        ctx.translate(cx, cy);
        ctx.rotate((rot * Math.PI) / 180);
        const rw = (Math.abs(rot) % 180 === 90) ? dh * zoom : dw * zoom;
        const rh = (Math.abs(rot) % 180 === 90) ? dw * zoom : dh * zoom;
        ctx.drawImage(spr, -rw / 2, -rh / 2, rw, rh);
      } else {
        ctx.drawImage(spr, dx, dy, dw * zoom, dh * zoom);
      }
      ctx.restore();
    }

    // Telegraphed ground hazards (fire pillars & shockwave knock-up/stun rings)
    for (const hz of (run.hazards || [])) {
      const [hx, hy] = toS(hz.x, hz.y);
      const r = Math.max(8, hz.radius * zoom);
      const p = Math.max(0, Math.min(1, hz.progress || 0));
      const isStun = hz.kind === "shockwave_stun";
      ctx.save();
      if (isStun) {
        ctx.fillStyle = `rgba(192, 132, 252, ${0.14 + 0.28 * p})`;
        ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = "#e879f9";
        ctx.lineWidth = 2.5;
        ctx.setLineDash([8, 6]);
        ctx.beginPath(); ctx.arc(hx, hy, Math.max(4, r * (1 - 0.55 * (1 - p))), 0, Math.PI * 2); ctx.stroke();
        ctx.setLineDash([]);
        ctx.strokeStyle = p > 0.78 ? "#fef08a" : "#c084fc";
        ctx.lineWidth = p > 0.78 ? 4 : 2.5;
        ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.stroke();
        ctx.font = "800 12px 'Segoe UI', sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = "#f5d0fe";
        ctx.fillText("STUN", hx, hy + 4);
      } else {
        ctx.fillStyle = `rgba(255, 93, 56, ${0.14 + 0.28 * p})`;
        ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = `rgba(253, 224, 71, ${0.24 + 0.36 * p})`;
        ctx.beginPath(); ctx.arc(hx, hy, Math.max(3, r * p), 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = p > 0.78 ? "#fef08a" : (hz.color || "#ff5d38");
        ctx.lineWidth = p > 0.78 ? 3.5 : 2;
        ctx.beginPath(); ctx.arc(hx, hy, r, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.restore();
    }

    // Visual effects (prefers assets/spells/<weapon_id>.png, then <kind>.png, then vector ring)
    for (const fx of run.effects) {
      const [fxX, fxY] = toS(fx.x, fx.y);
      const spellImg = (fx.weapon_id && this.assets.spell(fx.weapon_id)) || this.assets.spell(fx.kind);
      ctx.save();
      if (spellImg) {
        const d = Math.max(12, fx.radius * 2 * zoom);
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(spellImg, fxX - d / 2, fxY - d / 2, d, d);
      } else {
        if (fx.kind === "dash") {
          ctx.strokeStyle = "#7dd3fc";
          ctx.lineWidth = 4;
          ctx.globalAlpha = 0.85;
        } else {
          ctx.strokeStyle = fx.color;
          ctx.lineWidth = fx.kind === "explosion" ? 5 : 3;
        }
        ctx.beginPath(); ctx.arc(fxX, fxY, Math.max(3, fx.radius * zoom), 0, Math.PI * 2); ctx.stroke();
      }
      ctx.restore();
    }

    // Chests
    const chestSpr = this.assets.sprite("chest", 84, 84, "#fde047");
    for (const ch of run.chests) {
      const [cx, cy] = toS(ch.x, ch.y);
      const pulse = (13 + Math.sin(this.timeS * 4 + ch.id) * 3) * zoom;
      ctx.strokeStyle = "#fde047"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, pulse, 0, Math.PI * 2); ctx.stroke();
      const sz = 36 * zoom;
      ctx.drawImage(chestSpr, cx - sz / 2, cy - sz / 2, sz, sz);
    }

    // Corpse
    if (run.corpse) {
      const [cx, cy] = toS(run.corpse.x, run.corpse.y);
      const pulse = (18 + Math.sin(this.timeS * 5) * 4) * zoom;
      ctx.strokeStyle = "#c4b5fd"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(cx, cy, pulse, 0, Math.PI * 2); ctx.stroke();
      const spr = this.assets.sprite("corpse", 96, 112, "#c4b5fd");
      ctx.drawImage(spr, cx - 18 * zoom, cy - 28 * zoom, 36 * zoom, 42 * zoom);
    }

    // Soul orbs
    const soulSpr = this.assets.sprite("soul", 48, 48, "#5eead4");
    const osz = 15 * zoom;
    for (const s of run.souls) {
      const [ox, oy] = toS(s.x, s.y + Math.sin(s.age * 5) * 1.5);
      if (ox < -osz || ox > w + osz || oy < -osz || oy > h + osz) continue;
      ctx.drawImage(soulSpr, ox - osz / 2, oy - osz / 2, osz, osz);
    }

    // Enemies (visually magnified above their forgiving hitbox; ~2x bigger in compact Ossuary boss room)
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
      if (e.is_boss && run.world_id === "mirror_ossuary") {
        if (bossPhase === 1) name = "death";
        else if (bossPhase === 2) name = "boss_mirror_ossuary_p2";
        else name = "boss_mirror_ossuary_p3";
      }
      const spr = this.assets.sprite(name, e.is_boss ? 160 : 96, e.is_boss ? 160 : 96, e.is_boss ? "#ff5d73" : "#a78bfa", frameIdx);
      const [ew, eh] = this._spriteDims(spr, dim);
      ctx.save();
      if (e.hit_flash) ctx.globalAlpha = 0.55;
      ctx.drawImage(spr, ex - ew / 2, ey - eh / 2, ew, eh);
      ctx.restore();

      // Health bar above any non-boss enemy that took damage without being one-shot
      if (!e.is_boss && e.max_hp > 0 && e.hp < e.max_hp) {
        const ratio = Math.max(0, Math.min(1, e.hp / e.max_hp));
        const bw = Math.max(28, Math.min(64, dim * 0.9));
        const bh = 5;
        const bx = ex - bw / 2;
        const by = ey - dim / 2 - 9;
        ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
        ctx.fillRect(bx - 1, by - 1, bw + 2, bh + 2);
        ctx.fillStyle = e.type === "mirror_elite" ? "#e2e8f0" : "#ef4444";
        ctx.fillRect(bx, by, bw * ratio, bh);
      }
    }

    // Players
    for (const p of run.players) {
      const frameIdx = Math.floor((p.walk_time || 0) * 8) % 2;
      const spriteName = `player_${p.class_id || "archer"}`;
      const pSpr = this.assets.sprite(spriteName, 96, 112, p.color || "#7dd3fc", frameIdx);
      const [px, py] = toS(p.x, p.y);
      const liftY = (p.knockup_arc || 0) * 28 * zoom;
      const drawY = py - liftY;
      const playerTargetH = (isOssuary ? 78 : 42) * zoom;
      const [pw, ph] = this._spriteDims(pSpr, playerTargetH);
      ctx.save();
      if (!p.alive) ctx.globalAlpha = 0.3;
      else if (p.hurt_flash) ctx.globalAlpha = 0.55;
      else if (p.dashing) {
        ctx.fillStyle = "rgba(56, 189, 248, 0.35)";
        ctx.strokeStyle = "#7dd3fc";
        ctx.lineWidth = 3.5;
        ctx.beginPath(); ctx.arc(px, drawY, 16 * zoom, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      ctx.strokeStyle = p.color;
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.ellipse(px, py + 7 * zoom, 10 * zoom, 5 * zoom, 0, 0, Math.PI * 2); ctx.stroke();
      if (p.facing_x < -0.1) {
        ctx.translate(px, drawY); ctx.scale(-1, 1); ctx.drawImage(pSpr, -pw / 2, -ph / 2, pw, ph);
      } else {
        ctx.drawImage(pSpr, px - pw / 2, drawY - ph / 2, pw, ph);
      }
      ctx.restore();
      if (p.stunned) {
        ctx.save();
        ctx.font = "800 12px 'Segoe UI', sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = "#fde047";
        ctx.fillText("★ ÉTOURDI ★", px, drawY - ph / 2 - 14);
        ctx.restore();
      }

      if (run.is_multi || p.id !== this.state.you_id) {
        ctx.font = "700 13px 'Segoe UI', sans-serif";
        ctx.textAlign = "center";
        ctx.fillStyle = p.color;
        ctx.fillText(p.alive ? p.name : `${p.name} (${Math.ceil(p.respawn_timer)}s)`, px, py - ph / 2 - 12);
        const bw = 42, bh = 5;
        ctx.fillStyle = "#2d1018"; ctx.fillRect(px - bw / 2, py - ph / 2 - 8, bw, bh);
        ctx.fillStyle = p.color; ctx.fillRect(px - bw / 2, py - ph / 2 - 8, bw * Math.max(0, p.hp / Math.max(1, p.max_hp)), bh);
      }
    }

    // Scythe / melee slashes (prefers assets/spells/<weapon_id>.png, then slash.png)
    const fallbackSlashImg = this.assets.spell("slash");
    for (const sl of run.slashes) {
      const [sx, sy] = toS(sl.x, sl.y);
      const r = sl.range * zoom;
      const slashImg = (sl.weapon_id && this.assets.spell(sl.weapon_id)) || fallbackSlashImg;
      if (slashImg) {
        ctx.save();
        ctx.translate(sx, sy);
        ctx.rotate(sl.angle);
        const [sw, sh] = this._spriteDims(slashImg, r * 1.65);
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

    // Projectiles (prefers assets/spells/<weapon_id>.png, then <kind>.png, rotated along velocity)
    for (const pr of run.projectiles) {
      const [qx, qy] = toS(pr.x, pr.y);
      const isOssuaryOrb = isOssuary && pr.kind === "enemy_orb";
      const pImg = (pr.weapon_id && this.assets.spell(pr.weapon_id)) || this.assets.spell(pr.kind);
      if (pImg) {
        const ang = Math.atan2(pr.vy, pr.vx);
        const targetH = (isOssuaryOrb ? Math.max(40, pr.radius * 5.2) : Math.max(16, pr.radius * 3.8)) * zoom;
        const [pw, ph] = this._spriteDims(pImg, targetH);
        ctx.save();
        ctx.translate(qx, qy);
        ctx.rotate(ang);
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = "high";
        ctx.drawImage(pImg, -pw / 2, -ph / 2, pw, ph);
        ctx.restore();
        continue;
      }
      if (pr.kind === "arrow") {
        const ang = Math.atan2(pr.vy, pr.vx);
        const hl = 11 * zoom * 0.7;
        const tx = qx + Math.cos(ang) * hl, ty = qy + Math.sin(ang) * hl;
        const bx = qx - Math.cos(ang) * hl, by = qy - Math.sin(ang) * hl;
        ctx.strokeStyle = pr.color; ctx.lineWidth = Math.max(2, zoom * 0.8);
        ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(tx, ty); ctx.stroke();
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

    // Solid obstacles rendered above ground
    for (const o of run.obstacles) if (o.blocks_projectiles) drawObs(o);

    // Epic boss death cinematic (2.6s): vibrating boss sprite, 10 rotating god rays, shockwaves, burst particles
    if (deathAnim) {
      const [bx, by] = toS(deathAnim.x, deathAnim.y);
      const t = deathAnim.t;
      const isOss = deathAnim.worldId === "mirror_ossuary";

      // 10 rotating god-ray beams piercing outward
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

      // Expanding shockwave rings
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

      // Vibrating fading dying boss sprite (t < 2.05s)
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
        const bSpr = this.assets.sprite(sprName, 160, 160, "#fde047", Math.floor(t * 14) % 2);
        const [bw, bh] = this._spriteDims(bSpr, bossDim);
        ctx.save();
        ctx.globalAlpha = t > 1.3 ? Math.max(0.12, 1 - (t - 1.3) / 0.78) : (0.72 + 0.28 * Math.sin(t * 48));
        ctx.drawImage(bSpr, bx + jx - bw / 2, by + jy - bh / 2, bw, bh);
        ctx.restore();
      }

      // 90+ soul / ember burst particles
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

    // Optional hitbox debug overlay (toggle with [H])
    if (this.showHitboxes) {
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
      ctx.strokeStyle = "#facc15";
      ctx.lineWidth = 2;
      for (const p of run.players) {
        const [px, py] = toS(p.x, p.y);
        ctx.beginPath(); ctx.arc(px, py, p.radius * zoom, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.strokeStyle = "#ff5d73";
      for (const e of run.enemies) {
        const [ex, ey] = toS(e.x, e.y);
        ctx.beginPath(); ctx.arc(ex, ey, e.radius * zoom, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.font = "800 13px Consolas, monospace";
      ctx.textAlign = "left";
      ctx.fillStyle = "#4ade80";
      ctx.fillText("DEBUG HITBOX [H] ACTIF", 18, h - 82);
      ctx.restore();
    }

    // Optional LoL ornamental screen frame (end world shake/translate first)
    ctx.restore();

    // White-gold climax flash peaking at t = 2.05s during boss death
    if (deathAnim) {
      let flashAlpha = 0;
      if (deathAnim.t >= 1.75 && deathAnim.t < 2.05) {
        flashAlpha = ((deathAnim.t - 1.75) / 0.30) * 0.92;
      } else if (deathAnim.t >= 2.05 && deathAnim.t < 2.6) {
        flashAlpha = 0.92 * (1 - (deathAnim.t - 2.05) / 0.55);
      }
      if (flashAlpha > 0.01) {
        ctx.save();
        ctx.fillStyle = `rgba(255, 248, 214, ${flashAlpha})`;
        ctx.fillRect(0, 0, w, h);
        ctx.restore();
      }
    }

    // Celebratory rising soul particles behind the Victory panel
    if (run.status === "VICTORY" && !deathAnim && this.victoryParticles.length > 0) {
      ctx.save();
      for (const pt of this.victoryParticles) {
        ctx.globalAlpha = Math.min(0.85, Math.max(0.15, pt.y / Math.max(1, h) + 0.15));
        ctx.fillStyle = pt.col;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, pt.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    const hudFrame = this.assets.frame("hud_frame");
    if (hudFrame) {
      ctx.drawImage(hudFrame, 0, 0, w, h);
    } else {
      ctx.strokeStyle = "#c4a256"; ctx.lineWidth = 3;
      ctx.strokeRect(4, 4, w - 8, h - 8);
    }

    // HUD
    this._drawRunHud(ctx, w, h, run, me, camX, camY, zoom);

    // Spectral reticle during active play
    const showCrosshair = run.status === "PLAYING" && !this.pauseModalOpen && !deathAnim && !this.storyBeatId && !(run.you_cards?.length > 0 && !run.is_multi);
    document.body.style.cursor = showCrosshair ? "none" : "default";
    if (showCrosshair) {
      ctx.strokeStyle = "#bae6fd"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(this.mouseX, this.mouseY, 12, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#fef9c3";
      ctx.beginPath(); ctx.arc(this.mouseX, this.mouseY, 2.5, 0, Math.PI * 2); ctx.fill();
    }
  }

  _drawRunHud(ctx, w, h, run, me, camX, camY, zoom) {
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
        const ic = this.assets.iconCanvas(wid, "#7dd3fc");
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
        const ic = this.assets.iconCanvas(pid, "#5eead4");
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
}

window.addEventListener("DOMContentLoaded", () => { new SoulTourClient(); });
