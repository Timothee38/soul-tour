"""Deterministic structured obstacle layouts (streets, alleys, courtyards, canals, halls).

Pure Python with zero external imports so `sim/` stays strictly headless.
Expands each world's landmark obstacles into a denser, navigable labyrinthine arena
without dead-ends while keeping the spawn plaza and central lake completely clear.
"""

from __future__ import annotations

import math
from typing import Any

# Safe clearance rectangle around spawn_pos (default 520, 620)
_SPAWN_CLEAR_HALF_W = 190.0
_SPAWN_CLEAR_HALF_H = 180.0
_GAP_PADDING = 44.0


def _obs_bbox(obs: dict[str, Any]) -> tuple[float, float, float, float]:
    shape = str(obs.get("shape", "rect")).lower()
    x = float(obs.get("x", 0.0))
    y = float(obs.get("y", 0.0))
    if shape == "circle":
        r = float(obs.get("r", 24.0))
        return (x - r, y - r, x + r, y + r)
    if shape == "ellipse":
        rx = float(obs.get("rx", 40.0))
        ry = float(obs.get("ry", 30.0))
        return (x - rx, y - ry, x + rx, y + ry)
    w = float(obs.get("w", 80.0))
    h = float(obs.get("h", 60.0))
    return (x, y, x + w, y + h)


def _boxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    pad: float = 0.0,
) -> bool:
    return not (
        a[2] + pad <= b[0]
        or b[2] + pad <= a[0]
        or a[3] + pad <= b[1]
        or b[3] + pad <= a[1]
    )


