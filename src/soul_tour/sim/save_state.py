"""Local persistent save state (lantern souls, corpses per world, unlocks)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SAVE_SCHEMA_VERSION = 1
DEFAULT_SAVE_PATH = Path("save_state.json")

VALID_DIFFICULTIES = ("easy", "medium", "hard")

DEFAULT_KEYBINDS: dict[str, str] = {
    "up": "z",
    "down": "s",
    "left": "q",
    "right": "d",
    "mute": "m",
    "fullscreen": "f11",
}


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass
class UserSettings:
    """User preferences persisted inside save_state.json."""

    music_volume: float = 0.40
    sfx_volume: float = 0.65
    difficulty: str = "medium"
    keybinds: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_KEYBINDS))

    def to_dict(self) -> dict[str, Any]:
        merged = dict(DEFAULT_KEYBINDS)
        merged.update({str(k): str(v) for k, v in self.keybinds.items() if k in DEFAULT_KEYBINDS and v})
        diff = self.difficulty if self.difficulty in VALID_DIFFICULTIES else "medium"
        return {
            "music_volume": round(_clamp01(self.music_volume), 3),
            "sfx_volume": round(_clamp01(self.sfx_volume), 3),
            "difficulty": diff,
            "keybinds": merged,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> UserSettings:
        diff = str(raw.get("difficulty", "medium")).lower()
        if diff not in VALID_DIFFICULTIES:
            diff = "medium"
        kb_raw = raw.get("keybinds") or {}
        merged = dict(DEFAULT_KEYBINDS)
        if isinstance(kb_raw, dict):
            for action in DEFAULT_KEYBINDS:
                val = kb_raw.get(action)
                if isinstance(val, str) and val.strip():
                    merged[action] = val.strip().lower()
        try:
            music_vol = _clamp01(raw.get("music_volume", 0.40))
        except (TypeError, ValueError):
            music_vol = 0.40
        try:
            sfx_vol = _clamp01(raw.get("sfx_volume", 0.65))
        except (TypeError, ValueError):
            sfx_vol = 0.65
        return cls(
            music_volume=music_vol,
            sfx_volume=sfx_vol,
            difficulty=diff,
            keybinds=merged,
        )


@dataclass
class CorpseRecord:
    """Saved corpse left behind when the Ferryman falls on a level."""

    x: float
    y: float
    weapons: dict[str, int] = field(default_factory=dict)
    passives: dict[str, int] = field(default_factory=dict)
    souls_dropped: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": round(float(self.x), 2),
            "y": round(float(self.y), 2),
            "weapons": {str(k): int(v) for k, v in self.weapons.items()},
            "passives": {str(k): int(v) for k, v in self.passives.items()},
            "souls_dropped": int(self.souls_dropped),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> CorpseRecord:
        weapons_raw = raw.get("weapons") or {}
        passives_raw = raw.get("passives") or {}
        return cls(
            x=float(raw.get("x", 520.0)),
            y=float(raw.get("y", 620.0)),
            weapons={str(k): max(1, int(v)) for k, v in weapons_raw.items()},
            passives={str(k): max(1, int(v)) for k, v in passives_raw.items()},
            souls_dropped=max(0, int(raw.get("souls_dropped", 0))),
        )


@dataclass
class SaveState:
    """Persistent player progression stored locally as JSON."""

    lantern_souls: int = 0
    unlocked_worlds: list[str] = field(default_factory=lambda: ["lyon"])
    completed_worlds: list[str] = field(default_factory=list)
    corpses: dict[str, CorpseRecord] = field(default_factory=dict)
    total_runs: int = 0
    total_kills: int = 0
    settings: UserSettings = field(default_factory=UserSettings)
    schema_version: int = SAVE_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "lantern_souls": int(self.lantern_souls),
            "unlocked_worlds": list(dict.fromkeys(self.unlocked_worlds)),
            "completed_worlds": list(dict.fromkeys(self.completed_worlds)),
            "corpses": {world_id: rec.to_dict() for world_id, rec in self.corpses.items()},
            "total_runs": int(self.total_runs),
            "total_kills": int(self.total_kills),
            "settings": self.settings.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SaveState:
        unlocked = [str(w) for w in (raw.get("unlocked_worlds") or ["lyon"])]
        if "lyon" not in unlocked:
            unlocked.insert(0, "lyon")
        completed = [str(w) for w in (raw.get("completed_worlds") or [])]
        corpses_raw = raw.get("corpses") or {}
        corpses: dict[str, CorpseRecord] = {}
        if isinstance(corpses_raw, dict):
            for world_id, rec in corpses_raw.items():
                if isinstance(rec, dict):
                    corpses[str(world_id)] = CorpseRecord.from_dict(rec)
        settings_raw = raw.get("settings")
        settings = UserSettings.from_dict(settings_raw) if isinstance(settings_raw, dict) else UserSettings()
        return cls(
            lantern_souls=max(0, int(raw.get("lantern_souls", 0))),
            unlocked_worlds=list(dict.fromkeys(unlocked)),
            completed_worlds=list(dict.fromkeys(completed)),
            corpses=corpses,
            total_runs=max(0, int(raw.get("total_runs", 0))),
            total_kills=max(0, int(raw.get("total_kills", 0))),
            settings=settings,
            schema_version=int(raw.get("schema_version", SAVE_SCHEMA_VERSION)),
        )

    def mark_world_completed(self, world_id: str, souls_reward: int, unlocks_next: str | None = None) -> None:
        self.lantern_souls += max(0, int(souls_reward))
        if world_id not in self.completed_worlds:
            self.completed_worlds.append(world_id)
        if unlocks_next and unlocks_next not in self.unlocked_worlds:
            self.unlocked_worlds.append(unlocks_next)


def load_save(path: Path | str = DEFAULT_SAVE_PATH) -> SaveState:
    """Load SaveState from disk, returning defaults if missing or invalid."""
    save_path = Path(path)
    if not save_path.exists():
        return SaveState()
    try:
        with save_path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            return SaveState()
        return SaveState.from_dict(raw)
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return SaveState()


def write_save(state: SaveState, path: Path | str = DEFAULT_SAVE_PATH) -> Path:
    """Persist SaveState to disk safely as formatted UTF-8 JSON."""
    save_path = Path(path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = save_path.with_suffix(save_path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(state.to_dict(), fh, ensure_ascii=False, indent=2)
    tmp_path.replace(save_path)
    return save_path
