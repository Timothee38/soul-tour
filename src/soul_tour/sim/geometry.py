"""Obstacle collision, alpha-bound fitting, and enemy steering helpers."""

from __future__ import annotations

import math
from typing import Any, Callable

from .models import EnemyState, ObstacleEntity


def fit_obstacles_to_alpha_bounds(
    obstacles: list[ObstacleEntity],
    obstacle_bounds: dict[str, dict[str, float]],
) -> list[ObstacleEntity]:
    """Tighten collision hitboxes to measured opaque PNG bounds and split tiled building bars."""
    fitted: list[ObstacleEntity] = []
    for obs in obstacles:
        b = obstacle_bounds.get(obs.sprite)
        if not b:
            fitted.append(obs)
            continue
        aspect = max(0.25, float(b.get("aspect", 1.0)))
        ox = max(0.0, min(0.45, float(b.get("ox", 0.0))))
        oy = max(0.0, min(0.45, float(b.get("oy", 0.0))))
        ow = max(0.25, min(1.0, float(b.get("ow", 1.0))))
        oh = max(0.25, min(1.0, float(b.get("oh", 1.0))))
        fx = max(0.0, min(0.45, float(b.get("fx", 0.0))))
        fw = max(0.30, min(1.0, float(b.get("fw", ow))))

        if obs.shape == "rect" and obs.blocks_projectiles:
            box_ratio = obs.vis_w / max(1.0, obs.vis_h)
            if obs.vis_w > 260.0 and box_ratio > aspect * 1.55:
                cols = max(2, int(round(obs.vis_w / max(190.0, obs.vis_h * aspect))))
                tile_w = obs.vis_w / cols
                for i in range(cols):
                    vx = obs.vis_x + i * tile_w
                    vy = obs.vis_y
                    vh = obs.vis_h
                    new_w = max(tile_w * 0.40, tile_w * fw)
                    new_x = vx + tile_w * fx
                    new_h = max(vh * 0.55, vh * min(1.0, oh))
                    fitted.append(
                        ObstacleEntity(
                            id=f"{obs.id}_{i}",
                            shape="rect",
                            sprite=obs.sprite,
                            x=new_x,
                            y=vy + (vh - new_h),
                            w=new_w,
                            h=new_h,
                            blocks_projectiles=True,
                            color=obs.color,
                            vis_x=vx,
                            vis_y=vy,
                            vis_w=tile_w,
                            vis_h=vh,
                        )
                    )
                continue
            if obs.vis_h > 250.0 and box_ratio < aspect * 0.65:
                rows = max(2, int(round(obs.vis_h / max(175.0, obs.vis_w / aspect))))
                tile_h = obs.vis_h / rows
                for i in range(rows):
                    vx = obs.vis_x
                    vy = obs.vis_y + i * tile_h
                    vw = obs.vis_w
                    new_w = max(vw * 0.40, vw * fw)
                    new_x = vx + vw * fx
                    new_h = max(tile_h * 0.55, tile_h * min(1.0, oh))
                    fitted.append(
                        ObstacleEntity(
                            id=f"{obs.id}_{i}",
                            shape="rect",
                            sprite=obs.sprite,
                            x=new_x,
                            y=vy + (tile_h - new_h),
                            w=new_w,
                            h=new_h,
                            blocks_projectiles=True,
                            color=obs.color,
                            vis_x=vx,
                            vis_y=vy,
                            vis_w=vw,
                            vis_h=tile_h,
                        )
                    )
                continue
            # Single-building footprint: trim transparent left/right margins and anchor at base
            new_w = max(obs.vis_w * 0.40, obs.vis_w * fw)
            new_x = obs.vis_x + obs.vis_w * fx
            new_h = max(obs.vis_h * 0.55, obs.vis_h * min(1.0, oh))
            obs.x = new_x
            obs.w = new_w
            obs.h = new_h
            obs.y = obs.vis_y + (obs.vis_h - new_h)
        elif obs.shape == "ellipse":
            obs.rx = max(24.0, obs.vis_rx * ow)
            obs.ry = max(20.0, obs.vis_ry * oh)
            obs.x = obs.vis_x + (ox + ow * 0.5 - 0.5) * 2.0 * obs.vis_rx
            obs.y = obs.vis_y + (oy + oh * 0.5 - 0.5) * 2.0 * obs.vis_ry
        elif obs.shape == "circle":
            obs.r = max(12.0, obs.r * max(0.45, min(1.0, fw * 1.15)))
        fitted.append(obs)
    return fitted


def push_out_ellipse(x: float, y: float, lx: float, ly: float, rx: float, ry: float) -> tuple[float, float]:
    if rx <= 0.0 or ry <= 0.0:
        return (x, y)
    nx = (x - lx) / rx
    ny = (y - ly) / ry
    dist_sq = nx * nx + ny * ny
    if dist_sq < 1.0:
        if dist_sq < 1e-6:
            nx, ny = -1.0, 0.0
        else:
            d = math.sqrt(dist_sq)
            nx /= d
            ny /= d
        return (lx + nx * (rx + 0.5), ly + ny * (ry + 0.5))
    return (x, y)


