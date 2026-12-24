"""Boss patterns, telegraphed ground hazards, and enemy movement/attack updates."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from .combat import Projectile, VisualEffect
from .geometry import move_enemy_with_steering
from .models import EnemyState, HazardZone

if TYPE_CHECKING:
    from .world_sim import WorldSim


def spawn_fire_pillars(
    sim: WorldSim,
    count: int,
    bcfg: dict[str, Any],
    delay_override: float | None = None,
) -> None:
    delay = float(delay_override if delay_override is not None else bcfg.get("pillar_delay", 2.0))
    radius = float(bcfg.get("pillar_radius", 42.0))
    dmg = float(bcfg.get("pillar_damage", 24.0)) * sim.diff_cfg["damage_mult"] * sim.world_dmg_mult
    living = sim._living_players()
    if not living:
        return
    for i in range(count):
        target = living[i % len(living)]
        jitter = 0.0 if i == 0 else sim.rng.uniform(35.0, 110.0)
        ang = sim.rng.uniform(0.0, 2.0 * math.pi)
        hx = max(radius + 20.0, min(sim.arena_w - radius - 20.0, target.x + math.cos(ang) * jitter))
        hy = max(radius + 20.0, min(sim.arena_h - radius - 20.0, target.y + math.sin(ang) * jitter))
        hid = sim._next_hazard_id
        sim._next_hazard_id += 1
        sim.hazards.append(
            HazardZone(
                id=hid,
                x=hx,
                y=hy,
                radius=radius,
                delay=delay,
                damage=dmg,
                color="#ff5d38",
                kind="fire_pillar",
            )
        )


def spawn_shockwave_stun(sim: WorldSim, count: int, bcfg: dict[str, Any], phase: int) -> None:
    base_delay = float(bcfg.get("shockwave_delay", 1.75))
    delay = max(1.25, base_delay - 0.2 * (phase - 1))
    radius = float(bcfg.get("shockwave_radius", 52.0)) + 8.0 * (phase - 1)
    dmg = float(bcfg.get("shockwave_damage", 18.0)) * sim.diff_cfg["damage_mult"] * sim.world_dmg_mult
    stun_dur = float(bcfg.get("stun_duration", 0.85)) + 0.15 * (phase - 1)
    ku_dur = float(bcfg.get("knockup_duration", 0.55)) + 0.10 * (phase - 1)
    kb_speed = 230.0 + 35.0 * (phase - 1)
    living = sim._living_players()
    if not living:
        return
    for i in range(count):
        target = living[i % len(living)]
        jitter = 0.0 if i == 0 else sim.rng.uniform(40.0, 95.0)
        ang = sim.rng.uniform(0.0, 2.0 * math.pi)
        hx = max(radius + 20.0, min(sim.arena_w - radius - 20.0, target.x + math.cos(ang) * jitter))
        hy = max(radius + 20.0, min(sim.arena_h - radius - 20.0, target.y + math.sin(ang) * jitter))
        hid = sim._next_hazard_id
        sim._next_hazard_id += 1
        sim.hazards.append(
            HazardZone(
                id=hid,
                x=hx,
                y=hy,
                radius=radius,
                delay=delay,
                damage=dmg,
                color="#c084fc",
                kind="shockwave_stun",
                stun_duration=stun_dur,
                knockup_duration=ku_dur,
                knockback_speed=kb_speed,
            )
        )


def update_hazards(sim: WorldSim, dt: float) -> None:
    if not sim.hazards:
        return
    kept: list[HazardZone] = []
    living = sim._living_players()
    for hz in sim.hazards:
        hz.age += dt
        if hz.age >= hz.delay:
            sim.effects.append(
                VisualEffect(kind="explosion", x=hz.x, y=hz.y, max_radius=hz.radius, duration=0.42, color=hz.color)
            )
            for p in living:
                dx = p.x - hz.x
                dy = p.y - hz.y
                reach = hz.radius + p.radius
                if dx * dx + dy * dy <= reach * reach:
                    can_hit = p.invuln_timer <= 0.0
                    sim._damage_player(p, hz.damage)
                    if hz.kind == "shockwave_stun" and can_hit and p.alive:
                        p.stun_timer = max(p.stun_timer, hz.stun_duration)
                        p.knockup_timer = max(p.knockup_timer, hz.knockup_duration)
                        p.knockup_duration = max(p.knockup_duration, hz.knockup_duration)
                        d = math.hypot(dx, dy)
                        if d > 1e-3:
                            nx, ny = dx / d, dy / d
                        else:
                            ang = sim.rng.uniform(0.0, 2.0 * math.pi)
                            nx, ny = math.cos(ang), math.sin(ang)
                        p.knock_vx = nx * hz.knockback_speed
                        p.knock_vy = ny * hz.knockback_speed
                        sim.set_toast("Étourdi et projeté !", duration=1.2)
            sim.emit_event("hit")
        else:
            kept.append(hz)
    sim.hazards = kept


def update_enemies(sim: WorldSim, dt: float) -> None:
    bcfg = sim.world_cfg.get("boss", {})
    alive: list[EnemyState] = []
    living_players = sim._living_players()

    for enemy in sim.enemies:
        if enemy.hp <= 0:
            continue
        enemy.anim_time += dt
        if enemy.hit_flash > 0.0:
            enemy.hit_flash = max(0.0, enemy.hit_flash - dt)

        target = sim._nearest_living_player(enemy.x, enemy.y)
        if target is not None:
            dx = target.x - enemy.x
            dy = target.y - enemy.y
            dist = math.hypot(dx, dy) or 1.0
            nx, ny = dx / dist, dy / dist
        else:
            nx, ny = 0.0, 0.0

        if enemy.is_boss:
            if enemy.multi_phase:
                phase = max(1, min(enemy.boss_max_phases, enemy.boss_phase))

                enemy.pillar_cooldown -= dt
                if enemy.pillar_cooldown <= 0.0:
                    pillar_cds = (4.8, 4.0, 3.3)
                    pillar_delays = (2.0, 1.7, 1.45)
                    enemy.pillar_cooldown = pillar_cds[min(2, phase - 1)]
                    spawn_fire_pillars(sim, 1 + phase, bcfg, delay_override=pillar_delays[min(2, phase - 1)])

                enemy.shockwave_cooldown -= dt
                if enemy.shockwave_cooldown <= 0.0:
                    shock_cds = (8.5, 7.0, 5.8)
                    enemy.shockwave_cooldown = shock_cds[min(2, phase - 1)]
                    shock_count = 2 if phase >= 3 else 1
                    spawn_shockwave_stun(sim, shock_count, bcfg, phase)

                if phase >= 2:
                    if enemy.spin_timer > 0.0:
                        enemy.spin_timer -= dt
                        enemy.spin_angle += (6.6 if phase >= 3 else 5.4) * dt
                        enemy.spin_fire_cd -= dt
                        if enemy.spin_fire_cd <= 0.0:
                            enemy.spin_fire_cd = 0.11 if phase >= 3 else 0.13
                            pspeed = float(bcfg.get("projectile_speed", 150.0)) * (1.12 if phase >= 3 else 1.0)
                            pdmg = float(bcfg.get("projectile_damage", 15.0)) * sim.diff_cfg["damage_mult"] * sim.world_dmg_mult
                            arms = 4 if phase >= 3 else 3
                            for i in range(arms):
                                ang = enemy.spin_angle + (2.0 * math.pi * i) / arms
                                sim.projectiles.append(
                                    Projectile(
                                        id=sim._alloc_proj_id(),
                                        x=enemy.x,
                                        y=enemy.y,
                                        vx=math.cos(ang) * pspeed,
                                        vy=math.sin(ang) * pspeed,
                                        radius=9.0 if sim.boss_room else 5.0,
                                        damage=pdmg,
                                        knockback=0.0,
                                        lifetime=3.0,
                                        kind="enemy_orb",
                                        friendly=False,
                                        color="#facc15" if phase >= 3 else "#ff5d73",
                                    )
                                )
                    else:
                        enemy.spin_cooldown -= dt
                        if enemy.spin_cooldown <= 0.0:
                            enemy.spin_timer = float(bcfg.get("spin_duration", 3.0))
                            enemy.spin_cooldown = 5.8 if phase >= 3 else 7.0
                            enemy.spin_fire_cd = 0.0

                enemy.summon_cooldown -= dt
                if enemy.summon_cooldown <= 0.0:
                    summon_cds = (11.0, 9.5, 8.0)
                    enemy.summon_cooldown = summon_cds[min(2, phase - 1)]
                    active_elites = sum(1 for e in sim.enemies if not e.is_boss and e.hp > 0)
                    cap = 5 + phase
                    if active_elites < cap:
                        count = 1 if phase == 1 else int(bcfg.get("summon_count", 2))
                        for _ in range(count):
                            ang = sim.rng.uniform(0.0, 2.0 * math.pi)
                            sim.spawn_enemy("mirror_elite", enemy.x + math.cos(ang) * 70.0, enemy.y + math.sin(ang) * 70.0)
                        sim.set_toast("Des Reflets d'Élite surgissent !", duration=2.5)

            phase_speed_mult = 1.0 + 0.12 * (enemy.boss_phase - 1)
            if enemy.spin_timer > 0.0:
                move_vx = nx * enemy.speed * 0.25
                move_vy = ny * enemy.speed * 0.25
            elif enemy.dash_timer > 0.0:
                enemy.dash_timer -= dt
                dash_speed = float(bcfg.get("dash_speed", 225.0)) * phase_speed_mult
                move_vx = enemy.dash_dir_x * dash_speed
                move_vy = enemy.dash_dir_y * dash_speed
            else:
                move_vx = nx * enemy.speed * phase_speed_mult
                move_vy = ny * enemy.speed * phase_speed_mult
                enemy.dash_cooldown -= dt
                if enemy.dash_cooldown <= 0.0:
                    enemy.dash_timer = float(bcfg.get("dash_duration", 0.48))
                    enemy.dash_cooldown = float(bcfg.get("dash_cooldown", 8.5))
                    enemy.dash_dir_x, enemy.dash_dir_y = nx, ny

            if enemy.spin_timer <= 0.0:
                enemy.volley_cooldown -= dt
                if enemy.volley_cooldown <= 0.0:
                    enemy.volley_cooldown = float(bcfg.get("volley_cooldown", 3.0))
                    vcount = int(bcfg.get("volley_count", 8))
                    pspeed = float(bcfg.get("projectile_speed", 135.0))
                    pdmg = float(bcfg.get("projectile_damage", 12.0)) * sim.diff_cfg["damage_mult"] * sim.world_dmg_mult
                    base_ang = math.atan2(ny, nx)
                    for i in range(vcount):
                        ang = base_ang + (2.0 * math.pi * i) / max(1, vcount)
                        sim.projectiles.append(
                            Projectile(
                                id=sim._alloc_proj_id(),
                                x=enemy.x,
                                y=enemy.y,
                                vx=math.cos(ang) * pspeed,
                                vy=math.sin(ang) * pspeed,
                                radius=9.0 if sim.boss_room else 5.0,
                                damage=pdmg,
                                knockback=0.0,
                                lifetime=3.2,
                                kind="enemy_orb",
                                friendly=False,
                                color="#ff5d73",
                            )
                        )
        else:
            move_vx = nx * enemy.speed
            move_vy = ny * enemy.speed

        enemy.vx *= math.pow(0.06, dt)
        enemy.vy *= math.pow(0.06, dt)
        move_enemy_with_steering(enemy, move_vx, move_vy, dt, sim._resolve_obstacles)

        for p in living_players:
            if not p.alive:
                continue
            contact = p.radius + enemy.radius
            cdx = p.x - enemy.x
            cdy = p.y - enemy.y
            if cdx * cdx + cdy * cdy <= contact * contact:
                sim._damage_player(p, enemy.damage)

        alive.append(enemy)

    sim.enemies = alive
