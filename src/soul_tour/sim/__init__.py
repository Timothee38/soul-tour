"""Headless simulation layer for Soul Tour (no pygame imports allowed)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXED_DT: float = 1.0 / 60.0
MAX_DT: float = 0.05

# src/soul_tour/sim/__init__.py -> repo root is 3 parents up
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]
DATA_DIR: Path = PROJECT_ROOT / "data"


def load_worlds_data(data_dir: Path | None = None) -> dict[str, Any]:
    """Load worlds.json and hydrate `worlds` from `data/worlds/<id>.json` when split."""
    base = data_dir or DATA_DIR
    target = base / "worlds.json"
    with target.open("r", encoding="utf-8") as fh:
        data: dict[str, Any] = json.load(fh)
    if "worlds" not in data and isinstance(data.get("world_files"), list):
        worlds_dir = base / "worlds"
        loaded: list[dict[str, Any]] = []
        for wid in data["world_files"]:
            wpath = worlds_dir / f"{wid}.json"
            with wpath.open("r", encoding="utf-8") as wfh:
                loaded.append(json.load(wfh))
        data["worlds"] = loaded
    return data


def load_json_data(filename: str, data_dir: Path | None = None) -> dict[str, Any]:
    """Load a JSON file from the data directory."""
    if filename == "worlds.json":
        return load_worlds_data(data_dir)
    target = (data_dir or DATA_DIR) / filename
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def load_all_game_data(data_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return (worlds_data, weapons_data, upgrades_data)."""
    base = data_dir or DATA_DIR
    return (
        load_worlds_data(base),
        load_json_data("weapons.json", base),
        load_json_data("upgrades.json", base),
    )


def load_classes_data(data_dir: Path | None = None) -> dict[str, Any]:
    """Load classes.json if present, returning an empty dict otherwise."""
    base = data_dir or DATA_DIR
    target = base / "classes.json"
    if not target.exists():
        return {}
    return load_json_data("classes.json", base)


def load_story_data(data_dir: Path | None = None) -> dict[str, Any]:
    """Load story.json if present, returning an empty dict otherwise."""
    base = data_dir or DATA_DIR
    target = base / "story.json"
    if not target.exists():
        return {}
    return load_json_data("story.json", base)