def resolve_obstacles(
    x: float,
    y: float,
    radius: float,
    arena_w: float,
    arena_h: float,
    lake: dict[str, Any] | None,
    obstacles: list[ObstacleEntity],
) -> tuple[float, float]:
    """Clamp inside arena bounds and push smoothly outside lake and world obstacles."""
    for _ in range(2):
        x = max(radius + 16.0, min(arena_w - radius - 16.0, x))
        y = max(radius + 16.0, min(arena_h - radius - 16.0, y))

        if lake:
            x, y = push_out_ellipse(
                x,
                y,
                float(lake.get("x", 0.0)),
                float(lake.get("y", 0.0)),
                float(lake.get("rx", 0.0)) + radius,
                float(lake.get("ry", 0.0)) + radius,
            )

        for obs in obstacles:
            if obs.shape == "circle":
                dx = x - obs.x
                dy = y - obs.y
                min_d = obs.r + radius
                dist_sq = dx * dx + dy * dy
                if dist_sq < min_d * min_d:
                    if dist_sq < 1e-6:
                        x = obs.x - min_d - 0.5
                    else:
                        d = math.sqrt(dist_sq)
                        x = obs.x + (dx / d) * (min_d + 0.5)
                        y = obs.y + (dy / d) * (min_d + 0.5)
            elif obs.shape == "ellipse":
                x, y = push_out_ellipse(x, y, obs.x, obs.y, obs.rx + radius, obs.ry + radius)
            else:
                left, top = obs.x, obs.y
                right, bottom = obs.x + obs.w, obs.y + obs.h
                cx = max(left, min(right, x))
                cy = max(top, min(bottom, y))
                dx = x - cx
                dy = y - cy
                dist_sq = dx * dx + dy * dy
                if dist_sq == 0.0 and left <= x <= right and top <= y <= bottom:
                    d_left = x - left
                    d_right = right - x
                    d_top = y - top
                    d_bottom = bottom - y
                    best = min(d_left, d_right, d_top, d_bottom)
                    if best == d_left:
                        x = left - radius - 0.5
                    elif best == d_right:
                        x = right + radius + 0.5
                    elif best == d_top:
                        y = top - radius - 0.5
                    else:
                        y = bottom + radius + 0.5
                elif dist_sq < radius * radius:
                    d = math.sqrt(dist_sq) or 1.0
                    x = cx + (dx / d) * (radius + 0.5)
                    y = cy + (dy / d) * (radius + 0.5)

    return (x, y)


def point_blocked_by_obstacle(
    x: float,
    y: float,
    radius: float,
    obstacles: list[ObstacleEntity],
) -> bool:
    """Return True if a projectile at (x, y) hits an obstacle that blocks projectiles."""
    for obs in obstacles:
        if not obs.blocks_projectiles:
            continue
        if obs.shape == "circle":
            dx = x - obs.x
            dy = y - obs.y
            reach = obs.r + radius
            if dx * dx + dy * dy <= reach * reach:
                return True
        elif obs.shape == "ellipse":
            rx = obs.rx + radius
            ry = obs.ry + radius
            if rx > 0.0 and ry > 0.0:
                if ((x - obs.x) / rx) ** 2 + ((y - obs.y) / ry) ** 2 <= 1.0:
                    return True
        else:
            left, top = obs.x, obs.y
            right, bottom = obs.x + obs.w, obs.y + obs.h
            cx = max(left, min(right, x))
            cy = max(top, min(bottom, y))
            dx = x - cx
            dy = y - cy
            if dx * dx + dy * dy <= radius * radius:
                return True
    return False


def move_enemy_with_steering(
    enemy: EnemyState,
    move_vx: float,
    move_vy: float,
    dt: float,
    resolve_fn: Callable[[float, float, float], tuple[float, float]],
) -> None:
    """Move enemy and steer smoothly around obstacles instead of getting stuck."""
    intended_dx = (move_vx + enemy.vx) * dt
    intended_dy = (move_vy + enemy.vy) * dt
    intended_dist = math.hypot(intended_dx, intended_dy)
    cand_x, cand_y = resolve_fn(enemy.x + intended_dx, enemy.y + intended_dy, enemy.radius)
    actual_dist = math.hypot(cand_x - enemy.x, cand_y - enemy.y)

    if intended_dist > 1e-4 and actual_dist < intended_dist * 0.85:
        base_ang = math.atan2(intended_dy, intended_dx)
        best_x, best_y, best_dist = cand_x, cand_y, actual_dist
        chosen_sign = enemy.steer_sign
        for deg in (65.0, 95.0, 130.0):
            ang = base_ang + math.radians(deg * enemy.steer_sign)
            rx, ry = resolve_fn(
                enemy.x + math.cos(ang) * intended_dist,
                enemy.y + math.sin(ang) * intended_dist,
                enemy.radius,
            )
            d = math.hypot(rx - enemy.x, ry - enemy.y)
            if d >= intended_dist * 0.75:
                best_x, best_y, best_dist = rx, ry, d
                chosen_sign = enemy.steer_sign
                break
        else:
            for deg in (65.0, 95.0, 130.0):
                ang = base_ang - math.radians(deg * enemy.steer_sign)
                rx, ry = resolve_fn(
                    enemy.x + math.cos(ang) * intended_dist,
                    enemy.y + math.sin(ang) * intended_dist,
                    enemy.radius,
                )
                d = math.hypot(rx - enemy.x, ry - enemy.y)
                if d > best_dist + 0.05:
                    best_x, best_y, best_dist = rx, ry, d
                    chosen_sign = -enemy.steer_sign
                    if d >= intended_dist * 0.75:
                        break
        enemy.steer_sign = chosen_sign
        enemy.x, enemy.y = best_x, best_y
    else:
        enemy.x, enemy.y = cand_x, cand_y
