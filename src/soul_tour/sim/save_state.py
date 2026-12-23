"""Local persistent save state (lantern souls, corpses per world, unlocks)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SAVE_SCHEMA_VERSION = 1
DEFAULT_SAVE_PATH = Path("save_state.json")

VALID_DIFFICULTIES = ("easy", "medium", "hard")
VALID_CLASSES = ("archer", "brawler", "mage")
MIN_CITY_COUNT = 5
MAX_CITY_COUNT = 20


def _clamp_city_count(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = MAX_CITY_COUNT
    return max(MIN_CITY_COUNT, min(MAX_CITY_COUNT, n))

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
    city_count: int = MAX_CITY_COUNT
    keybinds: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_KEYBINDS))

    def to_dict(self) -> dict[str, Any]:
        merged = dict(DEFAULT_KEYBINDS)
        merged.update({str(k): str(v) for k, v in self.keybinds.items() if k in DEFAULT_KEYBINDS and v})
        diff = self.difficulty if self.difficulty in VALID_DIFFICULTIES else "medium"
        return {
            "music_volume": round(_clamp01(self.music_volume), 3),
            "sfx_volume": round(_clamp01(self.sfx_volume), 3),
            "difficulty": diff,
            "city_count": _clamp_city_count(self.city_count),
            "keybinds": merged,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> UserSettings:
        diff = str(raw.get("difficulty", "medium")).lower()
        if diff not in VALID_DIFFICULTIES:
            diff = "medium"
        city_count = _clamp_city_count(raw.get("city_count", MAX_CITY_COUNT))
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
            city_count=city_count,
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
    permanent_passives: dict[str, int] = field(default_factory=dict)
    selected_class: str | None = None
    seen_story_beats: list[str] = field(default_factory=list)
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
            "permanent_passives": {str(k): int(v) for k, v in self.permanent_passives.items() if int(v) > 0},
            "selected_class": self.selected_class if self.selected_class in VALID_CLASSES else None,
            "seen_story_beats": list(dict.fromkeys(self.seen_story_beats)),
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
        perm_raw = raw.get("permanent_passives") or {}
        permanent_passives: dict[str, int] = {}
        if isinstance(perm_raw, dict):
            for pid, lv in perm_raw.items():
                try:
                    ilv = int(lv)
                except (TypeError, ValueError):
                    continue
                if ilv > 0:
                    permanent_passives[str(pid)] = ilv
        raw_class = raw.get("selected_class")
        selected_class = str(raw_class).lower() if isinstance(raw_class, str) and str(raw_class).lower() in VALID_CLASSES else None
        seen_raw = raw.get("seen_story_beats") or []
        seen_story_beats = [str(b) for b in seen_raw] if isinstance(seen_raw, list) else []
        settings_raw = raw.get("settings")
        settings = UserSettings.from_dict(settings_raw) if isinstance(settings_raw, dict) else UserSettings()
        return cls(
            lantern_souls=max(0, int(raw.get("lantern_souls", 0))),
            unlocked_worlds=list(dict.fromkeys(unlocked)),
            completed_worlds=list(dict.fromkeys(completed)),
            corpses=corpses,
            permanent_passives=permanent_passives,
            selected_class=selected_class,
            seen_story_beats=list(dict.fromkeys(seen_story_beats)),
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

    def mark_story_seen(self, beat_id: str) -> None:
        key = str(beat_id).strip()
        if key and key not in self.seen_story_beats:
            self.seen_story_beats.append(key)

    def reset_all(self) -> None:
        """Reset all progression, corpses, permanent seals, class choice, and settings."""
        self.lantern_souls = 0
        self.unlocked_worlds = ["lyon"]
        self.completed_worlds = []
        self.corpses = {}
        self.permanent_passives = {}
        self.selected_class = None
        self.seen_story_beats = []
        self.total_runs = 0
        self.total_kills = 0
        self.settings = UserSettings()

    def merge_passives(self, passives: dict[str, int]) -> None:
        """Persist the highest rank reached for each passive seal across runs."""
        for pid, lv in passives.items():
            ilv = int(lv)
            if ilv > 0:
                key = str(pid)
                self.permanent_passives[key] = max(self.permanent_passives.get(key, 0), ilv)

    def check_secret_unlocks(
        self,
        all_city_ids: list[str],
        secret_world_id: str = "mirror_ossuary",
    ) -> bool:
        """Unlock the secret finale automatically once every city is unlocked and beaten."""
        if not all_city_ids or secret_world_id in self.unlocked_worlds:
            return False
        if all(cid in self.unlocked_worlds and cid in self.completed_worlds for cid in all_city_ids):
            self.unlocked_worlds.append(secret_world_id)
            return True
        return False

    def next_purchasable_world(self, ordered_city_ids: list[str]) -> str | None:
        """Return the next locked city strictly following `ordered_city_ids`."""
        for cid in ordered_city_ids:
            if cid not in self.unlocked_worlds:
                return cid
        return None

    def required_completed_world(self, world_id: str, ordered_city_ids: list[str]) -> str | None:
        """Return the previous city that must be beaten before buying `world_id`, or None."""
        if world_id not in ordered_city_ids:
            return None
        idx = ordered_city_ids.index(world_id)
        if idx > 0:
            prev_id = ordered_city_ids[idx - 1]
            if prev_id not in self.completed_worlds:
                return prev_id
        return None

    def unlock_all_dev(
        self,
        all_city_ids: list[str],
        secret_world_id: str = "mirror_ossuary",
        bonus_souls: int = 99999,
    ) -> None:
        """Dev helper: unlock every city, mark them cleared, and open the secret finale."""
        for cid in all_city_ids:
            if cid not in self.unlocked_worlds:
                self.unlocked_worlds.append(cid)
            if cid not in self.completed_worlds:
                self.completed_worlds.append(cid)
        if secret_world_id not in self.unlocked_worlds:
            self.unlocked_worlds.append(secret_world_id)
        self.lantern_souls = max(self.lantern_souls, int(bonus_souls))

    def purchase_world(
        self,
        world_id: str,
        cost: int,
        all_city_ids: list[str],
        secret_world_id: str = "mirror_ossuary",
        enforce_order: bool = True,
    ) -> tuple[bool, bool]:
        """Spend lantern souls to unlock `world_id`. Returns (purchased, secret_unlocked)."""
        if world_id in self.unlocked_worlds:
            return (False, self.check_secret_unlocks(all_city_ids, secret_world_id))
        if enforce_order:
            expected_next = self.next_purchasable_world(all_city_ids)
            if expected_next is not None and world_id != expected_next:
                return (False, False)
            if self.required_completed_world(world_id, all_city_ids) is not None:
                return (False, False)
        price = max(0, int(cost))
        if self.lantern_souls < price:
            return (False, False)
        self.lantern_souls -= price
        self.unlocked_worlds.append(world_id)
        secret_unlocked = self.check_secret_unlocks(all_city_ids, secret_world_id)
        return (True, secret_unlocked)


def compute_pending_story_beat(save: SaveState, active_city_ids: list[str]) -> str | None:
    """Return the next unseen milestone story beat based on beaten cities & finale status."""
    seen = set(save.seen_story_beats)
    if "mirror_ossuary" in save.completed_worlds and "epilogue_paradise" not in seen:
        return "epilogue_paradise"
    if not active_city_ids:
        return None
    n = len(active_city_ids)
    beaten = sum(1 for cid in active_city_ids if cid in save.completed_worlds)
    if "mirror_ossuary" in save.unlocked_worlds and beaten >= n and "ossuary_reveal" not in seen:
        return "ossuary_reveal"
    if beaten >= math.ceil(2 * n / 3) and "act_two_thirds" not in seen:
        return "act_two_thirds"
    if beaten >= math.ceil(n / 3) and "act_third" not in seen:
        return "act_third"
    return None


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
