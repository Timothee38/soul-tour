"""Native HD (1080p/4K) Antichambre de la Mort (HUB) and World Map views."""

from __future__ import annotations

import math
from typing import Any

import pygame

from soul_tour.render import REF_MAP_H, REF_MAP_W
from soul_tour.render.hud import wrap_text
from soul_tour.render.settings_view import format_difficulty_badge
from soul_tour.render.sprites import hex_color
from soul_tour.sim.save_state import SaveState


def _ui_scale(height: int) -> float:
    return max(0.55, height / 1080.0)


class HubView:
    """Antichambre de la Mort rendered natively at window resolution."""

    def __init__(self, hub_cfg: dict[str, Any], bg_override: pygame.Surface | None = None) -> None:
        self.hub_cfg = hub_cfg
        self._bg_override = bg_override
        self.dialogue_index = 0
        self._size: tuple[int, int] = (0, 0)
        self._bg: pygame.Surface | None = None
        self.font_xs: pygame.font.Font
        self.font_sm: pygame.font.Font
        self.font_md: pygame.font.Font
        self.font_lg: pygame.font.Font

    def _ensure_layout(self, w: int, h: int) -> float:
        s = _ui_scale(h)
        if (w, h) != self._size or self._bg is None:
            self._size = (w, h)
            family = "segoeui,arial,dejavusans"
            self.font_xs = pygame.font.SysFont(family, max(12, int(18 * s)))
            self.font_sm = pygame.font.SysFont(family, max(14, int(22 * s)))
            self.font_md = pygame.font.SysFont(family, max(18, int(28 * s)), bold=True)
            self.font_lg = pygame.font.SysFont(family, max(30, int(62 * s)), bold=True)
            self._bg = self._build_hub_bg(w, h, s)
        return s

    def _build_hub_bg(self, w: int, h: int, s: float) -> pygame.Surface:
        if self._bg_override is not None:
            return pygame.transform.smoothscale(self._bg_override, (w, h))
        surf = pygame.Surface((w, h))
        surf.fill((12, 10, 22))
        cx, cy = w // 2, int(h * 0.40)
        for r in range(int(h * 0.65), int(40 * s), -int(34 * s)):
            t = max(0.0, min(1.0, 1.0 - r / (h * 0.65)))
            col = (int(14 + 26 * t), int(12 + 22 * t), int(26 + 44 * t))
            pygame.draw.circle(surf, col, (cx, cy), r)

        floor_y = int(h * 0.56)
        tile_w = max(24, int(76 * s))
        tile_h = max(18, int(54 * s))
        for y in range(floor_y, h, tile_h):
            for x in range(0, w, tile_w):
                alt = ((x // tile_w) + (y // tile_h)) % 2 == 0
                c = (24, 22, 40) if alt else (31, 28, 52)
                pygame.draw.rect(surf, c, (x, y, tile_w, tile_h))
        pygame.draw.line(surf, (94, 80, 140), (0, floor_y), (w, floor_y), max(2, int(4 * s)))

        col_w = int(78 * s)
        for frac in (0.12, 0.27, 0.73, 0.88):
            px = int(w * frac) - col_w // 2
            top_y = int(h * 0.08)
            pygame.draw.rect(surf, (38, 36, 58), (px, top_y, col_w, floor_y - top_y))
            pygame.draw.rect(surf, (66, 62, 98), (px + int(10 * s), top_y, int(20 * s), floor_y - top_y))
            pygame.draw.rect(surf, (80, 74, 118), (px - int(12 * s), top_y - int(16 * s), col_w + int(24 * s), int(26 * s)), border_radius=int(4 * s))
            pygame.draw.rect(surf, (80, 74, 118), (px - int(12 * s), floor_y - int(24 * s), col_w + int(24 * s), int(24 * s)), border_radius=int(4 * s))
        return surf

    def advance_dialogue(self) -> None:
        lines = self.hub_cfg.get("intro_lines", [])
        if self.dialogue_index + 1 < len(lines):
            self.dialogue_index += 1

    def draw(
        self, surf: pygame.Surface, save: SaveState, time_s: float, mouse_pos: tuple[int, int]
    ) -> dict[str, pygame.Rect]:
        w, h = surf.get_size()
        s = self._ensure_layout(w, h)
        assert self._bg is not None
        surf.blit(self._bg, (0, 0))

        floor_y = int(h * 0.56)

        # Floating ghostly candles
        for i, frac in enumerate((0.36, 0.64)):
            cx = int(w * frac)
            fy = int(h * 0.36 + math.sin(time_s * 2.4 + i * 1.7) * 12 * s)
            glow = pygame.Surface((int(80 * s), int(80 * s)), pygame.SRCALPHA)
            pygame.draw.circle(glow, (94, 234, 212, 55), (int(40 * s), int(40 * s)), int(34 * s))
            surf.blit(glow, (cx - int(40 * s), fy - int(48 * s)))
            pygame.draw.rect(surf, (226, 232, 240), (cx - int(6 * s), fy, int(12 * s), int(34 * s)), border_radius=int(3 * s))
            pygame.draw.circle(surf, (94, 234, 212), (cx, fy - int(8 * s)), int(9 * s))
            pygame.draw.circle(surf, (240, 253, 250), (cx, fy - int(9 * s)), int(4 * s))

        # Master (La Mort) silhouette
        bob = int(math.sin(time_s * 1.8) * 9 * s)
        mx, my = w // 2, int(h * 0.36) + bob
        pygame.draw.polygon(
            surf,
            (18, 16, 30),
            [(mx - int(98 * s), floor_y + int(12 * s)), (mx - int(58 * s), my - int(32 * s)), (mx, my - int(92 * s)), (mx + int(58 * s), my - int(32 * s)), (mx + int(98 * s), floor_y + int(12 * s))],
        )
        pygame.draw.polygon(
            surf,
            (46, 36, 78),
            [(mx - int(72 * s), floor_y + int(12 * s)), (mx - int(42 * s), my - int(18 * s)), (mx, my - int(68 * s)), (mx + int(42 * s), my - int(18 * s)), (mx + int(72 * s), floor_y + int(12 * s))],
        )
        pygame.draw.circle(surf, (125, 211, 252), (mx - int(18 * s), my - int(22 * s)), max(3, int(7 * s)))
        pygame.draw.circle(surf, (125, 211, 252), (mx + int(18 * s), my - int(22 * s)), max(3, int(7 * s)))
        # Master's Lantern
        lx, ly = mx + int(86 * s), my + int(42 * s)
        pygame.draw.circle(surf, (253, 224, 71), (lx, ly), int(18 * s))
        pygame.draw.circle(surf, (254, 249, 195), (lx, ly), int(9 * s))

        # Title & Lantern pill
        title = self.font_lg.render("SOUL TOUR", True, (253, 224, 71))
        sub = self.font_sm.render(self.hub_cfg.get("name", "Antichambre de la Mort"), True, (196, 181, 253))
        surf.blit(title, (w // 2 - title.get_width() // 2, int(44 * s)))
        surf.blit(sub, (w // 2 - sub.get_width() // 2, int(116 * s)))

        lan_txt = self.font_sm.render(f"LANTERNE : {save.lantern_souls} ÂMES", True, (254, 240, 138))
        lan_rect = pygame.Rect(w - lan_txt.get_width() - int(68 * s), int(36 * s), lan_txt.get_width() + int(36 * s), int(48 * s))
        pygame.draw.rect(surf, (20, 18, 36), lan_rect, border_radius=int(10 * s))
        pygame.draw.rect(surf, (253, 224, 71), lan_rect, max(1, int(2 * s)), border_radius=int(10 * s))
        surf.blit(lan_txt, (lan_rect.centerx - lan_txt.get_width() // 2, lan_rect.centery - lan_txt.get_height() // 2))

        # Dialogue box
        d_margin = int(120 * s)
        dbox = pygame.Rect(d_margin, int(h * 0.62), w - d_margin * 2, int(185 * s))
        pygame.draw.rect(surf, (15, 18, 34), dbox, border_radius=int(14 * s))
        pygame.draw.rect(surf, (125, 211, 252), dbox, max(1, int(3 * s)), border_radius=int(14 * s))

        speaker = self.font_md.render(self.hub_cfg.get("speaker", "La Mort"), True, (125, 211, 252))
        surf.blit(speaker, (dbox.x + int(30 * s), dbox.y + int(22 * s)))

        lines = self.hub_cfg.get("intro_lines", ["En route, Passeur."])
        current_line = lines[min(self.dialogue_index, len(lines) - 1)]
        dy = dbox.y + int(72 * s)
        for wline in wrap_text(current_line, self.font_sm, dbox.width - int(64 * s))[:3]:
            ws = self.font_sm.render(wline, True, (226, 232, 240))
            surf.blit(ws, (dbox.x + int(30 * s), dy))
            dy += ws.get_height() + int(8 * s)

        if self.dialogue_index + 1 < len(lines):
            next_hint = self.font_xs.render("Espace ou clic : suite ▶", True, (148, 163, 184))
            surf.blit(next_hint, (dbox.right - next_hint.get_width() - int(24 * s), dbox.bottom - next_hint.get_height() - int(16 * s)))

        # Open World Map & Settings buttons
        btn_w, btn_h = int(380 * s), int(76 * s)
        set_w = int(260 * s)
        total_w = btn_w + int(24 * s) + set_w
        btn_map = pygame.Rect(w // 2 - total_w // 2, int(h * 0.84), btn_w, btn_h)
        hov = btn_map.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (46, 146, 104) if hov else (32, 110, 78), btn_map, border_radius=int(12 * s))
        pygame.draw.rect(surf, (134, 239, 172), btn_map, max(2, int(4 * s)) if hov else max(1, int(2 * s)), border_radius=int(12 * s))
        btxt = self.font_md.render("OUVRIR LA CARTE", True, (248, 250, 252))
        surf.blit(btxt, (btn_map.centerx - btxt.get_width() // 2, btn_map.centery - btxt.get_height() // 2))

        btn_settings = pygame.Rect(btn_map.right + int(24 * s), int(h * 0.84), set_w, btn_h)
        shov = btn_settings.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (52, 66, 98) if shov else (28, 36, 58), btn_settings, border_radius=int(12 * s))
        pygame.draw.rect(surf, (125, 211, 252) if shov else (100, 118, 146), btn_settings, max(2, int(4 * s)) if shov else max(1, int(2 * s)), border_radius=int(12 * s))
        stxt = self.font_md.render("PARAMÈTRES", True, (248, 250, 252))
        surf.blit(stxt, (btn_settings.centerx - stxt.get_width() // 2, btn_settings.centery - stxt.get_height() // 2))

        return {"open_map": btn_map, "settings": btn_settings, "dialogue": dbox}


class WorldMapView:
    """High-resolution world map rendered natively at window size."""

    def __init__(self, worlds_data: dict[str, Any], bg_override: pygame.Surface | None = None) -> None:
        self.worlds = worlds_data.get("worlds", [])
        self._bg_override = bg_override
        self._size: tuple[int, int] = (0, 0)
        self._bg: pygame.Surface | None = None
        self.font_xs: pygame.font.Font
        self.font_sm: pygame.font.Font
        self.font_md: pygame.font.Font
        self.font_lg: pygame.font.Font

    def _project(self, x: float, y: float, w: int, h: int) -> tuple[int, int]:
        return (int(x * w / REF_MAP_W), int(y * h / REF_MAP_H))

    def _ensure_layout(self, w: int, h: int) -> float:
        s = _ui_scale(h)
        if (w, h) != self._size or self._bg is None:
            self._size = (w, h)
            family = "segoeui,arial,dejavusans"
            self.font_xs = pygame.font.SysFont(family, max(12, int(18 * s)))
            self.font_sm = pygame.font.SysFont(family, max(14, int(22 * s)))
            self.font_md = pygame.font.SysFont(family, max(18, int(26 * s)), bold=True)
            self.font_lg = pygame.font.SysFont(family, max(24, int(40 * s)), bold=True)
            self._bg = self._build_world_map_bg(w, h, s)
        return s

    def _build_world_map_bg(self, w: int, h: int, s: float) -> pygame.Surface:
        if self._bg_override is not None:
            return pygame.transform.smoothscale(self._bg_override, (w, h))
        surf = pygame.Surface((w, h))
        surf.fill((18, 44, 68))

        for rx in range(0, int(REF_MAP_W), 32):
            px, _ = self._project(rx, 0, w, h)
            pygame.draw.line(surf, (24, 58, 88), (px, 0), (px, h), 1)
        for ry in range(0, int(REF_MAP_H), 32):
            _, py = self._project(0, ry, w, h)
            pygame.draw.line(surf, (24, 58, 88), (0, py), (w, py), 1)

        land = (54, 108, 86)
        shore = (86, 152, 118)
        continents = [
            [(48, 84), (92, 68), (156, 76), (168, 108), (144, 134), (118, 144), (94, 132), (62, 116)],
            [(104, 146), (126, 154), (138, 174), (168, 186), (158, 224), (132, 240), (120, 206), (104, 168)],
            [(222, 84), (258, 72), (288, 84), (282, 112), (256, 122), (228, 116)],
            [(224, 128), (272, 128), (296, 154), (282, 204), (254, 218), (236, 182), (218, 150)],
            [(282, 72), (366, 68), (416, 86), (420, 126), (392, 154), (350, 158), (314, 134), (286, 112)],
            [(402, 114), (412, 116), (410, 134), (400, 132)],
            [(356, 168), (382, 168), (392, 178), (364, 180)],
            [(376, 194), (418, 192), (426, 220), (390, 226), (374, 212)],
        ]
        for poly in continents:
            scaled_poly = [self._project(p[0], p[1], w, h) for p in poly]
            pygame.draw.polygon(surf, shore, scaled_poly)
            cx = sum(p[0] for p in scaled_poly) / len(scaled_poly)
            cy = sum(p[1] for p in scaled_poly) / len(scaled_poly)
            inner = [(int(cx + (p[0] - cx) * 0.90), int(cy + (p[1] - cy) * 0.90)) for p in scaled_poly]
            pygame.draw.polygon(surf, land, inner)

        pygame.draw.rect(surf, (14, 22, 36), (0, 0, w, h), max(4, int(10 * s)))
        pygame.draw.rect(surf, (120, 154, 182), (int(10 * s), int(10 * s), w - int(20 * s), h - int(20 * s)), max(1, int(2 * s)))
        return surf

    def draw(
        self, surf: pygame.Surface, save: SaveState, time_s: float, mouse_pos: tuple[int, int]
    ) -> tuple[dict[str, pygame.Rect], dict[str, pygame.Rect]]:
        w, h = surf.get_size()
        s = self._ensure_layout(w, h)
        assert self._bg is not None
        surf.blit(self._bg, (0, 0))

        # Top header bar
        pad = int(20 * s)
        bar_h = int(78 * s)
        pygame.draw.rect(surf, (14, 22, 36), (pad, pad, w - pad * 2, bar_h), border_radius=int(10 * s))
        pygame.draw.rect(surf, (94, 128, 156), (pad, pad, w - pad * 2, bar_h), max(1, int(2 * s)), border_radius=int(10 * s))
        title = self.font_lg.render("CARTE DU MONDE", True, (253, 224, 71))
        surf.blit(title, (pad + int(28 * s), pad + bar_h // 2 - title.get_height() // 2))

        diff_label = format_difficulty_badge(save.settings.difficulty)
        lan = self.font_sm.render(f"DIFFICULTÉ : {diff_label}   •   LANTERNE : {save.lantern_souls} ÂMES", True, (94, 234, 212))
        surf.blit(lan, (w - pad - lan.get_width() - int(28 * s), pad + bar_h // 2 - lan.get_height() // 2))

        lyon_pos = self._project(248, 108, w, h)
        for world in self.worlds:
            if world["id"] == "lyon":
                continue
            pos = self._project(*world.get("map_pos", [240, 120]), w, h)
            pygame.draw.line(surf, (88, 114, 142), lyon_pos, pos, max(1, int(2 * s)))

        node_rects: dict[str, pygame.Rect] = {}
        hovered_world: dict[str, Any] | None = None
        hit_r = max(24, int(38 * s))

        for world in self.worlds:
            wid = world["id"]
            px, py = self._project(*world.get("map_pos", [240, 120]), w, h)
            rect = pygame.Rect(px - hit_r, py - hit_r, hit_r * 2, hit_r * 2)
            node_rects[wid] = rect
            hov = rect.collidepoint(mouse_pos)
            if hov:
                hovered_world = world

            playable = bool(world.get("playable", False))
            unlocked = wid in save.unlocked_worlds
            completed = wid in save.completed_worlds
            active = playable and unlocked

            if active:
                pulse = int((24 + math.sin(time_s * 4.5) * 7) * s)
                col = hex_color(str(world.get("theme_color", "#5ad49a")))
                pygame.draw.circle(surf, (255, 255, 255) if hov else col, (px, py), pulse, max(2, int(3 * s)))
                pygame.draw.circle(surf, col, (px, py), int(15 * s))
                pygame.draw.circle(surf, (240, 253, 250), (px, py), int(6 * s))
                if completed:
                    pygame.draw.circle(surf, (253, 224, 71), (px + int(18 * s), py - int(18 * s)), int(7 * s))
                if wid in save.corpses:
                    pygame.draw.rect(surf, (196, 181, 253), (px - int(26 * s), py - int(26 * s), int(12 * s), int(12 * s)), border_radius=int(3 * s))
                lbl_col = (248, 250, 252)
            elif unlocked:
                pygame.draw.circle(surf, (148, 163, 184), (px, py), int(12 * s))
                lbl_col = (203, 213, 225)
            else:
                pygame.draw.circle(surf, (71, 85, 105), (px, py), int(10 * s))
                lbl_col = (148, 163, 184)

            short = str(world.get("short_name", wid))
            ls = self.font_sm.render(short, True, lbl_col)
            surf.blit(ls, (px - ls.get_width() // 2, py + int(24 * s)))

        # Bottom bar: Back button + Tooltip
        bot_h = int(68 * s)
        bot_y = h - pad - bot_h
        btn_back = pygame.Rect(pad, bot_y, int(230 * s), bot_h)
        bhov = btn_back.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (52, 66, 94) if bhov else (24, 34, 54), btn_back, border_radius=int(10 * s))
        pygame.draw.rect(surf, (148, 163, 184), btn_back, max(1, int(2 * s)), border_radius=int(10 * s))
        bt = self.font_sm.render("◀ Antichambre", True, (248, 250, 252))
        surf.blit(bt, (btn_back.centerx - bt.get_width() // 2, btn_back.centery - bt.get_height() // 2))

        btn_settings = pygame.Rect(w - pad - int(210 * s), bot_y, int(210 * s), bot_h)
        shov = btn_settings.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (52, 66, 98) if shov else (24, 34, 54), btn_settings, border_radius=int(10 * s))
        pygame.draw.rect(surf, (125, 211, 252) if shov else (148, 163, 184), btn_settings, max(1, int(2 * s)), border_radius=int(10 * s))
        st = self.font_sm.render("Paramètres", True, (248, 250, 252))
        surf.blit(st, (btn_settings.centerx - st.get_width() // 2, btn_settings.centery - st.get_height() // 2))

        info_rect = pygame.Rect(btn_back.right + int(18 * s), bot_y, btn_settings.left - btn_back.right - int(36 * s), bot_h)
        pygame.draw.rect(surf, (14, 22, 36), info_rect, border_radius=int(10 * s))
        pygame.draw.rect(surf, (94, 128, 156), info_rect, max(1, int(2 * s)), border_radius=int(10 * s))
        if hovered_world is not None:
            wid = hovered_world["id"]
            if hovered_world.get("playable") and wid in save.unlocked_worlds:
                extra = " • Dépouille présente !" if wid in save.corpses else ""
                msg = f"{hovered_world['name']}{extra} — Cliquer pour jouer"
                col = (134, 239, 172)
            elif wid in save.unlocked_worlds:
                msg = f"{hovered_world['name']} — Débloqué (contenu V2 à venir)"
                col = (253, 224, 71)
            else:
                msg = f"{hovered_world['name']} — Verrouillé ({hovered_world.get('coming_soon_note', 'V2')})"
                col = (148, 163, 184)
        else:
            msg = "Clique sur Lyon (ou Entrée) pour lancer la récolte d'âmes."
            col = (226, 232, 240)
        ms = self.font_sm.render(msg, True, col)
        surf.blit(ms, (info_rect.x + int(24 * s), info_rect.centery - ms.get_height() // 2))

        return node_rects, {"back": btn_back, "settings": btn_settings}
