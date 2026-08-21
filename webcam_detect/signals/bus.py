"""Named detection signals. Mapping consumes these; detection never sees Windows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SignalValue:
    id: str
    title: str
    kind: str  # bool | float | vec2 | vec3 | event
    value: Any
    confidence: float = 1.0
    visible: bool = True


class SignalBus:
    def __init__(self) -> None:
        self._vals: dict[str, SignalValue] = {}
        self.dt: float = 1 / 30

    def set(self, sid: str, title: str, kind: str, value: Any, confidence: float = 1.0, visible: bool = True) -> None:
        self._vals[sid] = SignalValue(sid, title, kind, value, float(confidence), bool(visible))

    def get(self, sid: str) -> SignalValue | None:
        return self._vals.get(sid)

    def value(self, sid: str, default: Any = None) -> Any:
        s = self._vals.get(sid)
        return default if s is None else s.value

    def items(self) -> dict[str, SignalValue]:
        return dict(self._vals)

    def clear(self) -> None:
        self._vals.clear()
