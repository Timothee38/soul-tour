"""Main entry point and native HD (1080p/4K) game loop for Soul Tour."""

from __future__ import annotations

import argparse
import ctypes
import math
import os
import sys
from pathlib import Path

import pygame

from soul_tour.render import ARENA_TEX_SCALE
from soul_tour.render.audio import AudioManager
from soul_tour.render.hud import HudRenderer
from soul_tour.render.settings_view import SettingsView
from soul_tour.render.sprites import SpriteBank, build_lyon_arena_surface, hex_color
from soul_tour.render.transitions import TransitionManager
from soul_tour.render.world_map import HubView, WorldMapView
from soul_tour.sim import FIXED_DT, load_all_game_data
from soul_tour.sim.save_state import DEFAULT_KEYBINDS, DEFAULT_SAVE_PATH, SaveState, load_save, write_save
from soul_tour.sim.world_sim import InputState, RunStatus, WorldSim

_IGNORED_REBIND_KEYS = {
    pygame.K_LSHIFT,
    pygame.K_RSHIFT,
    pygame.K_LCTRL,
    pygame.K_RCTRL,
    pygame.K_LALT,
    pygame.K_RALT,
    pygame.K_LMETA,
    pygame.K_RMETA,
}


def _enable_windows_dpi_awareness() -> None:
    """Prevent Windows display scaling blur on 1080p/4K monitors."""
    if sys.platform != "win32" or os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _pick_initial_window_size() -> tuple[int, int]:
    """Choose a crisp HD window size that fits the user's desktop."""
    if os.environ.get("SDL_VIDEODRIVER") == "dummy":
        return (1280, 720)
    try:
        sizes = pygame.display.get_desktop_sizes()
        if sizes:
            desk_w, desk_h = sizes[0]
            if desk_w >= 1920 and desk_h >= 1080:
                return (1920, 1080)
            return (max(1280, min(1920, desk_w - 80)), max(720, min(1080, desk_h - 100)))
    except pygame.error:
        pass
    return (1600, 900)


