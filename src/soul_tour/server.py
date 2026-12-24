"""Authoritative aiohttp HTTP + WebSocket LAN server for Soul Tour (1-4 players)."""

from __future__ import annotations

import asyncio
import json
import math
import socket
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from soul_tour.render.asset_bounds import scan_obstacle_alpha_bounds
from soul_tour.sim import DATA_DIR, FIXED_DT, PROJECT_ROOT, load_all_game_data, load_classes_data, load_story_data
from soul_tour.sim.save_state import (
    DEFAULT_KEYBINDS,
    DEFAULT_SAVE_PATH,
    MAX_CITY_COUNT,
    MIN_CITY_COUNT,
    VALID_CLASSES,
    VALID_DIFFICULTIES,
    SaveState,
    compute_pending_story_beat,
    load_save,
    write_save,
)
from soul_tour.sim.world_sim import MAX_PLAYERS, InputState, RunStatus, WorldSim

WEB_DIR: Path = Path(__file__).resolve().parent / "web"
ASSETS_DIR: Path = PROJECT_ROOT / "assets"


def scan_asset_manifest(assets_dir: Path) -> dict[str, dict[str, str]]:
    """Build `{category: {stem: '/assets/...'}}` recursively so assets can live in subfolders."""
    manifest: dict[str, dict[str, str]] = {}
    if not assets_dir.exists():
        return manifest
    for category in ("backgrounds", "frames", "icons", "obstacles", "spells", "sprites"):
        cat_dir = assets_dir / category
        mapping: dict[str, str] = {}
        if cat_dir.exists():
            for png in sorted(cat_dir.rglob("*.png")):
                rel = png.relative_to(assets_dir).as_posix()
                mapping[png.stem] = f"/assets/{rel}"
        manifest[category] = mapping
    return manifest