def _archetype_slots(style: str) -> list[dict[str, Any]]:
    """Return structured, open-corridor obstacle slots for a 1600x1200 arena."""
    if style in ("boss_room", "custom"):
        return []

    if style == "city_grid":
        # Long traversing avenues/bars + staggered urban blocks
        return [
            {"kind": "rect", "x": 100, "y": 130, "w": 420, "h": 82},
            {"kind": "rect", "x": 760, "y": 130, "w": 440, "h": 82},
            {"kind": "rect", "x": 1290, "y": 150, "w": 170, "h": 340},
            {"kind": "rect", "x": 100, "y": 380, "w": 120, "h": 320},
            {"kind": "rect", "x": 810, "y": 390, "w": 360, "h": 76},
            {"kind": "rect", "x": 110, "y": 840, "w": 400, "h": 84},
            {"kind": "rect", "x": 760, "y": 880, "w": 430, "h": 84},
            {"kind": "rect", "x": 1290, "y": 670, "w": 170, "h": 310},
            {"kind": "circle", "x": 1110, "y": 620, "r": 28},
            {"kind": "circle", "x": 360, "y": 280, "r": 26},
            {"kind": "circle", "x": 1120, "y": 280, "r": 26},
            {"kind": "circle", "x": 620, "y": 950, "r": 28},
            {"kind": "circle", "x": 640, "y": 290, "r": 26},
            {"kind": "circle", "x": 420, "y": 1030, "r": 26},
        ]

    if style == "park_alleys":
        # Long garden hedges/bars + tree-lined alleys
        return [
            {"kind": "rect", "x": 140, "y": 150, "w": 380, "h": 64},
            {"kind": "rect", "x": 920, "y": 150, "w": 420, "h": 64},
            {"kind": "rect", "x": 1340, "y": 360, "w": 96, "h": 360},
            {"kind": "rect", "x": 120, "y": 960, "w": 420, "h": 64},
            {"kind": "rect", "x": 1120, "y": 820, "w": 340, "h": 72},
            {"kind": "circle", "x": 660, "y": 190, "r": 28},
            {"kind": "circle", "x": 160, "y": 460, "r": 28},
            {"kind": "circle", "x": 170, "y": 740, "r": 30},
            {"kind": "circle", "x": 760, "y": 990, "r": 30},
            {"kind": "circle", "x": 1080, "y": 990, "r": 30},
            {"kind": "circle", "x": 1390, "y": 960, "r": 32},
            {"kind": "circle", "x": 430, "y": 310, "r": 26},
        ]

    if style == "canals_bridges":
        # Long segmented canal bars with wide crossing gaps & dockside structures
        return [
            {"kind": "water", "x": 110, "y": 260, "w": 420, "h": 66},
            {"kind": "water", "x": 720, "y": 240, "w": 440, "h": 66},
            {"kind": "water", "x": 120, "y": 870, "w": 420, "h": 66},
            {"kind": "water", "x": 740, "y": 890, "w": 440, "h": 66},
            {"kind": "rect", "x": 140, "y": 115, "w": 320, "h": 72},
            {"kind": "rect", "x": 920, "y": 110, "w": 320, "h": 72},
            {"kind": "rect", "x": 1300, "y": 420, "w": 130, "h": 340},
            {"kind": "rect", "x": 110, "y": 440, "w": 120, "h": 310},
            {"kind": "rect", "x": 780, "y": 530, "w": 240, "h": 76},
            {"kind": "circle", "x": 880, "y": 730, "r": 28},
            {"kind": "circle", "x": 1340, "y": 1030, "r": 28},
            {"kind": "circle", "x": 450, "y": 1040, "r": 26},
            {"kind": "circle", "x": 620, "y": 140, "r": 26},
        ]

    if style == "ruins_courtyard":
        # Long temple walls & ceremonial colonnades
        return [
            {"kind": "rect", "x": 130, "y": 150, "w": 420, "h": 68},
            {"kind": "rect", "x": 130, "y": 218, "w": 68, "h": 260},
            {"kind": "rect", "x": 1020, "y": 150, "w": 420, "h": 68},
            {"kind": "rect", "x": 1372, "y": 218, "w": 68, "h": 260},
            {"kind": "rect", "x": 130, "y": 970, "w": 420, "h": 68},
            {"kind": "rect", "x": 130, "y": 720, "w": 68, "h": 250},
            {"kind": "rect", "x": 1020, "y": 970, "w": 420, "h": 68},
            {"kind": "rect", "x": 1372, "y": 720, "w": 68, "h": 250},
            {"kind": "rect", "x": 820, "y": 540, "w": 360, "h": 64},
            {"kind": "circle", "x": 760, "y": 220, "r": 28},
            {"kind": "circle", "x": 760, "y": 960, "r": 28},
            {"kind": "circle", "x": 1120, "y": 730, "r": 30},
            {"kind": "circle", "x": 580, "y": 140, "r": 26},
            {"kind": "circle", "x": 580, "y": 1030, "r": 26},
            {"kind": "circle", "x": 1480, "y": 560, "r": 26},
        ]

    # Default: "mirror_hall" — symmetrical colonnade of pillars & cover bars
    return [
        {"kind": "rect", "x": 140, "y": 160, "w": 360, "h": 76},
        {"kind": "rect", "x": 920, "y": 160, "w": 400, "h": 76},
        {"kind": "rect", "x": 140, "y": 460, "w": 96, "h": 300},
        {"kind": "rect", "x": 1340, "y": 460, "w": 96, "h": 300},
        {"kind": "rect", "x": 140, "y": 940, "w": 360, "h": 76},
        {"kind": "rect", "x": 920, "y": 940, "w": 400, "h": 76},
        {"kind": "rect", "x": 880, "y": 520, "w": 280, "h": 74},
        {"kind": "circle", "x": 720, "y": 260, "r": 28},
        {"kind": "circle", "x": 720, "y": 920, "r": 28},
        {"kind": "circle", "x": 1140, "y": 360, "r": 28},
        {"kind": "circle", "x": 1140, "y": 820, "r": 28},
        {"kind": "circle", "x": 580, "y": 140, "r": 26},
        {"kind": "circle", "x": 580, "y": 1030, "r": 26},
    ]


