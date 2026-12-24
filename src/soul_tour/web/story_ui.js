// Narrative cutscene controller (Pokemon / Animal Crossing style dialogue + FX).

export class StoryController {
  constructor(client) {
    this.client = client;
    this.beatId = null;
    this.queue = [];
    this.hubLine = null;
    this.currentLine = null;
    this.fullText = "";
    this.charIdx = 0;
    this.charTimer = 0;
    this.effect = null;
    this.particles = [];
  }

  formatText(raw) {
    const c = this.client;
    const souls = Math.max(c.state?.save?.total_kills || 0, c.state?.save?.lantern_souls || 0);
    const isMulti = (c.state?.lobby?.length || 1) > 1;
    let txt = String(raw || "").replace(/\{souls\}/g, String(souls));
    if (isMulti) {
      txt = txt.replace(/\bLe Passeur\b/g, "Les Passeurs");
    }
    return txt;
  }

  sync() {
    const c = this.client;
    const seen = c.state?.save?.seen_story_beats || [];
    const introSeen = seen.includes("intro");
    const openMapBtn = document.getElementById("btn-open-map");
    if (openMapBtn) {
      openMapBtn.textContent = introSeen ? "OUVRIR LA CARTE" : "JOUER";
    }

    const activeId = c.state?.save?.active_story_beat || null;
    const modal = document.getElementById("ui-story");
    if (!modal) return;

    // Defer Ossuary epilogue until the epic boss death sequence finishes
    if (activeId === "epilogue_paradise" && c.bossDeathAnim && !c.bossDeathAnim.done) {
      return;
    }

    if (!activeId || (c.state && !c.state.you_class)) {
      if (this.beatId !== null && !activeId) {
        this.beatId = null;
        this.currentLine = null;
        this.queue = [];
        this.hubLine = null;
        this.effect = null;
        modal.classList.add("hidden");
      }
      return;
    }

    if (activeId === this.beatId) return;

    const beat = c.boot?.story?.beats?.[activeId];
    if (!beat) {
      if (c.state?.is_host) {
        c._send({ type: "action", action: "complete_story_beat", beat_id: activeId });
      }
      return;
    }

    this.beatId = activeId;
    this.queue = Array.isArray(beat.lines) ? beat.lines.map((l) => ({ ...l })) : [];
    this.hubLine = null;
    this.effect = null;
    this.particles = [];

    // Mood styling + optional custom PNG background (story_<mood>.png -> story_bg.png -> CSS gradient)
    modal.className = "overlay";
    modal.classList.add(`mood-${beat.mood || "sanctuary"}`);
    modal.style.backgroundImage = "";
    const bgName = beat.background || `story_${beat.mood || "sanctuary"}`;
    const tryStoryBg = (candidates) => {
      if (candidates.length === 0 || this.beatId !== activeId) return;
      const url = c.assets.backgroundUrl(candidates[0]);
      const img = new Image();
      img.onload = () => {
        if (this.beatId === activeId) {
          modal.style.backgroundImage = `linear-gradient(rgba(6,8,18,0.42), rgba(6,8,18,0.68)), url('${url}')`;
        }
      };
      img.onerror = () => tryStoryBg(candidates.slice(1));
      img.src = url;
    };
    tryStoryBg(bgName === "story_bg" ? [bgName] : [bgName, "story_bg"]);

    // Portraits
    const youClass = c.state?.you_class || "archer";
    const classCfg = c.boot?.classes?.classes?.[youClass] || {};
    const heroImg = document.getElementById("story-hero-img");
    if (heroImg) {
      const sp = c.assets.spriteSrcWithFallback(classCfg.sprite || `player_${youClass}`, 96, 112, classCfg.color || "#7dd3fc");
      let stage = 0;
      heroImg.onerror = () => {
        stage++;
        if (stage === 1) heroImg.src = sp.singleUrl;
        else { heroImg.onerror = null; heroImg.src = sp.fallbackDataUrl; }
      };
      heroImg.src = sp.primaryUrl;
    }
    const isMulti = (c.state?.lobby?.length || 1) > 1;
    const heroName = document.getElementById("story-hero-name");
    if (heroName) heroName.textContent = isMulti ? "Les Passeurs" : (classCfg.name || "Le Passeur");

    const deathPort = document.getElementById("story-portrait-right");
    if (deathPort) deathPort.classList.toggle("hidden", !beat.show_death);
    const deathImg = document.getElementById("story-death-img");
    if (deathImg && beat.show_death) {
      const deathSpriteName = beat.death_sprite || "death";
      const dsp = c.assets.spriteSrcWithFallback(deathSpriteName, 168, 196, "#facc15");
      let dStage = 0;
      deathImg.onerror = () => {
        dStage++;
        if (dStage === 1) deathImg.src = dsp.singleUrl;
        else { deathImg.onerror = null; deathImg.src = dsp.fallbackDataUrl; }
      };
      deathImg.src = dsp.primaryUrl;
    }

    const skipBtn = document.getElementById("btn-story-skip");
    if (skipBtn) skipBtn.classList.toggle("hidden", !c.state?.is_host);

    modal.classList.remove("hidden");
    this.nextLine();
  }

