"""Headless simulation tests verifying Soul Tour MVP invariants."""

from __future__ import annotations

import ast
from pathlib import Path

from soul_tour.net.protocol import (
    PlayerInputPacket,
    deserialize_packet,
    serialize_packet,
    snapshot_from_sim,
)
from soul_tour.sim import FIXED_DT, load_all_game_data
from soul_tour.sim.save_state import load_save, write_save
from soul_tour.sim.world_sim import InputState, RunStatus, WorldSim


def _make_sim(seed: int = 10, corpse_record=None) -> WorldSim:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    return WorldSim(
        world_id="lyon",
        worlds_data=worlds_data,
        weapons_data=weapons_data,
        upgrades_data=upgrades_data,
        corpse_record=corpse_record,
        seed=seed,
    )


def test_sim_and_net_never_import_pygame_or_aiohttp() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    targets = list((repo_root / "src" / "soul_tour" / "sim").rglob("*.py")) + list(
        (repo_root / "src" / "soul_tour" / "net").rglob("*.py")
    )
    assert targets
    banned = ("pygame", "aiohttp")
    for py_file in targets:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(banned), f"{alias.name} imported in {py_file}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(banned), f"{node.module} imported in {py_file}"


def test_movement_arena_clamp_and_lake_collision() -> None:
    sim = _make_sim()
    start_x = sim.player.x
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0))
    assert sim.player.x > start_x

    # Walk hard left toward the border
    for _ in range(600):
        sim.step_fixed(InputState(move_x=-1.0, move_y=0.0))
    assert sim.player.x >= sim.player.radius + 15.9

    # Walk directly into the lake center; player must stay outside ellipse
    lake = sim.world_cfg["lake"]
    nx, ny = sim._resolve_obstacles(float(lake["x"]), float(lake["y"]), sim.player.radius)
    dx = (nx - lake["x"]) / (lake["rx"] + sim.player.radius)
    dy = (ny - lake["y"]) / (lake["ry"] + sim.player.radius)
    assert dx * dx + dy * dy >= 0.99


def test_spectral_scythe_kills_enemy_and_drops_soul() -> None:
    sim = _make_sim()
    enemy = sim.spawn_enemy("wisp", sim.player.x + 28.0, sim.player.y)
    sim.player.facing_x = 1.0
    sim.player.facing_y = 0.0
    sim.player.facing_angle = 0.0
    sim.player.weapons = {"spectral_scythe": 1}
    sim.player.weapon_cooldowns = {"spectral_scythe": 0.0}

    # Tick 1 fires scythe (20 dmg), kills wisp (18 hp), and drops a soul orb
    sim.step_fixed(InputState())
    assert enemy.hp <= 0.0
    assert sim.player.kills >= 1
    assert len(sim.soul_orbs) == 1

    # Remaining ticks pull the magnetized orb into the player and award XP
    for _ in range(12):
        sim.step_fixed(InputState())
    assert len(sim.soul_orbs) == 0
    assert sim.player.souls >= 1
    assert sim.player.xp >= enemy.xp


def test_starter_soul_bow_shoots_toward_aim_and_kills_enemy() -> None:
    sim = _make_sim()
    assert "soul_bow" in sim.player.weapons
    enemy = sim.spawn_enemy("wisp", sim.player.x + 36.0, sim.player.y)
    sim.player.weapon_cooldowns["soul_bow"] = 0.0

    for _ in range(10):
        sim.step_fixed(InputState(aim_x=enemy.x, aim_y=enemy.y))

    assert enemy.hp <= 0.0
    assert sim.player.kills >= 1


def test_soul_xp_triggers_paused_level_up_with_three_cards() -> None:
    sim = _make_sim()
    sim.soul_orbs.clear()
    # Drop enough XP directly on the player to trigger a level-up
    sim._grant_xp(sim.player.xp_next)

    assert sim.status == RunStatus.LEVEL_UP
    assert len(sim.pending_cards) == 3

    tick_before = sim.tick
    elapsed_before = sim.elapsed
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0))
    assert sim.tick == tick_before
    assert sim.elapsed == elapsed_before

    assert sim.select_upgrade(0) is True
    assert sim.status == RunStatus.PLAYING
    sim.step_fixed(InputState())
    assert sim.tick == tick_before + 1


