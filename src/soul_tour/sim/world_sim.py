"""Headless fixed-timestep world simulation for Soul Tour (no pygame imports)."""

from __future__ import annotations

import math
import random
from typing import Any

from . import FIXED_DT, MAX_DT, load_classes_data
from .boss_ai import (
    spawn_fire_pillars,
    spawn_shockwave_stun,
    update_enemies,
    update_hazards,
)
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
from .geometry import (
    fit_obstacles_to_alpha_bounds,
    move_enemy_with_steering,
    point_blocked_by_obstacle as _point_blocked_by_obstacle,
    push_out_ellipse,
    resolve_obstacles,
)
from .leveling import (
    UpgradeCard,
    apply_upgrade_card,
    recompute_player_stats,
    roll_upgrade_cards,
    xp_for_next_level,
)
from .models import (
    DIFFICULTY_PRESETS,
    MAX_PLAYERS,
    PLAYER_COLORS,
    RESPAWN_TIME,
    ChestEntity,
    CorpseEntity,
    EnemyState,
    HazardZone,
    InputState,
    ObstacleEntity,
    PlayerState,
    RunStatus,
    SoulOrb,
    compute_world_tier,
    find_world_config,
    resolve_class_config,
)
from .pickups import (
    build_corpse_record as _build_corpse_record,
    open_chest as _open_chest,
    recover_corpse as _recover_corpse,
    spawn_chest as _spawn_chest,
    spawn_corpse_ambush as _spawn_corpse_ambush,
)
from .save_state import CorpseRecord

