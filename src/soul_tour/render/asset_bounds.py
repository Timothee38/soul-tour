"""One-shot PNG alpha bounding-box scanner for obstacle hitboxes (lives outside sim/)."""

from __future__ import annotations

import os
from pathlib import Path


def scan_obstacle_alpha_bounds(
    obstacles_dir: Path,
    min_alpha: int = 24,
) -> dict[str, dict[str, float]]:
    """Measure opaque alpha bounds and bottom-35% ground footprint for each obstacle PNG.

    Returns `{sprite_stem: {"aspect", "ox", "oy", "ow", "oh", "fx", "fw"}}` with values
    normalized to `[0, 1]`. Gracefully returns `{}` if pygame is unavailable or dir missing.
    """
    if not obstacles_dir.exists():
        return {}
    try:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame  # type: ignore[import-not-found]
    except Exception:
        return {}

    bounds: dict[str, dict[str, float]] = {}
    for png in sorted(obstacles_dir.rglob("*.png")):
        try:
            surf = pygame.image.load(str(png))
            w, h = surf.get_size()
            if w <= 0 or h <= 0:
                continue
            r = surf.get_bounding_rect(min_alpha=min_alpha)
            if r.w <= 0 or r.h <= 0:
                continue

            # Bottom 35% of the opaque region approximates the 2.5D ground footprint
            slice_h = max(1, int(round(r.h * 0.35)))
            slice_y = max(0, min(h - slice_h, r.bottom - slice_h))
            foot_surf = surf.subsurface(pygame.Rect(0, slice_y, w, slice_h))
            fr = foot_surf.get_bounding_rect(min_alpha=min_alpha)
            if fr.w <= 0:
                fr = r

            bounds[png.stem] = {
                "aspect": round(w / h, 4),
                "ox": round(r.x / w, 4),
                "oy": round(r.y / h, 4),
                "ow": round(r.w / w, 4),
                "oh": round(r.h / h, 4),
                "fx": round(fr.x / w, 4),
                "fw": round(fr.w / w, 4),
            }
        except Exception:
            continue
    return bounds
