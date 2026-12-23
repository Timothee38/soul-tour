"""Serializable snapshot/input structures for future self-hosted multiplayer.

Not used for active networking in MVP V1; keeps `sim/` cleanly decoupled
from rendering and ready for WebSockets/UDP synchronization later.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from soul_tour.sim.world_sim import WorldSim


@dataclass
class PlayerInputPacket:
    """Compact input command sent from a client to the authoritative host."""

    player_id: str
    tick: int
    move_x: float
    move_y: float
    selected_upgrade_index: int | None = None


@dataclass
class EntitySnapshot:
    """Replicated entity summary inside a WorldSnapshot."""

    id: int
    kind: str
    x: float
    y: float
    hp: float
    max_hp: float
    is_boss: bool = False


@dataclass
class WorldSnapshot:
    """Minimal authoritative simulation state broadcast to clients."""

    tick: int
    world_id: str
    status: str
    elapsed: float
    player_x: float
    player_y: float
    player_hp: float
    player_level: int
    player_souls: int
    enemies: list[EntitySnapshot] = field(default_factory=list)
    soul_orb_count: int = 0
    corpse_active: bool = False


def serialize_packet(packet: PlayerInputPacket | WorldSnapshot) -> str:
    """Serialize a protocol dataclass to JSON string."""
    return json.dumps(asdict(packet), separators=(",", ":"))


def deserialize_packet(payload: str, packet_type: str = "input") -> PlayerInputPacket | WorldSnapshot:
    """Deserialize a JSON string into a PlayerInputPacket or WorldSnapshot."""
    raw: dict[str, Any] = json.loads(payload)
    if packet_type == "input":
        return PlayerInputPacket(
            player_id=str(raw["player_id"]),
            tick=int(raw["tick"]),
            move_x=float(raw["move_x"]),
            move_y=float(raw["move_y"]),
            selected_upgrade_index=raw.get("selected_upgrade_index"),
        )
    if packet_type == "snapshot":
        enemies = [
            EntitySnapshot(
                id=int(e["id"]),
                kind=str(e["kind"]),
                x=float(e["x"]),
                y=float(e["y"]),
                hp=float(e["hp"]),
                max_hp=float(e["max_hp"]),
                is_boss=bool(e.get("is_boss", False)),
            )
            for e in raw.get("enemies", [])
        ]
        return WorldSnapshot(
            tick=int(raw["tick"]),
            world_id=str(raw["world_id"]),
            status=str(raw["status"]),
            elapsed=float(raw["elapsed"]),
            player_x=float(raw["player_x"]),
            player_y=float(raw["player_y"]),
            player_hp=float(raw["player_hp"]),
            player_level=int(raw["player_level"]),
            player_souls=int(raw["player_souls"]),
            enemies=enemies,
            soul_orb_count=int(raw.get("soul_orb_count", 0)),
            corpse_active=bool(raw.get("corpse_active", False)),
        )
    raise ValueError(f"Unsupported packet_type: {packet_type}")


def snapshot_from_sim(sim: WorldSim) -> WorldSnapshot:
    """Capture a lightweight serializable snapshot from a running WorldSim."""
    return WorldSnapshot(
        tick=sim.tick,
        world_id=sim.world_id,
        status=sim.status.value,
        elapsed=round(sim.elapsed, 3),
        player_x=round(sim.player.x, 2),
        player_y=round(sim.player.y, 2),
        player_hp=round(sim.player.hp, 2),
        player_level=sim.player.level,
        player_souls=sim.player.souls,
        enemies=[
            EntitySnapshot(
                id=e.id,
                kind=e.enemy_type,
                x=round(e.x, 2),
                y=round(e.y, 2),
                hp=round(e.hp, 2),
                max_hp=round(e.max_hp, 2),
                is_boss=e.is_boss,
            )
            for e in sim.enemies
        ],
        soul_orb_count=len(sim.soul_orbs),
        corpse_active=bool(sim.corpse and not sim.corpse.recovered),
    )