def test_boss_spawn_at_target_level_and_victory() -> None:
    sim = _make_sim()
    sim.player.level = sim.boss_level - 1
    sim.step_fixed(InputState())
    assert sim.boss_spawned is False

    sim.player.level = sim.boss_level
    sim.step_fixed(InputState())

    boss = sim.get_boss()
    assert sim.boss_spawned is True
    assert boss is not None
    assert boss.name == "Gardien de Lyon"

    sim._on_hit_enemy(boss, boss.max_hp + 50.0, 1.0, 0.0, 0.0)
    assert sim.boss_defeated is True
    assert sim.status == RunStatus.VICTORY


def test_corpserun_save_reload_recovery_and_ambush(tmp_path: Path) -> None:
    sim1 = _make_sim()
    sim1.player.weapons["ofuda"] = 3
    sim1.player.passives["seal_magnet"] = 2
    sim1.player.souls = 18
    sim1.player.x = 640.0
    sim1.player.y = 700.0

    # Simulate lethal hit
    sim1._damage_player(999.0)
    assert sim1.status == RunStatus.DEFEAT
    corpse_rec = sim1.build_corpse_record()
    assert corpse_rec.weapons["ofuda"] == 3
    assert len(corpse_rec.weapons) + len(corpse_rec.passives) <= 2

    save_file = tmp_path / "save_state.json"
    save = load_save(save_file)
    save.corpses["lyon"] = corpse_rec
    save.mark_world_completed("lyon", 40, "tokyo")
    write_save(save, save_file)

    reloaded = load_save(save_file)
    assert reloaded.lantern_souls == 40
    assert "tokyo" in reloaded.unlocked_worlds
    assert "lyon" in reloaded.corpses

    # Second run spawns the corpse and immediately restores upgrades + ambush wave on contact
    sim2 = _make_sim(corpse_record=reloaded.corpses["lyon"])
    assert sim2.corpse is not None
    assert sim2.corpse.recovered is False
    sim2.player.x = sim2.corpse.x
    sim2.player.y = sim2.corpse.y
    enemies_before = len(sim2.enemies)

    sim2.step_fixed(InputState())
    assert sim2.corpse.recovered is True
    assert sim2.player.weapons.get("ofuda", 0) >= 3
    expected_ambush = int(sim2.world_cfg["ambush_wave"]["count"])
    assert len(sim2.enemies) >= enemies_before + expected_ambush


def test_net_protocol_round_trip() -> None:
    sim = _make_sim()
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0))

    inp_pkt = PlayerInputPacket(player_id="p1", tick=sim.tick, move_x=1.0, move_y=-0.5)
    raw_inp = serialize_packet(inp_pkt)
    restored_inp = deserialize_packet(raw_inp, "input")
    assert restored_inp == inp_pkt

    snap = snapshot_from_sim(sim)
    raw_snap = serialize_packet(snap)
    restored_snap = deserialize_packet(raw_snap, "snapshot")
    assert restored_snap.world_id == "lyon"
    assert restored_snap.tick == sim.tick


def test_mouse_aim_directs_scythe_and_projectiles() -> None:
    import math

    sim = _make_sim()
    # Place an enemy to the RIGHT to make sure projectiles follow mouse aim (UP) instead of nearest enemy
    sim.spawn_enemy("wisp", sim.player.x + 120.0, sim.player.y)
    sim.player.weapons["spectral_scythe"] = 1
    sim.player.weapons["ofuda"] = 1
    sim.player.weapons["exorcism_chains"] = 1
    sim.player.weapons["chastise_cannon"] = 1
    sim.player.weapon_cooldowns = {wid: 0.0 for wid in sim.player.weapons}

    aim_x = sim.player.x
    aim_y = sim.player.y - 150.0
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0, aim_x=aim_x, aim_y=aim_y))

    expected_angle = -math.pi / 2.0
    assert abs(sim.player.facing_angle - expected_angle) < 0.05
    assert sim.slashes
    assert abs(sim.slashes[-1].angle - expected_angle) < 0.05

    friendly_projs = [p for p in sim.projectiles if p.friendly]
    assert {p.kind for p in friendly_projs} >= {"arrow", "ofuda", "chain", "cannon_orb"}
    for proj in friendly_projs:
        assert proj.vy < 0.0
        assert abs(proj.vx) < abs(proj.vy) * 0.3


