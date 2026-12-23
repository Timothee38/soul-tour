// Optional audio manager with smooth fade-in / fade-out and anti-spam cooldowns.

const SFX_COOLDOWNS = { hit: 0.055, soul: 0.045 };

export class AudioManager {
  constructor() {
    this.musicVolume = 0.4;
    this.sfxVolume = 0.65;
    this.muted = false;
    this.fadeOutDuration = 0.45;
    this.fadeInDuration = 0.7;

    this._sfxCache = new Map();
    this._sfxMissing = new Set();
    this._lastPlayed = new Map();

    this._currentTrack = null;
    this._pendingTrack = null;
    this._musicEl = null;
    this._musicPhase = "idle"; // "idle" | "fade_out" | "fade_in"
    this._fadeLevel = 0.0;
    this._unlocked = false;
    this._audioCtx = null;
    this._lastBlip = 0;
  }

  unlock() {
    if (!this._audioCtx && (window.AudioContext || window.webkitAudioContext)) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      this._audioCtx = new Ctx();
    }
    if (this._audioCtx && this._audioCtx.state === "suspended") {
      this._audioCtx.resume().catch(() => {});
    }
    if (this._unlocked) return;
    this._unlocked = true;
    if (this._musicEl && this._musicEl.paused && !this.muted) {
      this._musicEl.play().catch(() => {});
    }
  }

  playTextBlip(speaker = "hero") {
    if (this.muted || this.sfxVolume <= 0) return;
    const nowMs = performance.now();
    if (nowMs - this._lastBlip < 45) return;
    this._lastBlip = nowMs;
    if (!this._audioCtx && (window.AudioContext || window.webkitAudioContext)) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      this._audioCtx = new Ctx();
    }
    const ctx = this._audioCtx;
    if (!ctx || ctx.state !== "running") return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    let baseFreq = 450;
    let wave = "triangle";
    if (speaker === "death") {
      baseFreq = 175 + Math.random() * 28;
      wave = "sawtooth";
    } else if (speaker === "narrator") {
      baseFreq = 320 + Math.random() * 25;
      wave = "sine";
    } else {
      baseFreq = 430 + Math.random() * 90;
      wave = "triangle";
    }
    osc.type = wave;
    osc.frequency.setValueAtTime(baseFreq, now);
    osc.frequency.exponentialRampToValueAtTime(baseFreq * 1.06, now + 0.032);
    const vol = Math.min(0.14, 0.09 * this.sfxVolume);
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(vol, now + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.042);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.048);
  }

  _applyMusicVol() {
    if (!this._musicEl) return;
    this._musicEl.volume = this.muted ? 0 : Math.max(0, Math.min(1, this.musicVolume * this._fadeLevel));
  }

  setMusicVolume(v) {
    this.musicVolume = Math.max(0, Math.min(1, Number(v)));
    this._applyMusicVol();
  }

  setSfxVolume(v) {
    this.sfxVolume = Math.max(0, Math.min(1, Number(v)));
  }

  toggleMute() {
    this.muted = !this.muted;
    this._applyMusicVol();
    return this.muted;
  }

  playMusic(track) {
    if (this._pendingTrack === track) return;
    if (this._pendingTrack === null && track === this._currentTrack && this._musicPhase !== "fade_out") return;
    if (!this._musicEl) {
      this._startTrack(track);
    } else {
      this._pendingTrack = track;
      this._musicPhase = "fade_out";
    }
  }

  async _startTrack(track) {
    this._currentTrack = track;
    if (this._musicEl) {
      try { this._musicEl.pause(); } catch {}
      this._musicEl = null;
    }
    for (const ext of ["ogg", "mp3", "wav"]) {
      const url = `/assets/audio/music/${track}.${ext}`;
      try {
        const res = await fetch(url, { method: "HEAD" });
        if (!res.ok) continue;
        const el = new Audio(url);
        el.loop = true;
        el.volume = 0;
        this._musicEl = el;
        this._fadeLevel = 0;
        this._musicPhase = "fade_in";
        el.play().catch(() => {});
        return;
      } catch {
        continue;
      }
    }
    this._musicPhase = "idle";
    this._fadeLevel = 0;
  }

  update(dt) {
    if (this._musicPhase === "idle") return;
    if (this._musicPhase === "fade_out") {
      this._fadeLevel = Math.max(0, this._fadeLevel - dt / Math.max(0.05, this.fadeOutDuration));
      this._applyMusicVol();
      if (this._fadeLevel <= 0) {
        const next = this._pendingTrack;
        this._pendingTrack = null;
        if (next) this._startTrack(next);
        else this._musicPhase = "idle";
      }
    } else if (this._musicPhase === "fade_in") {
      this._fadeLevel = Math.min(1, this._fadeLevel + dt / Math.max(0.05, this.fadeInDuration));
      this._applyMusicVol();
      if (this._fadeLevel >= 1) this._musicPhase = "idle";
    }
  }

  async playSfx(name) {
    if (this.muted || this.sfxVolume <= 0) return;
    const cd = SFX_COOLDOWNS[name] || 0;
    const now = performance.now() / 1000;
    if (cd > 0 && now - (this._lastPlayed.get(name) || 0) < cd) return;
    this._lastPlayed.set(name, now);

    let url = this._sfxCache.get(name);
    if (!url) {
      if (this._sfxMissing.has(name)) {
        if (name === "bow") this.playSfx("projectile");
        return;
      }
      for (const ext of ["wav", "ogg"]) {
        const cand = `/assets/audio/sfx/${name}.${ext}`;
        try {
          const res = await fetch(cand, { method: "HEAD" });
          if (res.ok) {
            url = cand;
            this._sfxCache.set(name, url);
            break;
          }
        } catch {}
      }
      if (!url) {
        this._sfxMissing.add(name);
        if (name === "bow") this.playSfx("projectile");
        return;
      }
    }
    const snd = new Audio(url);
    snd.volume = this.sfxVolume;
    snd.play().catch(() => {});
  }
}
