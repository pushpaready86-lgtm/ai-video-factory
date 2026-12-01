"""Reusable character profiles so recurring characters stay consistent across scenes and episodes."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Character:
    id: str
    name: str
    description: str                  # body, face, hair, age
    outfit: str = ""
    colors: list[str] = field(default_factory=list)
    reference_images: list[str] = field(default_factory=list)   # local paths
    seed: int | None = None           # reused with providers that support seeds
    notes: str = ""

    def prompt_block(self) -> str:
        parts = [f"{self.name}: {self.description}"]
        if self.outfit: parts.append(f"always wearing {self.outfit}")
        if self.colors: parts.append("signature colours " + ", ".join(self.colors))
        return "; ".join(parts)


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s: raise ValueError("character name needs letters or digits")
    return s


class CharacterStore:
    """JSON-file store. Milestone 2 moves this into the backend database."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def _read(self) -> dict:
        if not self.path.exists(): return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, ch: Character) -> None:
        data = self._read()
        data[ch.id] = asdict(ch)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, cid: str) -> Character:
        data = self._read()
        if cid not in data: raise KeyError(f"character '{cid}' not found")
        return Character(**data[cid])

    def get_many(self, ids: list[str]) -> list[Character]:
        return [self.get(i) for i in ids]

    def list(self) -> list[Character]:
        return [Character(**v) for v in self._read().values()]

    def delete(self, cid: str) -> None:
        data = self._read()
        data.pop(cid, None)
        self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
