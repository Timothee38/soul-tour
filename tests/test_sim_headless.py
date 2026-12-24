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
    assert {"building", "greenhouse", "tree", "lake"} <= sprites

    bldg = next(o for o in sim.obstacles if o.sprite == "building")
    tree = next(o for o in sim.obstacles if o.sprite == "tree")
    lake = next(o for o in sim.obstacles if o.sprite == "lake")

    # Entity collision pushes smoothly outside rect building, circle tree, and ellipse lake
    bx, by = sim._resolve_obstacles(bldg.x + bldg.w * 0.5, bldg.y + bldg.h * 0.5, sim.player.radius)
    assert not sim.point_blocked_by_obstacle(bx, by, 0.0)

    tx, ty = sim._resolve_obstacles(tree.x, tree.y, sim.player.radius)
    assert (tx - tree.x) ** 2 + (ty - tree.y) ** 2 >= (tree.r + sim.player.radius) ** 2 - 1e-3

    lx, ly = sim._resolve_obstacles(lake.x, lake.y, sim.player.radius)
    norm_d = ((lx - lake.x) / (lake.rx + sim.player.radius)) ** 2 + ((ly - lake.y) / (lake.ry + sim.player.radius)) ** 2
    assert norm_d >= 1.0 - 1e-2

    # Projectiles stop on solid building, pass freely over flat lake
    assert sim.point_blocked_by_obstacle(bldg.x + 10.0, bldg.y + 10.0, 4.0) is True
    assert sim.point_blocked_by_obstacle(lake.x, lake.y, 4.0) is False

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
    assert [w["id"] for w in off_map] == ["mirror_ossuary"]
    assert off_map[0]["name"] == "L'Ossuaire des Miroirs"
    assert off_map[0]["hidden"] is True
    assert off_map[0]["unlock_condition"] == "unlock_all_cities"
    assert off_map[0]["lantern_distortion"] == 1.0

    # Verify 4 acts x 5 cities
    for act in (1, 2, 3, 4):
        assert len([w for w in worlds if w["act"] == act]) == 5

    hex_re = re.compile(r"^#[0-9a-fA-F]{6}$")
    required = ("id", "name", "country", "act", "unlocked", "unlock_cost", "map_coords", "palette", "biome_hint", "boss_id", "lantern_distortion")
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


def test_world_purchase_and_mirror_ossuary_auto_unlock(tmp_path: Path) -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    ordered_cities = sorted(
        [w for w in worlds_data["worlds"] if not w.get("hidden") and not w.get("off_map")],
        key=lambda w: int(w.get("unlock_cost", 0)),
    )
    city_ids = [w["id"] for w in ordered_cities]
    assert len(city_ids) == 20
    assert city_ids[0] == "lyon" and city_ids[1] == "nyc"

    save_file = tmp_path / "save.json"
    save = load_save(save_file)
    save.lantern_souls = 20

    # Strict order: skipping straight to Tokyo must fail
    assert save.next_purchasable_world(city_ids) == "nyc"
    bought, secret = save.purchase_world("tokyo", 100, city_ids)
    assert bought is False and secret is False

    # Cannot buy NYC before beating Lyon
    save.lantern_souls = 10000
    assert save.required_completed_world("nyc", city_ids) == "lyon"
    bought, secret = save.purchase_world("nyc", 30, city_ids)
    assert bought is False and secret is False

    # Beat Lyon, then insufficient souls still refuses purchase
    save.mark_world_completed("lyon", 0)
    save.lantern_souls = 20
    bought, secret = save.purchase_world("nyc", 30, city_ids)
    assert bought is False and secret is False
    assert "nyc" not in save.unlocked_worlds
    assert save.lantern_souls == 20

    # Valid sequential purchase deducts souls and advances next_purchasable_world
    save.lantern_souls = 10000
    bought, secret = save.purchase_world("nyc", 30, city_ids)
    assert bought is True and secret is False
    assert "nyc" in save.unlocked_worlds
    assert save.next_purchasable_world(city_ids) == "london"
    assert "mirror_ossuary" not in save.unlocked_worlds
    assert save.lantern_souls == 9970

    # Purchased city is immediately playable via world_defaults without duplicated JSON
    sim_tokyo = WorldSim("tokyo", worlds_data, weapons_data, upgrades_data, seed=3)
    assert sim_tokyo.world_cfg["boss"]["name"] == "Gardien de Tokyo"
    assert len(sim_tokyo.world_cfg["waves"]) == 4
    assert len(sim_tokyo.obstacles) >= 4

    # Unlocking and beating the remaining cities in order unlocks L'Ossuaire des Miroirs
    last_city = city_ids[-1]
    for prev_cid, cid in zip(city_ids[:-1], city_ids[1:]):
        save.mark_world_completed(prev_cid, 0)
        if cid not in save.unlocked_worlds:
            save.purchase_world(cid, 10, city_ids)
    assert "mirror_ossuary" not in save.unlocked_worlds
    assert save.check_secret_unlocks(city_ids) is False
    save.mark_world_completed(last_city, 0)
    assert save.check_secret_unlocks(city_ids) is True
    assert "mirror_ossuary" in save.unlocked_worlds

    # Dev helper unlocks everything in one shot
    dev_save = load_save(tmp_path / "dev_save.json")
    dev_save.unlock_all_dev(city_ids)
    assert all(cid in dev_save.unlocked_worlds for cid in city_ids)
    assert "mirror_ossuary" in dev_save.unlocked_worlds
    assert dev_save.lantern_souls >= 99999

    # Cairo features pyramids
    sim_cairo = WorldSim("cairo", worlds_data, weapons_data, upgrades_data, seed=2)
    cairo_sprites = {o.sprite for o in sim_cairo.obstacles}
    assert {"great_pyramid", "pyramid"} <= cairo_sprites

    # Secret world is a compact boss room with Le Maître des Reflets spawned immediately
    sim_ossuary = WorldSim("mirror_ossuary", worlds_data, weapons_data, upgrades_data, seed=7)
    boss = sim_ossuary.get_boss()
    assert boss is not None
    assert boss.name == "Le Maître des Reflets"
    assert any(o.sprite == "mirror_pillar" for o in sim_ossuary.obstacles)