def _pick_theme_sprites(base_obstacles: list[dict[str, Any]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]], tuple[str, str]]:
    """Extract themed solid rect, solid circle, and flat water sprite choices."""
    rect_solids: list[tuple[str, str]] = []
    circle_solids: list[tuple[str, str]] = []
    water_choice: tuple[str, str] | None = None

    for o in base_obstacles:
        sp = str(o.get("sprite", "obstacle"))
        col = str(o.get("color", "#64748b"))
        shape = str(o.get("shape", "rect")).lower()
        blocks = bool(o.get("blocks_projectiles", False))
        if not blocks and water_choice is None and shape == "rect":
            water_choice = (sp, col)
        elif blocks and shape == "rect":
            rect_solids.append((sp, col))
        elif blocks and shape == "circle":
            circle_solids.append((sp, col))

    if not rect_solids:
        rect_solids = circle_solids[:2] if circle_solids else [("building", "#64748b")]
    if not circle_solids:
        circle_solids = rect_solids[:2] if rect_solids else [("tree", "#4ade80")]
    if water_choice is None:
        water_choice = ("river", "#38bdf8")
    return (rect_solids, circle_solids, water_choice)


def expand_world_obstacles(world_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Keep all landmark obstacles and fill open corridors according to `layout_style`."""
    base: list[dict[str, Any]] = [dict(o) for o in (world_cfg.get("obstacles") or [])]
    style = str(world_cfg.get("layout_style", "city_grid")).lower()
    slots = _archetype_slots(style)

    arena_size = world_cfg.get("arena_size", [1600, 1200])
    arena_w, arena_h = float(arena_size[0]), float(arena_size[1])
    spawn = world_cfg.get("spawn_pos", [520.0, 620.0])
    sx, sy = float(spawn[0]), float(spawn[1])
    spawn_box = (
        sx - _SPAWN_CLEAR_HALF_W,
        sy - _SPAWN_CLEAR_HALF_H,
        sx + _SPAWN_CLEAR_HALF_W,
        sy + _SPAWN_CLEAR_HALF_H,
    )

    lake = world_cfg.get("lake")
    lake_box: tuple[float, float, float, float] | None = None
    if isinstance(lake, dict):
        lx, ly = float(lake.get("x", 0.0)), float(lake.get("y", 0.0))
        rx, ry = float(lake.get("rx", 0.0)) + 52.0, float(lake.get("ry", 0.0)) + 52.0
        lake_box = (lx - rx, ly - ry, lx + rx, ly + ry)

    occupied = [_obs_bbox(o) for o in base]
    rect_solids, circle_solids, water_choice = _pick_theme_sprites(base)
    wid = str(world_cfg.get("id", "world"))

    result = list(base)
    r_idx = 0
    c_idx = 0

    for i, slot in enumerate(slots):
        kind = slot["kind"]
        if kind == "circle":
            cand: dict[str, Any] = {
                "id": f"{wid}_gen_{i}",
                "shape": "circle",
                "sprite": circle_solids[c_idx % len(circle_solids)][0],
                "color": circle_solids[c_idx % len(circle_solids)][1],
                "x": float(slot["x"]),
                "y": float(slot["y"]),
                "r": float(slot["r"]),
                "blocks_projectiles": True,
            }
            c_idx += 1
        elif kind == "water":
            cand = {
                "id": f"{wid}_gen_{i}",
                "shape": "rect",
                "sprite": water_choice[0],
                "color": water_choice[1],
                "x": float(slot["x"]),
                "y": float(slot["y"]),
                "w": float(slot["w"]),
                "h": float(slot["h"]),
                "blocks_projectiles": False,
            }
        else:
            cand = {
                "id": f"{wid}_gen_{i}",
                "shape": "rect",
                "sprite": rect_solids[r_idx % len(rect_solids)][0],
                "color": rect_solids[r_idx % len(rect_solids)][1],
                "x": float(slot["x"]),
                "y": float(slot["y"]),
                "w": float(slot["w"]),
                "h": float(slot["h"]),
                "blocks_projectiles": True,
            }
            r_idx += 1

        box = _obs_bbox(cand)
        if box[0] < 48.0 or box[1] < 48.0 or box[2] > arena_w - 48.0 or box[3] > arena_h - 48.0:
            continue
        if _boxes_overlap(box, spawn_box, pad=0.0):
            continue
        if lake_box is not None and _boxes_overlap(box, lake_box, pad=0.0):
            continue
        if any(_boxes_overlap(box, occ, pad=_GAP_PADDING) for occ in occupied):
            continue

        occupied.append(box)
        result.append(cand)

    return result