def test_chests_spawn_and_trigger_heal_or_ambush() -> None:
    sim = _make_sim(seed=99)
    expected_initial = int(sim.world_cfg["chests"]["initial_count"])
    assert len(sim.chests) == expected_initial

    lake = sim.world_cfg["lake"]
    for chest in sim.chests:
        dx = (chest.x - lake["x"]) / (lake["rx"] + chest.radius)
        dy = (chest.y - lake["y"]) / (lake["ry"] + chest.radius)
        assert dx * dx + dy * dy >= 0.99

    # Heal chest outcome
    sim.player.hp = 40.0
    heal_chest = sim.chests[0]
    sim.consume_events()
    outcome_heal = sim.open_chest(heal_chest, force_heal=True)
    assert outcome_heal == "heal"
    assert sim.player.hp > 40.0
    assert "chest_heal" in sim.consume_events()

    # Ambush chest outcome (spawns 3 or 4 enemies)
    ambush_chest = sim.chests[1]
    enemies_before = len(sim.enemies)
    outcome_ambush = sim.open_chest(ambush_chest, force_heal=False)
    assert outcome_ambush == "ambush"
    spawned = len(sim.enemies) - enemies_before
    assert 3 <= spawned <= 4
    assert "chest_ambush" in sim.consume_events()


def test_lyon_boss_levels_difficulty_and_settings_persistence(tmp_path: Path) -> None:
    import json

    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    sim_easy = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=5, difficulty="easy")
    sim_med = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=5, difficulty="medium")
    sim_hard = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=5, difficulty="hard")

    assert sim_easy.boss_level == 10
    assert sim_med.boss_level == 20
    assert sim_hard.boss_level == 30

    e_easy = sim_easy.spawn_enemy("wisp", 500.0, 500.0)
    e_med = sim_med.spawn_enemy("wisp", 500.0, 500.0)
    e_hard = sim_hard.spawn_enemy("wisp", 500.0, 500.0)
    assert e_easy.max_hp < e_med.max_hp < e_hard.max_hp
    assert e_easy.damage < e_med.damage < e_hard.damage

    b_easy = sim_easy.spawn_boss()
    b_med = sim_med.spawn_boss()
    b_hard = sim_hard.spawn_boss()
    assert b_easy is not None and b_med is not None and b_hard is not None
    assert b_easy.max_hp < b_med.max_hp < b_hard.max_hp
    assert b_easy.damage < b_med.damage < b_hard.damage

    # Backwards-compatible load of a save file without a "settings" key
    legacy_path = tmp_path / "legacy_save.json"
    legacy_path.write_text(json.dumps({"lantern_souls": 12, "unlocked_worlds": ["lyon"]}), encoding="utf-8")
    loaded = load_save(legacy_path)
    assert loaded.lantern_souls == 12
    assert loaded.settings.difficulty == "medium"
    assert loaded.settings.keybinds["up"] == "z"

    # Persist custom settings
    loaded.settings.music_volume = 0.25
    loaded.settings.sfx_volume = 0.90
    loaded.settings.difficulty = "hard"
    loaded.settings.keybinds["up"] = "w"
    write_save(loaded, legacy_path)

    reloaded = load_save(legacy_path)
    assert reloaded.settings.music_volume == 0.25
    assert reloaded.settings.sfx_volume == 0.90
    assert reloaded.settings.difficulty == "hard"
    assert reloaded.settings.keybinds["up"] == "w"


