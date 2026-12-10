from __future__ import annotations

import datetime
from collections.abc import MutableMapping
from typing import Any

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

Base = declarative_base()


class Player(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    level = Column(Integer, default=1)
    xp = Column(Float, default=0.0)

    plastic_resources = relationship("PlasticResource", back_populates="player", cascade="all, delete-orphan")
    math_discoveries = relationship("MathDiscovery", back_populates="player", cascade="all, delete-orphan")


class PlasticResource(Base):
    __tablename__ = "plastic_resources"

    id = Column(Integer, primary_key=True)
    type = Column(String(50), nullable=False)  # PET, HDPE, LDPE
    weight_grams = Column(Float, nullable=False)
    collected_at = Column(DateTime, default=datetime.datetime.utcnow)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)

    player = relationship("Player", back_populates="plastic_resources")


class MathDiscovery(Base):
    __tablename__ = "math_discoveries"

    id = Column(Integer, primary_key=True)
    manifold_type = Column(String(100), nullable=False)  # Riemannian, Pseudo-Riemannian
    curvature_metric = Column(Float, nullable=False)
    coordinates = Column(String(100), nullable=False)
    discovered_at = Column(DateTime, default=datetime.datetime.utcnow)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)

    player = relationship("Player", back_populates="math_discoveries")


class NodeGraphNode(MutableMapping):
    """Dynamisches Dunder-Overlay für JSONPath-Traversierung und ORM-Mappings."""

    def __init__(self, node_id: str, data: dict[str, Any] | None = None) -> None:
        self.id = node_id
        self._data: dict[str, Any] = dict(data) if data is not None else {}

    def __getitem__(self, key: str) -> Any:
        if str(key).startswith("$"):
            return self._resolve_path(str(key))
        return self._data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        if str(key).startswith("$"):
            self._mutate_path(str(key), value)
        else:
            self._data[key] = value

    def __delitem__(self, key: str) -> None:
        del self._data[key]

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def _resolve_path(self, path: str) -> Any:
        if path == "$":
            return self._data
        clean_path = path[2:] if path.startswith("$.") else path[1:]
        current: Any = self._data
        for part in clean_path.split("."):
            if not part:
                continue
            if "[" in part and part.endswith("]"):
                key, idx_str = part[:-1].split("[", 1)
                container = current.get(key, []) if isinstance(current, dict) else getattr(current, key, [])
                current = container[int(idx_str)]
            else:
                current = current[part] if isinstance(current, dict) else getattr(current, part)
        return current

    def _mutate_path(self, path: str, value: Any) -> None:
        clean_path = path[2:] if path.startswith("$.") else path[1:]
        parts = clean_path.split(".")
        curr: dict[str, Any] = self._data
        for part in parts[:-1]:
            nxt = curr.setdefault(part, {})
            if not isinstance(nxt, dict):
                raise TypeError(f"Pfadsegment '{part}' ist kein Dict.")
            curr = nxt
        curr[parts[-1]] = value
