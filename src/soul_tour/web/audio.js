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
  }

  unlock() {
    if (this._unlocked) return;
    this._unlocked = true;
    if (this._musicEl && this._musicEl.paused && !this.muted) {
      this._musicEl.play().catch(() => {});
    }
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