__all__ = [
    "DIFFICULTY_PRESETS",
    "MAX_PLAYERS",
    "PLAYER_COLORS",
    "RESPAWN_TIME",
    "ChestEntity",
    "CorpseEntity",
    "EnemyState",
    "HazardZone",
    "InputState",
    "ObstacleEntity",
    "PlayerState",
    "RunStatus",
    "SoulOrb",
    "WorldSim",
    "find_world_config",
]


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
        sx, sy = self._resolve_obstacles(float(spawn_pos[0]), float(spawn_pos[1]), 8.0)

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
        self.world_tier: int = 0 if self.boss_room else compute_world_tier(worlds_data, world_id)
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
            for _ in range(int(self.chest_cfg.get("initial_count", 0))):
                self.spawn_chest()

        if self.boss_room:
            self.spawn_boss(at_pos=(self.arena_w * 0.72, self.arena_h * 0.5))

        self.victory_souls_reward: int = int(self.world_cfg.get("lantern_souls", 40))

    def _fit_obstacles_to_alpha_bounds(self, obstacle_bounds: dict[str, dict[str, float]]) -> None:
        self.obstacles = fit_obstacles_to_alpha_bounds(self.obstacles, obstacle_bounds)

    def _push_out_ellipse(self, x: float, y: float, lx: float, ly: float, rx: float, ry: float) -> tuple[float, float]:
        return push_out_ellipse(x, y, lx, ly, rx, ry)

    def _resolve_obstacles(self, x: float, y: float, radius: float) -> tuple[float, float]:
        return resolve_obstacles(x, y, radius, self.arena_w, self.arena_h, self.lake, self.obstacles)

    def point_blocked_by_obstacle(self, x: float, y: float, radius: float = 0.0) -> bool:
        return _point_blocked_by_obstacle(x, y, radius, self.obstacles)

    def _move_enemy_with_steering(self, enemy: EnemyState, move_vx: float, move_vy: float, dt: float) -> None:
        move_enemy_with_steering(enemy, move_vx, move_vy, dt, self._resolve_obstacles)

    def _spawn_fire_pillars(self, count: int, bcfg: dict[str, Any], delay_override: float | None = None) -> None:
        spawn_fire_pillars(self, count, bcfg, delay_override=delay_override)

    def _spawn_shockwave_stun(self, count: int, bcfg: dict[str, Any], phase: int) -> None:
        spawn_shockwave_stun(self, count, bcfg, phase)

    def _update_hazards(self, dt: float) -> None:
        update_hazards(self, dt)

    def _update_enemies(self, dt: float) -> None:
        update_enemies(self, dt)

    def emit_event(self, event_name: str) -> None:
        self.events.append(event_name)

    def _configure_player_for_class(self, player: PlayerState, class_id: str | None) -> None:
        cfg = resolve_class_config(self.classes_data, class_id)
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
        self.dev_god_mode = bool(enabled)
        for p in self.players.values():
            p.god_mode = self.dev_god_mode
            cfg = resolve_class_config(self.classes_data, p.class_id)
            class_dash_cd = float(cfg.get("dash_cooldown_max", 4.0)) if cfg else 4.0
            p.dash_cooldown_max = 1.0 if self.dev_god_mode else class_dash_cd
            if self.dev_god_mode:
                p.dash_cooldown = min(p.dash_cooldown, 1.0)
            recompute_player_stats(p, self.upgrades_data)
            p.hp = p.max_hp if self.dev_god_mode else min(p.hp, p.max_hp)

    def remove_player(self, player_id: str) -> None:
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
        if not self.events:
            return []
        out = self.events
        self.events = []
        return out

    def _alloc_chest_id(self) -> int:
        val = self._next_chest_id
        self._next_chest_id += 1
        return val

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

    def spawn_chest(self, x: float | None = None, y: float | None = None) -> ChestEntity:
        return _spawn_chest(self, x, y)

    def open_chest(self, chest: ChestEntity, force_heal: bool | None = None) -> str:
        return _open_chest(self, chest, force_heal=force_heal)

    def _active_wave(self) -> dict[str, Any]:
        waves = self.world_cfg.get("waves", [])
        for wave in waves:
            if float(wave.get("start_time", 0.0)) <= self.elapsed < float(wave.get("end_time", 99999.0)):
                return wave
        return waves[-1] if waves else {}

    def spawn_enemy(self, enemy_type: str, x: float, y: float) -> EnemyState:
        cfg = self.world_cfg.get("enemies", {}).get(enemy_type) or {
            "name": enemy_type, "hp": 20, "speed": 60, "damage": 8, "radius": 8, "xp": 10, "color": "#a78bfa",
        }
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
            self.spawn_enemy(etype, self.player.x + math.cos(ang) * dist, self.player.y + math.sin(ang) * dist)

    def _spawn_corpse_ambush(self, cx: float, cy: float) -> int:
        return _spawn_corpse_ambush(self, cx, cy)

    def _recover_corpse(self, collector: PlayerState | None = None) -> None:
        _recover_corpse(self, collector=collector)

    def _on_hit_enemy(self, enemy: EnemyState, damage: float, dir_x: float, dir_y: float, knockback: float) -> None:
        if enemy.hp <= 0:
            return
        enemy.hp -= damage
        enemy.hit_flash = 0.12
        self.emit_event("hit")
        mag = math.hypot(dir_x, dir_y)
        if mag > 1e-4 and knockback > 0.0:
            kb_scale = 0.25 if enemy.is_boss else 1.0
            enemy.vx += (dir_x / mag) * knockback * kb_scale
            enemy.vy += (dir_y / mag) * knockback * kb_scale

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
                    VisualEffect(kind="level_ring", x=p.x, y=p.y, max_radius=62.0, duration=0.45, color=p.color, owner_id=p.player_id)
                )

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
        return _build_corpse_record(self)

    def _rebuild_spatial_grid(self) -> dict[int, EnemyState]:
        self.grid.clear()
        enemy_by_id: dict[int, EnemyState] = {}
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            enemy_by_id[enemy.id] = enemy
            self.grid.insert(enemy.id, enemy.x, enemy.y, enemy.radius)
        return enemy_by_id

    def _update_souls(self, dt: float) -> None:
        kept: list[SoulOrb] = []
        xp_gained = 0
        living_players = self._living_players()
        for orb in self.soul_orbs:
            orb.age += dt
            target: PlayerState | None = None
            best_sq = float("inf")
            for p in living_players:
                dx, dy = p.x - orb.x, p.y - orb.y
                d_sq = dx * dx + dy * dy
                if d_sq <= p.magnet_radius * p.magnet_radius or orb.magnetized:
                    if d_sq < best_sq:
                        best_sq = d_sq
                        target = p
            if target is not None:
                orb.magnetized = True
                d = math.sqrt(best_sq) or 1.0
                orb.x += ((target.x - orb.x) / d) * 215.0 * dt
                orb.y += ((target.y - orb.y) / d) * 215.0 * dt
                pickup_r = target.radius + 7.0
                if (target.x - orb.x) ** 2 + (target.y - orb.y) ** 2 <= pickup_r * pickup_r:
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
                p.x, p.y = self._resolve_obstacles(ally.x + 24.0, ally.y, p.radius)
                p.alive = True
                p.hp = max(1.0, p.max_hp * 0.70)
                p.invuln_timer = 2.0
                self.effects.append(
                    VisualEffect(kind="level_ring", x=p.x, y=p.y, max_radius=56.0, duration=0.5, color=p.color)
                )
                self.set_toast(f"{p.name} réapparaît !", duration=2.5)
                self.emit_event("level_up")

    def step_fixed(self, inp: InputState | dict[str, InputState], dt: float = FIXED_DT) -> None:
        if self.toast_timer > 0.0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer <= 0.0:
                self.toast_message = ""
        if self.status != RunStatus.PLAYING:
            return

        self.tick += 1
        self.elapsed += dt
        input_map: dict[str, InputState] = inp if isinstance(inp, dict) else {self.player.player_id: inp}

        self._update_respawns(dt)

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
                nx, ny = p.x + p.knock_vx * dt, p.y + p.knock_vy * dt
                p.knock_vx *= math.pow(0.08, dt)
                p.knock_vy *= math.pow(0.08, dt)
                p.x, p.y = self._resolve_obstacles(nx, ny, p.radius)
                continue
            if p.stun_timer > 0.0:
                continue

            mx, my = float(pinp.move_x), float(pinp.move_y)
            mag = math.hypot(mx, my)
            if mag > 1e-4:
                mx /= mag
                my /= mag
                p.facing_x, p.facing_y = mx, my
                p.facing_angle = math.atan2(my, mx)
                p.walk_time += dt
            else:
                mx = my = 0.0

            if pinp.dash and p.dash_cooldown <= 0.0 and p.dash_timer <= 0.0:
                ddx, ddy = (mx, my) if mag > 1e-4 else (p.facing_x, p.facing_y)
                dmag = math.hypot(ddx, ddy)
                p.dash_dir_x, p.dash_dir_y = (ddx / dmag, ddy / dmag) if dmag > 1e-4 else (1.0, 0.0)
                p.dash_timer = 0.22
                p.dash_cooldown = p.dash_cooldown_max
                p.invuln_timer = max(p.invuln_timer, 0.28)
                self.effects.append(
                    VisualEffect(kind="dash", x=p.x, y=p.y, max_radius=22.0, duration=0.22, color=p.color, owner_id=p.player_id)
                )
                self.emit_event("dash")

            if p.dash_timer > 0.0:
                nx, ny = p.x + p.dash_dir_x * (p.speed * 4.2) * dt, p.y + p.dash_dir_y * (p.speed * 4.2) * dt
            else:
                nx, ny = p.x + mx * p.speed * dt, p.y + my * p.speed * dt
            p.x, p.y = self._resolve_obstacles(nx, ny, p.radius)

            if pinp.aim_x is not None and pinp.aim_y is not None:
                adx, ady = float(pinp.aim_x) - p.x, float(pinp.aim_y) - p.y
                amag = math.hypot(adx, ady)
                if amag > 1e-4:
                    p.facing_x, p.facing_y = adx / amag, ady / amag
                    p.facing_angle = math.atan2(ady, adx)

        if self.corpse is not None and not self.corpse.recovered:
            self.corpse.pulse_age += dt
            for p in self._living_players():
                reach = p.radius + self.corpse.radius
                if (p.x - self.corpse.x) ** 2 + (p.y - self.corpse.y) ** 2 <= reach * reach:
                    self._recover_corpse(collector=p)
                    break

        if self.chest_cfg and len(self.chests) < int(self.chest_cfg.get("max_active", 5)):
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
                    reach = p.radius + chest.radius
                    if (p.x - chest.x) ** 2 + (p.y - chest.y) ** 2 <= reach * reach:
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

        if not self.boss_room:
            wave = self._active_wave()
            self.spawn_timer -= dt
            if self.spawn_timer <= 0.0:
                self._spawn_wave_batch()
                self.spawn_timer = float(wave.get("spawn_interval", 1.0)) * self.diff_cfg["spawn_interval_mult"]
            if not self.boss_spawned and self.player.level >= self.boss_level:
                self.spawn_boss()

        enemy_by_id = self._rebuild_spatial_grid()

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
                    self.emit_event("bow" if wtype == "bow_arrow" else ("scythe" if wtype == "arc_slash" else "projectile"))
                p.weapon_cooldowns[wid] = cd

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
        self._update_enemies(dt)
        self._update_hazards(dt)
        self._update_souls(dt)

    def update(self, dt: float, inp: InputState) -> int:
        clamped = max(0.0, min(MAX_DT, float(dt)))
        self._accumulator += clamped
        steps = 0
        while self._accumulator >= FIXED_DT:
            self.step_fixed(inp, FIXED_DT)
            self._accumulator -= FIXED_DT
            steps += 1
        return steps
