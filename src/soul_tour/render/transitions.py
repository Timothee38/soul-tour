"""Smooth screen transitions: fade, map zoom into a selected city, and circular iris wipe."""

from __future__ import annotations

import math
from typing import Callable

import pygame

_COLORKEY = (255, 0, 255)
_BG_DARK = (8, 10, 18)


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_in_quad(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t


class TransitionManager:
    """Non-blocking two-phase screen transition controller (out -> callback -> in)."""

    def __init__(self) -> None:
        self.active: bool = False
        self.kind: str = "fade"  # "fade" | "map_zoom" | "iris"
        self.phase: str = "idle"  # "idle" | "out" | "in"
        self._timer: float = 0.0
        self._out_dur: float = 0.22
        self._in_dur: float = 0.22
        self._on_midpoint: Callable[[], None] | None = None
        self._snapshot: pygame.Surface | None = None
        self._focus_pos: tuple[int, int] | None = None
        self._mask_cache: pygame.Surface | None = None

    @property
    def blocking_input(self) -> bool:
        return self.active and self.phase == "out"

    def start(
        self,
        kind: str,
        on_midpoint: Callable[[], None],
        snapshot: pygame.Surface | None = None,
        focus_pos: tuple[int, int] | None = None,
    ) -> None:
        """Start a transition; ignores duplicate calls while already closing."""
        if self.phase == "out":
            return
        self.kind = kind
        self.phase = "out"
        self.active = True
        self._timer = 0.0
        self._on_midpoint = on_midpoint
        self._snapshot = snapshot.copy() if snapshot is not None else None
        self._focus_pos = focus_pos

        if kind == "map_zoom":
            self._out_dur = 0.52
            self._in_dur = 0.36
        elif kind == "iris":
            self._out_dur = 0.44
            self._in_dur = 0.36
        else:
            self._out_dur = 0.20
            self._in_dur = 0.22

    def update(self, dt: float) -> None:
        if not self.active:
            return
        self._timer += max(0.0, float(dt))
        if self.phase == "out" and self._timer >= self._out_dur:
            self._timer = 0.0
            self.phase = "in"
            cb = self._on_midpoint
            self._on_midpoint = None
            if cb is not None:
                cb()
        elif self.phase == "in" and self._timer >= self._in_dur:
            self.active = False
            self.phase = "idle"
            self._snapshot = None

    def _get_iris_mask(self, size: tuple[int, int]) -> pygame.Surface:
        if self._mask_cache is None or self._mask_cache.get_size() != size:
            mask = pygame.Surface(size)
            mask.set_colorkey(_COLORKEY)
            self._mask_cache = mask
        return self._mask_cache

    def draw(self, surf: pygame.Surface) -> None:
        if not self.active:
            return
        w, h = surf.get_size()
        fx, fy = self._focus_pos if self._focus_pos is not None else (w // 2, h // 2)
        fx = max(0, min(w, int(fx)))
        fy = max(0, min(h, int(fy)))

        if self.phase == "out":
            progress = min(1.0, self._timer / max(0.01, self._out_dur))
        else:
            progress = min(1.0, self._timer / max(0.01, self._in_dur))

        if self.kind == "map_zoom" and self.phase == "out" and self._snapshot is not None:
            e = _ease_in_quad(progress)
            zoom = 1.0 + e * 2.0
            crop_w = max(16, int(w / zoom))
            crop_h = max(16, int(h / zoom))
            # Shift focus smoothly toward the screen center as we zoom in
            cx = int(w * 0.5 + (fx - w * 0.5) * min(1.0, e * 1.4))
            cy = int(h * 0.5 + (fy - h * 0.5) * min(1.0, e * 1.4))
            rx = max(0, min(w - crop_w, cx - crop_w // 2))
            ry = max(0, min(h - crop_h, cy - crop_h // 2))
            cropped = self._snapshot.subsurface(pygame.Rect(rx, ry, crop_w, crop_h))
            pygame.transform.smoothscale(cropped, (w, h), surf)
            # Soft dark fade overlay as we enter the level
            alpha = int(255 * max(0.0, (progress - 0.15) / 0.85))
            if alpha > 0:
                overlay = pygame.Surface((w, h), pygame.SRCALPHA)
                overlay.fill((*_BG_DARK, alpha))
                surf.blit(overlay, (0, 0))
            return

        if self.kind == "iris":
            max_r = int(math.hypot(max(fx, w - fx), max(fy, h - fy))) + 16
            if self.phase == "out":
                radius = int(max_r * (1.0 - _ease_in_out(progress)))
            else:
                radius = int(max_r * _ease_in_out(progress))
            mask = self._get_iris_mask((w, h))
            mask.fill(_BG_DARK)
            if radius > 0:
                pygame.draw.circle(mask, _COLORKEY, (fx, fy), radius)
            surf.blit(mask, (0, 0))
            return

        # Standard smooth fade (and fade-in half of map_zoom)
        if self.phase == "out":
            alpha = int(255 * _ease_in_out(progress))
        else:
            alpha = int(255 * (1.0 - _ease_in_out(progress)))
        if alpha > 0:
            overlay = pygame.Surface((w, h), pygame.SRCALPHA)
            overlay.fill((*_BG_DARK, alpha))
            surf.blit(overlay, (0, 0))