  nextLine() {
    if (this.queue.length === 0) {
      if (this.hubLine) {
        this.showLine(this.hubLine);
        return;
      }
      if (this.client.state?.is_host) {
        this.client._send({ type: "action", action: "complete_story_beat", beat_id: this.beatId });
      }
      return;
    }
    this.showLine(this.queue.shift());
  }

  showLine(line) {
    this.currentLine = line;
    this.fullText = this.formatText(line.text);
    this.charIdx = 0;
    this.charTimer = 0;
    if (line.effect) {
      this.effect = line.effect;
      if (line.effect === "souls_to_paradise") {
        this.spawnParadiseParticles(85);
      }
    }

    const speakerEl = document.getElementById("story-speaker");
    const isMulti = (this.client.state?.lobby?.length || 1) > 1;
    let name = line.name || (line.speaker === "death" ? "La Mort" : "Le Passeur");
    if (line.speaker === "hero" && isMulti) name = "Les Passeurs";
    if (speakerEl) {
      speakerEl.textContent = name;
      speakerEl.style.color = line.speaker === "death" ? "#facc15" : (line.speaker === "narrator" ? "#a5f3fc" : "#7dd3fc");
    }

    document.getElementById("story-portrait-left")?.classList.toggle("speaking", line.speaker === "hero");
    document.getElementById("story-portrait-right")?.classList.toggle("speaking", line.speaker === "death");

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

  renderChoices(choices) {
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
        this.hubLine = ch.return_to_choices ? this.currentLine : null;
        this.queue = [...replyLines, ...this.queue];
        choicesEl.classList.add("hidden");
        this.nextLine();
      };
      choicesEl.appendChild(btn);
    }
    const hintEl = document.getElementById("story-hint");
    if (hintEl) hintEl.textContent = "Choisis une réponse";
  }

  advance() {
    if (!this.beatId || !this.currentLine) return;
    if (this.charIdx < this.fullText.length) {
      this.charIdx = this.fullText.length;
      const textEl = document.getElementById("story-text");
      if (textEl) textEl.textContent = this.fullText;
      if (this.currentLine.choices) {
        this.renderChoices(this.currentLine.choices);
      } else {
        const hintEl = document.getElementById("story-hint");
        if (hintEl) hintEl.textContent = "Espace / Clic : suite ▶";
      }
      return;
    }
    if (this.currentLine.choices) return;
    this.nextLine();
  }

  spawnParadiseParticles(count = 60) {
    const w = window.innerWidth;
    const h = window.innerHeight;
    for (let i = 0; i < count; i++) {
      this.particles.push({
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

  update(dt) {
    if (!this.beatId) return;
    const c = this.client;
    if (this.currentLine && this.charIdx < this.fullText.length) {
      this.charTimer += dt;
      const speed = 44;
      while (this.charTimer >= 1 / speed && this.charIdx < this.fullText.length) {
        this.charTimer -= 1 / speed;
        const ch = this.fullText[this.charIdx];
        this.charIdx++;
        if (ch && ch.trim()) {
          c.audio.playTextBlip(this.currentLine.speaker || "hero");
        }
      }
      const textEl = document.getElementById("story-text");
      if (textEl) textEl.textContent = this.fullText.slice(0, this.charIdx);
      if (this.charIdx >= this.fullText.length) {
        if (this.currentLine.choices) {
          this.renderChoices(this.currentLine.choices);
        } else {
          const hintEl = document.getElementById("story-hint");
          if (hintEl) hintEl.textContent = "Espace / Clic : suite ▶";
        }
      }
    }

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

    if (this.effect === "portal_map") {
      const cx = w / 2, cy = h * 0.42;
      for (let i = 0; i < 4; i++) {
        const r = ((c.timeS * 80 + i * 55) % 220) + 24;
        const alpha = Math.max(0, 1 - r / 244);
        fctx.strokeStyle = i % 2 === 0 ? `rgba(125,211,252,${alpha})` : `rgba(250,204,21,${alpha})`;
        fctx.lineWidth = 4;
        fctx.beginPath();
        fctx.ellipse(cx, cy, r * 1.15, r * 0.65, 0, 0, Math.PI * 2);
        fctx.stroke();
      }
    } else if (this.effect === "souls_to_paradise") {
      if (this.particles.length < 95 && Math.random() < 0.7) {
        this.spawnParadiseParticles(2);
      }
      const next = [];
      for (const pt of this.particles) {
        pt.y -= pt.vy * dt;
        pt.x += (pt.vx + Math.sin(c.timeS * 2 + pt.phase) * 18) * dt;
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
      this.particles = next;
    }
  }
}