def test_each_city_has_distinct_obstacles_clear_of_spawn() -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    sprite_sets = set()
    for w in worlds_data["worlds"]:
        obs_list = w.get("obstacles", [])
        assert len(obs_list) >= 3, f"{w['id']} should define its own obstacles"
        sprite_sets.add(tuple(sorted(o["sprite"] for o in obs_list)))
        sim = WorldSim(w["id"], worlds_data, weapons_data, upgrades_data, seed=1)
        min_obs = 4 if w.get("boss_room") else 10
        assert len(sim.obstacles) >= min_obs, f"{w['id']} only has {len(sim.obstacles)} obstacles"
        assert not sim.point_blocked_by_obstacle(sim.player.x, sim.player.y, sim.player.radius), (
            f"Spawn blocked on {w['id']}"
        )
    assert len(sprite_sets) >= 15


def test_playable_area_and_outer_decorative_border() -> None:
    sim = _make_sim()
    assert sim.tile_size == 80.0
    assert sim.border_tiles == 3
    assert sim.border_margin == 240.0
    assert sim.playable_area == {"x": 0.0, "y": 0.0, "w": 1600.0, "h": 1200.0}

    # Player remains strictly confined inside playable_area even when pushing into the decorative band
    rx, ry = sim._resolve_obstacles(-120.0, 1450.0, sim.player.radius)
    assert rx >= sim.player.radius
    assert ry <= sim.arena_h - sim.player.radius


