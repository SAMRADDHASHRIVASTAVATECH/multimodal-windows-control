from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

PortKind = Literal["bool", "float", "vec2", "vec3", "event", "any", "str"]


@dataclass(frozen=True)
class Port:
    id: str
    title: str
    kind: PortKind
    optional: bool = False


@dataclass(frozen=True)
class Param:
    id: str
    title: str
    kind: str  # float | int | bool | str | choice | key
    default: Any
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[str, ...] | None = None
    unit: str = ""


@dataclass(frozen=True)
class BlockDef:
    id: str
    title: str
    category: str  # input | logic | output
    group: str
    description: str
    inputs: tuple[Port, ...] = ()
    outputs: tuple[Port, ...] = ()
    params: tuple[Param, ...] = ()
    tags: tuple[str, ...] = ()
    signal: str | None = None  # for input blocks
    action: str | None = None  # for output blocks


def kinds_compatible(src: PortKind, dst: PortKind) -> bool:
    if dst == "any" or src == "any":
        return True
    if src == dst:
        return True
    if src == "event" and dst == "bool":
        return True
    if src == "bool" and dst == "event":
        return True
    if src == "float" and dst == "bool":
        return True  # implicit threshold
    if src == "vec2" and dst == "float":
        return True  # magnitude
    return False


def coerce(value: Any, src: PortKind, dst: PortKind) -> Any:
    if src == dst or dst == "any":
        return value
    if src == "event" and dst == "bool":
        return bool(value)
    if src == "bool" and dst == "event":
        return bool(value)
    if src == "float" and dst == "bool":
        try:
            return float(value) >= 0.5
        except (TypeError, ValueError):
            return False
    if src == "vec2" and dst == "float":
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            return float((value[0] ** 2 + value[1] ** 2) ** 0.5)
        return 0.0
    if src == "str" and dst == "bool":
        return bool(value)
    if dst == "str":
        return "" if value is None else str(value)
    return value
