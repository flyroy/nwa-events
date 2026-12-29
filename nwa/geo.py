"""Town lookup: which ring a town is in and how far it is from Rogers."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

TOWNS_FILE = Path(__file__).resolve().parent.parent / "config" / "towns.yaml"
_STATE = re.compile(r",?\s*(ar|ark|arkansas|ok|okla|oklahoma|mo|missouri)\.?$")


def _key(town: str) -> str:
    t = town.lower().strip()
    t = _STATE.sub("", t)
    t = re.sub(r"[^a-z ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


@lru_cache(maxsize=1)
def _table(path: str = str(TOWNS_FILE)) -> dict[str, tuple[str, tuple[str, int]]]:
    data = yaml.safe_load(Path(path).read_text())
    table: dict[str, tuple[str, tuple[str, int]]] = {}
    for name, info in data["towns"].items():
        entry = (name, (info["ring"], int(info["miles"])))
        table[_key(name)] = entry
        for alias in info.get("aliases", []):
            table[_key(alias)] = entry
    return table


def lookup(town: str | None) -> tuple[str, int] | None:
    if not town:
        return None
    hit = _table().get(_key(town))
    return hit[1] if hit else None


def canonical(town: str | None) -> str | None:
    """The town's name as towns.yaml spells it (aliases and misspellings mapped)."""
    hit = _table().get(_key(town)) if town else None
    return hit[0] if hit else None