def test_world_obstacles_collision_and_projectile_blocking() -> None:
    sim = _make_sim()
    shapes = {obs.shape for obs in sim.obstacles}
    sprites = {obs.sprite for obs in sim.obstacles}
    assert {"rect", "circle"} <= shapes
    assert {"building", "tree", "river"} <= sprites

    bldg = next(o for o in sim.obstacles if o.sprite == "building")
    tree = next(o for o in sim.obstacles if o.sprite == "tree")
    river = next(o for o in sim.obstacles if o.sprite == "river")

    # Entity collision pushes smoothly outside rect building, circle tree, and rect river
    bx, by = sim._resolve_obstacles(bldg.x + bldg.w * 0.5, bldg.y + bldg.h * 0.5, sim.player.radius)
    assert not sim.point_blocked_by_obstacle(bx, by, 0.0)

    tx, ty = sim._resolve_obstacles(tree.x, tree.y, sim.player.radius)
    assert (tx - tree.x) ** 2 + (ty - tree.y) ** 2 >= (tree.r + sim.player.radius) ** 2 - 1e-3

    rx, ry = sim._resolve_obstacles(river.x + river.w * 0.5, river.y + river.h * 0.5, sim.player.radius)
    inside_river = (river.x <= rx <= river.x + river.w) and (river.y <= ry <= river.y + river.h)
    assert inside_river is False

    # Projectiles stop on solid building, pass freely over flat river
    assert sim.point_blocked_by_obstacle(bldg.x + 10.0, bldg.y + 10.0, 4.0) is True
    assert sim.point_blocked_by_obstacle(river.x + 20.0, river.y + 20.0, 4.0) is False

    sim.player.x = bldg.x - 16.0
    sim.player.y = bldg.y + bldg.h * 0.5
    sim.player.weapon_cooldowns = {"soul_bow": 0.0}
    sim.enemies.clear()
    sim.step_fixed(InputState(aim_x=bldg.x + bldg.w * 0.5, aim_y=bldg.y + bldg.h * 0.5))
    # Arrow fired straight into the building should be stopped shortly after
    for _ in range(15):
        sim.step_fixed(InputState(aim_x=bldg.x + bldg.w * 0.5, aim_y=bldg.y + bldg.h * 0.5))
        sim.player.weapon_cooldowns["soul_bow"] = 99.0
    assert all(p.x < bldg.x + bldg.w for p in sim.projectiles if p.kind == "arrow")


def test_multiplayer_shared_xp_no_pause_and_respawn() -> None:
    sim = _make_sim(seed=21)
    p1 = sim.player
    p2 = sim.add_player("p2", "Allié")
    assert len(sim.players) == 2

    # Shared XP levels up BOTH players WITHOUT pausing the game
    sim._grant_xp(p1.xp_next)
    assert sim.status == RunStatus.PLAYING
    assert p1.level == 2 and p2.level == 2
    assert len(p1.pending_cards) == 3
    assert len(p2.pending_cards) == 3

    # Independent card selections
    assert sim.select_upgrade(0, player_id="p2") is True
    assert len(p2.pending_cards) == 0
    assert len(p1.pending_cards) == 3

    # Killing one player in co-op starts a 15s respawn timer instead of Game Over
    sim._damage_player(p2, 999.0)
    assert p2.alive is False
    assert p2.respawn_timer == 15.0
    assert sim.status == RunStatus.PLAYING

    # Advance 15.5 seconds: p2 automatically respawns near p1
    ticks = int(15.5 / FIXED_DT)
    for _ in range(ticks):
        sim.enemies.clear()
        p1.invuln_timer = 1.0
        sim.step_fixed({"p1": InputState(), "p2": InputState()})
    assert p2.alive is True
    assert p2.hp > 0.0

    # Team defeat triggers only when ALL players fall
    p1.invuln_timer = 0.0
    p2.invuln_timer = 0.0
    sim._damage_player(p1, 999.0)
    assert sim.status == RunStatus.PLAYING
    sim._damage_player(p2, 999.0)
    assert sim.status == RunStatus.DEFEAT


def test_worlds_json_has_20_cities_plus_hidden_finale() -> None:
    import re

    worlds_data, _, _ = load_all_game_data()
    assert worlds_data["hub"]["id"] == "hub"
    worlds = worlds_data["worlds"]
    assert len(worlds) == 21

    unlocked = [w for w in worlds if w["unlocked"]]
    assert [w["id"] for w in unlocked] == ["lyon"]

    off_map = [w for w in worlds if w.get("off_map")]
    assert [w["id"] for w in off_map] == ["sanctuary_underworld"]
    assert off_map[0]["hidden"] is True
    assert off_map[0]["lantern_distortion"] == 1.0

    # Verify 4 acts x 5 cities
    for act in (1, 2, 3, 4):
        assert len([w for w in worlds if w["act"] == act]) == 5

    hex_re = re.compile(r"^#[0-9a-fA-F]{6}$")
    required = ("id", "name", "country", "act", "unlocked", "map_coords", "palette", "biome_hint", "boss_id", "lantern_distortion")
    prev_dist = -1.0
    for w in worlds:
        for key in required:
            assert key in w, f"Missing {key} in {w.get('id')}"
        coords = w["map_coords"]
        assert len(coords) == 2 and all(0.0 <= float(c) <= 1.0 for c in coords)
        assert 3 <= len(w["palette"]) <= 4
        assert all(hex_re.match(c) for c in w["palette"])
        dist = float(w["lantern_distortion"])
        assert 0.0 <= dist <= 1.0
        assert dist >= prev_dist
        prev_dist = dist






