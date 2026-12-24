"""Pure simulation data models and configuration helpers for Soul Tour."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .layouts import expand_world_obstacles
from .leveling import UpgradeCard
from .save_state import CorpseRecord


class RunStatus(str, Enum):
    PLAYING = "PLAYING"
    LEVEL_UP = "LEVEL_UP"
    VICTORY = "VICTORY"
    DEFEAT = "DEFEAT"


DIFFICULTY_PRESETS: dict[str, dict[str, float]] = {
    "easy": {
        "hp_mult": 0.75,
        "damage_mult": 0.75,
        "speed_mult": 0.90,
        "spawn_interval_mult": 1.15,
        "boss_level": 10,
    },
    "medium": {
        "hp_mult": 1.0,
        "damage_mult": 1.0,
        "speed_mult": 1.0,
        "spawn_interval_mult": 1.0,
        "boss_level": 20,
    },
    "hard": {
        "hp_mult": 1.35,
        "damage_mult": 1.35,
        "speed_mult": 1.12,
        "spawn_interval_mult": 0.85,
        "boss_level": 30,
    },
}


@dataclass
class InputState:
    """Normalized movement command and optional world-space aim target."""

    move_x: float = 0.0
    move_y: float = 0.0
    aim_x: float | None = None
    aim_y: float | None = None
    dash: bool = False


MAX_PLAYERS = 4
RESPAWN_TIME = 15.0
PLAYER_COLORS = ["#7dd3fc", "#f9a8d4", "#86efac", "#fde047"]


@dataclass
class PlayerState:
    x: float
    y: float
    player_id: str = "p1"
    name: str = "Passeur"
    color: str = "#7dd3fc"
    alive: bool = True
    respawn_timer: float = 0.0
    radius: float = 8.0
    facing_x: float = 1.0
    facing_y: float = 0.0
    facing_angle: float = 0.0
    hp: float = 100.0
    max_hp: float = 100.0
    base_max_hp: float = 100.0
    base_speed: float = 106.0
    speed: float = 106.0
    base_magnet: float = 52.0
    magnet_radius: float = 52.0
    cooldown_mult: float = 1.0
    area_mult: float = 1.0
    damage_mult: float = 1.0
    base_cooldown_mult: float = 1.0
    base_area_mult: float = 1.0
    base_damage_mult: float = 1.0
    class_id: str = "archer"
    allowed_weapons: list[str] = field(default_factory=list)
    level: int = 1
    xp: int = 0
    xp_next: int = 24
    souls: int = 0
    kills: int = 0
    invuln_timer: float = 0.0
    hurt_flash: float = 0.0
    walk_time: float = 0.0
    dash_cooldown: float = 0.0
    dash_cooldown_max: float = 4.0
    dash_timer: float = 0.0
    dash_dir_x: float = 1.0
    dash_dir_y: float = 0.0
    stun_timer: float = 0.0
    knockup_timer: float = 0.0
    knockup_duration: float = 0.0
    knock_vx: float = 0.0
    knock_vy: float = 0.0
    god_mode: bool = False
    weapons: dict[str, int] = field(default_factory=lambda: {"soul_bow": 1})
    passives: dict[str, int] = field(default_factory=dict)
    weapon_cooldowns: dict[str, float] = field(default_factory=lambda: {"soul_bow": 0.15})
    pending_cards: list[UpgradeCard] = field(default_factory=list)
    pending_level_ups: int = 0


@dataclass
class EnemyState:
    id: int
    enemy_type: str
    name: str
    x: float
    y: float
    radius: float
    hp: float
    max_hp: float
    speed: float
    damage: float
    xp: int
    color: str
    is_boss: bool = False
    vx: float = 0.0
    vy: float = 0.0
    hit_flash: float = 0.0
    anim_time: float = 0.0
    dash_timer: float = 0.0
    dash_cooldown: float = 4.0
    dash_dir_x: float = 1.0
    dash_dir_y: float = 0.0
    volley_cooldown: float = 2.6
    steer_sign: int = 1
    boss_phase: int = 1
    boss_max_phases: int = 1
    multi_phase: bool = False
    pillar_cooldown: float = 3.5
    shockwave_cooldown: float = 6.5
    spin_timer: float = 0.0
    spin_angle: float = 0.0
    spin_fire_cd: float = 0.0
    spin_cooldown: float = 7.0
    summon_cooldown: float = 8.5


@dataclass
class HazardZone:
    """Telegraphed ground attack (fire pillar or stun/knock-up shockwave)."""

    id: int
    x: float
    y: float
    radius: float
    delay: float
    damage: float
    color: str = "#ff5d38"
    kind: str = "fire_pillar"
    stun_duration: float = 0.0
    knockup_duration: float = 0.0
    knockback_speed: float = 0.0
    age: float = 0.0


@dataclass
class SoulOrb:
    x: float
    y: float
    xp: int = 10
    radius: float = 4.0
    magnetized: bool = False
    age: float = 0.0


@dataclass
class CorpseEntity:
    x: float
    y: float
    record: CorpseRecord
    radius: float = 18.0
    recovered: bool = False
    pulse_age: float = 0.0


@dataclass
class ChestEntity:
    id: int
    x: float
    y: float
    radius: float = 14.0
    opened: bool = False
    pulse_age: float = 0.0


@dataclass
class ObstacleEntity:
    id: str
    shape: str  # "rect" | "circle" | "ellipse"
    sprite: str
    x: float
    y: float
    w: float = 0.0
    h: float = 0.0
    r: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    blocks_projectiles: bool = False
    color: str = "#94a3b8"
    vis_x: float = 0.0
    vis_y: float = 0.0
    vis_w: float = 0.0
    vis_h: float = 0.0
    vis_rx: float = 0.0
    vis_ry: float = 0.0


def find_world_config(worlds_data: dict[str, Any], world_id: str) -> dict[str, Any]:
    """Find a world entry by id in worlds.json, merging shared `world_defaults`."""
    defaults = worlds_data.get("world_defaults") or {}
    for entry in worlds_data.get("worlds", []):
        if entry.get("id") == world_id:
            merged: dict[str, Any] = dict(defaults)
            merged.update(entry)
            if isinstance(defaults.get("enemies"), dict) and isinstance(entry.get("enemies"), dict):
                merged["enemies"] = {**defaults["enemies"], **entry["enemies"]}
            if "boss" not in entry and isinstance(defaults.get("boss"), dict):
                boss_cfg = dict(defaults["boss"])
                if entry.get("boss_id"):
                    boss_cfg["id"] = entry["boss_id"]
                short = entry.get("short_name") or entry.get("name") or world_id
                boss_cfg["name"] = f"Gardien de {short}"
                merged["boss"] = boss_cfg
            merged["obstacles"] = expand_world_obstacles(merged)
            return merged
    raise KeyError(f"Unknown world_id: {world_id}")


def compute_world_tier(worlds_data: dict[str, Any], world_id: str) -> int:
    """Return 0-based progression tier for a non-hidden city ordered by unlock_cost."""
    cities = [
        (int(w.get("unlock_cost", 0)), idx, str(w["id"]))
        for idx, w in enumerate(worlds_data.get("worlds", []))
        if not w.get("hidden") and not w.get("off_map")
    ]
    cities.sort(key=lambda item: (item[0], item[1]))
    for tier, (_, _, cid) in enumerate(cities):
        if cid == world_id:
            return tier
    return 0


def resolve_class_config(classes_data: dict[str, Any], class_id: str | None) -> dict[str, Any]:
    classes_map = classes_data.get("classes") or {}
    if not classes_map:
        return {}
    default_id = str(classes_data.get("default_class", "archer"))
    key = str(class_id or default_id).lower()
    if key in classes_map:
        return dict(classes_map[key])
    if default_id in classes_map:
        return dict(classes_map[default_id])
    return dict(next(iter(classes_map.values())))
