"""Headless fixed-timestep world simulation for Soul Tour."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from . import FIXED_DT, MAX_DT, load_classes_data
from .combat import (
    Projectile,
    ScytheSlash,
    SpatialGrid,
    VisualEffect,
    fire_weapon,
    update_effects,
    update_projectiles,
    update_slashes,
)
from .layouts import expand_world_obstacles
from .leveling import (
    UpgradeCard,
    apply_upgrade_card,
    recompute_player_stats,
    roll_upgrade_cards,
    xp_for_next_level,
)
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


def _compute_world_tier(worlds_data: dict[str, Any], world_id: str) -> int:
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


def _resolve_class_config(classes_data: dict[str, Any], class_id: str | None) -> dict[str, Any]:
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


class WorldSim:
    """Pure simulation state for a single level run (no pygame dependency)."""

    def __init__(
        self,
        world_id: str,
        worlds_data: dict[str, Any],
        weapons_data: dict[str, Any],
        upgrades_data: dict[str, Any],
        corpse_record: CorpseRecord | None = None,
        seed: int | None = None,
        difficulty: str = "medium",
        initial_passives: dict[str, int] | None = None,
        dev_god_mode: bool = False,
        classes_data: dict[str, Any] | None = None,
        player_class: str = "archer",
        obstacle_bounds: dict[str, dict[str, float]] | None = None,
    ) -> None:
        self.world_id = world_id
        self.worlds_data = worlds_data
        self.weapons_data = weapons_data
        self.upgrades_data = upgrades_data
        self.classes_data: dict[str, Any] = classes_data if classes_data is not None else load_classes_data()
        self.world_cfg = find_world_config(worlds_data, world_id)
        self.rng = random.Random(seed)
        diff_key = str(difficulty).lower()
        self.difficulty = diff_key if diff_key in DIFFICULTY_PRESETS else "medium"
        self.diff_cfg = DIFFICULTY_PRESETS[self.difficulty]

        arena_size = self.world_cfg.get("arena_size", [1600, 1200])
        self.arena_w = float(arena_size[0])
        self.arena_h = float(arena_size[1])
        self.tile_size: float = float(self.world_cfg.get("tile_size", 80.0))
        self.border_tiles: int = max(0, int(self.world_cfg.get("border_tiles", 3)))
        self.border_margin: float = self.tile_size * self.border_tiles
        self.playable_area: dict[str, float] = {
            "x": 0.0,
            "y": 0.0,
            "w": self.arena_w,
            "h": self.arena_h,
        }
        self.decorations: list[dict[str, Any]] = list(self.world_cfg.get("decorations") or [])
        self.lake = self.world_cfg.get("lake")

        self.obstacles: list[ObstacleEntity] = []
        for idx, raw_obs in enumerate(self.world_cfg.get("obstacles") or []):
            if not isinstance(raw_obs, dict):
                continue
            self.obstacles.append(
                ObstacleEntity(
                    id=str(raw_obs.get("id", f"obs_{idx}")),
                    shape=str(raw_obs.get("shape", "rect")).lower(),
                    sprite=str(raw_obs.get("sprite", "obstacle")),
                    x=float(raw_obs.get("x", 0.0)),
                    y=float(raw_obs.get("y", 0.0)),
                    w=float(raw_obs.get("w", 0.0)),
                    h=float(raw_obs.get("h", 0.0)),
                    r=float(raw_obs.get("r", 0.0)),
                    rx=float(raw_obs.get("rx", 0.0)),
                    ry=float(raw_obs.get("ry", 0.0)),
                    blocks_projectiles=bool(raw_obs.get("blocks_projectiles", False)),
                    color=str(raw_obs.get("color", "#94a3b8")),
                    vis_x=float(raw_obs.get("x", 0.0)),
                    vis_y=float(raw_obs.get("y", 0.0)),
                    vis_w=float(raw_obs.get("w", 0.0)),
                    vis_h=float(raw_obs.get("h", 0.0)),
                    vis_rx=float(raw_obs.get("rx", 0.0)),
                    vis_ry=float(raw_obs.get("ry", 0.0)),
                )
            )
        if obstacle_bounds:
            self._fit_obstacles_to_alpha_bounds(obstacle_bounds)

        spawn_pos = self.world_cfg.get("spawn_pos", [self.arena_w * 0.35, self.arena_h * 0.5])
        sx, sy = float(spawn_pos[0]), float(spawn_pos[1])
        sx, sy = self._resolve_obstacles(sx, sy, 8.0)

        self._starter_weapon = "soul_bow"
        for wid, wcfg in weapons_data.get("weapons", {}).items():
            if wcfg.get("starter"):
                self._starter_weapon = wid
                break

        self._initial_passives: dict[str, int] = {
            str(k): max(1, int(v)) for k, v in (initial_passives or {}).items() if int(v) > 0
        }
        self.dev_god_mode: bool = bool(dev_god_mode)

        self.player = PlayerState(
            x=sx,
            y=sy,
            player_id="p1",
            name="Passeur 1",
            color=PLAYER_COLORS[0],
            xp_next=xp_for_next_level(1),
            god_mode=self.dev_god_mode,
            weapons={self._starter_weapon: 1},
            passives=dict(self._initial_passives),
            weapon_cooldowns={self._starter_weapon: 0.15},
        )
        self._configure_player_for_class(self.player, player_class)
        self.players: dict[str, PlayerState] = {"p1": self.player}
        self._color_cursor = 1

        self.status: RunStatus = RunStatus.PLAYING
        self.tick: int = 0
        self.elapsed: float = 0.0
        self._accumulator: float = 0.0

        self.boss_room: bool = bool(self.world_cfg.get("boss_room", False))
        self.world_tier: int = 0 if self.boss_room else _compute_world_tier(worlds_data, world_id)
        self.world_hp_mult: float = 1.0 + 0.18 * self.world_tier
        self.world_dmg_mult: float = 1.0 + 0.08 * self.world_tier
        self.world_speed_mult: float = min(1.45, 1.0 + 0.02 * self.world_tier)
        boss_levels = self.world_cfg.get("boss_levels") or {}
        self.boss_level: int = int(boss_levels.get(self.difficulty, self.diff_cfg["boss_level"]))
        self.boss_spawned: bool = False
        self.boss_defeated: bool = False
        self.boss_id: int | None = None
        self.boss_death_info: dict[str, Any] | None = None

        self.spawn_timer: float = 0.4
        self._next_id: int = 1
        self._next_proj_id: int = 1
        self._next_chest_id: int = 1
        self._next_hazard_id: int = 1

        self.enemies: list[EnemyState] = []
        self.soul_orbs: list[SoulOrb] = []
        self.chests: list[ChestEntity] = []
        self.hazards: list[HazardZone] = []
        self.slashes: list[ScytheSlash] = []
        self.projectiles: list[Projectile] = []
        self.effects: list[VisualEffect] = []
        self.grid = SpatialGrid(cell_size=64.0)
        self.events: list[str] = []

        self.pending_cards: list[UpgradeCard] = []
        self.pending_level_ups: int = 0
        self.toast_message: str = ""
        self.toast_timer: float = 0.0

        self.corpse: CorpseEntity | None = None
        if corpse_record is not None:
            cx, cy = self._resolve_obstacles(corpse_record.x, corpse_record.y, 12.0)
            self.corpse = CorpseEntity(x=cx, y=cy, record=corpse_record)

        self.chest_cfg: dict[str, Any] = dict(self.world_cfg.get("chests") or {})
        self.chest_spawn_timer: float = float(self.chest_cfg.get("spawn_interval", 24.0))
        if not self.boss_room:
            initial_chests = int(self.chest_cfg.get("initial_count", 0))
            for _ in range(initial_chests):
                self.spawn_chest()

        if self.boss_room:
            self.spawn_boss(at_pos=(self.arena_w * 0.72, self.arena_h * 0.5))

        self.victory_souls_reward: int = int(self.world_cfg.get("lantern_souls", 40))

    def _fit_obstacles_to_alpha_bounds(self, obstacle_bounds: dict[str, dict[str, float]]) -> None:
        """Tighten collision hitboxes to measured opaque PNG bounds and split tiled building bars."""
        fitted: list[ObstacleEntity] = []
        for obs in self.obstacles:
            b = obstacle_bounds.get(obs.sprite)
            if not b:
                fitted.append(obs)
                continue
            aspect = max(0.25, float(b.get("aspect", 1.0)))
            ox = max(0.0, min(0.45, float(b.get("ox", 0.0))))
            oy = max(0.0, min(0.45, float(b.get("oy", 0.0))))
            ow = max(0.25, min(1.0, float(b.get("ow", 1.0))))
            oh = max(0.25, min(1.0, float(b.get("oh", 1.0))))
            fx = max(0.0, min(0.45, float(b.get("fx", 0.0))))
            fw = max(0.30, min(1.0, float(b.get("fw", ow))))

            if obs.shape == "rect" and obs.blocks_projectiles:
                box_ratio = obs.vis_w / max(1.0, obs.vis_h)
                if obs.vis_w > 260.0 and box_ratio > aspect * 1.55:
                    cols = max(2, int(round(obs.vis_w / max(190.0, obs.vis_h * aspect))))
                    tile_w = obs.vis_w / cols
                    for i in range(cols):
                        vx = obs.vis_x + i * tile_w
                        vy = obs.vis_y
                        vh = obs.vis_h
                        new_w = max(tile_w * 0.40, tile_w * fw)
                        new_x = vx + tile_w * fx
                        new_h = max(vh * 0.55, vh * min(1.0, oh))
                        fitted.append(
                            ObstacleEntity(
                                id=f"{obs.id}_{i}",
                                shape="rect",
                                sprite=obs.sprite,
                                x=new_x,
                                y=vy + (vh - new_h),
                                w=new_w,
                                h=new_h,
                                blocks_projectiles=True,
                                color=obs.color,
                                vis_x=vx,
                                vis_y=vy,
                                vis_w=tile_w,
                                vis_h=vh,
                            )
                        )
                    continue
                if obs.vis_h > 250.0 and box_ratio < aspect * 0.65:
                    rows = max(2, int(round(obs.vis_h / max(175.0, obs.vis_w / aspect))))
                    tile_h = obs.vis_h / rows
                    for i in range(rows):
                        vx = obs.vis_x
                        vy = obs.vis_y + i * tile_h
                        vw = obs.vis_w
                        new_w = max(vw * 0.40, vw * fw)
                        new_x = vx + vw * fx
                        new_h = max(tile_h * 0.55, tile_h * min(1.0, oh))
                        fitted.append(
                            ObstacleEntity(
                                id=f"{obs.id}_{i}",
                                shape="rect",
                                sprite=obs.sprite,
                                x=new_x,
                                y=vy + (tile_h - new_h),
                                w=new_w,
                                h=new_h,
                                blocks_projectiles=True,
                                color=obs.color,
                                vis_x=vx,
                                vis_y=vy,
                                vis_w=vw,
                                vis_h=tile_h,
                            )
                        )
                    continue
                # Single-building footprint: trim transparent left/right margins and anchor at base
                new_w = max(obs.vis_w * 0.40, obs.vis_w * fw)
                new_x = obs.vis_x + obs.vis_w * fx
                new_h = max(obs.vis_h * 0.55, obs.vis_h * min(1.0, oh))
                obs.x = new_x
                obs.w = new_w
                obs.h = new_h
                obs.y = obs.vis_y + (obs.vis_h - new_h)
            elif obs.shape == "ellipse":
                obs.rx = max(24.0, obs.vis_rx * ow)
                obs.ry = max(20.0, obs.vis_ry * oh)
                obs.x = obs.vis_x + (ox + ow * 0.5 - 0.5) * 2.0 * obs.vis_rx
                obs.y = obs.vis_y + (oy + oh * 0.5 - 0.5) * 2.0 * obs.vis_ry
            elif obs.shape == "circle":
                obs.r = max(12.0, obs.r * max(0.45, min(1.0, fw * 1.15)))
            fitted.append(obs)
        self.obstacles = fitted

    def emit_event(self, event_name: str) -> None:
        """Queue a lightweight event name for optional audio/UI consumers."""
        self.events.append(event_name)

    def _configure_player_for_class(self, player: PlayerState, class_id: str | None) -> None:
        cfg = _resolve_class_config(self.classes_data, class_id)
        if cfg:
            player.class_id = str(cfg.get("id", class_id or "archer"))
            player.base_max_hp = float(cfg.get("base_max_hp", 100.0))
            player.base_speed = float(cfg.get("base_speed", 106.0))
            player.base_cooldown_mult = float(cfg.get("base_cooldown_mult", 1.0))
            player.base_area_mult = float(cfg.get("base_area_mult", 1.0))
            player.base_damage_mult = float(cfg.get("base_damage_mult", 1.0))
            base_dash_cd = float(cfg.get("dash_cooldown_max", 4.0))
            starter = str(cfg.get("starter_weapon", self._starter_weapon))
            weapons_pool = [str(w) for w in (cfg.get("weapons") or [])]
            if starter not in weapons_pool and starter:
                weapons_pool.insert(0, starter)
            player.allowed_weapons = weapons_pool
        else:
            player.class_id = str(class_id or "archer")
            base_dash_cd = 4.0
            starter = self._starter_weapon
            player.allowed_weapons = []
        player.dash_cooldown_max = 1.0 if self.dev_god_mode else base_dash_cd
        player.weapons = {starter: 1}
        player.weapon_cooldowns = {starter: 0.15}
        recompute_player_stats(player, self.upgrades_data)
        player.hp = player.max_hp

    def add_player(self, player_id: str, name: str | None = None, class_id: str | None = None) -> PlayerState:
        """Add a co-op player (up to MAX_PLAYERS) near an existing living player."""
        if player_id in self.players:
            return self.players[player_id]
        if len(self.players) >= MAX_PLAYERS:
            raise ValueError(f"Maximum {MAX_PLAYERS} players reached")
        anchor = self._living_players()[0] if self._living_players() else self.player
        offset_ang = self._color_cursor * 1.6
        sx, sy = self._resolve_obstacles(
            anchor.x + math.cos(offset_ang) * 28.0,
            anchor.y + math.sin(offset_ang) * 28.0,
            8.0,
        )
        color = PLAYER_COLORS[self._color_cursor % len(PLAYER_COLORS)]
        self._color_cursor += 1
        p = PlayerState(
            x=sx,
            y=sy,
            player_id=player_id,
            name=name or f"Passeur {len(self.players) + 1}",
            color=color,
            level=self.player.level,
            xp=self.player.xp,
            xp_next=self.player.xp_next,
            god_mode=self.dev_god_mode,
            weapons={self._starter_weapon: 1},
            passives=dict(self._initial_passives),
            weapon_cooldowns={self._starter_weapon: 0.15},
        )
        self._configure_player_for_class(p, class_id)
        self.players[player_id] = p
        if p.level > 1:
            p.pending_level_ups = p.level - 1
            self._open_level_up_for_player(p)
        return p

    def set_god_mode(self, enabled: bool) -> None:
        """Toggle dev god mode live for all players in the current run."""
        self.dev_god_mode = bool(enabled)
        for p in self.players.values():
            p.god_mode = self.dev_god_mode
            cfg = _resolve_class_config(self.classes_data, p.class_id)
            class_dash_cd = float(cfg.get("dash_cooldown_max", 4.0)) if cfg else 4.0
            p.dash_cooldown_max = 1.0 if self.dev_god_mode else class_dash_cd
            if self.dev_god_mode:
                p.dash_cooldown = min(p.dash_cooldown, 1.0)
            recompute_player_stats(p, self.upgrades_data)
            if self.dev_god_mode:
                p.hp = p.max_hp
            else:
                p.hp = min(p.hp, p.max_hp)

    def remove_player(self, player_id: str) -> None:
        """Remove a disconnected player safely."""
        if player_id not in self.players or len(self.players) <= 1:
            return
        self.players.pop(player_id, None)
        if self.player.player_id == player_id:
            self.player = next(iter(self.players.values()))

    def _living_players(self) -> list[PlayerState]:
        return [p for p in self.players.values() if p.alive]

    def _nearest_living_player(self, x: float, y: float) -> PlayerState | None:
        living = self._living_players()
        if not living:
            return None
        best = living[0]
        best_sq = (best.x - x) ** 2 + (best.y - y) ** 2
        for p in living[1:]:
            d_sq = (p.x - x) ** 2 + (p.y - y) ** 2
            if d_sq < best_sq:
                best_sq = d_sq
                best = p
        return best

    def consume_events(self) -> list[str]:
        """Return and clear all queued simulation events."""
        if not self.events:
            return []
        out = self.events
        self.events = []
        return out

    def _alloc_chest_id(self) -> int:
        val = self._next_chest_id
        self._next_chest_id += 1
        return val

    def spawn_chest(self, x: float | None = None, y: float | None = None) -> ChestEntity:
        """Spawn a chest on the arena away from the lake and player spawn."""
        radius = 14.0
        if x is None or y is None:
            cx, cy = self.player.x, self.player.y
            for _ in range(25):
                cand_x = self.rng.uniform(90.0, self.arena_w - 90.0)
                cand_y = self.rng.uniform(90.0, self.arena_h - 90.0)
                rx, ry = self._resolve_obstacles(cand_x, cand_y, radius + 12.0)
                if math.hypot(rx - self.player.x, ry - self.player.y) < 140.0:
                    continue
                if any(math.hypot(rx - c.x, ry - c.y) < 110.0 for c in self.chests):
                    continue
                cx, cy = rx, ry
                break
            else:
                cx, cy = self._resolve_obstacles(self.player.x + 180.0, self.player.y, radius)
        else:
            cx, cy = self._resolve_obstacles(x, y, radius)
        chest = ChestEntity(id=self._alloc_chest_id(), x=cx, y=cy, radius=radius)
        self.chests.append(chest)
        return chest

    def open_chest(self, chest: ChestEntity, force_heal: bool | None = None) -> str:
        """Resolve chest pickup: restore HP or trigger a 3-4 mob ambush."""
        if chest.opened:
            return "already_opened"
        chest.opened = True

        heal_chance = float(self.chest_cfg.get("heal_chance", 0.55))
        is_heal = (self.rng.random() < heal_chance) if force_heal is None else bool(force_heal)

        if is_heal:
            amount = float(self.chest_cfg.get("heal_amount", 35.0))
            self.player.hp = min(self.player.max_hp, self.player.hp + amount)
            self.effects.append(
                VisualEffect(kind="pulse", x=chest.x, y=chest.y, max_radius=54.0, duration=0.45, color="#4ade80")
            )
            self.set_toast(f"Coffre : +{int(amount)} PV restaurés !", duration=3.0)
            self.emit_event("chest_heal")
            return "heal"

        ambush_min = int(self.chest_cfg.get("ambush_min", 3))
        ambush_max = max(ambush_min, int(self.chest_cfg.get("ambush_max", 4)))
        count = self.rng.randint(ambush_min, ambush_max)
        radius = float(self.chest_cfg.get("ambush_radius", 75.0))
        etypes = list(self.chest_cfg.get("ambush_enemy_types") or ["shade_runner"])
        for i in range(count):
            ang = (2.0 * math.pi * i) / max(1, count)
            sx = chest.x + math.cos(ang) * radius
            sy = chest.y + math.sin(ang) * radius
            self.spawn_enemy(self.rng.choice(etypes), sx, sy)
        self.effects.append(
            VisualEffect(kind="corpse_burst", x=chest.x, y=chest.y, max_radius=radius * 0.9, duration=0.48, color="#f43f5e")
        )
        self.set_toast(f"Coffre piégé ! {count} ennemis surgissent !", duration=3.2)
        self.emit_event("chest_ambush")
        return "ambush"

    def _alloc_enemy_id(self) -> int:
        val = self._next_id
        self._next_id += 1
        return val

    def _alloc_proj_id(self) -> int:
        val = self._next_proj_id
        self._next_proj_id += 1
        return val

    def set_toast(self, message: str, duration: float = 3.0) -> None:
        self.toast_message = message
        self.toast_timer = duration

    def _push_out_ellipse(self, x: float, y: float, lx: float, ly: float, rx: float, ry: float) -> tuple[float, float]:
        if rx <= 0.0 or ry <= 0.0:
            return (x, y)
        nx = (x - lx) / rx
        ny = (y - ly) / ry
        dist_sq = nx * nx + ny * ny
        if dist_sq < 1.0:
            if dist_sq < 1e-6:
                nx, ny = -1.0, 0.0
            else:
                d = math.sqrt(dist_sq)
                nx /= d
                ny /= d
            return (lx + nx * (rx + 0.5), ly + ny * (ry + 0.5))
        return (x, y)

    def _resolve_obstacles(self, x: float, y: float, radius: float) -> tuple[float, float]:
        """Clamp inside arena bounds and push smoothly outside lake and world obstacles."""
        for _ in range(2):
            x = max(radius + 16.0, min(self.arena_w - radius - 16.0, x))
            y = max(radius + 16.0, min(self.arena_h - radius - 16.0, y))

            if self.lake:
                x, y = self._push_out_ellipse(
                    x,
                    y,
                    float(self.lake.get("x", 0.0)),
                    float(self.lake.get("y", 0.0)),
                    float(self.lake.get("rx", 0.0)) + radius,
                    float(self.lake.get("ry", 0.0)) + radius,
                )

            for obs in self.obstacles:
                if obs.shape == "circle":
                    dx = x - obs.x
                    dy = y - obs.y
                    min_d = obs.r + radius
                    dist_sq = dx * dx + dy * dy
                    if dist_sq < min_d * min_d:
                        if dist_sq < 1e-6:
                            x = obs.x - min_d - 0.5
                        else:
                            d = math.sqrt(dist_sq)
                            x = obs.x + (dx / d) * (min_d + 0.5)
                            y = obs.y + (dy / d) * (min_d + 0.5)
                elif obs.shape == "ellipse":
                    x, y = self._push_out_ellipse(x, y, obs.x, obs.y, obs.rx + radius, obs.ry + radius)
                else:
                    # Axis-aligned rect: closest point push-out
                    left, top = obs.x, obs.y
                    right, bottom = obs.x + obs.w, obs.y + obs.h
                    cx = max(left, min(right, x))
                    cy = max(top, min(bottom, y))
                    dx = x - cx
                    dy = y - cy
                    dist_sq = dx * dx + dy * dy
                    if dist_sq == 0.0 and left <= x <= right and top <= y <= bottom:
                        # Center strictly inside rect -> push out via nearest edge
                        d_left = x - left
                        d_right = right - x
                        d_top = y - top
                        d_bottom = bottom - y
                        best = min(d_left, d_right, d_top, d_bottom)
                        if best == d_left:
                            x = left - radius - 0.5
                        elif best == d_right:
                            x = right + radius + 0.5
                        elif best == d_top:
                            y = top - radius - 0.5
                        else:
                            y = bottom + radius + 0.5
                    elif dist_sq < radius * radius:
                        d = math.sqrt(dist_sq) or 1.0
                        x = cx + (dx / d) * (radius + 0.5)
                        y = cy + (dy / d) * (radius + 0.5)

        return (x, y)

    def point_blocked_by_obstacle(self, x: float, y: float, radius: float = 0.0) -> bool:
        """Return True if a projectile at (x, y) hits an obstacle that blocks projectiles."""
        for obs in self.obstacles:
            if not obs.blocks_projectiles:
                continue
            if obs.shape == "circle":
                dx = x - obs.x
                dy = y - obs.y
                reach = obs.r + radius
                if dx * dx + dy * dy <= reach * reach:
                    return True
            elif obs.shape == "ellipse":
                rx = obs.rx + radius
                ry = obs.ry + radius
                if rx > 0.0 and ry > 0.0:
                    if ((x - obs.x) / rx) ** 2 + ((y - obs.y) / ry) ** 2 <= 1.0:
                        return True
            else:
                left, top = obs.x, obs.y
                right, bottom = obs.x + obs.w, obs.y + obs.h
                cx = max(left, min(right, x))
                cy = max(top, min(bottom, y))
                dx = x - cx
                dy = y - cy
                if dx * dx + dy * dy <= radius * radius:
                    return True
        return False

    def _active_wave(self) -> dict[str, Any]:
        waves = self.world_cfg.get("waves", [])
        for wave in waves:
            if float(wave.get("start_time", 0.0)) <= self.elapsed < float(wave.get("end_time", 99999.0)):
                return wave
        return waves[-1] if waves else {}

    def spawn_enemy(self, enemy_type: str, x: float, y: float) -> EnemyState:
        cfg = self.world_cfg.get("enemies", {}).get(enemy_type)
        if not cfg:
            cfg = {"name": enemy_type, "hp": 20, "speed": 60, "damage": 8, "radius": 8, "xp": 10, "color": "#a78bfa"}
        radius = float(cfg.get("radius", 8.0))
        ex, ey = self._resolve_obstacles(x, y, radius)
        hp = float(cfg.get("hp", 20.0)) * self.diff_cfg["hp_mult"] * self.world_hp_mult
        speed = float(cfg.get("speed", 60.0)) * self.diff_cfg["speed_mult"] * self.world_speed_mult
        damage = float(cfg.get("damage", 8.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult
        enemy = EnemyState(
            id=self._alloc_enemy_id(),
            enemy_type=enemy_type,
            name=str(cfg.get("name", enemy_type)),
            x=ex,
            y=ey,
            radius=radius,
            hp=hp,
            max_hp=hp,
            speed=speed,
            damage=damage,
            xp=int(cfg.get("xp", 10)),
            color=str(cfg.get("color", "#a78bfa")),
        )
        self.enemies.append(enemy)
        return enemy

    def spawn_boss(self, at_pos: tuple[float, float] | None = None) -> EnemyState | None:
        if self.boss_spawned:
            return None
        bcfg = self.world_cfg.get("boss")
        if not bcfg:
            return None
        if at_pos is not None:
            bx, by = float(at_pos[0]), float(at_pos[1])
        else:
            angle = self.rng.uniform(0.0, 2.0 * math.pi)
            bx = self.player.x + math.cos(angle) * 195.0
            by = self.player.y + math.sin(angle) * 195.0
        radius = float(bcfg.get("radius", 18.0))
        bx, by = self._resolve_obstacles(bx, by, radius)
        bhp = float(bcfg.get("hp", 900.0)) * self.diff_cfg["hp_mult"] * self.world_hp_mult
        bspeed = float(bcfg.get("speed", 72.0)) * self.diff_cfg["speed_mult"] * self.world_speed_mult
        bdamage = float(bcfg.get("damage", 20.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult

        boss = EnemyState(
            id=self._alloc_enemy_id(),
            enemy_type=str(bcfg.get("id", "boss")),
            name=str(bcfg.get("name", "Gardien de Lyon")),
            x=bx,
            y=by,
            radius=radius,
            hp=bhp,
            max_hp=bhp,
            speed=bspeed,
            damage=bdamage,
            xp=int(bcfg.get("xp", 150)),
            color=str(bcfg.get("color", "#ff5d73")),
            is_boss=True,
            multi_phase=bool(bcfg.get("multi_phase", self.boss_room)),
            boss_max_phases=max(1, int(bcfg.get("phases", 3 if bool(bcfg.get("multi_phase", self.boss_room)) else 1))),
            dash_cooldown=float(bcfg.get("dash_cooldown", 8.5)),
            volley_cooldown=float(bcfg.get("volley_cooldown", 3.0)),
            pillar_cooldown=float(bcfg.get("pillar_cooldown", 4.8)),
            shockwave_cooldown=float(bcfg.get("shockwave_cooldown", 7.5)),
            spin_cooldown=float(bcfg.get("spin_cooldown", 7.0)),
            summon_cooldown=float(bcfg.get("summon_cooldown", 11.0)),
        )
        self.enemies.append(boss)
        self.boss_spawned = True
        self.boss_id = boss.id
        self.effects.append(
            VisualEffect(kind="corpse_burst", x=bx, y=by, max_radius=68.0, duration=0.55, color="#ff5d73")
        )
        self.set_toast(f"{boss.name} apparaît !", duration=3.5)
        self.emit_event("boss_spawn")
        return boss

    def get_boss(self) -> EnemyState | None:
        if self.boss_id is None:
            return None
        for enemy in self.enemies:
            if enemy.id == self.boss_id and enemy.hp > 0:
                return enemy
        return None

    def _spawn_wave_batch(self) -> None:
        wave = self._active_wave()
        if not wave:
            return
        max_enemies = int(wave.get("max_enemies", 50))
        if len(self.enemies) >= max_enemies:
            return
        weights_map = wave.get("weights", {"wisp": 1})
        types = list(weights_map.keys())
        weights = [max(1, int(weights_map[t])) for t in types]
        batch = int(wave.get("batch_size", 2))
        if self.boss_spawned:
            batch = max(1, batch // 2)

        for _ in range(batch):
            if len(self.enemies) >= max_enemies:
                break
            etype = self.rng.choices(types, weights=weights, k=1)[0]
            ang = self.rng.uniform(0.0, 2.0 * math.pi)
            dist = self.rng.uniform(220.0, 295.0)
            sx = self.player.x + math.cos(ang) * dist
            sy = self.player.y + math.sin(ang) * dist
            self.spawn_enemy(etype, sx, sy)

    def _spawn_corpse_ambush(self, cx: float, cy: float) -> int:
        ambush_cfg = self.world_cfg.get("ambush_wave", {})
        count = int(ambush_cfg.get("count", 7))
        etype = str(ambush_cfg.get("enemy_type", "shade_runner"))
        radius = float(ambush_cfg.get("radius", 95.0))
        for i in range(count):
            ang = (2.0 * math.pi * i) / max(1, count)
            sx = cx + math.cos(ang) * radius
            sy = cy + math.sin(ang) * radius
            self.spawn_enemy(etype, sx, sy)
        self.effects.append(
            VisualEffect(kind="corpse_burst", x=cx, y=cy, max_radius=radius * 0.9, duration=0.5, color="#c4b5fd")
        )
        return count

    def _recover_corpse(self, collector: PlayerState | None = None) -> None:
        if self.corpse is None or self.corpse.recovered:
            return
        target = collector or self.player
        rec = self.corpse.record
        self.corpse.recovered = True

        recovered_labels: list[str] = []
        slots = 2
        weapons_cfg = self.weapons_data.get("weapons", {})
        passives_cfg = self.upgrades_data.get("passives", {})

        # Prioritize non-starter weapons, then starter weapon upgrades, then passives
        weapon_items = sorted(
            rec.weapons.items(),
            key=lambda kv: (0 if not weapons_cfg.get(kv[0], {}).get("starter") else 1, -kv[1]),
        )
        for wid, saved_level in weapon_items:
            if slots <= 0:
                break
            cfg = weapons_cfg.get(wid)
            if not cfg:
                continue
            max_level = int(cfg.get("max_level", 5))
            current = int(target.weapons.get(wid, 0))
            if current == 0:
                new_lv = min(max_level, max(1, saved_level))
            elif current < saved_level:
                new_lv = min(max_level, saved_level)
            else:
                new_lv = min(max_level, current + 1)
            target.weapons[wid] = new_lv
            target.weapon_cooldowns.setdefault(wid, 0.05)
            recovered_labels.append(f"{cfg.get('name', wid)} Niv. {new_lv}")
            slots -= 1

        if slots > 0:
            for pid, saved_level in rec.passives.items():
                if slots <= 0:
                    break
                cfg = passives_cfg.get(pid)
                if not cfg:
                    continue
                max_level = int(cfg.get("max_level", 5))
                current = int(target.passives.get(pid, 0))
                new_lv = min(max_level, max(current + 1, saved_level))
                target.passives[pid] = new_lv
                recovered_labels.append(f"{cfg.get('name', pid)} Rang {new_lv}")
                slots -= 1
            recompute_player_stats(target, self.upgrades_data)

        if rec.souls_dropped > 0:
            target.souls += max(5, rec.souls_dropped // 2)

        self._spawn_corpse_ambush(self.corpse.x, self.corpse.y)
        summary = ", ".join(recovered_labels) if recovered_labels else "équipement spectral"
        self.set_toast(f"Dépouille récupérée : {summary} ! Embuscade !", duration=4.0)
        self.emit_event("corpse_recover")

    def _on_hit_enemy(self, enemy: EnemyState, damage: float, dir_x: float, dir_y: float, knockback: float) -> None:
        if enemy.hp <= 0:
            return
        enemy.hp -= damage
        enemy.hit_flash = 0.12
        self.emit_event("hit")
        mag = math.hypot(dir_x, dir_y)
        if mag > 1e-4 and knockback > 0.0:
            kb_scale = 0.25 if enemy.is_boss else 1.0
            nx = dir_x / mag
            ny = dir_y / mag
            enemy.vx += nx * knockback * kb_scale
            enemy.vy += ny * knockback * kb_scale

        if enemy.hp <= 0:
            if enemy.is_boss and enemy.multi_phase and enemy.boss_phase < enemy.boss_max_phases:
                enemy.boss_phase += 1
                enemy.hp = enemy.max_hp
                self.projectiles = [pr for pr in self.projectiles if pr.friendly]
                burst_col = "#facc15" if enemy.boss_phase >= enemy.boss_max_phases else "#fb923c"
                self.effects.append(
                    VisualEffect(kind="corpse_burst", x=enemy.x, y=enemy.y, max_radius=110.0, duration=0.65, color=burst_col)
                )
                self.set_toast(f"{enemy.name} — PHASE {enemy.boss_phase}/{enemy.boss_max_phases} !", duration=3.5)
                self.emit_event("boss_spawn")
                self.emit_event(f"boss_phase_{enemy.boss_phase}")
                return
            self.player.kills += 1
            self.soul_orbs.append(SoulOrb(x=enemy.x, y=enemy.y, xp=enemy.xp))
            if enemy.is_boss:
                self.boss_defeated = True
                self.boss_death_info = {
                    "x": round(enemy.x, 1),
                    "y": round(enemy.y, 1),
                    "name": enemy.name,
                    "phase": enemy.boss_phase,
                }
                self.status = RunStatus.VICTORY
                self.player.souls += self.victory_souls_reward
                self.effects.append(
                    VisualEffect(kind="explosion", x=enemy.x, y=enemy.y, max_radius=120.0, duration=0.85, color="#fde68a")
                )
                self.set_toast(f"{enemy.name} vaincu !", duration=4.0)
                self.emit_event("boss_death")
                self.emit_event("victory")

    def _damage_player(self, target_or_amount: PlayerState | float, amount: float | None = None) -> None:
        if isinstance(target_or_amount, PlayerState):
            target = target_or_amount
            dmg = float(amount or 0.0)
        else:
            target = self.player
            dmg = float(target_or_amount)
        if self.status != RunStatus.PLAYING or not target.alive or target.invuln_timer > 0.0:
            return
        target.hp -= dmg
        target.invuln_timer = 0.45
        target.hurt_flash = 0.20
        if target.hp <= 0.0:
            target.hp = 0.0
            target.alive = False
            if self._living_players():
                target.respawn_timer = RESPAWN_TIME
                self.set_toast(f"{target.name} est tombé ! Retour dans {int(RESPAWN_TIME)} s.", duration=3.5)
                self.emit_event("player_hurt")
            else:
                self.status = RunStatus.DEFEAT
                self.set_toast("L'équipe est tombée... Votre dépouille demeure.", duration=4.0)
                self.emit_event("defeat")
        else:
            self.emit_event("player_hurt")

    def _open_level_up_for_player(self, target: PlayerState) -> None:
        target.pending_cards = roll_upgrade_cards(
            target.weapons,
            target.passives,
            self.weapons_data,
            self.upgrades_data,
            rng=self.rng,
            count=3,
            allowed_weapons=target.allowed_weapons or None,
        )
        if target is self.player:
            self.pending_cards = list(target.pending_cards)

    def _grant_xp(self, amount: int) -> None:
        self.player.xp += amount
        levels_gained = 0
        while self.player.xp >= self.player.xp_next:
            self.player.xp -= self.player.xp_next
            self.player.level += 1
            self.player.xp_next = xp_for_next_level(self.player.level)
            levels_gained += 1
            for p in self._living_players():
                self.effects.append(
                    VisualEffect(
                        kind="level_ring",
                        x=p.x,
                        y=p.y,
                        max_radius=62.0,
                        duration=0.45,
                        color=p.color,
                        owner_id=p.player_id,
                    )
                )

        # Mirror shared team XP/level on every player
        for p in self.players.values():
            p.level = self.player.level
            p.xp = self.player.xp
            p.xp_next = self.player.xp_next

        if levels_gained <= 0:
            return

        if len(self.players) == 1:
            self.pending_level_ups += levels_gained
            self.player.pending_level_ups = self.pending_level_ups
            if self.status == RunStatus.PLAYING:
                self._open_level_up_prompt()
                self.emit_event("level_up")
        else:
            # Shared XP WITHOUT pause in multiplayer: each player drafts independently
            for p in self.players.values():
                p.pending_level_ups += levels_gained
                if not p.pending_cards:
                    self._open_level_up_for_player(p)
            self.pending_level_ups = self.player.pending_level_ups
            self.pending_cards = list(self.player.pending_cards)
            self.emit_event("level_up")

    def _open_level_up_prompt(self) -> None:
        self.status = RunStatus.LEVEL_UP
        self._open_level_up_for_player(self.player)

    def select_upgrade(self, index: int, player_id: str | None = None) -> bool:
        """Select one of the 3 presented level-up cards for `player_id` (default host)."""
        target = self.players.get(player_id or self.player.player_id)
        if target is None:
            return False
        is_solo = len(self.players) == 1
        if is_solo and self.status != RunStatus.LEVEL_UP:
            return False
        cards = target.pending_cards or (self.pending_cards if target is self.player else [])
        if index < 0 or index >= len(cards):
            return False

        card = cards[index]
        label = apply_upgrade_card(target, card, self.weapons_data, self.upgrades_data)
        target.pending_level_ups = max(0, target.pending_level_ups - 1)
        target.pending_cards = []
        if target is self.player:
            self.pending_level_ups = target.pending_level_ups
            self.pending_cards = []

        self.set_toast(f"{target.name} : {label}" if not is_solo else f"Acquis : {label}", duration=2.2)
        self.emit_event("card_select")

        if target.pending_level_ups > 0:
            self._open_level_up_for_player(target)
        elif is_solo:
            self.status = RunStatus.PLAYING
        return True

    def build_corpse_record(self) -> CorpseRecord:
        """Create a corpse snapshot capturing position and 1-2 weapons/upgrades."""
        saved_weapons: dict[str, int] = {}
        saved_passives: dict[str, int] = {}
        slots = 2
        weapons_cfg = self.weapons_data.get("weapons", {})

        # Keep up to 2 best weapons (prefer non-starters so corpserun feels rewarding)
        ordered_weapons = sorted(
            self.player.weapons.items(),
            key=lambda kv: (0 if not weapons_cfg.get(kv[0], {}).get("starter") else 1, -kv[1]),
        )
        for wid, lv in ordered_weapons:
            if slots <= 0:
                break
            saved_weapons[wid] = max(1, int(lv))
            slots -= 1

        if slots > 0:
            ordered_passives = sorted(self.player.passives.items(), key=lambda kv: -kv[1])
            for pid, lv in ordered_passives:
                if slots <= 0:
                    break
                saved_passives[pid] = max(1, int(lv))
                slots -= 1

        return CorpseRecord(
            x=self.player.x,
            y=self.player.y,
            weapons=saved_weapons,
            passives=saved_passives,
            souls_dropped=self.player.souls,
        )

    def _rebuild_spatial_grid(self) -> dict[int, EnemyState]:
        self.grid.clear()
        enemy_by_id: dict[int, EnemyState] = {}
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            enemy_by_id[enemy.id] = enemy
            self.grid.insert(enemy.id, enemy.x, enemy.y, enemy.radius)
        return enemy_by_id

    def _spawn_fire_pillars(self, count: int, bcfg: dict[str, Any], delay_override: float | None = None) -> None:
        delay = float(delay_override if delay_override is not None else bcfg.get("pillar_delay", 2.0))
        radius = float(bcfg.get("pillar_radius", 42.0))
        dmg = float(bcfg.get("pillar_damage", 24.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult
        living = self._living_players()
        if not living:
            return
        for i in range(count):
            target = living[i % len(living)]
            jitter = 0.0 if i == 0 else self.rng.uniform(35.0, 110.0)
            ang = self.rng.uniform(0.0, 2.0 * math.pi)
            hx = max(radius + 20.0, min(self.arena_w - radius - 20.0, target.x + math.cos(ang) * jitter))
            hy = max(radius + 20.0, min(self.arena_h - radius - 20.0, target.y + math.sin(ang) * jitter))
            hid = self._next_hazard_id
            self._next_hazard_id += 1
            self.hazards.append(
                HazardZone(
                    id=hid,
                    x=hx,
                    y=hy,
                    radius=radius,
                    delay=delay,
                    damage=dmg,
                    color="#ff5d38",
                    kind="fire_pillar",
                )
            )

    def _spawn_shockwave_stun(self, count: int, bcfg: dict[str, Any], phase: int) -> None:
        base_delay = float(bcfg.get("shockwave_delay", 1.75))
        delay = max(1.25, base_delay - 0.2 * (phase - 1))
        radius = float(bcfg.get("shockwave_radius", 52.0)) + 8.0 * (phase - 1)
        dmg = float(bcfg.get("shockwave_damage", 18.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult
        stun_dur = float(bcfg.get("stun_duration", 0.85)) + 0.15 * (phase - 1)
        ku_dur = float(bcfg.get("knockup_duration", 0.55)) + 0.10 * (phase - 1)
        kb_speed = 230.0 + 35.0 * (phase - 1)
        living = self._living_players()
        if not living:
            return
        for i in range(count):
            target = living[i % len(living)]
            jitter = 0.0 if i == 0 else self.rng.uniform(40.0, 95.0)
            ang = self.rng.uniform(0.0, 2.0 * math.pi)
            hx = max(radius + 20.0, min(self.arena_w - radius - 20.0, target.x + math.cos(ang) * jitter))
            hy = max(radius + 20.0, min(self.arena_h - radius - 20.0, target.y + math.sin(ang) * jitter))
            hid = self._next_hazard_id
            self._next_hazard_id += 1
            self.hazards.append(
                HazardZone(
                    id=hid,
                    x=hx,
                    y=hy,
                    radius=radius,
                    delay=delay,
                    damage=dmg,
                    color="#c084fc",
                    kind="shockwave_stun",
                    stun_duration=stun_dur,
                    knockup_duration=ku_dur,
                    knockback_speed=kb_speed,
                )
            )

    def _update_hazards(self, dt: float) -> None:
        if not self.hazards:
            return
        kept: list[HazardZone] = []
        living = self._living_players()
        for hz in self.hazards:
            hz.age += dt
            if hz.age >= hz.delay:
                self.effects.append(
                    VisualEffect(kind="explosion", x=hz.x, y=hz.y, max_radius=hz.radius, duration=0.42, color=hz.color)
                )
                for p in living:
                    dx = p.x - hz.x
                    dy = p.y - hz.y
                    reach = hz.radius + p.radius
                    if dx * dx + dy * dy <= reach * reach:
                        can_hit = p.invuln_timer <= 0.0
                        self._damage_player(p, hz.damage)
                        if hz.kind == "shockwave_stun" and can_hit and p.alive:
                            p.stun_timer = max(p.stun_timer, hz.stun_duration)
                            p.knockup_timer = max(p.knockup_timer, hz.knockup_duration)
                            p.knockup_duration = max(p.knockup_duration, hz.knockup_duration)
                            d = math.hypot(dx, dy)
                            if d > 1e-3:
                                nx, ny = dx / d, dy / d
                            else:
                                ang = self.rng.uniform(0.0, 2.0 * math.pi)
                                nx, ny = math.cos(ang), math.sin(ang)
                            p.knock_vx = nx * hz.knockback_speed
                            p.knock_vy = ny * hz.knockback_speed
                            self.set_toast("Étourdi et projeté !", duration=1.2)
                self.emit_event("hit")
            else:
                kept.append(hz)
        self.hazards = kept

    def _move_enemy_with_steering(self, enemy: EnemyState, move_vx: float, move_vy: float, dt: float) -> None:
        """Move enemy and steer smoothly around obstacles instead of getting stuck."""
        intended_dx = (move_vx + enemy.vx) * dt
        intended_dy = (move_vy + enemy.vy) * dt
        intended_dist = math.hypot(intended_dx, intended_dy)
        cand_x, cand_y = self._resolve_obstacles(enemy.x + intended_dx, enemy.y + intended_dy, enemy.radius)
        actual_dist = math.hypot(cand_x - enemy.x, cand_y - enemy.y)

        if intended_dist > 1e-4 and actual_dist < intended_dist * 0.85:
            base_ang = math.atan2(intended_dy, intended_dx)
            best_x, best_y, best_dist = cand_x, cand_y, actual_dist
            chosen_sign = enemy.steer_sign
            for deg in (65.0, 95.0, 130.0):
                ang = base_ang + math.radians(deg * enemy.steer_sign)
                rx, ry = self._resolve_obstacles(
                    enemy.x + math.cos(ang) * intended_dist,
                    enemy.y + math.sin(ang) * intended_dist,
                    enemy.radius,
                )
                d = math.hypot(rx - enemy.x, ry - enemy.y)
                if d >= intended_dist * 0.75:
                    best_x, best_y, best_dist = rx, ry, d
                    chosen_sign = enemy.steer_sign
                    break
            else:
                for deg in (65.0, 95.0, 130.0):
                    ang = base_ang - math.radians(deg * enemy.steer_sign)
                    rx, ry = self._resolve_obstacles(
                        enemy.x + math.cos(ang) * intended_dist,
                        enemy.y + math.sin(ang) * intended_dist,
                        enemy.radius,
                    )
                    d = math.hypot(rx - enemy.x, ry - enemy.y)
                    if d > best_dist + 0.05:
                        best_x, best_y, best_dist = rx, ry, d
                        chosen_sign = -enemy.steer_sign
                        if d >= intended_dist * 0.75:
                            break
            enemy.steer_sign = chosen_sign
            enemy.x, enemy.y = best_x, best_y
        else:
            enemy.x, enemy.y = cand_x, cand_y

    def _update_enemies(self, dt: float) -> None:
        bcfg = self.world_cfg.get("boss", {})
        alive: list[EnemyState] = []
        living_players = self._living_players()

        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            enemy.anim_time += dt
            if enemy.hit_flash > 0.0:
                enemy.hit_flash = max(0.0, enemy.hit_flash - dt)

            target = self._nearest_living_player(enemy.x, enemy.y)
            if target is not None:
                dx = target.x - enemy.x
                dy = target.y - enemy.y
                dist = math.hypot(dx, dy) or 1.0
                nx, ny = dx / dist, dy / dist
            else:
                nx, ny = 0.0, 0.0

            if enemy.is_boss:
                # 3-bar multi-phase bosses (phases advance in _on_hit_enemy when each full bar is depleted)
                if enemy.multi_phase:
                    phase = max(1, min(enemy.boss_max_phases, enemy.boss_phase))

                    # Attack 1: Telegraphed fire pillars (faster & denser each phase)
                    enemy.pillar_cooldown -= dt
                    if enemy.pillar_cooldown <= 0.0:
                        pillar_cds = (4.8, 4.0, 3.3)
                        pillar_delays = (2.0, 1.7, 1.45)
                        enemy.pillar_cooldown = pillar_cds[min(2, phase - 1)]
                        self._spawn_fire_pillars(1 + phase, bcfg, delay_override=pillar_delays[min(2, phase - 1)])

                    # Attack 2: Shockwave knock-up + stun (escalates each phase)
                    enemy.shockwave_cooldown -= dt
                    if enemy.shockwave_cooldown <= 0.0:
                        shock_cds = (8.5, 7.0, 5.8)
                        enemy.shockwave_cooldown = shock_cds[min(2, phase - 1)]
                        shock_count = 2 if phase >= 3 else 1
                        self._spawn_shockwave_stun(shock_count, bcfg, phase)

                    # Attack 3 (Phase 2+): 3-second spinning spiral barrage (faster & wider in Phase 3)
                    if phase >= 2:
                        if enemy.spin_timer > 0.0:
                            enemy.spin_timer -= dt
                            enemy.spin_angle += (6.6 if phase >= 3 else 5.4) * dt
                            enemy.spin_fire_cd -= dt
                            if enemy.spin_fire_cd <= 0.0:
                                enemy.spin_fire_cd = 0.11 if phase >= 3 else 0.13
                                pspeed = float(bcfg.get("projectile_speed", 150.0)) * (1.12 if phase >= 3 else 1.0)
                                pdmg = float(bcfg.get("projectile_damage", 15.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult
                                arms = 4 if phase >= 3 else 3
                                for i in range(arms):
                                    ang = enemy.spin_angle + (2.0 * math.pi * i) / arms
                                    self.projectiles.append(
                                        Projectile(
                                            id=self._alloc_proj_id(),
                                            x=enemy.x,
                                            y=enemy.y,
                                            vx=math.cos(ang) * pspeed,
                                            vy=math.sin(ang) * pspeed,
                                            radius=9.0 if self.boss_room else 5.0,
                                            damage=pdmg,
                                            knockback=0.0,
                                            lifetime=3.0,
                                            kind="enemy_orb",
                                            friendly=False,
                                            color="#facc15" if phase >= 3 else "#ff5d73",
                                        )
                                    )
                        else:
                            enemy.spin_cooldown -= dt
                            if enemy.spin_cooldown <= 0.0:
                                enemy.spin_timer = float(bcfg.get("spin_duration", 3.0))
                                enemy.spin_cooldown = 5.8 if phase >= 3 else 7.0
                                enemy.spin_fire_cd = 0.0

                    # Attack 4 (All phases, escalating): Summon tough mirror elites
                    enemy.summon_cooldown -= dt
                    if enemy.summon_cooldown <= 0.0:
                        summon_cds = (11.0, 9.5, 8.0)
                        enemy.summon_cooldown = summon_cds[min(2, phase - 1)]
                        active_elites = sum(1 for e in self.enemies if not e.is_boss and e.hp > 0)
                        cap = 5 + phase
                        if active_elites < cap:
                            count = 1 if phase == 1 else int(bcfg.get("summon_count", 2))
                            for _ in range(count):
                                ang = self.rng.uniform(0.0, 2.0 * math.pi)
                                self.spawn_enemy("mirror_elite", enemy.x + math.cos(ang) * 70.0, enemy.y + math.sin(ang) * 70.0)
                            self.set_toast("Des Reflets d'Élite surgissent !", duration=2.5)

                phase_speed_mult = 1.0 + 0.12 * (enemy.boss_phase - 1)
                if enemy.spin_timer > 0.0:
                    move_vx = nx * enemy.speed * 0.25
                    move_vy = ny * enemy.speed * 0.25
                elif enemy.dash_timer > 0.0:
                    enemy.dash_timer -= dt
                    dash_speed = float(bcfg.get("dash_speed", 225.0)) * phase_speed_mult
                    move_vx = enemy.dash_dir_x * dash_speed
                    move_vy = enemy.dash_dir_y * dash_speed
                else:
                    move_vx = nx * enemy.speed * phase_speed_mult
                    move_vy = ny * enemy.speed * phase_speed_mult
                    enemy.dash_cooldown -= dt
                    if enemy.dash_cooldown <= 0.0:
                        enemy.dash_timer = float(bcfg.get("dash_duration", 0.48))
                        enemy.dash_cooldown = float(bcfg.get("dash_cooldown", 8.5))
                        enemy.dash_dir_x, enemy.dash_dir_y = nx, ny

                if enemy.spin_timer <= 0.0:
                    enemy.volley_cooldown -= dt
                    if enemy.volley_cooldown <= 0.0:
                        enemy.volley_cooldown = float(bcfg.get("volley_cooldown", 3.0))
                        vcount = int(bcfg.get("volley_count", 8))
                        pspeed = float(bcfg.get("projectile_speed", 135.0))
                        pdmg = float(bcfg.get("projectile_damage", 12.0)) * self.diff_cfg["damage_mult"] * self.world_dmg_mult
                        base_ang = math.atan2(ny, nx)
                        for i in range(vcount):
                            ang = base_ang + (2.0 * math.pi * i) / max(1, vcount)
                            self.projectiles.append(
                                Projectile(
                                    id=self._alloc_proj_id(),
                                    x=enemy.x,
                                    y=enemy.y,
                                    vx=math.cos(ang) * pspeed,
                                    vy=math.sin(ang) * pspeed,
                                    radius=9.0 if self.boss_room else 5.0,
                                    damage=pdmg,
                                    knockback=0.0,
                                    lifetime=3.2,
                                    kind="enemy_orb",
                                    friendly=False,
                                    color="#ff5d73",
                                )
                            )
            else:
                move_vx = nx * enemy.speed
                move_vy = ny * enemy.speed

            enemy.vx *= math.pow(0.06, dt)
            enemy.vy *= math.pow(0.06, dt)
            self._move_enemy_with_steering(enemy, move_vx, move_vy, dt)

            # Soft contact damage check against every living player
            for p in living_players:
                if not p.alive:
                    continue
                contact = p.radius + enemy.radius
                cdx = p.x - enemy.x
                cdy = p.y - enemy.y
                if cdx * cdx + cdy * cdy <= contact * contact:
                    self._damage_player(p, enemy.damage)

            alive.append(enemy)

        self.enemies = alive

    def _update_souls(self, dt: float) -> None:
        kept: list[SoulOrb] = []
        xp_gained = 0
        living_players = self._living_players()

        for orb in self.soul_orbs:
            orb.age += dt
            target: PlayerState | None = None
            best_sq = float("inf")
            for p in living_players:
                dx = p.x - orb.x
                dy = p.y - orb.y
                d_sq = dx * dx + dy * dy
                if d_sq <= p.magnet_radius * p.magnet_radius or orb.magnetized:
                    if d_sq < best_sq:
                        best_sq = d_sq
                        target = p
            if target is not None:
                orb.magnetized = True
                dx = target.x - orb.x
                dy = target.y - orb.y
                d = math.sqrt(best_sq) or 1.0
                pull_speed = 215.0
                orb.x += (dx / d) * pull_speed * dt
                orb.y += (dy / d) * pull_speed * dt
                dx = target.x - orb.x
                dy = target.y - orb.y
                pickup_r = target.radius + 7.0
                if dx * dx + dy * dy <= pickup_r * pickup_r:
                    xp_gained += orb.xp
                    self.player.souls += 1
                    if target is not self.player:
                        target.souls += 1
                    self.emit_event("soul")
                    continue
            kept.append(orb)

        self.soul_orbs = kept
        if xp_gained > 0 and self.status == RunStatus.PLAYING:
            self._grant_xp(xp_gained)

    def _update_respawns(self, dt: float) -> None:
        living = self._living_players()
        if not living:
            return
        for p in self.players.values():
            if p.alive or p.respawn_timer <= 0.0:
                continue
            p.respawn_timer = max(0.0, p.respawn_timer - dt)
            if p.respawn_timer <= 0.0:
                ally = living[0]
                rx, ry = self._resolve_obstacles(ally.x + 24.0, ally.y, p.radius)
                p.x = rx
                p.y = ry
                p.alive = True
                p.hp = max(1.0, p.max_hp * 0.70)
                p.invuln_timer = 2.0
                self.effects.append(
                    VisualEffect(kind="level_ring", x=p.x, y=p.y, max_radius=56.0, duration=0.5, color=p.color)
                )
                self.set_toast(f"{p.name} réapparaît !", duration=2.5)
                self.emit_event("level_up")

    def step_fixed(self, inp: InputState | dict[str, InputState], dt: float = FIXED_DT) -> None:
        """Advance the simulation by one fixed timestep (solo InputState or per-player dict)."""
        if self.toast_timer > 0.0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer <= 0.0:
                self.toast_message = ""

        if self.status != RunStatus.PLAYING:
            return

        self.tick += 1
        self.elapsed += dt

        input_map: dict[str, InputState] = (
            inp if isinstance(inp, dict) else {self.player.player_id: inp}
        )

        # Auto-respawn downed co-op allies after 15 s
        self._update_respawns(dt)

        # Move and orient every living player
        for pid, p in self.players.items():
            if not p.alive:
                continue
            if p.invuln_timer > 0.0:
                p.invuln_timer = max(0.0, p.invuln_timer - dt)
            if p.hurt_flash > 0.0:
                p.hurt_flash = max(0.0, p.hurt_flash - dt)
            if p.dash_cooldown > 0.0:
                p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
            if p.dash_timer > 0.0:
                p.dash_timer = max(0.0, p.dash_timer - dt)
            if p.stun_timer > 0.0:
                p.stun_timer = max(0.0, p.stun_timer - dt)
            if p.knockup_timer > 0.0:
                p.knockup_timer = max(0.0, p.knockup_timer - dt)

            pinp = input_map.get(pid) or InputState()
            if p.knockup_timer > 0.0:
                nx = p.x + p.knock_vx * dt
                ny = p.y + p.knock_vy * dt
                p.knock_vx *= math.pow(0.08, dt)
                p.knock_vy *= math.pow(0.08, dt)
                p.x, p.y = self._resolve_obstacles(nx, ny, p.radius)
                continue
            if p.stun_timer > 0.0:
                continue

            mx = float(pinp.move_x)
            my = float(pinp.move_y)
            mag = math.hypot(mx, my)
            if mag > 1e-4:
                mx /= mag
                my /= mag
                p.facing_x = mx
                p.facing_y = my
                p.facing_angle = math.atan2(my, mx)
                p.walk_time += dt
            else:
                mx = 0.0
                my = 0.0

            if pinp.dash and p.dash_cooldown <= 0.0 and p.dash_timer <= 0.0:
                ddx, ddy = (mx, my) if mag > 1e-4 else (p.facing_x, p.facing_y)
                dmag = math.hypot(ddx, ddy)
                if dmag > 1e-4:
                    p.dash_dir_x = ddx / dmag
                    p.dash_dir_y = ddy / dmag
                else:
                    p.dash_dir_x, p.dash_dir_y = 1.0, 0.0
                p.dash_timer = 0.22
                p.dash_cooldown = p.dash_cooldown_max
                p.invuln_timer = max(p.invuln_timer, 0.28)
                self.effects.append(
                    VisualEffect(kind="dash", x=p.x, y=p.y, max_radius=22.0, duration=0.22, color=p.color, owner_id=p.player_id)
                )
                self.emit_event("dash")

            if p.dash_timer > 0.0:
                nx = p.x + p.dash_dir_x * (p.speed * 4.2) * dt
                ny = p.y + p.dash_dir_y * (p.speed * 4.2) * dt
            else:
                nx = p.x + mx * p.speed * dt
                ny = p.y + my * p.speed * dt
            p.x, p.y = self._resolve_obstacles(nx, ny, p.radius)

            # Mouse aim overrides facing direction when provided (world coordinates)
            if pinp.aim_x is not None and pinp.aim_y is not None:
                adx = float(pinp.aim_x) - p.x
                ady = float(pinp.aim_y) - p.y
                amag = math.hypot(adx, ady)
                if amag > 1e-4:
                    p.facing_x = adx / amag
                    p.facing_y = ady / amag
                    p.facing_angle = math.atan2(ady, adx)

        # Corpse recovery on immediate contact with any living player
        if self.corpse is not None and not self.corpse.recovered:
            self.corpse.pulse_age += dt
            for p in self._living_players():
                cdx = p.x - self.corpse.x
                cdy = p.y - self.corpse.y
                reach = p.radius + self.corpse.radius
                if cdx * cdx + cdy * cdy <= reach * reach:
                    self._recover_corpse(collector=p)
                    break

        # Chest spawning and pickup (heal or 3-4 mob ambush)
        if self.chest_cfg:
            max_active = int(self.chest_cfg.get("max_active", 5))
            if len(self.chests) < max_active:
                self.chest_spawn_timer -= dt
                if self.chest_spawn_timer <= 0.0:
                    self.spawn_chest()
                    self.chest_spawn_timer = float(self.chest_cfg.get("spawn_interval", 24.0))

        if self.chests:
            kept_chests: list[ChestEntity] = []
            living = self._living_players()
            for chest in self.chests:
                chest.pulse_age += dt
                for p in living:
                    cdx = p.x - chest.x
                    cdy = p.y - chest.y
                    reach = p.radius + chest.radius
                    if cdx * cdx + cdy * cdy <= reach * reach:
                        prev_player = self.player
                        self.player = p
                        try:
                            self.open_chest(chest)
                        finally:
                            self.player = prev_player
                        break
                if not chest.opened:
                    kept_chests.append(chest)
            self.chests = kept_chests

        # Wave & boss spawning (disabled in dedicated boss rooms)
        if not self.boss_room:
            wave = self._active_wave()
            self.spawn_timer -= dt
            if self.spawn_timer <= 0.0:
                self._spawn_wave_batch()
                self.spawn_timer = float(wave.get("spawn_interval", 1.0)) * self.diff_cfg["spawn_interval_mult"]

            if not self.boss_spawned and self.player.level >= self.boss_level:
                self.spawn_boss()

        # Build spatial hash once for weapon/projectile queries
        enemy_by_id = self._rebuild_spatial_grid()

        # Auto-fire all owned weapons for every living player
        for p in self._living_players():
            for wid, lv in list(p.weapons.items()):
                cd = p.weapon_cooldowns.get(wid, 0.0) - dt
                if cd <= 0.0:
                    cd = fire_weapon(
                        weapon_id=wid,
                        level=lv,
                        weapons_data=self.weapons_data,
                        player=p,
                        enemies=self.enemies,
                        grid=self.grid,
                        enemy_by_id=enemy_by_id,
                        slashes=self.slashes,
                        projectiles=self.projectiles,
                        effects=self.effects,
                        next_proj_id=self._alloc_proj_id,
                        on_hit_enemy=self._on_hit_enemy,
                    )
                    wtype = self.weapons_data.get("weapons", {}).get(wid, {}).get("type", "")
                    if wtype == "bow_arrow":
                        self.emit_event("bow")
                    elif wtype == "arc_slash":
                        self.emit_event("scythe")
                    else:
                        self.emit_event("projectile")
                p.weapon_cooldowns[wid] = cd

        # Advance combat objects
        update_slashes(dt, self.players, self.slashes, self.grid, enemy_by_id, self._on_hit_enemy)
        update_projectiles(
            dt,
            self.players,
            self.enemies,
            self.projectiles,
            self.effects,
            self.grid,
            enemy_by_id,
            self.arena_w,
            self.arena_h,
            self._on_hit_enemy,
            self._damage_player,
            is_blocked=self.point_blocked_by_obstacle,
        )
        update_effects(dt, self.effects, self.players)

        # Advance enemies, telegraphed hazards & souls
        self._update_enemies(dt)
        self._update_hazards(dt)
        self._update_souls(dt)

    def update(self, dt: float, inp: InputState) -> int:
        """Clamp dt and advance using a fixed timestep accumulator. Returns ticks run."""
        clamped = max(0.0, min(MAX_DT, float(dt)))
        self._accumulator += clamped
        steps = 0
        while self._accumulator >= FIXED_DT:
            self.step_fixed(inp, FIXED_DT)
            self._accumulator -= FIXED_DT
            steps += 1
        return steps