def test_mirror_ossuary_boss_room_phases_and_mob_steering() -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    sim = WorldSim("mirror_ossuary", worlds_data, weapons_data, upgrades_data, seed=11)
    assert sim.boss_room is True
    assert sim.arena_w == 960.0 and sim.arena_h == 720.0
    boss = sim.get_boss()
    assert boss is not None and boss.boss_phase == 1 and boss.boss_max_phases == 3

    # Trigger Phase 1 fire pillars (2.0 s telegraph) and summon
    boss.pillar_cooldown = 0.0
    boss.summon_cooldown = 0.0
    sim.step_fixed(InputState())
    assert any(h.kind == "fire_pillar" and h.delay == 2.0 for h in sim.hazards)
    elites = [e for e in sim.enemies if e.enemy_type == "mirror_elite"]
    assert len(elites) >= 1
    assert elites[0].max_hp >= 150.0

    # Shockwave stun + knock-up hazard applies CC and blocks player movement
    boss.shockwave_cooldown = 0.0
    sim.step_fixed(InputState())
    shock = next(h for h in sim.hazards if h.kind == "shockwave_stun")
    sim.player.x = shock.x + 8.0
    sim.player.y = shock.y
    sim.player.invuln_timer = 0.0
    shock.age = shock.delay
    sim._update_hazards(FIXED_DT)
    assert sim.player.stun_timer > 0.0
    assert sim.player.knockup_timer > 0.0
    sim.player.knockup_timer = 0.0
    stunned_x = sim.player.x
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0, dash=True), FIXED_DT)
    assert sim.player.x == stunned_x
    assert sim.player.dash_timer == 0.0
    sim.player.stun_timer = 0.0

    # Deplete Phase 1 full bar -> transitions to Phase 2 with full HP (boss NOT dead)
    sim.consume_events()
    sim._on_hit_enemy(boss, boss.hp + 10.0, 1.0, 0.0, 0.0)
    assert boss.boss_phase == 2
    assert boss.hp == boss.max_hp
    assert sim.status == RunStatus.PLAYING
    assert "boss_phase_2" in sim.consume_events()

    # Phase 2 unlocks 3.0 s spinning spiral barrage
    boss.spin_cooldown = 0.0
    sim.step_fixed(InputState())
    assert boss.spin_timer > 2.5

    # Deplete Phase 2 full bar -> transitions to Phase 3 with full HP (boss NOT dead)
    sim.consume_events()
    sim._on_hit_enemy(boss, boss.hp + 10.0, 1.0, 0.0, 0.0)
    assert boss.boss_phase == 3
    assert boss.hp == boss.max_hp
    assert sim.status == RunStatus.PLAYING
    assert "boss_phase_3" in sim.consume_events()

    # Deplete Phase 3 full bar -> boss defeated, boss_death_info set, & VICTORY
    sim.consume_events()
    sim._on_hit_enemy(boss, boss.hp + 10.0, 1.0, 0.0, 0.0)
    assert sim.boss_defeated is True
    assert sim.status == RunStatus.VICTORY
    assert sim.boss_death_info is not None
    assert sim.boss_death_info["name"] == boss.name
    assert sim.boss_death_info["phase"] == 3
    death_events = sim.consume_events()
    assert "boss_death" in death_events
    assert "victory" in death_events

    # Steering test: enemy facing a solid building steers around instead of staying stuck
    sim_lyon = _make_sim(seed=3)
    sim_lyon.enemies.clear()
    bldg = next(o for o in sim_lyon.obstacles if o.shape == "rect" and o.blocks_projectiles)
    sim_lyon.player.x = bldg.x + bldg.w * 0.5
    sim_lyon.player.y = bldg.y - 30.0
    mob = sim_lyon.spawn_enemy("shade_runner", bldg.x + bldg.w * 0.5, bldg.y + bldg.h + 12.0)
    start_x = mob.x
    for _ in range(45):
        sim_lyon.step_fixed(InputState())
    assert abs(mob.x - start_x) > 15.0
    assert float(sim.world_cfg["boss"]["dash_cooldown"]) >= 8.0


def test_player_dash_moves_fast_grants_iframes_and_4s_cooldown() -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    sim = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1)
    start_x = sim.player.x

    # Trigger dash to the right
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0, dash=True), FIXED_DT)
    assert sim.player.dash_timer > 0.0
    assert sim.player.invuln_timer > 0.0
    assert sim.player.dash_cooldown_max - 0.1 <= sim.player.dash_cooldown <= sim.player.dash_cooldown_max

    # Advance during dash duration (~0.22s)
    for _ in range(15):
        sim.step_fixed(InputState(move_x=1.0, move_y=0.0, dash=False), FIXED_DT)
    dashed_dist = sim.player.x - start_x
    assert dashed_dist > 80.0, f"Expected fast dash burst, moved only {dashed_dist:.1f}px"

    # Trying to dash again while on cooldown must not trigger
    prev_cd = sim.player.dash_cooldown
    sim.step_fixed(InputState(move_x=1.0, move_y=0.0, dash=True), FIXED_DT)
    assert sim.player.dash_timer == 0.0
    assert sim.player.dash_cooldown < prev_cd

    # After full cooldown total, dash is ready again
    for _ in range(int(sim.player.dash_cooldown_max / FIXED_DT) + 2):
        sim.step_fixed(InputState(), FIXED_DT)
    assert sim.player.dash_cooldown == 0.0


