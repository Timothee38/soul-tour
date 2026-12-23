"""Native HD (1080p/4K) Settings view: audio volumes, difficulty, and keybinds."""

from __future__ import annotations

import pygame

from soul_tour.sim.save_state import UserSettings

DIFFICULTY_LABELS: list[tuple[str, str, str]] = [
    ("easy", "Facile", "×0.75 • Boss Niv. 10"),
    ("medium", "Normal", "×1.0 • Boss Niv. 20"),
    ("hard", "Difficile", "×1.35 • Boss Niv. 30"),
]

KEYBIND_ROWS: list[tuple[str, str]] = [
    ("up", "Monter"),
    ("down", "Descendre"),
    ("left", "Gauche"),
    ("right", "Droite"),
    ("mute", "Couper / activer son"),
    ("fullscreen", "Plein écran"),
]


def _ui_scale(height: int) -> float:
    return max(0.55, height / 1080.0)


def format_difficulty_badge(difficulty: str) -> str:
    return {"easy": "FACILE", "medium": "NORMAL", "hard": "DIFFICILE"}.get(difficulty, "NORMAL")


class SettingsView:
    """Interactive settings panel rendered directly at window resolution."""

    def __init__(self) -> None:
        self._font_h: int = -1
        self.font_xs: pygame.font.Font
        self.font_sm: pygame.font.Font
        self.font_md: pygame.font.Font
        self.font_lg: pygame.font.Font

    def _ensure_fonts(self, height: int) -> float:
        s = _ui_scale(height)
        if height != self._font_h:
            self._font_h = height
            family = "segoeui,arial,dejavusans"
            self.font_xs = pygame.font.SysFont(family, max(12, int(17 * s)))
            self.font_sm = pygame.font.SysFont(family, max(14, int(21 * s)))
            self.font_md = pygame.font.SysFont(family, max(16, int(25 * s)), bold=True)
            self.font_lg = pygame.font.SysFont(family, max(24, int(44 * s)), bold=True)
        return s

    def draw(
        self,
        surf: pygame.Surface,
        settings: UserSettings,
        mouse_pos: tuple[int, int],
        rebinding_action: str | None = None,
    ) -> dict[str, pygame.Rect]:
        w, h = surf.get_size()
        s = self._ensure_fonts(h)
        bw = max(1, int(2 * s))
        rects: dict[str, pygame.Rect] = {}

        # Dark atmospheric backdrop
        surf.fill((12, 14, 28))
        for r in range(int(h * 0.65), int(80 * s), -int(55 * s)):
            t = max(0.0, min(1.0, 1.0 - r / (h * 0.65)))
            col = (int(14 + 20 * t), int(18 + 20 * t), int(34 + 34 * t))
            pygame.draw.circle(surf, col, (w // 2, h // 2), r)

        # Outer card panel
        pw = min(w - int(64 * s), int(1180 * s))
        ph = min(h - int(64 * s), int(920 * s))
        panel = pygame.Rect(w // 2 - pw // 2, h // 2 - ph // 2, pw, ph)
        pygame.draw.rect(surf, (16, 22, 40), panel, border_radius=int(18 * s))
        pygame.draw.rect(surf, (100, 128, 168), panel, max(2, int(3 * s)), border_radius=int(18 * s))

        # Title
        title = self.font_lg.render("PARAMÈTRES", True, (253, 224, 71))
        surf.blit(title, (w // 2 - title.get_width() // 2, panel.y + int(28 * s)))

        pad_x = panel.x + int(56 * s)
        inner_w = panel.width - int(112 * s)
        cur_y = panel.y + int(106 * s)

        # --- AUDIO SECTION ---
        sec_audio = self.font_md.render("AUDIO", True, (125, 211, 252))
        surf.blit(sec_audio, (pad_x, cur_y))
        cur_y += sec_audio.get_height() + int(18 * s)

        for key, label, value in (
            ("music", "Volume musique", settings.music_volume),
            ("sfx", "Volume effets", settings.sfx_volume),
        ):
            lbl = self.font_sm.render(label, True, (226, 232, 240))
            surf.blit(lbl, (pad_x, cur_y + int(8 * s)))

            btn_sz = int(42 * s)
            bar_x = pad_x + int(290 * s)
            bar_w = inner_w - int(490 * s)
            bar_h = int(20 * s)
            bar_y = cur_y + (btn_sz - bar_h) // 2

            minus_rect = pygame.Rect(bar_x - btn_sz - int(14 * s), cur_y, btn_sz, btn_sz)
            plus_rect = pygame.Rect(bar_x + bar_w + int(14 * s), cur_y, btn_sz, btn_sz)
            bar_rect = pygame.Rect(bar_x, bar_y, bar_w, bar_h)
            rects[f"{key}_minus"] = minus_rect
            rects[f"{key}_plus"] = plus_rect
            rects[f"{key}_bar"] = bar_rect

            for r, sym in ((minus_rect, "-"), (plus_rect, "+")):
                hov = r.collidepoint(mouse_pos)
                pygame.draw.rect(surf, (48, 64, 96) if hov else (28, 38, 62), r, border_radius=int(8 * s))
                pygame.draw.rect(surf, (125, 211, 252) if hov else (94, 114, 146), r, bw, border_radius=int(8 * s))
                ts = self.font_md.render(sym, True, (248, 250, 252))
                surf.blit(ts, (r.centerx - ts.get_width() // 2, r.centery - ts.get_height() // 2))

            pygame.draw.rect(surf, (30, 41, 59), bar_rect, border_radius=int(8 * s))
            fill_w = int(bar_w * max(0.0, min(1.0, value)))
            if fill_w > 0:
                pygame.draw.rect(surf, (56, 189, 248), (bar_x, bar_y, fill_w, bar_h), border_radius=int(8 * s))
            knob_x = bar_x + fill_w
            pygame.draw.circle(surf, (254, 249, 195), (knob_x, bar_y + bar_h // 2), int(14 * s))
            pygame.draw.rect(surf, (100, 128, 168), bar_rect, bw, border_radius=int(8 * s))

            pct = self.font_sm.render(f"{int(round(value * 100))}%", True, (254, 240, 138))
            surf.blit(pct, (plus_rect.right + int(18 * s), cur_y + int(8 * s)))

            cur_y += btn_sz + int(18 * s)

        cur_y += int(14 * s)

        # --- DIFFICULTY SECTION ---
        sec_diff = self.font_md.render("DIFFICULTÉ", True, (125, 211, 252))
        surf.blit(sec_diff, (pad_x, cur_y))
        cur_y += sec_diff.get_height() + int(18 * s)

        gap = int(22 * s)
        dw = (inner_w - gap * 2) // 3
        dh = int(84 * s)
        for i, (diff_id, diff_name, diff_desc) in enumerate(DIFFICULTY_LABELS):
            dr = pygame.Rect(pad_x + i * (dw + gap), cur_y, dw, dh)
            rects[f"diff_{diff_id}"] = dr
            selected = settings.difficulty == diff_id
            hov = dr.collidepoint(mouse_pos)
            accent = (74, 222, 128) if diff_id == "easy" else (253, 224, 71) if diff_id == "medium" else (255, 93, 115)
            bg = (34, 48, 76) if selected else (28, 38, 60) if hov else (20, 28, 46)
            pygame.draw.rect(surf, bg, dr, border_radius=int(10 * s))
            pygame.draw.rect(surf, accent if selected else (94, 114, 146), dr, max(2, int(3 * s)) if selected else bw, border_radius=int(10 * s))
            ns = self.font_md.render(diff_name, True, accent if selected else (248, 250, 252))
            ds = self.font_xs.render(diff_desc, True, (203, 213, 225))
            surf.blit(ns, (dr.centerx - ns.get_width() // 2, dr.y + int(14 * s)))
            surf.blit(ds, (dr.centerx - ds.get_width() // 2, dr.y + int(48 * s)))

        cur_y += dh + int(32 * s)

        # --- KEYBINDS SECTION ---
        sec_keys = self.font_md.render("TOUCHES", True, (125, 211, 252))
        surf.blit(sec_keys, (pad_x, cur_y))
        reset_w, reset_h = int(230 * s), int(38 * s)
        reset_rect = pygame.Rect(pad_x + inner_w - reset_w, cur_y - int(4 * s), reset_w, reset_h)
        rects["reset_keys"] = reset_rect
        rhov = reset_rect.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (58, 48, 78) if rhov else (36, 32, 54), reset_rect, border_radius=int(8 * s))
        pygame.draw.rect(surf, (196, 181, 253) if rhov else (118, 108, 152), reset_rect, bw, border_radius=int(8 * s))
        rt = self.font_xs.render("Réinitialiser (ZQSD)", True, (248, 250, 252))
        surf.blit(rt, (reset_rect.centerx - rt.get_width() // 2, reset_rect.centery - rt.get_height() // 2))
        cur_y += sec_keys.get_height() + int(18 * s)

        # 2-column grid for keybinds
        col_gap = int(32 * s)
        col_w = (inner_w - col_gap) // 2
        row_h = int(52 * s)
        for i, (action, label) in enumerate(KEYBIND_ROWS):
            col_i = i % 2
            row_i = i // 2
            rx = pad_x + col_i * (col_w + col_gap)
            ry = cur_y + row_i * (row_h + int(14 * s))
            lbl = self.font_sm.render(label, True, (226, 232, 240))
            surf.blit(lbl, (rx, ry + row_h // 2 - lbl.get_height() // 2))

            kb_w = int(210 * s)
            kb_rect = pygame.Rect(rx + col_w - kb_w, ry, kb_w, row_h)
            rects[f"bind_{action}"] = kb_rect
            is_active = rebinding_action == action
            hov = kb_rect.collidepoint(mouse_pos)
            bg = (74, 48, 92) if is_active else (44, 58, 86) if hov else (24, 34, 56)
            border = (253, 224, 71) if is_active else (125, 211, 252) if hov else (94, 114, 146)
            pygame.draw.rect(surf, bg, kb_rect, border_radius=int(8 * s))
            pygame.draw.rect(surf, border, kb_rect, max(2, int(3 * s)) if is_active else bw, border_radius=int(8 * s))
            key_text = "Touche..." if is_active else settings.keybinds.get(action, "?").upper()
            kt = self.font_sm.render(key_text, True, (254, 240, 138) if is_active else (248, 250, 252))
            surf.blit(kt, (kb_rect.centerx - kt.get_width() // 2, kb_rect.centery - kt.get_height() // 2))

        note = self.font_xs.render("Flèches directionnelles toujours actives en secours  •  Échap annule la capture", True, (148, 163, 184))
        surf.blit(note, (w // 2 - note.get_width() // 2, panel.bottom - int(124 * s)))

        # Back button
        back_w, back_h = int(260 * s), int(62 * s)
        back_rect = pygame.Rect(w // 2 - back_w // 2, panel.bottom - int(86 * s), back_w, back_h)
        rects["back"] = back_rect
        bhov = back_rect.collidepoint(mouse_pos)
        pygame.draw.rect(surf, (46, 146, 104) if bhov else (32, 110, 78), back_rect, border_radius=int(10 * s))
        pygame.draw.rect(surf, (134, 239, 172), back_rect, max(2, int(3 * s)) if bhov else bw, border_radius=int(10 * s))
        bt = self.font_md.render("RETOUR", True, (248, 250, 252))
        surf.blit(bt, (back_rect.centerx - bt.get_width() // 2, back_rect.centery - bt.get_height() // 2))

        return rects
