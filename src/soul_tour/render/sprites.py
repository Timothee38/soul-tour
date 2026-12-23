"""PNG-first asset library with minimalist missing-sprite placeholders."""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

import pygame

from soul_tour.render import ARENA_TEX_SCALE


def hex_color(value: str, fallback: tuple[int, int, int] = (200, 220, 255)) -> tuple[int, int, int]:
    """Convert '#rrggbb' to RGB tuple safely."""
    s = value.strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            return fallback
    return fallback


def load_png_if_exists(path: Path) -> pygame.Surface | None:
    """Load a PNG sprite with alpha if present on disk."""
    if not path.exists():
        return None
    try:
        surf = pygame.image.load(str(path))
        if pygame.display.get_surface() is not None:
            return surf.convert_alpha()
        return surf
    except pygame.error:
        return None


def _make_missing_placeholder(
    label: str,
    size: tuple[int, int],
    accent: tuple[int, int, int] = (232, 121, 249),
) -> pygame.Surface:
    """Minimalist checker placeholder that clearly signals a missing PNG asset."""
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    cell = max(8, min(w, h) // 6)
    dark = (32, 24, 38, 225)
    mag = (162, 28, 175, 195)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            alt = ((x // cell) + (y // cell)) % 2 == 0
            pygame.draw.rect(surf, dark if alt else mag, (x, y, cell, cell))

    # Diagonal cross + crisp accent frame
    pygame.draw.line(surf, (255, 255, 255, 85), (2, 2), (w - 3, h - 3), 2)
    pygame.draw.line(surf, (255, 255, 255, 85), (w - 3, 2), (2, h - 3), 2)
    pygame.draw.rect(surf, (*accent, 255), (0, 0, w, h), max(2, min(w, h) // 20))

    # Centered readable tag ("NO PNG" + asset name)
    if pygame.font.get_init():
        font_size = max(10, min(20, min(w, h) // 5))
        font = pygame.font.SysFont("consolas,dejavusansmono,monospace", font_size, bold=True)
        top_txt = font.render("NO PNG", True, (255, 255, 255))
        short_label = label if len(label) <= 10 else label[:9] + "…"
        bot_txt = font.render(short_label, True, (254, 240, 138))
        pad = 3
        bg_w = max(top_txt.get_width(), bot_txt.get_width()) + pad * 2
        bg_h = top_txt.get_height() + bot_txt.get_height() + pad * 2
        if bg_w <= w - 4 and bg_h <= h - 4:
            bx = (w - bg_w) // 2
            by = (h - bg_h) // 2
            pygame.draw.rect(surf, (10, 10, 18, 220), (bx, by, bg_w, bg_h), border_radius=3)
            surf.blit(top_txt, (w // 2 - top_txt.get_width() // 2, by + pad))
            surf.blit(bot_txt, (w // 2 - bot_txt.get_width() // 2, by + pad + top_txt.get_height()))
    return surf


class SpriteBank:
    """Loads PNG assets from assets/{sprites,icons,backgrounds}/ with minimal fallbacks."""

    def __init__(self, assets_dir: Path | None = None) -> None:
        self.assets_root = assets_dir or Path("assets")
        self.sprites_dir = self.assets_root / "sprites"
        self.icons_dir = self.assets_root / "icons"
        self.backgrounds_dir = self.assets_root / "backgrounds"
        self.obstacles_dir = self.assets_root / "obstacles"
        self.frames_dir = self.assets_root / "frames"

        self.missing_assets: list[str] = []
        self.player_frames: list[pygame.Surface] = []
        self.enemy_frames: dict[str, list[pygame.Surface]] = {}
        self.boss_frames: list[pygame.Surface] = []
        self.corpse_sprite: pygame.Surface | None = None
        self.soul_sprite: pygame.Surface | None = None
        self.chest_sprite: pygame.Surface | None = None
        self.icons: dict[str, pygame.Surface] = {}
        self._obstacle_cache: dict[tuple[str, str], pygame.Surface] = {}
        self._scale_cache: dict[tuple[int, int, int], pygame.Surface] = {}
        self._build_all()

    def get_scaled(self, surf: pygame.Surface, width: int, height: int) -> pygame.Surface:
        """Cache smoothscaled surfaces by (surface_id, width, height)."""
        w = max(1, int(width))
        h = max(1, int(height))
        if surf.get_width() == w and surf.get_height() == h:
            return surf
        key = (id(surf), w, h)
        cached = self._scale_cache.get(key)
        if cached is not None:
            return cached
        if len(self._scale_cache) > 256:
            self._scale_cache.clear()
        scaled = pygame.transform.smoothscale(surf, (w, h))
        self._scale_cache[key] = scaled
        return scaled

    def _load_sprite_pair(
        self,
        name: str,
        placeholder_size: tuple[int, int],
        accent: tuple[int, int, int],
    ) -> list[pygame.Surface]:
        f0 = load_png_if_exists(self.sprites_dir / f"{name}_0.png")
        f1 = load_png_if_exists(self.sprites_dir / f"{name}_1.png")
        if f0 is not None and f1 is not None:
            return [f0, f1]
        single = load_png_if_exists(self.sprites_dir / f"{name}.png")
        if single is not None:
            return [single, single]
        self.missing_assets.append(f"sprites/{name}.png")
        ph = _make_missing_placeholder(name, placeholder_size, accent)
        return [ph, ph]

    def _load_single_sprite(
        self,
        name: str,
        placeholder_size: tuple[int, int],
        accent: tuple[int, int, int],
    ) -> pygame.Surface:
        loaded = load_png_if_exists(self.sprites_dir / f"{name}.png")
        if loaded is not None:
            return loaded
        self.missing_assets.append(f"sprites/{name}.png")
        return _make_missing_placeholder(name, placeholder_size, accent)

    def _load_icon(self, item_id: str, accent: tuple[int, int, int]) -> pygame.Surface:
        # Check assets/icons/<id>.png first, then legacy assets/sprites/icon_<id>.png
        for candidate in (self.icons_dir / f"{item_id}.png", self.sprites_dir / f"icon_{item_id}.png"):
            loaded = load_png_if_exists(candidate)
            if loaded is not None:
                return loaded
        self.missing_assets.append(f"icons/{item_id}.png")
        return _make_missing_placeholder(item_id, (96, 96), accent)

    def load_background_if_exists(self, name: str) -> pygame.Surface | None:
        """Load an optional full background PNG from assets/backgrounds/<name>.png."""
        path = self.backgrounds_dir / f"{name}.png"
        loaded = load_png_if_exists(path)
        if loaded is None and f"backgrounds/{name}.png" not in self.missing_assets:
            self.missing_assets.append(f"backgrounds/{name}.png")
        return loaded

    def load_frame_if_exists(self, name: str) -> pygame.Surface | None:
        """Load an optional ornamental border/HUD frame PNG from assets/frames/<name>.png."""
        path = self.frames_dir / f"{name}.png"
        loaded = load_png_if_exists(path)
        if loaded is None and f"frames/{name}.png" not in self.missing_assets:
            self.missing_assets.append(f"frames/{name}.png")
        return loaded

    def get_obstacle_sprite(
        self,
        sprite_name: str,
        shape: str,
        base_size: tuple[int, int],
        accent: tuple[int, int, int] = (148, 163, 184),
    ) -> pygame.Surface:
        """Load assets/obstacles/<sprite_name>.png or build a shape-matched placeholder."""
        key = (sprite_name, shape)
        cached = self._obstacle_cache.get(key)
        if cached is not None:
            return cached

        loaded = load_png_if_exists(self.obstacles_dir / f"{sprite_name}.png")
        if loaded is not None:
            self._obstacle_cache[key] = loaded
            return loaded

        tag = f"obstacles/{sprite_name}.png"
        if tag not in self.missing_assets:
            self.missing_assets.append(tag)

        w = max(48, int(base_size[0]))
        h = max(48, int(base_size[1]))
        ph = _make_missing_placeholder(sprite_name, (w, h), accent)
        if shape in ("circle", "ellipse"):
            mask = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.ellipse(mask, (255, 255, 255, 255), (0, 0, w, h))
            ph.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            pygame.draw.ellipse(ph, (*accent, 255), (0, 0, w, h), max(2, min(w, h) // 18))
        self._obstacle_cache[key] = ph
        return ph

    def _build_all(self) -> None:
        self.player_frames = self._load_sprite_pair("player", (96, 112), (125, 211, 252))
        self.enemy_frames["wisp"] = self._load_sprite_pair("wisp", (72, 72), (126, 232, 250))
        self.enemy_frames["shade_runner"] = self._load_sprite_pair("shade_runner", (84, 84), (167, 139, 250))
        self.enemy_frames["bell_stalker"] = self._load_sprite_pair("bell_stalker", (96, 96), (251, 191, 36))
        self.enemy_frames["lantern_brute"] = self._load_sprite_pair("lantern_brute", (120, 120), (248, 113, 113))
        self.boss_frames = self._load_sprite_pair("boss_lyon", (160, 160), (255, 93, 115))

        self.corpse_sprite = self._load_single_sprite("corpse", (96, 112), (196, 181, 253))
        self.soul_sprite = self._load_single_sprite("soul", (48, 48), (94, 234, 212))
        self.chest_sprite = self._load_single_sprite("chest", (84, 84), (253, 224, 71))

        icon_specs = (
            ("soul_bow", (125, 211, 252)),
            ("spectral_scythe", (125, 211, 252)),
            ("ofuda", (253, 230, 138)),
            ("exorcism_chains", (196, 181, 253)),
            ("censer", (134, 239, 172)),
            ("chastise_cannon", (251, 146, 60)),
            ("seal", (94, 234, 212)),
        )
        for item_id, accent in icon_specs:
            self.icons[item_id] = self._load_icon(item_id, accent)

    def get_icon(self, item_id: str) -> pygame.Surface:
        # Support optional per-seal icon PNGs without polluting missing_assets list
        if item_id not in self.icons:
            custom = load_png_if_exists(self.icons_dir / f"{item_id}.png")
            if custom is not None:
                self.icons[item_id] = custom
                return custom
            return self.icons["seal"]
        return self.icons[item_id]


def build_lyon_arena_surface(world_cfg: dict[str, Any], scale: int = ARENA_TEX_SCALE) -> pygame.Surface:
    """Minimal playable fallback layout for Lyon when assets/backgrounds/lyon_arena.png is absent."""
    base_w, base_h = map(int, world_cfg.get("arena_size", [1600, 1200]))
    s = max(1, int(scale))
    w, h = base_w * s, base_h * s
    surf = pygame.Surface((w, h))
    rng = random.Random(42)

    # Clean dusk grass grid so movement & camera motion stay clearly readable
    surf.fill((34, 68, 52))
    grid_step = 80 * s
    for gx in range(0, w, grid_step):
        pygame.draw.line(surf, (44, 82, 64), (gx, 0), (gx, h), max(1, s))
    for gy in range(0, h, grid_step):
        pygame.draw.line(surf, (44, 82, 64), (0, gy), (w, gy), max(1, s))

    # Minimalist main avenues (matching Parc de la Tête d'Or layout)
    pygame.draw.rect(surf, (58, 66, 80), (0, 598 * s, w, 44 * s))
    pygame.draw.rect(surf, (58, 66, 80), (492 * s, 0, 44 * s, h))

    # Elliptical lake collision landmark (matches world_sim obstacle exactly)
    lake = world_cfg.get("lake")
    if lake:
        lx, ly = int(lake["x"]) * s, int(lake["y"]) * s
        rx, ry = int(lake["rx"]) * s, int(lake["ry"]) * s
        path_rect = pygame.Rect(lx - rx - 60 * s, ly - ry - 52 * s, (rx + 60 * s) * 2, (ry + 52 * s) * 2)
        pygame.draw.ellipse(surf, (112, 92, 68), path_rect, 24 * s)
        water_rect = pygame.Rect(lx - rx, ly - ry, rx * 2, ry * 2)
        pygame.draw.ellipse(surf, (40, 108, 152), water_rect)
        pygame.draw.ellipse(surf, (125, 211, 252), water_rect, 3 * s)

    # Subtle marker dots & arena border
    for _ in range(90):
        px = rng.randrange(40 * s, w - 40 * s)
        py = rng.randrange(40 * s, h - 40 * s)
        pygame.draw.circle(surf, (52, 96, 74), (px, py), 3 * s)

    # Ornamental arena border (LoL-style dark iron + double gold trim + corner diamonds)
    gold = (202, 166, 86)
    gold_hi = (246, 220, 148)
    iron = (20, 26, 36)
    pygame.draw.rect(surf, iron, (0, 0, w, h), 18 * s)
    pygame.draw.rect(surf, gold, (6 * s, 6 * s, w - 12 * s, h - 12 * s), 3 * s)
    pygame.draw.rect(surf, (44, 58, 78), (11 * s, 11 * s, w - 22 * s, h - 22 * s), 5 * s)
    pygame.draw.rect(surf, gold_hi, (16 * s, 16 * s, w - 32 * s, h - 32 * s), 2 * s)
    for cx, cy in ((22 * s, 22 * s), (w - 22 * s, 22 * s), (22 * s, h - 22 * s), (w - 22 * s, h - 22 * s)):
        r = 16 * s
        pygame.draw.polygon(surf, iron, [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)])
        pygame.draw.polygon(surf, gold, [(cx, cy - r + 3 * s), (cx + r - 3 * s, cy), (cx, cy + r - 3 * s), (cx - r + 3 * s, cy)], 2 * s)
        pygame.draw.circle(surf, (94, 234, 212), (cx, cy), 4 * s)

    if pygame.font.get_init():
        font = pygame.font.SysFont("consolas,dejavusansmono,monospace", 16 * s, bold=True)
        note = font.render("FALLBACK : assets/backgrounds/lyon_arena.png", True, (148, 163, 184))
        surf.blit(note, (520 * s - note.get_width() // 2, 540 * s))
    return surf