def test_permanent_passives_persist_and_stack_across_worlds() -> None:
    from soul_tour.sim.save_state import SaveState

    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    save = SaveState()
    save.merge_passives({"seal_might": 2, "seal_vitality": 3})
    save.merge_passives({"seal_might": 1, "seal_vitality": 4, "seal_haste": 1})
    assert save.permanent_passives == {"seal_might": 2, "seal_vitality": 4, "seal_haste": 1}

    restored = SaveState.from_dict(save.to_dict())
    assert restored.permanent_passives == {"seal_might": 2, "seal_vitality": 4, "seal_haste": 1}

    # Backward compatibility: old saves without permanent_passives default to {}
    old_save = SaveState.from_dict({"unlocked_worlds": ["lyon"]})
    assert old_save.permanent_passives == {}

    sim_base = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1)
    sim_stacked = WorldSim(
        "tokyo",
        worlds_data,
        weapons_data,
        upgrades_data,
        seed=1,
        initial_passives=restored.permanent_passives,
    )
    assert sim_stacked.player.max_hp == sim_base.player.max_hp + 4 * 20.0
    assert sim_stacked.player.hp == sim_stacked.player.max_hp
    assert sim_stacked.player.damage_mult > sim_base.player.damage_mult
    assert sim_stacked.player.cooldown_mult < sim_base.player.cooldown_mult


def test_world_tier_scaling_and_dev_god_mode() -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    sim_lyon = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1)
    sim_tokyo = WorldSim("tokyo", worlds_data, weapons_data, upgrades_data, seed=1)
    sim_mexico = WorldSim("mexico_city", worlds_data, weapons_data, upgrades_data, seed=1)

    assert sim_lyon.world_tier == 0
    assert sim_tokyo.world_tier > sim_lyon.world_tier
    assert sim_mexico.world_tier > sim_tokyo.world_tier

    e_lyon = sim_lyon.spawn_enemy("wisp", 200.0, 200.0)
    e_tokyo = sim_tokyo.spawn_enemy("wisp", 200.0, 200.0)
    e_mexico = sim_mexico.spawn_enemy("wisp", 200.0, 200.0)
    assert e_tokyo.max_hp > e_lyon.max_hp
    assert e_mexico.max_hp > e_tokyo.max_hp
    assert e_tokyo.damage > e_lyon.damage
    assert e_mexico.damage > e_tokyo.damage

    # Dev god mode at init
    sim_god = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1, dev_god_mode=True)
    assert sim_god.player.max_hp >= 5000.0
    assert sim_god.player.hp == sim_god.player.max_hp
    assert sim_god.player.damage_mult >= 8.0
    assert sim_god.player.dash_cooldown_max == 1.0

    # Dev god mode toggled live
    sim_lyon.set_god_mode(True)
    assert sim_lyon.player.max_hp >= 5000.0
    assert sim_lyon.player.hp == sim_lyon.player.max_hp
    assert sim_lyon.player.damage_mult >= 8.0
    assert sim_lyon.player.dash_cooldown_max == 1.0

    sim_lyon.set_god_mode(False)
    assert sim_lyon.player.max_hp == sim_lyon.player.base_max_hp
    assert sim_lyon.player.hp <= sim_lyon.player.max_hp
    assert sim_lyon.player.damage_mult == sim_lyon.player.base_damage_mult
    assert sim_lyon.player.dash_cooldown_max == 3.4


