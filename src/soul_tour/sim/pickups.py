"""Chest spawning/opening and corpserun recovery helpers for Soul Tour."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .combat import VisualEffect
from .leveling import recompute_player_stats
from .models import ChestEntity, PlayerState
from .save_state import CorpseRecord

if TYPE_CHECKING:
    from .world_sim import WorldSim


def spawn_chest(sim: WorldSim, x: float | None = None, y: float | None = None) -> ChestEntity:
    radius = 14.0
    if x is None or y is None:
        cx, cy = sim.player.x, sim.player.y
        for _ in range(25):
            rx, ry = sim._resolve_obstacles(
                sim.rng.uniform(90.0, sim.arena_w - 90.0),
                sim.rng.uniform(90.0, sim.arena_h - 90.0),
                radius + 12.0,
            )
            if math.hypot(rx - sim.player.x, ry - sim.player.y) < 140.0:
                continue
            if any(math.hypot(rx - c.x, ry - c.y) < 110.0 for c in sim.chests):
                continue
            cx, cy = rx, ry
            break
        else:
            cx, cy = sim._resolve_obstacles(sim.player.x + 180.0, sim.player.y, radius)
    else:
        cx, cy = sim._resolve_obstacles(x, y, radius)
    chest = ChestEntity(id=sim._alloc_chest_id(), x=cx, y=cy, radius=radius)
    sim.chests.append(chest)
    return chest


def open_chest(sim: WorldSim, chest: ChestEntity, force_heal: bool | None = None) -> str:
    if chest.opened:
        return "already_opened"
    chest.opened = True

    heal_chance = float(sim.chest_cfg.get("heal_chance", 0.55))
    is_heal = (sim.rng.random() < heal_chance) if force_heal is None else bool(force_heal)

    if is_heal:
        amount = float(sim.chest_cfg.get("heal_amount", 35.0))
        sim.player.hp = min(sim.player.max_hp, sim.player.hp + amount)
        sim.effects.append(
            VisualEffect(kind="pulse", x=chest.x, y=chest.y, max_radius=54.0, duration=0.45, color="#4ade80")
        )
        sim.set_toast(f"Coffre : +{int(amount)} PV restaurés !", duration=3.0)
        sim.emit_event("chest_heal")
        return "heal"

    ambush_min = int(sim.chest_cfg.get("ambush_min", 3))
    ambush_max = max(ambush_min, int(sim.chest_cfg.get("ambush_max", 4)))
    count = sim.rng.randint(ambush_min, ambush_max)
    radius = float(sim.chest_cfg.get("ambush_radius", 75.0))
    etypes = list(sim.chest_cfg.get("ambush_enemy_types") or ["shade_runner"])
    for i in range(count):
        ang = (2.0 * math.pi * i) / max(1, count)
        sim.spawn_enemy(sim.rng.choice(etypes), chest.x + math.cos(ang) * radius, chest.y + math.sin(ang) * radius)
    sim.effects.append(
        VisualEffect(kind="corpse_burst", x=chest.x, y=chest.y, max_radius=radius * 0.9, duration=0.48, color="#f43f5e")
    )
    sim.set_toast(f"Coffre piégé ! {count} ennemis surgissent !", duration=3.2)
    sim.emit_event("chest_ambush")
    return "ambush"


def spawn_corpse_ambush(sim: WorldSim, cx: float, cy: float) -> int:
    ambush_cfg = sim.world_cfg.get("ambush_wave", {})
    count = int(ambush_cfg.get("count", 7))
    etype = str(ambush_cfg.get("enemy_type", "shade_runner"))
    radius = float(ambush_cfg.get("radius", 95.0))
    for i in range(count):
        ang = (2.0 * math.pi * i) / max(1, count)
        sim.spawn_enemy(etype, cx + math.cos(ang) * radius, cy + math.sin(ang) * radius)
    sim.effects.append(
        VisualEffect(kind="corpse_burst", x=cx, y=cy, max_radius=radius * 0.9, duration=0.5, color="#c4b5fd")
    )
    return count


def recover_corpse(sim: WorldSim, collector: PlayerState | None = None) -> None:
    if sim.corpse is None or sim.corpse.recovered:
        return
    target = collector or sim.player
    rec = sim.corpse.record
    sim.corpse.recovered = True

    recovered_labels: list[str] = []
    slots = 2
    weapons_cfg = sim.weapons_data.get("weapons", {})
    passives_cfg = sim.upgrades_data.get("passives", {})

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
        new_lv = min(
            max_level,
            max(1, saved_level) if current == 0 else (saved_level if current < saved_level else current + 1),
        )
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
        recompute_player_stats(target, sim.upgrades_data)

    if rec.souls_dropped > 0:
        target.souls += max(5, rec.souls_dropped // 2)

    spawn_corpse_ambush(sim, sim.corpse.x, sim.corpse.y)
    summary = ", ".join(recovered_labels) if recovered_labels else "équipement spectral"
    sim.set_toast(f"Dépouille récupérée : {summary} ! Embuscade !", duration=4.0)
    sim.emit_event("corpse_recover")


def build_corpse_record(sim: WorldSim) -> CorpseRecord:
    saved_weapons: dict[str, int] = {}
    saved_passives: dict[str, int] = {}
    slots = 2
    weapons_cfg = sim.weapons_data.get("weapons", {})
    ordered_weapons = sorted(
        sim.player.weapons.items(),
        key=lambda kv: (0 if not weapons_cfg.get(kv[0], {}).get("starter") else 1, -kv[1]),
    )
    for wid, lv in ordered_weapons:
        if slots <= 0:
            break
        saved_weapons[wid] = max(1, int(lv))
        slots -= 1

    if slots > 0:
        for pid, lv in sorted(sim.player.passives.items(), key=lambda kv: -kv[1]):
            if slots <= 0:
                break
            saved_passives[pid] = max(1, int(lv))
            slots -= 1

    return CorpseRecord(
        x=sim.player.x,
        y=sim.player.y,
        weapons=saved_weapons,
        passives=saved_passives,
        souls_dropped=sim.player.souls,
    )