def detect_lan_ip() -> str:
    """Best-effort detection of the host machine's LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


class ClientSession:
    def __init__(self, player_id: str, name: str, ws: web.WebSocketResponse) -> None:
        self.player_id = player_id
        self.name = name
        self.ws = ws
        self.class_id: str | None = None
        self.inp = InputState()


class SoulTourServer:
    """Hosts the web client, static assets, and real-time authoritative simulation."""

    def __init__(
        self,
        save_path: Path = DEFAULT_SAVE_PATH,
        persist_save: bool = True,
        data_dir: Path | None = None,
        assets_dir: Path | None = None,
        dev_mode: bool = False,
        dev_unlock_all: bool = False,
        dev_god_mode: bool = False,
    ) -> None:
        self.worlds_data, self.weapons_data, self.upgrades_data = load_all_game_data(data_dir or DATA_DIR)
        self.classes_data = load_classes_data(data_dir or DATA_DIR)
        self.story_data = load_story_data(data_dir or DATA_DIR)
        self.assets_dir = assets_dir or ASSETS_DIR
        self.asset_manifest = scan_asset_manifest(self.assets_dir)
        self.obstacle_bounds = scan_obstacle_alpha_bounds(self.assets_dir / "obstacles")
        self.save_path = Path(save_path)
        self.persist_save = persist_save
        self.dev_mode: bool = bool(dev_mode or dev_unlock_all or dev_god_mode)
        self.dev_god_mode: bool = bool(dev_god_mode)
        self.save: SaveState = load_save(self.save_path) if persist_save else SaveState()
        if dev_unlock_all:
            self.save.unlock_all_dev(self._all_city_ids(include_all=True))

        self.state: str = "HUB"  # "HUB" | "WORLD_MAP" | "SETTINGS" | "RUN"
        self.active_story_beat: str | None = None
        self.paused: bool = False
        self.sim: WorldSim | None = None
        self.run_outcome_saved: bool = False
        self.active_world_id: str = "lyon"

        self.clients: dict[str, ClientSession] = {}
        self.host_id: str | None = None
        self._next_pid_num: int = 1
        self._sim_task: asyncio.Task[None] | None = None
        self._shutdown = False
        self.lan_url: str = "http://127.0.0.1:8000"

    def _save_if_enabled(self) -> None:
        if self.persist_save:
            write_save(self.save, self.save_path)

    def _alloc_player_id(self) -> str:
        # Always give p1 when lobby is empty so first browser tab is host
        used = set(self.clients.keys())
        for i in range(1, MAX_PLAYERS + 1):
            cand = f"p{i}"
            if cand not in used:
                return cand
        self._next_pid_num += 1
        return f"p{self._next_pid_num}"

    def _save_summary(self) -> dict[str, Any]:
        ordered = self._all_city_ids()
        next_world = self.save.next_purchasable_world(ordered)
        req_clear = self.save.required_completed_world(next_world, ordered) if next_world else None
        return {
            "lantern_souls": self.save.lantern_souls,
            "unlocked_worlds": list(self.save.unlocked_worlds),
            "completed_worlds": list(self.save.completed_worlds),
            "corpses": list(self.save.corpses.keys()),
            "next_unlock_world": next_world,
            "next_unlock_requires_clear": req_clear,
            "active_city_ids": ordered,
            "seen_story_beats": list(self.save.seen_story_beats),
            "active_story_beat": self.active_story_beat,
            "dev_mode": self.dev_mode,
            "dev_god_mode": self.dev_god_mode,
            "permanent_passives": dict(self.save.permanent_passives),
            "selected_class": self.save.selected_class,
            "total_runs": self.save.total_runs,
            "total_kills": self.save.total_kills,
            "settings": self.save.settings.to_dict(),
        }

    def _lobby_payload(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c.player_id,
                "name": c.name,
                "class_id": c.class_id,
                "is_host": c.player_id == self.host_id,
            }
            for c in self.clients.values()
        ]

    def _start_run(self, world_id: str = "lyon") -> None:
        corpse = self.save.corpses.get(world_id)
        self.active_world_id = world_id
        ordered = sorted(self.clients.values(), key=lambda c: (0 if c.player_id == self.host_id else 1, c.player_id))
        host_class = (ordered[0].class_id if ordered else None) or self.save.selected_class or "archer"
        self.sim = WorldSim(
            world_id=world_id,
            worlds_data=self.worlds_data,
            weapons_data=self.weapons_data,
            upgrades_data=self.upgrades_data,
            corpse_record=corpse,
            difficulty=self.save.settings.difficulty,
            initial_passives=self.save.permanent_passives,
            dev_god_mode=self.dev_god_mode,
            classes_data=self.classes_data,
            player_class=host_class,
            obstacle_bounds=self.obstacle_bounds,
        )
        # Attach connected co-op clients to the new simulation
        if ordered:
            host_client = ordered[0]
            # Map first client to default p1
            if host_client.player_id != "p1":
                p1 = self.sim.players.pop("p1")
                p1.player_id = host_client.player_id
                p1.name = host_client.name
                self.sim.players[host_client.player_id] = p1
                self.sim.player = p1
            else:
                self.sim.player.name = host_client.name
            for extra in ordered[1:]:
                self.sim.add_player(extra.player_id, extra.name, class_id=extra.class_id or "archer")

        self.run_outcome_saved = False
        self.paused = False
        self.state = "RUN"
        self.save.total_runs += 1
        self._save_if_enabled()

    def _all_city_ids(self, include_all: bool = False) -> list[str]:
        cities = [
            (int(w.get("unlock_cost", 0)), idx, str(w["id"]))
            for idx, w in enumerate(self.worlds_data.get("worlds", []))
            if not w.get("hidden") and not w.get("off_map")
        ]
        cities.sort(key=lambda item: (item[0], item[1]))
        ordered = [cid for _, _, cid in cities]
        if include_all:
            return ordered
        limit = max(MIN_CITY_COUNT, min(MAX_CITY_COUNT, int(self.save.settings.city_count)))
        return ordered[:limit]

    def _check_auto_story_beats(self) -> None:
        if self.active_story_beat is None and self.state in ("HUB", "WORLD_MAP"):
            pending = compute_pending_story_beat(self.save, self._all_city_ids())
            if pending is not None:
                self.active_story_beat = pending

    def _persist_run_outcome(self) -> None:
        if self.sim is None or self.run_outcome_saved:
            return
        if self.sim.status == RunStatus.VICTORY:
            reward = self.sim.victory_souls_reward + max(0, self.sim.player.souls)
            self.save.mark_world_completed(self.sim.world_id, reward, unlocks_next=None)
            self.save.merge_passives(self.sim.player.passives)
            self.save.check_secret_unlocks(self._all_city_ids())
            self.save.corpses.pop(self.sim.world_id, None)
            self.save.total_kills += sum(p.kills for p in self.sim.players.values())
            if self.sim.world_id == "mirror_ossuary" and "epilogue_paradise" not in self.save.seen_story_beats:
                self.active_story_beat = "epilogue_paradise"
            self._save_if_enabled()
            self.run_outcome_saved = True
        elif self.sim.status == RunStatus.DEFEAT:
            self.save.lantern_souls += max(0, self.sim.player.souls // 2)
            self.save.merge_passives(self.sim.player.passives)
            self.save.corpses[self.sim.world_id] = self.sim.build_corpse_record()
            self.save.total_kills += sum(p.kills for p in self.sim.players.values())
            self._save_if_enabled()
            self.run_outcome_saved = True

    def _build_snapshot_for_client(self, client: ClientSession, events: list[str]) -> dict[str, Any]:
        base: dict[str, Any] = {
            "type": "state",
            "screen": self.state,
            "you_id": client.player_id,
            "you_class": client.class_id,
            "is_host": client.player_id == self.host_id,
            "lan_url": self.lan_url,
            "max_players": MAX_PLAYERS,
            "lobby": self._lobby_payload(),
            "save": self._save_summary(),
            "events": events,
        }
        if self.sim is not None and self.state == "RUN":
            sim = self.sim
            you_player = sim.players.get(client.player_id)
            you_cards = [asdict(c) for c in (you_player.pending_cards if you_player else [])]
            boss = sim.get_boss()
            base["run"] = {
                "world_id": sim.world_id,
                "status": sim.status.value,
                "tick": sim.tick,
                "elapsed": round(sim.elapsed, 2),
                "arena_w": sim.arena_w,
                "arena_h": sim.arena_h,
                "tile_size": sim.tile_size,
                "border_tiles": sim.border_tiles,
                "border_margin": sim.border_margin,
                "playable_area": sim.playable_area,
                "decorations": sim.decorations,
                "palette": list(sim.world_cfg.get("palette") or ["#224434", "#5ad49a", "#3a4250", "#fde68a"]),
                "lake": sim.lake,
                "boss_level": sim.boss_level,
                "boss_spawned": sim.boss_spawned,
                "boss_defeated": sim.boss_defeated,
                "boss_death": sim.boss_death_info,
                "victory_souls_reward": sim.victory_souls_reward,
                "world_tier": sim.world_tier,
                "difficulty": sim.difficulty,
                "is_multi": len(sim.players) > 1,
                "team_level": sim.player.level,
                "team_xp": sim.player.xp,
                "team_xp_next": sim.player.xp_next,
                "team_souls": sim.player.souls,
                "team_kills": sim.player.kills,
                "toast": sim.toast_message,
                "you_cards": you_cards,
                "you_pending_levels": you_player.pending_level_ups if you_player else 0,
                "boss": (
                    {
                        "name": boss.name,
                        "hp": round(boss.hp, 1),
                        "max_hp": round(boss.max_hp, 1),
                        "phase": boss.boss_phase,
                        "max_phases": boss.boss_max_phases,
                    }
                    if boss is not None
                    else None
                ),
                "hazards": [
                    {
                        "id": hz.id,
                        "kind": hz.kind,
                        "x": round(hz.x, 1),
                        "y": round(hz.y, 1),
                        "radius": round(hz.radius, 1),
                        "progress": round(min(1.0, hz.age / max(0.05, hz.delay)), 3),
                        "color": hz.color,
                    }
                    for hz in sim.hazards
                ],
                "players": [
                    {
                        "id": p.player_id,
                        "name": p.name,
                        "class_id": p.class_id,
                        "color": p.color,
                        "x": round(p.x, 1),
                        "y": round(p.y, 1),
                        "radius": p.radius,
                        "facing_x": round(p.facing_x, 3),
                        "facing_y": round(p.facing_y, 3),
                        "hp": round(p.hp, 1),
                        "max_hp": round(p.max_hp, 1),
                        "alive": p.alive,
                        "respawn_timer": round(p.respawn_timer, 1),
                        "hurt_flash": p.hurt_flash > 0.0,
                        "invuln": p.invuln_timer > 0.0,
                        "dash_cd": round(p.dash_cooldown, 2),
                        "dash_cd_max": round(p.dash_cooldown_max, 2),
                        "dashing": p.dash_timer > 0.0,
                        "stunned": p.stun_timer > 0.0,
                        "knockup_arc": (
                            round(math.sin(math.pi * (p.knockup_timer / p.knockup_duration)), 3)
                            if p.knockup_timer > 0.0 and p.knockup_duration > 0.0
                            else 0.0
                        ),
                        "damage_mult": round(p.damage_mult, 2),
                        "passives": dict(p.passives),
                        "god_mode": p.god_mode,
                        "walk_time": round(p.walk_time, 2),
                        "weapons": dict(p.weapons),
                    }
                    for p in sim.players.values()
                ],
                "enemies": [
                    {
                        "id": e.id,
                        "type": e.enemy_type,
                        "x": round(e.x, 1),
                        "y": round(e.y, 1),
                        "radius": e.radius,
                        "hp": round(e.hp, 1),
                        "max_hp": round(e.max_hp, 1),
                        "is_boss": e.is_boss,
                        "phase": e.boss_phase,
                        "hit_flash": e.hit_flash > 0.0,
                        "anim_time": round(e.anim_time, 2),
                    }
                    for e in sim.enemies
                ],
                "slashes": [
                    {
                        "x": round(s.x, 1),
                        "y": round(s.y, 1),
                        "angle": round(s.angle, 3),
                        "arc_rad": round(s.arc_rad, 3),
                        "range": round(s.range, 1),
                        "color": s.color,
                        "weapon_id": s.weapon_id,
                    }
                    for s in sim.slashes
                ],
                "projectiles": [
                    {
                        "x": round(pr.x, 1),
                        "y": round(pr.y, 1),
                        "vx": round(pr.vx, 1),
                        "vy": round(pr.vy, 1),
                        "radius": pr.radius,
                        "kind": pr.kind,
                        "weapon_id": pr.weapon_id,
                        "friendly": pr.friendly,
                        "color": pr.color,
                    }
                    for pr in sim.projectiles
                ],
                "effects": [
                    {
                        "kind": fx.kind,
                        "weapon_id": fx.weapon_id,
                        "x": round(fx.x, 1),
                        "y": round(fx.y, 1),
                        "radius": round(fx.radius, 1),
                        "color": fx.color,
                    }
                    for fx in sim.effects
                ],
                "souls": [
                    {
                        "x": round(o.x, 1),
                        "y": round(o.y, 1),
                        "age": round(o.age, 2),
                    }
                    for o in sim.soul_orbs
                ],
                "chests": [
                    {
                        "id": ch.id,
                        "x": round(ch.x, 1),
                        "y": round(ch.y, 1),
                    }
                    for ch in sim.chests
                ],
                "corpse": (
                    {
                        "x": round(sim.corpse.x, 1),
                        "y": round(sim.corpse.y, 1),
                    }
                    if sim.corpse is not None and not sim.corpse.recovered
                    else None
                ),
                "obstacles": [
                    {
                        "id": o.id,
                        "shape": o.shape,
                        "sprite": o.sprite,
                        "x": o.x,
                        "y": o.y,
                        "w": o.w,
                        "h": o.h,
                        "r": o.r,
                        "rx": o.rx,
                        "ry": o.ry,
                        "vis_x": o.vis_x,
                        "vis_y": o.vis_y,
                        "vis_w": o.vis_w,
                        "vis_h": o.vis_h,
                        "vis_rx": o.vis_rx,
                        "vis_ry": o.vis_ry,
                        "blocks_projectiles": o.blocks_projectiles,
                        "color": o.color,
                    }
                    for o in sim.obstacles
                ],
            }
        return base

    async def broadcast(self, events: list[str] | None = None) -> None:
        ev = events or []
        dead: list[str] = []
        for pid, client in list(self.clients.items()):
            if client.ws.closed:
                dead.append(pid)
                continue
            payload = self._build_snapshot_for_client(client, ev)
            try:
                await client.ws.send_str(json.dumps(payload, separators=(",", ":")))
            except Exception:
                dead.append(pid)
        for pid in dead:
            self._disconnect_client(pid)

    def _disconnect_client(self, pid: str) -> None:
        self.clients.pop(pid, None)
        if self.sim is not None and pid in self.sim.players and len(self.sim.players) > 1:
            self.sim.remove_player(pid)
        if self.host_id == pid:
            self.host_id = next(iter(self.clients.keys()), None)

    async def _sim_loop(self) -> None:
        last = time.monotonic()
        acc = 0.0
        bcast_acc = 0.0
        pending_events: list[str] = []
        try:
            while not self._shutdown:
                await asyncio.sleep(1.0 / 60.0)
                now = time.monotonic()
                dt = max(0.0, min(0.05, now - last))
                last = now
                acc += dt
                bcast_acc += dt

                if self.state == "RUN" and self.sim is not None:
                    if (self.paused and len(self.clients) <= 1) or self.active_story_beat is not None:
                        acc = 0.0
                    else:
                        inputs = {pid: c.inp for pid, c in self.clients.items()}
                        while acc >= FIXED_DT:
                            self.sim.step_fixed(inputs, FIXED_DT)
                            for c in self.clients.values():
                                c.inp.dash = False
                            acc -= FIXED_DT
                        ev = self.sim.consume_events()
                        pending_events.extend(ev)
                        if self.sim.world_id == "mirror_ossuary":
                            if "boss_phase_2" in ev:
                                self.active_story_beat = "ossuary_phase_2"
                            elif "boss_phase_3" in ev:
                                self.active_story_beat = "ossuary_phase_3"
                        self._persist_run_outcome()
                else:
                    acc = 0.0

                if bcast_acc >= (1.0 / 30.0):
                    bcast_acc = 0.0
                    if self.clients:
                        await self.broadcast(pending_events)
                    pending_events = []
        except asyncio.CancelledError:
            return

    async def _handle_message(self, client: ClientSession, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return
        mtype = msg.get("type")
        is_host = client.player_id == self.host_id

        if mtype == "join":
            name = str(msg.get("name", "")).strip()
            if name:
                client.name = name[:18]
                if self.sim is not None and client.player_id in self.sim.players:
                    self.sim.players[client.player_id].name = client.name
            await self.broadcast()
            return

        if mtype == "select_class":
            cid = str(msg.get("class_id", "")).lower()
            if cid in VALID_CLASSES:
                client.class_id = cid
                if is_host:
                    self.save.selected_class = cid
                    self._save_if_enabled()
                await self.broadcast(["card_select"])
            return

        if mtype == "dash":
            client.inp.dash = True
            return

        if mtype == "input":
            client.inp = InputState(
                move_x=float(msg.get("move_x", 0.0)),
                move_y=float(msg.get("move_y", 0.0)),
                aim_x=float(msg["aim_x"]) if msg.get("aim_x") is not None else None,
                aim_y=float(msg["aim_y"]) if msg.get("aim_y") is not None else None,
                dash=bool(msg.get("dash", False)) or client.inp.dash,
            )
            return

        if mtype == "select_card" and self.sim is not None:
            idx = int(msg.get("index", -1))
            self.sim.select_upgrade(idx, player_id=client.player_id)
            events = self.sim.consume_events()
            await self.broadcast(events)
            return

        if mtype == "action" and is_host:
            action = msg.get("action")
            if action == "set_screen":
                target = str(msg.get("screen", "HUB"))
                if target in ("HUB", "WORLD_MAP", "SETTINGS"):
                    self.paused = False
                    self.state = target
                    self._check_auto_story_beats()
            elif action == "play_intro":
                self.active_story_beat = "intro"
            elif action == "complete_story_beat":
                beat_id = str(msg.get("beat_id") or self.active_story_beat or "")
                if beat_id and beat_id not in ("ossuary_phase_2", "ossuary_phase_3"):
                    self.save.mark_story_seen(beat_id)
                    self._save_if_enabled()
                self.active_story_beat = None
                if beat_id == "intro":
                    self.state = "WORLD_MAP"
                    self._check_auto_story_beats()
                elif beat_id == "ossuary_confrontation":
                    self._start_run("mirror_ossuary")
                elif beat_id == "epilogue_paradise":
                    self.state = "HUB"
                elif beat_id not in ("ossuary_phase_2", "ossuary_phase_3"):
                    self._check_auto_story_beats()
            elif action == "set_pause":
                if self.state == "RUN":
                    self.paused = bool(msg.get("paused", False))
            elif action == "start_run":
                world_id = str(msg.get("world_id", "lyon"))
                if world_id in self.save.unlocked_worlds:
                    if world_id == "mirror_ossuary" and "ossuary_confrontation" not in self.save.seen_story_beats:
                        self.active_story_beat = "ossuary_confrontation"
                    else:
                        self._start_run(world_id)
            elif action == "buy_world":
                world_id = str(msg.get("world_id", ""))
                target_cfg = next((w for w in self.worlds_data.get("worlds", []) if w.get("id") == world_id), None)
                if target_cfg and target_cfg.get("unlock_condition") != "unlock_all_cities":
                    cost = int(target_cfg.get("unlock_cost", 0))
                    purchased, secret_unlocked = self.save.purchase_world(world_id, cost, self._all_city_ids())
                    if purchased:
                        self._save_if_enabled()
                        await self.broadcast(["level_up" if secret_unlocked else "card_select"])
                        return
            elif action == "dev_unlock_all" and self.dev_mode:
                self.save.unlock_all_dev(self._all_city_ids(include_all=True))
                await self.broadcast(["level_up"])
                return
            elif action == "dev_toggle_god" and self.dev_mode:
                self.dev_god_mode = not self.dev_god_mode
                if self.sim is not None:
                    self.sim.set_god_mode(self.dev_god_mode)
                await self.broadcast(["level_up" if self.dev_god_mode else "card_select"])
                return
            elif action == "exit_run":
                if self.sim is not None:
                    self.save.merge_passives(self.sim.player.passives)
                    self._save_if_enabled()
                self.paused = False
                self.state = "WORLD_MAP"
                self._check_auto_story_beats()
            elif action == "replay":
                self._start_run(self.active_world_id)
            elif action == "reset_save":
                self.save.reset_all()
                self.dev_god_mode = False
                self.active_story_beat = None
                self.sim = None
                self.paused = False
                self.state = "HUB"
                for c in self.clients.values():
                    c.class_id = None
                self._save_if_enabled()
                await self.broadcast()
                return
            elif action == "update_settings":
                diff = str(msg.get("difficulty", self.save.settings.difficulty)).lower()
                if diff in VALID_DIFFICULTIES:
                    self.save.settings.difficulty = diff
                if "city_count" in msg:
                    try:
                        n = int(msg["city_count"])
                    except (TypeError, ValueError):
                        n = MAX_CITY_COUNT
                    self.save.settings.city_count = max(MIN_CITY_COUNT, min(MAX_CITY_COUNT, n))
                    self.save.check_secret_unlocks(self._all_city_ids())
                if "music_volume" in msg:
                    self.save.settings.music_volume = max(0.0, min(1.0, float(msg["music_volume"])))
                if "sfx_volume" in msg:
                    self.save.settings.sfx_volume = max(0.0, min(1.0, float(msg["sfx_volume"])))
                kb = msg.get("keybinds")
                if isinstance(kb, dict):
                    for k in DEFAULT_KEYBINDS:
                        if isinstance(kb.get(k), str) and kb[k].strip():
                            self.save.settings.keybinds[k] = kb[k].strip().lower()
                self._save_if_enabled()
            await self.broadcast()

    async def handle_index(self, _request: web.Request) -> web.Response:
        return web.FileResponse(WEB_DIR / "index.html")

    async def handle_bootstrap(self, _request: web.Request) -> web.Response:
        return web.json_response(
            {
                "worlds": self.worlds_data,
                "weapons": self.weapons_data,
                "upgrades": self.upgrades_data,
                "classes": self.classes_data,
                "story": self.story_data,
                "asset_manifest": self.asset_manifest,
                "save": self._save_summary(),
                "lan_url": self.lan_url,
                "max_players": MAX_PLAYERS,
            }
        )

    async def handle_ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20.0)
        await ws.prepare(request)

        if len(self.clients) >= MAX_PLAYERS:
            await ws.send_str(json.dumps({"type": "error", "message": "Salon complet (4 joueurs max)."}))
            await ws.close()
            return ws

        pid = self._alloc_player_id()
        client = ClientSession(player_id=pid, name=f"Passeur {pid[1:]}", ws=ws)
        self.clients[pid] = client
        if self.host_id is None:
            self.host_id = pid
            client.class_id = self.save.selected_class
        if self.sim is not None and self.state == "RUN" and pid not in self.sim.players:
            try:
                self.sim.add_player(pid, client.name, class_id=client.class_id or "archer")
            except ValueError:
                pass

        await self.broadcast()

        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    await self._handle_message(client, msg.data)
                elif msg.type == WSMsgType.ERROR:
                    break
        finally:
            self._disconnect_client(pid)
            await self.broadcast()

        return ws

    async def _on_startup(self, _app: web.Application) -> None:
        self._shutdown = False
        self._sim_task = asyncio.create_task(self._sim_loop())

    async def _on_cleanup(self, _app: web.Application) -> None:
        self._shutdown = True
        if self._sim_task is not None:
            self._sim_task.cancel()
            try:
                await self._sim_task
            except asyncio.CancelledError:
                pass
        for client in list(self.clients.values()):
            if not client.ws.closed:
                await client.ws.close()

    def build_app(self) -> web.Application:
        @web.middleware
        async def no_cache_assets(request: web.Request, handler):
            resp = await handler(request)
            if request.path == "/" or request.path.startswith(("/assets/", "/static/")):
                resp.headers["Cache-Control"] = "no-store, max-age=0"
            return resp

        app = web.Application(middlewares=[no_cache_assets])
        app.router.add_get("/", self.handle_index)
        app.router.add_get("/api/bootstrap", self.handle_bootstrap)
        app.router.add_get("/ws", self.handle_ws)
        app.router.add_static("/static/", WEB_DIR, show_index=False)
        if self.assets_dir.exists():
            app.router.add_static("/assets/", self.assets_dir, show_index=False)
        app.on_startup.append(self._on_startup)
        app.on_cleanup.append(self._on_cleanup)
        return app