def test_three_classes_stats_starters_and_exclusive_weapon_pools() -> None:
    from soul_tour.sim import load_classes_data
    from soul_tour.sim.leveling import roll_upgrade_cards
    from soul_tour.sim.save_state import SaveState

    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    classes_data = load_classes_data()
    assert set(classes_data["classes"].keys()) == {"archer", "brawler", "mage"}

    sims = {
        cid: WorldSim(
            "lyon",
            worlds_data,
            weapons_data,
            upgrades_data,
            seed=42,
            classes_data=classes_data,
            player_class=cid,
        )
        for cid in ("archer", "brawler", "mage")
    }

    # Distinct base stats & starter weapons
    assert sims["brawler"].player.max_hp > sims["archer"].player.max_hp > sims["mage"].player.max_hp
    assert sims["archer"].player.base_speed > sims["mage"].player.base_speed > sims["brawler"].player.base_speed
    assert set(sims["archer"].player.weapons.keys()) == {"soul_bow"}
    assert set(sims["brawler"].player.weapons.keys()) == {"spectral_scythe"}
    assert set(sims["mage"].player.weapons.keys()) == {"ofuda"}

    # Upgrade rolls NEVER offer a weapon outside the class pool
    for cid, sim in sims.items():
        allowed = set(classes_data["classes"][cid]["weapons"])
        assert allowed == set(sim.player.allowed_weapons)
        for seed in range(25):
            import random

            cards = roll_upgrade_cards(
                sim.player.weapons,
                sim.player.passives,
                weapons_data,
                upgrades_data,
                rng=random.Random(seed),
                count=3,
                allowed_weapons=sim.player.allowed_weapons,
            )
            for c in cards:
                if c.kind in ("new_weapon", "weapon_upgrade"):
                    assert c.item_id in allowed, f"{cid} rolled foreign weapon {c.item_id}"

    # SaveState selected_class defaults to None and round-trips cleanly
    save = SaveState()
    assert save.selected_class is None
    save.selected_class = "mage"
    restored = SaveState.from_dict(save.to_dict())
    assert restored.selected_class == "mage"
    # Invalid class falls back to None safely
    assert SaveState.from_dict({"selected_class": "paladin"}).selected_class is None


def test_city_count_setting_clamps_and_unlocks_ossuary_early() -> None:
    from soul_tour.sim.save_state import MAX_CITY_COUNT, MIN_CITY_COUNT, SaveState

    worlds_data, _, _ = load_all_game_data()
    all_cities = [
        str(w["id"])
        for w in sorted(
            (w for w in worlds_data["worlds"] if not w.get("hidden") and not w.get("off_map")),
            key=lambda w: int(w.get("unlock_cost", 0)),
        )
    ]
    assert len(all_cities) == 20

    save = SaveState()
    assert save.settings.city_count == MAX_CITY_COUNT

    # Clamping via from_dict / to_dict
    assert SaveState.from_dict({"settings": {"city_count": 2}}).settings.city_count == MIN_CITY_COUNT
    assert SaveState.from_dict({"settings": {"city_count": 99}}).settings.city_count == MAX_CITY_COUNT
    save.settings.city_count = 5
    restored = SaveState.from_dict(save.to_dict())
    assert restored.settings.city_count == 5

    # Beating only the first 5 cities unlocks mirror_ossuary when city_count == 5
    for cid in all_cities[:5]:
        if cid not in restored.unlocked_worlds:
            restored.unlocked_worlds.append(cid)
        if cid not in restored.completed_worlds:
            restored.completed_worlds.append(cid)

    assert restored.check_secret_unlocks(all_cities[:20]) is False
    assert "mirror_ossuary" not in restored.unlocked_worlds
    assert restored.check_secret_unlocks(all_cities[:5]) is True
    assert "mirror_ossuary" in restored.unlocked_worlds


def test_save_state_reset_all_clears_progression() -> None:
    from soul_tour.sim.save_state import CorpseRecord, SaveState

    save = SaveState(
        lantern_souls=1234,
        unlocked_worlds=["lyon", "nyc", "mirror_ossuary"],
        completed_worlds=["lyon", "nyc"],
        corpses={"lyon": CorpseRecord(x=100.0, y=100.0)},
        permanent_passives={"seal_might": 5},
        selected_class="mage",
        total_runs=9,
        total_kills=500,
    )
    save.settings.city_count = 7
    save.settings.difficulty = "hard"

    save.reset_all()
    assert save.lantern_souls == 0
    assert save.unlocked_worlds == ["lyon"]
    assert save.completed_worlds == []
    assert save.corpses == {}
    assert save.permanent_passives == {}
    assert save.selected_class is None
    assert save.total_runs == 0
    assert save.total_kills == 0
    assert save.settings.city_count == 20
    assert save.settings.difficulty == "medium"


