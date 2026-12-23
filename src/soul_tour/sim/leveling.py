"""Weighted 3-card level-up drafting and upgrade application (headless)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Protocol


class _PlayerLike(Protocol):
    hp: float
    max_hp: float
    base_max_hp: float
    base_speed: float
    speed: float
    base_magnet: float
    magnet_radius: float
    cooldown_mult: float
    area_mult: float
    damage_mult: float
    souls: int
    weapons: dict[str, int]
    passives: dict[str, int]
    weapon_cooldowns: dict[str, float]


@dataclass(frozen=True)
class UpgradeCard:
    """Single clickable card presented in the level-up overlay."""

    kind: str  # "weapon_upgrade" | "new_weapon" | "passive" | "fallback"
    item_id: str
    title: str
    subtitle: str
    description: str
    target_level: int
    color: str


def xp_for_next_level(level: int) -> int:
    """Return XP required to advance from `level` to `level + 1`."""
    lv = max(1, int(level))
    return 20 + (lv - 1) * 14 + (lv - 1) * (lv - 1)


def recompute_player_stats(player: _PlayerLike, upgrades_data: dict[str, Any]) -> None:
    """Recompute derived player stats from base stats and owned passive seals."""
    passives_cfg = upgrades_data.get("passives", {})
    prev_max_hp = player.max_hp

    cooldown_mult = float(getattr(player, "base_cooldown_mult", 1.0))
    area_mult = float(getattr(player, "base_area_mult", 1.0))
    damage_mult = float(getattr(player, "base_damage_mult", 1.0))
    speed_mult = 1.0
    magnet_bonus = 0.0
    max_hp_bonus = 0.0

    for passive_id, level in player.passives.items():
        if level <= 0:
            continue
        cfg = passives_cfg.get(passive_id)
        if not cfg:
            continue
        stat = cfg.get("stat")
        mode = cfg.get("mode", "add")
        per_level = float(cfg.get("per_level", 0.0))

        if stat == "cooldown_mult":
            if mode == "mult":
                for _ in range(level):
                    cooldown_mult *= 1.0 + per_level
            else:
                cooldown_mult += per_level * level
            min_val = float(cfg.get("min_value", 0.4))
            cooldown_mult = max(min_val, cooldown_mult)
        elif stat == "area_mult":
            area_mult += per_level * level
        elif stat == "damage_mult":
            damage_mult += per_level * level
        elif stat == "speed_mult":
            speed_mult += per_level * level
        elif stat == "magnet_bonus":
            magnet_bonus += per_level * level
        elif stat == "max_hp_bonus":
            max_hp_bonus += per_level * level

    player.cooldown_mult = round(cooldown_mult, 4)
    player.area_mult = round(area_mult, 4)
    player.damage_mult = round(damage_mult, 4)
    player.speed = player.base_speed * speed_mult
    player.magnet_radius = player.base_magnet + magnet_bonus
    player.max_hp = player.base_max_hp + max_hp_bonus

    if getattr(player, "god_mode", False):
        player.max_hp = max(player.max_hp, 5000.0) + max_hp_bonus
        player.damage_mult = round(damage_mult * 8.0, 4)
        player.cooldown_mult = round(min(cooldown_mult, 0.35), 4)
        player.speed = player.speed * 1.35
        player.hp = min(player.max_hp, max(player.hp, player.max_hp if prev_max_hp < 4000.0 else player.hp))
        return

    if player.max_hp > prev_max_hp:
        player.hp += player.max_hp - prev_max_hp
    player.hp = min(player.hp, player.max_hp)


def _build_candidates(
    weapons_owned: dict[str, int],
    passives_owned: dict[str, int],
    weapons_data: dict[str, Any],
    upgrades_data: dict[str, Any],
    allowed_weapons: set[str] | list[str] | None = None,
) -> dict[str, list[UpgradeCard]]:
    weapons_cfg = weapons_data.get("weapons", {})
    passives_cfg = upgrades_data.get("passives", {})
    allowed_set = set(allowed_weapons) if allowed_weapons is not None else None

    weapon_upgrades: list[UpgradeCard] = []
    new_weapons: list[UpgradeCard] = []
    passives: list[UpgradeCard] = []

    for wid, cfg in weapons_cfg.items():
        if allowed_set is not None and wid not in allowed_set:
            continue
        max_level = int(cfg.get("max_level", len(cfg.get("levels", [])) or 5))
        current = int(weapons_owned.get(wid, 0))
        color = str(cfg.get("color", "#7dd3fc"))
        name = str(cfg.get("name", wid))
        desc = str(cfg.get("short_desc", ""))
        if current == 0:
            new_weapons.append(
                UpgradeCard(
                    kind="new_weapon",
                    item_id=wid,
                    title=name,
                    subtitle="NOUVELLE ARME",
                    description=desc,
                    target_level=1,
                    color=color,
                )
            )
        elif current < max_level:
            nxt = current + 1
            weapon_upgrades.append(
                UpgradeCard(
                    kind="weapon_upgrade",
                    item_id=wid,
                    title=name,
                    subtitle=f"AMÉLIORATION • NIV. {nxt}",
                    description=f"Renforce {name} ({current} → {nxt}).",
                    target_level=nxt,
                    color=color,
                )
            )

    for pid, cfg in passives_cfg.items():
        max_level = int(cfg.get("max_level", 5))
        current = int(passives_owned.get(pid, 0))
        if current < max_level:
            nxt = current + 1
            passives.append(
                UpgradeCard(
                    kind="passive",
                    item_id=pid,
                    title=str(cfg.get("name", pid)),
                    subtitle=f"SCEAU • RANG {nxt}",
                    description=str(cfg.get("short_desc", "")),
                    target_level=nxt,
                    color=str(cfg.get("color", "#5eead4")),
                )
            )

    return {
        "weapon_upgrade": weapon_upgrades,
        "new_weapon": new_weapons,
        "passive": passives,
    }


def _fallback_cards(needed: int) -> list[UpgradeCard]:
    templates = [
        UpgradeCard(
            kind="fallback",
            item_id="soul_heal",
            title="Souffle d'Âme",
            subtitle="SOIN",
            description="Restaure 35 PV immédiatement.",
            target_level=1,
            color="#4ade80",
        ),
        UpgradeCard(
            kind="fallback",
            item_id="lantern_spark",
            title="Éclat de Lanterne",
            subtitle="BONUS",
            description="Ajoute +15 âmes à la récolte.",
            target_level=1,
            color="#fde68a",
        ),
        UpgradeCard(
            kind="fallback",
            item_id="vital_surge",
            title="Vigueur Spectrale",
            subtitle="BONUS",
            description="Restaure 20 PV et +10 âmes.",
            target_level=1,
            color="#7dd3fc",
        ),
    ]
    result: list[UpgradeCard] = []
    for i in range(needed):
        result.append(templates[i % len(templates)])
    return result


def roll_upgrade_cards(
    weapons_owned: dict[str, int],
    passives_owned: dict[str, int],
    weapons_data: dict[str, Any],
    upgrades_data: dict[str, Any],
    rng: random.Random | None = None,
    count: int = 3,
    allowed_weapons: set[str] | list[str] | None = None,
) -> list[UpgradeCard]:
    """Roll `count` distinct upgrade cards using weighted categories."""
    chooser = rng or random.Random()
    weights_cfg = upgrades_data.get("category_weights", {})
    pools = _build_candidates(
        weapons_owned,
        passives_owned,
        weapons_data,
        upgrades_data,
        allowed_weapons=allowed_weapons,
    )

    chosen: list[UpgradeCard] = []
    seen: set[tuple[str, str]] = set()

    while len(chosen) < count:
        available_cats = [cat for cat, items in pools.items() if items]
        if not available_cats:
            break
        cat_weights = [max(1.0, float(weights_cfg.get(cat, 1.0))) for cat in available_cats]
        picked_cat = chooser.choices(available_cats, weights=cat_weights, k=1)[0]
        pool = pools[picked_cat]
        idx = chooser.randrange(len(pool))
        card = pool.pop(idx)
        key = (card.kind, card.item_id)
        if key not in seen:
            seen.add(key)
            chosen.append(card)

    if len(chosen) < count:
        chosen.extend(_fallback_cards(count - len(chosen)))

    return chosen


def apply_upgrade_card(
    player: _PlayerLike,
    card: UpgradeCard,
    weapons_data: dict[str, Any],
    upgrades_data: dict[str, Any],
) -> str:
    """Apply a chosen card to the player and return a short summary string."""
    weapons_cfg = weapons_data.get("weapons", {})
    passives_cfg = upgrades_data.get("passives", {})

    if card.kind in ("new_weapon", "weapon_upgrade"):
        cfg = weapons_cfg.get(card.item_id)
        max_level = int(cfg.get("max_level", 5)) if cfg else 5
        current = int(player.weapons.get(card.item_id, 0))
        new_level = min(max_level, max(current + 1, card.target_level))
        player.weapons[card.item_id] = new_level
        player.weapon_cooldowns.setdefault(card.item_id, 0.0)
        return f"{card.title} Niv. {new_level}"

    if card.kind == "passive":
        cfg = passives_cfg.get(card.item_id)
        max_level = int(cfg.get("max_level", 5)) if cfg else 5
        current = int(player.passives.get(card.item_id, 0))
        new_level = min(max_level, max(current + 1, card.target_level))
        player.passives[card.item_id] = new_level
        recompute_player_stats(player, upgrades_data)
        return f"{card.title} Rang {new_level}"

    # Fallback cards
    if card.item_id == "soul_heal":
        player.hp = min(player.max_hp, player.hp + 35.0)
        return "+35 PV"
    if card.item_id == "lantern_spark":
        player.souls += 15
        return "+15 Âmes"
    player.hp = min(player.max_hp, player.hp + 20.0)
    player.souls += 10
    return "+20 PV, +10 Âmes"
