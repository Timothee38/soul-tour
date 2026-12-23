"""Optional audio manager with smooth music fade-in/out for Soul Tour."""

from __future__ import annotations

import time
from pathlib import Path

import pygame

SFX_EXTENSIONS = (".wav", ".ogg")
MUSIC_EXTENSIONS = (".ogg", ".mp3", ".wav")

# Prevent overlapping machine-gun audio spam on rapid hits/pickups
SFX_COOLDOWNS: dict[str, float] = {
    "hit": 0.055,
    "soul": 0.045,
}


class AudioManager:
    """Safely initializes pygame.mixer and plays optional SFX/music assets with fades."""

    def __init__(self, audio_dir: Path | None = None) -> None:
        self.audio_dir = audio_dir or Path("assets/audio")
        self.sfx_dir = self.audio_dir / "sfx"
        self.music_dir = self.audio_dir / "music"
        self.enabled: bool = False
        self.muted: bool = False
        self.sfx_volume: float = 0.65
        self.music_volume: float = 0.40
        self.fade_out_duration: float = 0.45
        self.fade_in_duration: float = 0.70

        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._last_played: dict[str, float] = {}
        self._current_music: str | None = None
        self._pending_music: str | None = None
        self._music_phase: str = "idle"  # "idle" | "fade_out" | "fade_in"
        self._music_fade_level: float = 0.0
        self._music_playing: bool = False
        self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self.enabled = True
            self._load_sfx()
        except pygame.error:
            self.enabled = False

    def _load_sfx(self) -> None:
        if not self.enabled or not self.sfx_dir.exists():
            return
        for path in sorted(self.sfx_dir.iterdir()):
            if not path.is_file() or path.suffix.lower() not in SFX_EXTENSIONS:
                continue
            try:
                snd = pygame.mixer.Sound(str(path))
                snd.set_volume(self.sfx_volume)
                self._sounds[path.stem] = snd
            except pygame.error:
                continue

    def _apply_effective_music_volume(self) -> None:
        if not self.enabled:
            return
        vol = 0.0 if self.muted else self.music_volume * max(0.0, min(1.0, self._music_fade_level))
        try:
            pygame.mixer.music.set_volume(vol)
        except pygame.error:
            pass

    def _find_music_file(self, track: str) -> Path | None:
        if not self.music_dir.exists():
            return None
        for ext in MUSIC_EXTENSIONS:
            cand = self.music_dir / f"{track}{ext}"
            if cand.exists():
                return cand
        return None

    def _start_music_track(self, track: str) -> None:
        self._current_music = track
        target = self._find_music_file(track)
        if target is None:
            self._music_playing = False
            self._music_fade_level = 0.0
            self._music_phase = "idle"
            try:
                pygame.mixer.music.stop()
            except pygame.error:
                pass
            return
        try:
            pygame.mixer.music.load(str(target))
            self._music_fade_level = 0.0
            self._music_phase = "fade_in"
            self._music_playing = True
            self._apply_effective_music_volume()
            pygame.mixer.music.play(-1)
        except pygame.error:
            self._music_playing = False
            self._music_phase = "idle"

    def play_sfx(self, name: str) -> None:
        if not self.enabled or self.muted:
            return
        snd = self._sounds.get(name)
        if snd is None and name == "bow":
            snd = self._sounds.get("projectile")
        if snd is None:
            return
        cd = SFX_COOLDOWNS.get(name, 0.0)
        if cd > 0.0:
            now = time.monotonic()
            if now - self._last_played.get(name, 0.0) < cd:
                return
            self._last_played[name] = now
        try:
            snd.play()
        except pygame.error:
            pass

    def play_music(self, track: str) -> None:
        """Cross-transition to `track` with smooth fade-out then fade-in."""
        if not self.enabled:
            return
        # Ignore redundant request if already playing or queued for this track
        if self._pending_music == track:
            return
        if self._pending_music is None and track == self._current_music and self._music_phase != "fade_out":
            return

        if not self._music_playing:
            self._pending_music = None
            self._start_music_track(track)
        else:
            self._pending_music = track
            self._music_phase = "fade_out"

    def update(self, dt: float) -> None:
        """Advance smooth music fade-in / fade-out envelope."""
        if not self.enabled or self._music_phase == "idle":
            return
        step = max(0.0, float(dt))
        if self._music_phase == "fade_out":
            rate = 1.0 / max(0.05, self.fade_out_duration)
            self._music_fade_level = max(0.0, self._music_fade_level - step * rate)
            self._apply_effective_music_volume()
            if self._music_fade_level <= 0.0:
                next_track = self._pending_music
                self._pending_music = None
                if next_track is not None:
                    self._start_music_track(next_track)
                else:
                    self._music_phase = "idle"
                    self._music_playing = False
                    try:
                        pygame.mixer.music.stop()
                    except pygame.error:
                        pass
        elif self._music_phase == "fade_in":
            rate = 1.0 / max(0.05, self.fade_in_duration)
            self._music_fade_level = min(1.0, self._music_fade_level + step * rate)
            self._apply_effective_music_volume()
            if self._music_fade_level >= 1.0:
                self._music_phase = "idle"

    def set_music_volume(self, volume: float) -> float:
        self.music_volume = max(0.0, min(1.0, float(volume)))
        self._apply_effective_music_volume()
        return self.music_volume

    def set_sfx_volume(self, volume: float) -> float:
        self.sfx_volume = max(0.0, min(1.0, float(volume)))
        for snd in self._sounds.values():
            try:
                snd.set_volume(self.sfx_volume)
            except pygame.error:
                pass
        return self.sfx_volume

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        self._apply_effective_music_volume()
        return self.muted