def test_story_beats_loading_thresholds_and_persistence() -> None:
    from soul_tour.sim import load_story_data
    from soul_tour.sim.save_state import SaveState, compute_pending_story_beat

    story = load_story_data()
    beats = story.get("beats", {})
    for bid in (
        "intro",
        "act_third",
        "act_two_thirds",
        "ossuary_reveal",
        "ossuary_confrontation",
        "ossuary_phase_2",
        "ossuary_phase_3",
        "epilogue_paradise",
    ):
        assert bid in beats, f"Missing story beat {bid}"
        assert len(beats[bid].get("lines", [])) >= 1
    assert beats["ossuary_phase_2"]["death_sprite"] == "boss_mirror_ossuary_p2"
    assert beats["ossuary_phase_3"]["death_sprite"] == "boss_mirror_ossuary_p3"

    # 5-city campaign thresholds: 1/3 -> 2, 2/3 -> 4, all -> 5
    cities5 = ["lyon", "nyc", "london", "venice", "barcelona"]
    save = SaveState()
    save.completed_worlds = ["lyon"]
    assert compute_pending_story_beat(save, cities5) is None
    save.completed_worlds = ["lyon", "nyc"]
    assert compute_pending_story_beat(save, cities5) == "act_third"
    save.mark_story_seen("act_third")
    save.completed_worlds = ["lyon", "nyc", "london"]
    assert compute_pending_story_beat(save, cities5) is None
    save.completed_worlds = ["lyon", "nyc", "london", "venice"]
    assert compute_pending_story_beat(save, cities5) == "act_two_thirds"
    save.mark_story_seen("act_two_thirds")
    save.completed_worlds = list(cities5)
    save.unlocked_worlds = list(cities5) + ["mirror_ossuary"]
    assert compute_pending_story_beat(save, cities5) == "ossuary_reveal"
    save.mark_story_seen("ossuary_reveal")
    assert compute_pending_story_beat(save, cities5) is None
    save.completed_worlds.append("mirror_ossuary")
    assert compute_pending_story_beat(save, cities5) == "epilogue_paradise"

    # Persistence & reset_all
    restored = SaveState.from_dict(save.to_dict())
    assert restored.seen_story_beats == ["act_third", "act_two_thirds", "ossuary_reveal"]
    restored.reset_all()
    assert restored.seen_story_beats == []


def test_obstacle_alpha_bounds_tighten_hitboxes_and_preserve_visuals() -> None:
    worlds_data, weapons_data, upgrades_data = load_all_game_data()
    bounds = {
        "building": {"aspect": 1.0, "ox": 0.16, "oy": 0.08, "ow": 0.67, "oh": 0.86, "fx": 0.16, "fw": 0.67},
        "lake": {"aspect": 1.0, "ox": 0.05, "oy": 0.06, "ow": 0.90, "oh": 0.88, "fx": 0.05, "fw": 0.90},
        "tree": {"aspect": 1.0, "ox": 0.04, "oy": 0.05, "ow": 0.92, "oh": 0.90, "fx": 0.28, "fw": 0.45},
    }
    sim_raw = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1)
    sim_fit = WorldSim("lyon", worlds_data, weapons_data, upgrades_data, seed=1, obstacle_bounds=bounds)

    bldg = next(o for o in sim_fit.obstacles if o.id == "bldg_nw")
    assert bldg.w < bldg.vis_w
    assert bldg.x > bldg.vis_x

    lake = next(o for o in sim_fit.obstacles if o.id == "lake_center")
    assert lake.rx < lake.vis_rx
    assert lake.ry < lake.vis_ry
    # Shoreline collision pushes player outside the ellipse
    lx, _ = sim_fit._resolve_obstacles(lake.x + lake.rx * 0.5, lake.y, sim_fit.player.radius)
    assert abs(lx - lake.x) >= lake.rx

    # Wide building bar splits into separate buildings with a walkable corridor between them
    split_bldgs = sorted(
        (o for o in sim_fit.obstacles if o.sprite == "building" and "_" in o.id and o.id.split("_")[-1].isdigit()),
        key=lambda o: (o.vis_y, o.x),
    )
    assert len(split_bldgs) >= 2
    b1, b2 = split_bldgs[0], split_bldgs[1]
    assert b2.x - (b1.x + b1.w) > 20.0

    tree_raw = next(o for o in sim_raw.obstacles if o.id == "tree_1")
    tree_fit = next(o for o in sim_fit.obstacles if o.id == "tree_1")
    assert tree_fit.r < tree_raw.r










