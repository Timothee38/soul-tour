"""Native HD (1080p/4K) HUD, clickable 3-card level-up overlay, and end overlays."""

from __future__ import annotations

import math

import pygame

from soul_tour.render.sprites import SpriteBank, hex_color
from soul_tour.sim.world_sim import RunStatus, WorldSim


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    """Wrap short French UI copy to fit cleanly inside a card or dialogue box."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        test = f"{cur} {word}".strip()
        if font.size(test)[0] <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _ui_scale(height: int) -> float:
    return max(0.55, height / 1080.0)


class HudRenderer:
    """Renders crisp antialiased HUD and overlays directly at window resolution."""

    def __init__(self, sprites: SpriteBank) -> None:
        self.sprites = sprites
        self._font_cache_h: int = -1
        self.font_xs: pygame.font.Font
        self.font_sm: pygame.font.Font
        self.font_md: pygame.font.Font
        self.font_lg: pygame.font.Font
        self._ensure_fonts(1080)

    def _ensure_fonts(self, height: int) -> float:
        s = _ui_scale(height)
        if height != self._font_cache_h:
            self._font_cache_h = height
            family = "segoeui,arial,dejavusans"
            self.font_xs = pygame.font.SysFont(family, max(12, int(17 * s)))
            self.font_sm = pygame.font.SysFont(family, max(14, int(21 * s)))
            self.font_md = pygame.font.SysFont(family, max(16, int(25 * s)), bold=True)
            self.font_lg = pygame.font.SysFont(family, max(24, int(40 * s)), bold=True)
        return s

    def draw_crosshair(self, surf: pygame.Surface, mouse_pos: tuple[int, int]) -> None:
        """Draw a subtle crisp spectral aiming reticle at the mouse cursor."""
        _, h = surf.get_size()
        s = _ui_scale(h)
        mx, my = int(mouse_pos[0]), int(mouse_pos[1])
        r_out = max(8, int(14 * s))
        gap = max(3, int(5 * s))
        arm = max(5, int(9 * s))
        w = max(1, int(2 * s))
        col = (186, 230, 253)
        pygame.draw.circle(surf, col, (mx, my), r_out, w)
        pygame.draw.line(surf, col, (mx - gap - arm, my), (mx - gap, my), w)
        pygame.draw.line(surf, col, (mx + gap, my), (mx + gap + arm, my), w)
        pygame.draw.line(surf, col, (mx, my - gap - arm), (mx, my - gap), w)
        pygame.draw.line(surf, col, (mx, my + gap), (mx, my + gap + arm), w)
        pygame.draw.circle(surf, (254, 249, 195), (mx, my), max(2, int(2.5 * s)))

    def draw_screen_frame(self, surf: pygame.Surface, frame_override: pygame.Surface | None = None) -> None:
        """Draw an optional LoL-style ornamental viewport border (PNG or subtle gold fallback)."""
        w, h = surf.get_size()
        if frame_override is not None:
            scaled = self.sprites.get_scaled(frame_override, w, h)
            surf.blit(scaled, (0, 0))
            return
        s = _ui_scale(h)
        gold = (196, 162, 86)
        dark = (22, 28, 42)
        t = max(2, int(3 * s))
        pygame.draw.rect(surf, dark, (0, 0, w, h), max(4, int(8 * s)))
        pygame.draw.rect(surf, gold, (max(2, int(4 * s)), max(2, int(4 * s)), w - max(4, int(8 * s)), h - max(4, int(8 * s))), max(1, int(2 * s)))
        # Subtle ornamental corner L-brackets
        arm = int(52 * s)
        inset = int(10 * s)
        for sx, sy, dx, dy in (
            (inset, inset, 1, 1),
            (w - inset, inset, -1, 1),
            (inset, h - inset, 1, -1),
            (w - inset, h - inset, -1, -1),
        ):
            pygame.draw.line(surf, gold, (sx, sy), (sx + dx * arm, sy), t)
            pygame.draw.line(surf, gold, (sx, sy), (sx, sy + dy * arm), t)
            pygame.draw.circle(surf, (246, 224, 152), (sx + dx * int(6 * s), sy + dy * int(6 * s)), max(2, int(4 * s)))

    def draw_run_hud(
        self,
        surf: pygame.Surface,
        sim: WorldSim,
        cam_x: float,
        cam_y: float,
        zoom: float,
    ) -> None:
        w, h = surf.get_size()
        s = self._ensure_fonts(h)
        bw = max(1, int(2 * s))

        # Full-width top XP bar
        xp_h = max(10, int(18 * s))
        xp_ratio = min(1.0, sim.player.xp / max(1, sim.player.xp_next))
        pygame.draw.rect(surf, (12, 18, 34), (0, 0, w, xp_h))
        if xp_ratio > 0:
            fill_w = int((w - 2) * xp_ratio)
            pygame.draw.rect(surf, (56, 189, 248), (1, 1, fill_w, xp_h - 2))
            pygame.draw.rect(surf, (186, 230, 253), (1, 1, fill_w, max(2, (xp_h - 2) // 3)))

        # Left status panel (Level + HP)
        pad = int(18 * s)
        left_rect = pygame.Rect(pad, xp_h + int(14 * s), int(330 * s), int(78 * s))
        pygame.draw.rect(surf, (14, 20, 38), left_rect, border_radius=int(10 * s))
        pygame.draw.rect(surf, (82, 98, 126), left_rect, bw, border_radius=int(10 * s))

        lv_txt = self.font_md.render(f"NIV. {sim.player.level}", True, (125, 211, 252))
        surf.blit(lv_txt, (left_rect.x + int(16 * s), left_rect.centery - lv_txt.get_height() // 2))

        hp_x = left_rect.x + int(118 * s)
        hp_w = left_rect.right - hp_x - int(18 * s)
        hp_h = int(20 * s)
        hp_y = left_rect.y + int(16 * s)
        hp_ratio = max(0.0, min(1.0, sim.player.hp / max(1.0, sim.player.max_hp)))
        pygame.draw.rect(surf, (48, 16, 26), (hp_x, hp_y, hp_w, hp_h), border_radius=int(6 * s))
        if hp_ratio > 0:
            pygame.draw.rect(surf, (239, 68, 68), (hp_x + 1, hp_y + 1, max(1, int((hp_w - 2) * hp_ratio)), hp_h - 2), border_radius=int(5 * s))
            pygame.draw.rect(surf, (252, 165, 165), (hp_x + 2, hp_y + 2, max(1, int((hp_w - 4) * hp_ratio)), max(2, hp_h // 4)), border_radius=int(3 * s))
        hp_label = self.font_xs.render(f"{int(math.ceil(sim.player.hp))} / {int(sim.player.max_hp)} PV", True, (255, 240, 240))
        surf.blit(hp_label, (hp_x + hp_w // 2 - hp_label.get_width() // 2, hp_y + hp_h + int(6 * s)))

        # Center timer / Boss level target
        mm, ss = int(sim.elapsed) // 60, int(sim.elapsed) % 60
        timer_str = f"{mm:02d}:{ss:02d}"
        if not sim.boss_spawned:
            sub_str = f"BOSS NIV. {sim.boss_level}"
            sub_col = (253, 224, 71) if (sim.boss_level - sim.player.level) <= 2 else (168, 182, 204)
        else:
            sub_str = "BOSS ACTIF"
            sub_col = (255, 93, 115)

        t_surf = self.font_md.render(timer_str, True, (248, 250, 252))
        s_surf = self.font_xs.render(sub_str, True, sub_col)
        surf.blit(t_surf, (w // 2 - t_surf.get_width() // 2, xp_h + int(14 * s)))
        surf.blit(s_surf, (w // 2 - s_surf.get_width() // 2, xp_h + int(44 * s)))

        # Right counters (Souls + Kills)
        right_rect = pygame.Rect(w - pad - int(290 * s), xp_h + int(14 * s), int(290 * s), int(64 * s))
        pygame.draw.rect(surf, (14, 20, 38), right_rect, border_radius=int(10 * s))
        pygame.draw.rect(surf, (82, 98, 126), right_rect, bw, border_radius=int(10 * s))
        souls_surf = self.font_sm.render(f"ÂMES  {sim.player.souls}", True, (94, 234, 212))
        kills_surf = self.font_sm.render(f"KO  {sim.player.kills}", True, (253, 230, 138))
        surf.blit(souls_surf, (right_rect.x + int(20 * s), right_rect.centery - souls_surf.get_height() // 2))
        surf.blit(kills_surf, (right_rect.right - kills_surf.get_width() - int(22 * s), right_rect.centery - kills_surf.get_height() // 2))

        # Bottom-left owned weapon chips
        chip_w = int(76 * s)
        chip_h = int(60 * s)
        icon_sz = int(42 * s)
        wx = pad
        wy = h - pad - chip_h
        for wid, lv in sim.player.weapons.items():
            rect = pygame.Rect(wx, wy, chip_w, chip_h)
            pygame.draw.rect(surf, (14, 20, 38), rect, border_radius=int(8 * s))
            pygame.draw.rect(surf, (100, 116, 139), rect, bw, border_radius=int(8 * s))
            icon = self.sprites.get_scaled(self.sprites.get_icon(wid), icon_sz, icon_sz)
            surf.blit(icon, (wx + int(6 * s), wy + (chip_h - icon_sz) // 2))
            lv_s = self.font_sm.render(str(lv), True, (248, 250, 252))
            surf.blit(lv_s, (rect.right - lv_s.get_width() - int(8 * s), rect.bottom - lv_s.get_height() - int(4 * s)))
            wx += chip_w + int(10 * s)

        # Boss health bar
        boss = sim.get_boss()
        if boss is not None:
            bar_w = int(640 * s)
            bar_h = int(22 * s)
            bx = w // 2 - bar_w // 2
            by = xp_h + int(84 * s)
            ratio = max(0.0, min(1.0, boss.hp / max(1.0, boss.max_hp)))
            pygame.draw.rect(surf, (28, 10, 18), (bx - 3, by - 3, bar_w + 6, bar_h + 6), border_radius=int(7 * s))
            pygame.draw.rect(surf, (255, 93, 115), (bx, by, int(bar_w * ratio), bar_h), border_radius=int(5 * s))
            pygame.draw.rect(surf, (253, 224, 71), (bx - 3, by - 3, bar_w + 6, bar_h + 6), bw, border_radius=int(7 * s))
            bname = self.font_sm.render(boss.name.upper(), True, (254, 240, 138))
            surf.blit(bname, (w // 2 - bname.get_width() // 2, by + bar_h + int(8 * s)))

        # Off-screen corpse direction indicator
        if sim.corpse is not None and not sim.corpse.recovered:
            sx = (sim.corpse.x - cam_x) * zoom
            sy = (sim.corpse.y - cam_y) * zoom
            margin = int(32 * s)
            if sx < margin or sx > w - margin or sy < margin or sy > h - margin:
                ang = math.atan2(sy - h * 0.5, sx - w * 0.5)
                ix = max(int(60 * s), min(w - int(60 * s), int(w * 0.5 + math.cos(ang) * (w * 0.42))))
                iy = max(int(120 * s), min(h - int(65 * s), int(h * 0.5 + math.sin(ang) * (h * 0.39))))
                tip = (int(ix + math.cos(ang) * 22 * s), int(iy + math.sin(ang) * 22 * s))
                left = (int(ix + math.cos(ang + 2.4) * 16 * s), int(iy + math.sin(ang + 2.4) * 16 * s))
                right = (int(ix + math.cos(ang - 2.4) * 16 * s), int(iy + math.sin(ang - 2.4) * 16 * s))
                pygame.draw.polygon(surf, (196, 181, 253), [tip, left, right])
                tag = self.font_xs.render("CORPS", True, (221, 214, 254))
                surf.blit(tag, (ix - tag.get_width() // 2, iy + int(20 * s)))

        # Small controls hint (bottom-right)
        hint_c = self.font_xs.render("ZQSD : bouger  •  Souris : viser  •  M : son  •  F11 : plein écran", True, (186, 198, 216))
        surf.blit(hint_c, (w - pad - hint_c.get_width(), h - pad - hint_c.get_height()))

        # Toast banner
        if sim.toast_message:
            msg = self.font_sm.render(sim.toast_message, True, (254, 249, 195))
            tw = msg.get_width() + int(38 * s)
            th = msg.get_height() + int(18 * s)
            tx = w // 2 - tw // 2
            ty = h - int(104 * s)
            pygame.draw.rect(surf, (14, 20, 38), (tx, ty, tw, th), border_radius=int(8 * s))
            pygame.draw.rect(surf, (250, 204, 21), (tx, ty, tw, th), bw, border_radius=int(8 * s))
            surf.blit(msg, (tx + int(19 * s), ty + int(9 * s)))

    def draw_level_up_overlay(
        self, surf: pygame.Surface, sim: WorldSim, mouse_pos: tuple[int, int]
    ) -> list[pygame.Rect]:
        w, h = surf.get_size()
        s = self._ensure_fonts(h)
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((6, 10, 20, 190))
        surf.blit(dim, (0, 0))

        title = self.font_lg.render("MONTÉE DE NIVEAU", True, (125, 211, 252))
        hint = self.font_sm.render("Choisis une carte  (clic souris ou touches 1 / 2 / 3)", True, (203, 213, 225))
        surf.blit(title, (w // 2 - title.get_width() // 2, int(115 * s)))
        surf.blit(hint, (w // 2 - hint.get_width() // 2, int(174 * s)))

        card_w = int(340 * s)
        card_h = int(430 * s)
        gap = int(42 * s)
        total_w = card_w * 3 + gap * 2
        start_x = w // 2 - total_w // 2
        start_y = int(260 * s)
        icon_sz = int(88 * s)

        rects: list[pygame.Rect] = []
        for idx, card in enumerate(sim.pending_cards):
            rx = start_x + idx * (card_w + gap)
            rect = pygame.Rect(rx, start_y, card_w, card_h)
            rects.append(rect)
            hovered = rect.collidepoint(mouse_pos)
            accent = hex_color(card.color)

            # Soft drop shadow
            shadow = rect.move(0, int(8 * s))
            pygame.draw.rect(surf, (4, 6, 14), shadow, border_radius=int(14 * s))

            bg = (30, 42, 68) if hovered else (16, 24, 42)
            pygame.draw.rect(surf, bg, rect, border_radius=int(14 * s))
            pygame.draw.rect(
                surf,
                accent if hovered else (94, 108, 134),
                rect,
                max(2, int(4 * s)) if hovered else max(1, int(2 * s)),
                border_radius=int(14 * s),
            )

            # Top accent stripe & hotkey pill
            pygame.draw.rect(surf, accent, (rx + int(16 * s), start_y + int(14 * s), card_w - int(32 * s), max(4, int(8 * s))), border_radius=int(4 * s))
            key_badge = self.font_md.render(f"[{idx + 1}]", True, (254, 240, 138))
            surf.blit(key_badge, (rx + card_w - key_badge.get_width() - int(20 * s), start_y + int(34 * s)))

            # Crisp HD icon
            icon_key = card.item_id if card.kind in ("new_weapon", "weapon_upgrade") else "seal"
            icon = self.sprites.get_scaled(self.sprites.get_icon(icon_key), icon_sz, icon_sz)
            surf.blit(icon, (rx + card_w // 2 - icon_sz // 2, start_y + int(76 * s)))

            # Title & subtitle
            cy = start_y + int(186 * s)
            for line in wrap_text(card.title, self.font_md, card_w - int(36 * s))[:2]:
                ls = self.font_md.render(line, True, (248, 250, 252))
                surf.blit(ls, (rx + card_w // 2 - ls.get_width() // 2, cy))
                cy += ls.get_height() + int(4 * s)

            sub = self.font_xs.render(card.subtitle, True, accent)
            surf.blit(sub, (rx + card_w // 2 - sub.get_width() // 2, cy + int(6 * s)))
            cy += sub.get_height() + int(28 * s)

            # Description
            for line in wrap_text(card.description, self.font_sm, card_w - int(44 * s))[:4]:
                ds = self.font_sm.render(line, True, (203, 213, 225))
                surf.blit(ds, (rx + card_w // 2 - ds.get_width() // 2, cy))
                cy += ds.get_height() + int(6 * s)

        return rects

    def draw_end_overlay(
        self, surf: pygame.Surface, sim: WorldSim, mouse_pos: tuple[int, int]
    ) -> dict[str, pygame.Rect]:
        w, h = surf.get_size()
        s = self._ensure_fonts(h)
        victory = sim.status == RunStatus.VICTORY
        dim = pygame.Surface((w, h), pygame.SRCALPHA)
        dim.fill((8, 12, 22, 200))
        surf.blit(dim, (0, 0))

        pw, ph = int(760 * s), int(420 * s)
        panel = pygame.Rect(w // 2 - pw // 2, h // 2 - ph // 2, pw, ph)
        accent = (74, 222, 128) if victory else (255, 93, 115)
        pygame.draw.rect(surf, (15, 23, 42), panel, border_radius=int(16 * s))
        pygame.draw.rect(surf, accent, panel, max(2, int(4 * s)), border_radius=int(16 * s))

        heading = "VICTOIRE — LYON PURIFIÉ" if victory else "PASSEUR TOMBÉ"
        h_surf = self.font_lg.render(heading, True, accent)
        surf.blit(h_surf, (w // 2 - h_surf.get_width() // 2, panel.y + int(42 * s)))

        mm, ss = int(sim.elapsed) // 60, int(sim.elapsed) % 60
        stats = [
            f"Temps : {mm:02d}:{ss:02d}   •   Niveau : {sim.player.level}",
            f"Ennemis vaincus : {sim.player.kills}   •   Âmes : {sim.player.souls}",
            f"+{sim.victory_souls_reward} âmes ajoutées à la Lanterne !"
            if victory
            else "Votre dépouille attend sur Lyon (1–2 objets récupérables).",
        ]
        sy = panel.y + int(128 * s)
        for line in stats:
            ls = self.font_sm.render(line, True, (226, 232, 240))
            surf.blit(ls, (w // 2 - ls.get_width() // 2, sy))
            sy += ls.get_height() + int(18 * s)

        bw_btn, bh_btn = int(280 * s), int(72 * s)
        btn_retry = pygame.Rect(w // 2 - bw_btn - int(22 * s), panel.bottom - int(112 * s), bw_btn, bh_btn)
        btn_map = pygame.Rect(w // 2 + int(22 * s), panel.bottom - int(112 * s), bw_btn, bh_btn)

        for rect, label, primary in (
            (btn_retry, "Rejouer Lyon", True),
            (btn_map, "Carte du monde", False),
        ):
            hov = rect.collidepoint(mouse_pos)
            fill = (42, 128, 92) if (primary and hov) else (30, 96, 70) if primary else (48, 62, 92) if hov else (30, 41, 59)
            border = (134, 239, 172) if primary else (148, 163, 184)
            pygame.draw.rect(surf, fill, rect, border_radius=int(10 * s))
            pygame.draw.rect(surf, border, rect, max(1, int(2 * s)), border_radius=int(10 * s))
            ls = self.font_md.render(label, True, (248, 250, 252))
            surf.blit(ls, (rect.centerx - ls.get_width() // 2, rect.centery - ls.get_height() // 2))

        return {"retry": btn_retry, "map": btn_map}
