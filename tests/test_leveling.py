"""Headless tests for the weighted 3-card leveling system."""

from __future__ import annotations

import random

from soul_tour.sim import load_all_game_data
from soul_tour.sim.leveling import (
    UpgradeCard,
    apply_upgrade_card,
    roll_upgrade_cards,
    xp_for_next_level,
)
from soul_tour.sim.world_sim import PlayerState


def test_roll_three_distinct_cards_deterministic() -> None:
    _, weapons_data, upgrades_data = load_all_game_data()
    rng_a = random.Random(12345)
    rng_b = random.Random(12345)

    cards_a = roll_upgrade_cards({"spectral_scythe": 1}, {}, weapons_data, upgrades_data, rng=rng_a, count=3)
    cards_b = roll_upgrade_cards({"spectral_scythe": 1}, {}, weapons_data, upgrades_data, rng=rng_b, count=3)

    assert len(cards_a) == 3
    assert cards_a == cards_b
    keys = {(c.kind, c.item_id) for c in cards_a}
    assert len(keys) == 3


def test_roll_respects_max_levels_and_falls_back() -> None:
    _, weapons_data, upgrades_data = load_all_game_data()
    maxed_weapons = {wid: int(cfg["max_level"]) for wid, cfg in weapons_data["weapons"].items()}
    maxed_passives = {pid: int(cfg["max_level"]) for pid, cfg in upgrades_data["passives"].items()}

    cards = roll_upgrade_cards(maxed_weapons, maxed_passives, weapons_data, upgrades_data, rng=random.Random(7), count=3)
    assert len(cards) == 3
    assert all(c.kind == "fallback" for c in cards)


def test_apply_new_weapon_upgrade_and_passive() -> None:
    _, weapons_data, upgrades_data = load_all_game_data()
    player = PlayerState(x=0.0, y=0.0, xp_next=xp_for_next_level(1))

    new_card = UpgradeCard(
        kind="new_weapon",
        item_id="ofuda",
        title="Ofuda",
        subtitle="NOUVELLE ARME",
        description="",
        target_level=1,
        color="#fde68a",
    )
    apply_upgrade_card(player, new_card, weapons_data, upgrades_data)
    assert player.weapons["ofuda"] == 1

    up_card = UpgradeCard(
        kind="weapon_upgrade",
        item_id="ofuda",
        title="Ofuda",
        subtitle="NIV. 2",
        description="",
        target_level=2,
        color="#fde68a",
    )
    apply_upgrade_card(player, up_card, weapons_data, upgrades_data)
    assert player.weapons["ofuda"] == 2

    haste_card = UpgradeCard(
        kind="passive",
        item_id="seal_haste",
        title="Sceau de Célérité",
        subtitle="RANG 1",
        description="",
        target_level=1,
        color="#38bdf8",
    )
    prev_cd = player.cooldown_mult
    apply_upgrade_card(player, haste_card, weapons_data, upgrades_data)
    assert player.passives["seal_haste"] == 1
    assert player.cooldown_mult < prev_cd

    vit_card = UpgradeCard(
        kind="passive",
        item_id="seal_vitality",
        title="Sceau de Vitalité",
        subtitle="RANG 1",
        description="",
        target_level=1,
        color="#4ade80",
    )
    prev_max = player.max_hp
    apply_upgrade_card(player, vit_card, weapons_data, upgrades_data)
    assert player.max_hp == prev_max + 20.0