class SoulTourApp:
    """Manages native HD display, state transitions, mouse aiming, and persistence."""

    def __init__(self, save_path: Path = DEFAULT_SAVE_PATH) -> None:
        _enable_windows_dpi_awareness()
        pygame.init()
        pygame.display.set_caption("Soul Tour — MVP V1")
        self._windowed_size = _pick_initial_window_size()
        self._fullscreen = False
        self.screen = pygame.display.set_mode(self._windowed_size, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()

        self.worlds_data, self.weapons_data, self.upgrades_data = load_all_game_data()
        self.save_path = save_path
        self.save: SaveState = load_save(self.save_path)

        self.sprites = SpriteBank()
        self.audio = AudioManager()
        self.audio.set_music_volume(self.save.settings.music_volume)
        self.audio.set_sfx_volume(self.save.settings.sfx_volume)
        self.hud = HudRenderer(self.sprites)
        self.hub_view = HubView(
            self.worlds_data.get("hub", {}),
            bg_override=self.sprites.load_background_if_exists("hub_bg"),
        )
        self.map_view = WorldMapView(
            self.worlds_data,
            bg_override=self.sprites.load_background_if_exists("world_map_bg"),
        )
        self.settings_view = SettingsView()
        self.transition = TransitionManager()
        self.arena_surfaces: dict[str, pygame.Surface] = {}
        self._hud_frame: pygame.Surface | None = self.sprites.load_frame_if_exists("hud_frame")

        self.state: str = "HUB"  # "HUB" | "WORLD_MAP" | "SETTINGS" | "RUN"
        self._settings_return_state: str = "HUB"
        self._rebinding_action: str | None = None
        self.audio.play_music("hub")
        self.sim: WorldSim | None = None
        self.run_outcome_saved: bool = False
        self.time_s: float = 0.0
        self.running: bool = True

        # Cached interactive rects (native screen coordinates)
        self._hub_rects: dict[str, pygame.Rect] = {}
        self._map_nodes: dict[str, pygame.Rect] = {}
        self._map_buttons: dict[str, pygame.Rect] = {}
        self._settings_rects: dict[str, pygame.Rect] = {}
        self._card_rects: list[pygame.Rect] = []
        self._end_rects: dict[str, pygame.Rect] = {}

        # Last camera parameters for accurate screen -> world mouse aiming
        self._last_cam_x: float = 0.0
        self._last_cam_y: float = 0.0
        self._last_zoom: float = 3.0

    def _toggle_fullscreen(self) -> None:
        self._fullscreen = not self._fullscreen
        if self._fullscreen:
            self._windowed_size = self.screen.get_size()
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(self._windowed_size, pygame.RESIZABLE)

    def _camera_params(self, sim: WorldSim) -> tuple[float, float, float, float, float]:
        sw, sh = self.screen.get_size()
        zoom = max(1.5, sh / 340.0)
        view_w = sw / zoom
        view_h = sh / zoom
        if view_w >= sim.arena_w:
            cam_x = (sim.arena_w - view_w) * 0.5
        else:
            cam_x = max(0.0, min(sim.arena_w - view_w, sim.player.x - view_w * 0.5))
        if view_h >= sim.arena_h:
            cam_y = (sim.arena_h - view_h) * 0.5
        else:
            cam_y = max(0.0, min(sim.arena_h - view_h, sim.player.y - view_h * 0.5))
        return (cam_x, cam_y, view_w, view_h, zoom)

    def _get_arena_surface(self, world_id: str, world_cfg: dict) -> pygame.Surface:
        surf = self.arena_surfaces.get(world_id)
        if surf is None:
            custom_bg = self.sprites.load_background_if_exists(f"{world_id}_arena")
            if custom_bg is not None:
                base_w, base_h = map(int, world_cfg.get("arena_size", [1600, 1200]))
                target_size = (base_w * ARENA_TEX_SCALE, base_h * ARENA_TEX_SCALE)
                surf = (
                    custom_bg
                    if custom_bg.get_size() == target_size
                    else pygame.transform.smoothscale(custom_bg, target_size)
                )
            else:
                surf = build_lyon_arena_surface(world_cfg, scale=ARENA_TEX_SCALE)
            border_frame = self.sprites.load_frame_if_exists(f"{world_id}_border") or self.sprites.load_frame_if_exists("arena_border")
            if border_frame is not None:
                surf.blit(pygame.transform.smoothscale(border_frame, surf.get_size()), (0, 0))
            self.arena_surfaces[world_id] = surf
        return surf

    def _set_state(self, new_state: str, music_track: str | None = None) -> None:
        self.state = new_state
        if music_track:
            self.audio.play_music(music_track)
        elif new_state in ("HUB", "WORLD_MAP", "SETTINGS"):
            self.audio.play_music("hub")

    def _player_screen_pos(self) -> tuple[int, int]:
        sw, sh = self.screen.get_size()
        if self.sim is None:
            return (sw // 2, sh // 2)
        cam_x, cam_y, _, _, zoom = self._camera_params(self.sim)
        return (int((self.sim.player.x - cam_x) * zoom), int((self.sim.player.y - cam_y) * zoom))

    def _transition_to(
        self,
        kind: str,
        target_state: str,
        music_track: str | None = None,
        focus_pos: tuple[int, int] | None = None,
    ) -> None:
        snap = self.screen if kind == "map_zoom" else None
        self.transition.start(
            kind=kind,
            on_midpoint=lambda: self._set_state(target_state, music_track=music_track),
            snapshot=snap,
            focus_pos=focus_pos,
        )

    def _launch_run_with_zoom(self, world_id: str = "lyon") -> None:
        node_rect = self._map_nodes.get(world_id)
        focus = node_rect.center if node_rect is not None else (self.screen.get_width() // 2, self.screen.get_height() // 2)
        self.transition.start(
            kind="map_zoom",
            on_midpoint=lambda: self.start_run(world_id),
            snapshot=self.screen,
            focus_pos=focus,
        )

    def _exit_run_with_iris(self, replay: bool = False) -> None:
        focus = self._player_screen_pos()
        if replay and self.sim is not None:
            wid = self.sim.world_id
            self.transition.start(
                kind="iris",
                on_midpoint=lambda: self.start_run(wid),
                focus_pos=focus,
            )
        else:
            self.transition.start(
                kind="iris",
                on_midpoint=lambda: self._set_state("WORLD_MAP"),
                focus_pos=focus,
            )

    def _open_settings(self, return_to: str) -> None:
        self._settings_return_state = return_to
        self._rebinding_action = None
        self._transition_to("fade", "SETTINGS")

    def _key_code(self, action: str, fallback: int) -> int:
        key_name = self.save.settings.keybinds.get(action, DEFAULT_KEYBINDS.get(action, ""))
        if not key_name:
            return fallback
        try:
            return pygame.key.key_code(key_name)
        except ValueError:
            return fallback

    def _apply_volume_change(self, target: str, new_value: float) -> None:
        clamped = round(max(0.0, min(1.0, new_value)), 2)
        if target == "music":
            self.save.settings.music_volume = clamped
            self.audio.set_music_volume(clamped)
        else:
            self.save.settings.sfx_volume = clamped
            self.audio.set_sfx_volume(clamped)
        write_save(self.save, self.save_path)

    def start_run(self, world_id: str = "lyon") -> None:
        corpse = self.save.corpses.get(world_id)
        self.sim = WorldSim(
            world_id=world_id,
            worlds_data=self.worlds_data,
            weapons_data=self.weapons_data,
            upgrades_data=self.upgrades_data,
            corpse_record=corpse,
            difficulty=self.save.settings.difficulty,
        )
        self.run_outcome_saved = False
        self._set_state("RUN", music_track=world_id)
        self.save.total_runs += 1
        write_save(self.save, self.save_path)

    def _card_index_from_key(self, event: pygame.event.Event) -> int | None:
        if event.key in (pygame.K_1, pygame.K_KP1) or event.scancode == pygame.KSCAN_1:
            return 0
        if event.key in (pygame.K_2, pygame.K_KP2) or event.scancode == pygame.KSCAN_2:
            return 1
        if event.key in (pygame.K_3, pygame.K_KP3) or event.scancode == pygame.KSCAN_3:
            return 2
        return None

    def _read_input(self, sim: WorldSim) -> InputState:
        keys = pygame.key.get_pressed()
        k_up = self._key_code("up", pygame.K_z)
        k_down = self._key_code("down", pygame.K_s)
        k_left = self._key_code("left", pygame.K_q)
        k_right = self._key_code("right", pygame.K_d)
        mx = 0.0
        my = 0.0
        if keys[k_right] or keys[pygame.K_RIGHT]:
            mx += 1.0
        if keys[k_left] or keys[pygame.K_LEFT]:
            mx -= 1.0
        if keys[k_down] or keys[pygame.K_DOWN]:
            my += 1.0
        if keys[k_up] or keys[pygame.K_UP]:
            my -= 1.0

        cam_x, cam_y, _, _, zoom = self._camera_params(sim)
        self._last_cam_x, self._last_cam_y, self._last_zoom = cam_x, cam_y, zoom
        mouse_x, mouse_y = pygame.mouse.get_pos()
        aim_x = cam_x + mouse_x / zoom
        aim_y = cam_y + mouse_y / zoom
        return InputState(move_x=mx, move_y=my, aim_x=aim_x, aim_y=aim_y)

    def _persist_run_outcome(self) -> None:
        if self.sim is None or self.run_outcome_saved:
            return
        if self.sim.status == RunStatus.VICTORY:
            unlocks = self.sim.world_cfg.get("unlocks_next")
            self.save.mark_world_completed(self.sim.world_id, self.sim.victory_souls_reward, unlocks)
            self.save.corpses.pop(self.sim.world_id, None)
            self.save.total_kills += self.sim.player.kills
            write_save(self.save, self.save_path)
            self.run_outcome_saved = True
        elif self.sim.status == RunStatus.DEFEAT:
            self.save.corpses[self.sim.world_id] = self.sim.build_corpse_record()
            self.save.total_kills += self.sim.player.kills
            write_save(self.save, self.save_path)
            self.run_outcome_saved = True

    def _handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return

        if event.type == pygame.KEYDOWN:
            if self.state == "SETTINGS" and self._rebinding_action is not None:
                if event.key == pygame.K_ESCAPE:
                    self._rebinding_action = None
                elif event.key not in _IGNORED_REBIND_KEYS:
                    key_name = pygame.key.name(event.key).strip().lower()
                    if key_name:
                        self.save.settings.keybinds[self._rebinding_action] = key_name
                        write_save(self.save, self.save_path)
                    self._rebinding_action = None
                return

            if event.key == self._key_code("fullscreen", pygame.K_F11):
                self._toggle_fullscreen()
                return
            if event.key == self._key_code("mute", pygame.K_m):
                self.audio.toggle_mute()
                return
            if self.transition.blocking_input:
                return

            if self.state == "HUB":
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._transition_to("fade", "WORLD_MAP")
                elif event.key == pygame.K_SPACE:
                    self.hub_view.advance_dialogue()
                elif event.key == pygame.K_ESCAPE:
                    self.running = False
            elif self.state == "WORLD_MAP":
                if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self._launch_run_with_zoom("lyon")
                elif event.key == pygame.K_ESCAPE:
                    self._transition_to("fade", "HUB")
            elif self.state == "SETTINGS":
                if event.key == pygame.K_ESCAPE:
                    self._transition_to("fade", self._settings_return_state)
            elif self.state == "RUN" and self.sim is not None:
                if self.sim.status == RunStatus.LEVEL_UP:
                    idx = self._card_index_from_key(event)
                    if idx is not None:
                        self.sim.select_upgrade(idx)
                elif self.sim.status in (RunStatus.VICTORY, RunStatus.DEFEAT):
                    if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_r):
                        self._exit_run_with_iris(replay=True)
                    elif event.key == pygame.K_ESCAPE:
                        self._exit_run_with_iris(replay=False)
                else:
                    if event.key == pygame.K_ESCAPE:
                        self._exit_run_with_iris(replay=False)

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.transition.blocking_input:
                return
            pos = event.pos
            if self.state == "HUB":
                if self._hub_rects.get("open_map") and self._hub_rects["open_map"].collidepoint(pos):
                    self._transition_to("fade", "WORLD_MAP")
                elif self._hub_rects.get("settings") and self._hub_rects["settings"].collidepoint(pos):
                    self._open_settings("HUB")
                elif self._hub_rects.get("dialogue") and self._hub_rects["dialogue"].collidepoint(pos):
                    self.hub_view.advance_dialogue()
            elif self.state == "WORLD_MAP":
                if self._map_buttons.get("back") and self._map_buttons["back"].collidepoint(pos):
                    self._transition_to("fade", "HUB")
                elif self._map_buttons.get("settings") and self._map_buttons["settings"].collidepoint(pos):
                    self._open_settings("WORLD_MAP")
                else:
                    for world in self.worlds_data.get("worlds", []):
                        wid = world["id"]
                        rect = self._map_nodes.get(wid)
                        if rect and rect.collidepoint(pos) and world.get("playable") and wid in self.save.unlocked_worlds:
                            self._launch_run_with_zoom(wid)
                            break
            elif self.state == "SETTINGS":
                self._handle_settings_click(pos)
            elif self.state == "RUN" and self.sim is not None:
                if self.sim.status == RunStatus.LEVEL_UP:
                    for idx, rect in enumerate(self._card_rects):
                        if rect.collidepoint(pos):
                            self.sim.select_upgrade(idx)
                            break
                elif self.sim.status in (RunStatus.VICTORY, RunStatus.DEFEAT):
                    if self._end_rects.get("retry") and self._end_rects["retry"].collidepoint(pos):
                        self._exit_run_with_iris(replay=True)
                    elif self._end_rects.get("map") and self._end_rects["map"].collidepoint(pos):
                        self._exit_run_with_iris(replay=False)

    def _handle_settings_click(self, pos: tuple[int, int]) -> None:
        r = self._settings_rects
        # Audio volume sliders & -/+ buttons
        for target, current in (("music", self.save.settings.music_volume), ("sfx", self.save.settings.sfx_volume)):
            if r.get(f"{target}_minus") and r[f"{target}_minus"].collidepoint(pos):
                self._apply_volume_change(target, current - 0.10)
                return
            if r.get(f"{target}_plus") and r[f"{target}_plus"].collidepoint(pos):
                self._apply_volume_change(target, current + 0.10)
                return
            bar = r.get(f"{target}_bar")
            if bar and bar.inflate(16, 22).collidepoint(pos) and bar.width > 0:
                ratio = (pos[0] - bar.x) / bar.width
                self._apply_volume_change(target, ratio)
                return

        # Difficulty buttons
        for diff_id in ("easy", "medium", "hard"):
            drect = r.get(f"diff_{diff_id}")
            if drect and drect.collidepoint(pos):
                self.save.settings.difficulty = diff_id
                write_save(self.save, self.save_path)
                return

        # Keybind rows & reset
        if r.get("reset_keys") and r["reset_keys"].collidepoint(pos):
            self.save.settings.keybinds = dict(DEFAULT_KEYBINDS)
            self._rebinding_action = None
            write_save(self.save, self.save_path)
            return

        for action in DEFAULT_KEYBINDS:
            krect = r.get(f"bind_{action}")
            if krect and krect.collidepoint(pos):
                self._rebinding_action = None if self._rebinding_action == action else action
                return

        if r.get("back") and r["back"].collidepoint(pos):
            self._rebinding_action = None
            self._transition_to("fade", self._settings_return_state)

    def _draw_run(self, surf: pygame.Surface, sim: WorldSim, mouse_pos: tuple[int, int]) -> None:
        sw, sh = surf.get_size()
        cam_x, cam_y, view_w, view_h, zoom = self._camera_params(sim)
        self._last_cam_x, self._last_cam_y, self._last_zoom = cam_x, cam_y, zoom

        arena = self._get_arena_surface(sim.world_id, sim.world_cfg)
        tex_w, tex_h = arena.get_size()
        src_x = max(0, min(tex_w - 1, int(cam_x * ARENA_TEX_SCALE)))
        src_y = max(0, min(tex_h - 1, int(cam_y * ARENA_TEX_SCALE)))
        src_w = max(1, min(tex_w - src_x, int(view_w * ARENA_TEX_SCALE)))
        src_h = max(1, min(tex_h - src_y, int(view_h * ARENA_TEX_SCALE)))
        surf.fill((14, 24, 20))
        crop = arena.subsurface(pygame.Rect(src_x, src_y, src_w, src_h))
        if (src_w, src_h) == (sw, sh):
            surf.blit(crop, (0, 0))
        else:
            pygame.transform.smoothscale(crop, (sw, sh), surf)

        def to_screen(wx: float, wy: float) -> tuple[int, int]:
            return (int((wx - cam_x) * zoom), int((wy - cam_y) * zoom))

        def draw_obstacle(obs) -> None:
            accent = hex_color(obs.color)
            if obs.shape == "circle":
                draw_w = int(obs.r * 2.0 * zoom)
                draw_h = draw_w
                ox, oy = to_screen(obs.x - obs.r, obs.y - obs.r)
                base_spr = self.sprites.get_obstacle_sprite(obs.sprite, obs.shape, (int(obs.r * 4), int(obs.r * 4)), accent)
                if obs.blocks_projectiles:
                    pygame.draw.ellipse(surf, (10, 18, 16), (ox + int(4 * zoom), oy + int(8 * zoom), draw_w, draw_h))
            elif obs.shape == "ellipse":
                draw_w = int(obs.rx * 2.0 * zoom)
                draw_h = int(obs.ry * 2.0 * zoom)
                ox, oy = to_screen(obs.x - obs.rx, obs.y - obs.ry)
                base_spr = self.sprites.get_obstacle_sprite(obs.sprite, obs.shape, (int(obs.rx * 4), int(obs.ry * 4)), accent)
            else:
                draw_w = int(obs.w * zoom)
                draw_h = int(obs.h * zoom)
                ox, oy = to_screen(obs.x, obs.y)
                base_spr = self.sprites.get_obstacle_sprite(obs.sprite, obs.shape, (int(obs.w * 2), int(obs.h * 2)), accent)
                if obs.blocks_projectiles:
                    pygame.draw.rect(surf, (10, 16, 22), (ox + int(5 * zoom), oy + int(6 * zoom), draw_w, draw_h), border_radius=4)
            if ox > sw + 64 or oy > sh + 64 or ox + draw_w < -64 or oy + draw_h < -64:
                return
            surf.blit(self.sprites.get_scaled(base_spr, draw_w, draw_h), (ox, oy))

        # Flat ground obstacles first (e.g. rivers)
        for obs in sim.obstacles:
            if not obs.blocks_projectiles:
                draw_obstacle(obs)

        # Visual pulse / explosion effects beneath entities
        for fx in sim.effects:
            fx_x, fx_y = to_screen(fx.x, fx.y)
            rad = max(3, int(fx.radius * zoom))
            col = hex_color(fx.color)
            thickness = max(2, int((5 if fx.kind == "explosion" else 3) * (zoom / 3.0)))
            pygame.draw.circle(surf, col, (fx_x, fx_y), rad, thickness)

        # Chests (heal or 3-4 mob ambush)
        if self.sprites.chest_sprite is not None:
            ch_sz = int(26 * zoom)
            ch_spr = self.sprites.get_scaled(self.sprites.chest_sprite, ch_sz, ch_sz)
            for chest in sim.chests:
                cx, cy = to_screen(chest.x, chest.y)
                if cx < -80 or cx > sw + 80 or cy < -80 or cy > sh + 80:
                    continue
                pulse = int((13 + math.sin(self.time_s * 4.0 + chest.id) * 3) * zoom)
                pygame.draw.circle(surf, (253, 224, 71), (cx, cy), pulse, max(2, int(zoom * 0.6)))
                surf.blit(ch_spr, (cx - ch_sz // 2, cy - ch_sz // 2))

        # Corpse beacon
        if sim.corpse is not None and not sim.corpse.recovered and self.sprites.corpse_sprite is not None:
            cx, cy = to_screen(sim.corpse.x, sim.corpse.y)
            pulse = int((16 + math.sin(self.time_s * 5.0) * 4) * zoom)
            pygame.draw.circle(surf, (196, 181, 253), (cx, cy), pulse, max(2, int(zoom * 0.7)))
            cw = int(26 * zoom)
            ch = int(30 * zoom)
            cspr = self.sprites.get_scaled(self.sprites.corpse_sprite, cw, ch)
            surf.blit(cspr, (cx - cw // 2, cy - int(ch * 0.65)))

        # Soul XP orbs
        if self.sprites.soul_sprite is not None:
            osize = max(10, int(11 * zoom))
            ospr = self.sprites.get_scaled(self.sprites.soul_sprite, osize, osize)
            for orb in sim.soul_orbs:
                ox, oy = to_screen(orb.x, orb.y + math.sin(orb.age * 5.0) * 1.5)
                if -osize <= ox <= sw + osize and -osize <= oy <= sh + osize:
                    surf.blit(ospr, (ox - osize // 2, oy - osize // 2))

        # Enemies
        for enemy in sim.enemies:
            ex, ey = to_screen(enemy.x, enemy.y)
            if ex < -160 or ex > sw + 160 or ey < -160 or ey > sh + 160:
                continue
            frame_idx = int(enemy.anim_time * 6.0) % 2
            if enemy.is_boss:
                base_spr = self.sprites.boss_frames[frame_idx]
                draw_w = int(42 * zoom)
                draw_h = int(42 * zoom)
            else:
                frames = self.sprites.enemy_frames.get(enemy.enemy_type, self.sprites.enemy_frames["wisp"])
                base_spr = frames[frame_idx]
                world_dim = max(14.0, enemy.radius * 2.4)
                draw_w = int(world_dim * zoom)
                draw_h = int(world_dim * zoom)
            spr = self.sprites.get_scaled(base_spr, draw_w, draw_h)
            if enemy.hit_flash > 0.0:
                flash = spr.copy()
                flash.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGB_ADD)
                surf.blit(flash, (ex - draw_w // 2, ey - draw_h // 2))
            else:
                surf.blit(spr, (ex - draw_w // 2, ey - draw_h // 2))

        # Player (Ferryman)
        p_idx = int(sim.player.walk_time * 8.0) % 2
        pw = int(20 * zoom)
        ph = int(24 * zoom)
        p_spr = self.sprites.get_scaled(self.sprites.player_frames[p_idx], pw, ph)
        if sim.player.facing_x < -0.1:
            p_spr = pygame.transform.flip(p_spr, True, False)
        px, py = to_screen(sim.player.x, sim.player.y)
        pygame.draw.ellipse(surf, (10, 20, 16), (px - int(8 * zoom), py + int(5 * zoom), int(16 * zoom), int(7 * zoom)))
        if sim.player.hurt_flash > 0.0:
            flash = p_spr.copy()
            flash.fill((255, 80, 80, 0), special_flags=pygame.BLEND_RGB_ADD)
            surf.blit(flash, (px - pw // 2, py - ph // 2 - int(zoom)))
        else:
            surf.blit(p_spr, (px - pw // 2, py - ph // 2 - int(zoom)))

        # Crisp Spectral Scythe arcs aimed toward cursor
        for slash in sim.slashes:
            sx, sy = to_screen(slash.x, slash.y)
            r = int(slash.range * zoom)
            ri = max(int(12 * zoom), int((slash.range - 14.0) * zoom))
            steps = 22
            start_a = slash.angle - slash.arc_rad * 0.5
            pts = []
            inner_pts = []
            for i in range(steps + 1):
                a = start_a + slash.arc_rad * (i / steps)
                pts.append((sx + int(math.cos(a) * r), sy + int(math.sin(a) * r)))
            for i in range(steps, -1, -1):
                a = start_a + slash.arc_rad * (i / steps)
                inner_pts.append((sx + int(math.cos(a) * ri), sy + int(math.sin(a) * ri)))
            col = hex_color(slash.color)
            if len(pts) >= 2:
                pygame.draw.polygon(surf, col, pts + inner_pts)
                pygame.draw.lines(surf, (240, 253, 255), False, pts, max(2, int(zoom * 1.1)))

        # HD Projectiles
        for proj in sim.projectiles:
            qx, qy = to_screen(proj.x, proj.y)
            col = hex_color(proj.color)
            pr = max(4, int(proj.radius * zoom))
            if proj.kind == "arrow":
                ang = math.atan2(proj.vy, proj.vx)
                half_len = max(12.0, 14.0 * zoom * 0.55)
                tx = qx + int(math.cos(ang) * half_len)
                ty = qy + int(math.sin(ang) * half_len)
                bx = qx - int(math.cos(ang) * half_len)
                by = qy - int(math.sin(ang) * half_len)
                pygame.draw.line(surf, col, (bx, by), (tx, ty), max(2, int(zoom * 0.85)))
                # Bright glowing arrowhead
                tip_l = (tx - int(math.cos(ang - 0.55) * half_len * 0.55), ty - int(math.sin(ang - 0.55) * half_len * 0.55))
                tip_r = (tx - int(math.cos(ang + 0.55) * half_len * 0.55), ty - int(math.sin(ang + 0.55) * half_len * 0.55))
                pygame.draw.polygon(surf, (240, 253, 255), [(tx, ty), tip_l, tip_r])
                # Subtle tail fletching
                fl_l = (bx + int(math.cos(ang - 2.35) * half_len * 0.35), by + int(math.sin(ang - 2.35) * half_len * 0.35))
                fl_r = (bx + int(math.cos(ang + 2.35) * half_len * 0.35), by + int(math.sin(ang + 2.35) * half_len * 0.35))
                pygame.draw.line(surf, (186, 230, 253), (bx, by), fl_l, max(1, int(zoom * 0.5)))
                pygame.draw.line(surf, (186, 230, 253), (bx, by), fl_r, max(1, int(zoom * 0.5)))
            elif proj.kind == "ofuda":
                rw, rh = max(8, int(proj.radius * 1.5 * zoom)), max(12, int(proj.radius * 2.1 * zoom))
                ang_deg = -math.degrees(math.atan2(proj.vy, proj.vx)) - 90.0
                card = pygame.Surface((rw, rh), pygame.SRCALPHA)
                pygame.draw.rect(card, (180, 83, 9), (0, 0, rw, rh), border_radius=2)
                pygame.draw.rect(card, col, (1, 1, rw - 2, rh - 2), border_radius=2)
                pygame.draw.line(card, (220, 38, 38), (rw // 2, 2), (rw // 2, rh - 3), max(2, rw // 4))
                rot = pygame.transform.rotate(card, ang_deg)
                surf.blit(rot, (qx - rot.get_width() // 2, qy - rot.get_height() // 2))
            elif proj.kind == "chain":
                pygame.draw.circle(surf, col, (qx, qy), pr, max(2, int(zoom * 0.9)))
                pygame.draw.circle(surf, (240, 240, 255), (qx, qy), max(2, pr // 2), max(1, int(zoom * 0.5)))
            elif proj.kind == "cannon_orb":
                pygame.draw.circle(surf, (234, 88, 12), (qx, qy), pr)
                pygame.draw.circle(surf, col, (qx - pr // 6, qy - pr // 6), max(3, int(pr * 0.72)))
                pygame.draw.circle(surf, (254, 249, 195), (qx - pr // 4, qy - pr // 4), max(2, int(pr * 0.35)))
            else:
                pygame.draw.circle(surf, col, (qx, qy), pr)
                pygame.draw.circle(surf, (255, 240, 240), (qx, qy), max(2, pr // 2))

        # Solid vertical obstacles (e.g. buildings, trees) rendered above ground entities
        for obs in sim.obstacles:
            if obs.blocks_projectiles:
                draw_obstacle(obs)

        # Native HD HUD & optional ornamental screen frame
        self.hud.draw_screen_frame(surf, self._hud_frame)
        self.hud.draw_run_hud(surf, sim, cam_x, cam_y, zoom)
        if sim.status == RunStatus.LEVEL_UP:
            self._card_rects = self.hud.draw_level_up_overlay(surf, sim, mouse_pos)
        elif sim.status in (RunStatus.VICTORY, RunStatus.DEFEAT):
            self._end_rects = self.hud.draw_end_overlay(surf, sim, mouse_pos)
        else:
            self.hud.draw_crosshair(surf, mouse_pos)

    def render_frame(self) -> None:
        mouse_pos = pygame.mouse.get_pos()
        show_cursor = not (self.state == "RUN" and self.sim is not None and self.sim.status == RunStatus.PLAYING)
        pygame.mouse.set_visible(show_cursor)

        if self.state == "HUB":
            self._hub_rects = self.hub_view.draw(self.screen, self.save, self.time_s, mouse_pos)
        elif self.state == "WORLD_MAP":
            self._map_nodes, self._map_buttons = self.map_view.draw(self.screen, self.save, self.time_s, mouse_pos)
        elif self.state == "SETTINGS":
            self._settings_rects = self.settings_view.draw(
                self.screen, self.save.settings, mouse_pos, self._rebinding_action
            )
        elif self.state == "RUN" and self.sim is not None:
            self._draw_run(self.screen, self.sim, mouse_pos)

        self.transition.draw(self.screen)
        pygame.display.flip()

    def run(self) -> None:
        while self.running:
            dt = self.clock.tick(60) / 1000.0
            self.time_s += dt
            self.audio.update(dt)
            self.transition.update(dt)
            for event in pygame.event.get():
                self._handle_event(event)

            if self.state == "RUN" and self.sim is not None and not self.transition.blocking_input:
                self.sim.update(dt, self._read_input(self.sim))
                for evt in self.sim.consume_events():
                    self.audio.play_sfx(evt)
                self._persist_run_outcome()

            self.render_frame()
        pygame.quit()

    def run_smoke_test(self) -> None:
        """Render a few HD frames across HUB, WORLD_MAP, and RUN without blocking."""
        self.state = "HUB"
        for _ in range(3):
            self.time_s += FIXED_DT
            self.render_frame()

        self.state = "WORLD_MAP"
        for _ in range(3):
            self.time_s += FIXED_DT
            self.render_frame()

        self.state = "SETTINGS"
        for _ in range(2):
            self.time_s += FIXED_DT
            self.render_frame()

        self.sim = WorldSim(
            "lyon",
            self.worlds_data,
            self.weapons_data,
            self.upgrades_data,
            seed=1,
            difficulty=self.save.settings.difficulty,
        )
        self.state = "RUN"
        for _ in range(10):
            self.time_s += FIXED_DT
            self.sim.update(FIXED_DT, InputState(move_x=1.0, move_y=0.0, aim_x=700.0, aim_y=500.0))
            self.render_frame()

        self.sim._open_level_up_prompt()
        self.render_frame()

        # Verify screen transitions (map_zoom and circular iris) without mutating save_state.json
        self.state = "WORLD_MAP"
        self.render_frame()
        self.transition.start(
            kind="map_zoom",
            on_midpoint=lambda: setattr(self, "state", "RUN"),
            snapshot=self.screen,
            focus_pos=(self.screen.get_width() // 2, self.screen.get_height() // 2),
        )
        for _ in range(4):
            self.transition.update(0.15)
            self.render_frame()
        self._exit_run_with_iris(replay=False)
        for _ in range(4):
            self.transition.update(0.15)
            self.render_frame()
        pygame.quit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Soul Tour — MVP V1")
    parser.add_argument("--smoke-test", action="store_true", help="Run a short headless render check and exit.")
    args = parser.parse_args(argv)

    app = SoulTourApp()
    if args.smoke_test:
        app.run_smoke_test()
        return 0
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
