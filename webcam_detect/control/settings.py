"""Thread-safe control settings. Shared by the Control Center and DetectionAPI.

Detection enable flags are independent of outline / status-display flags.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable, Iterable

CATEGORIES: tuple[str, ...] = (
    "head",
    "face",
    "eyes",
    "eyebrows",
    "arms",
    "hands",
    "fingers",
)

Listener = Callable[[str, object], None]


def _default_enabled() -> dict[str, bool]:
    return {name: True for name in CATEGORIES}


@dataclass
class ControlSettings:
    enabled: dict[str, bool] = field(default_factory=_default_enabled)
    outlines: bool = True
    status_display: bool = True
    audio: bool = True
    remote: bool = True
    pnp: bool = True


class ControlStore:
    """Single source of truth for toggles. Engine, UI, and API all talk to this."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._s = ControlSettings()
        self._listeners: list[Listener] = []

    def snapshot(self) -> ControlSettings:
        with self._lock:
            return ControlSettings(
                enabled=dict(self._s.enabled),
                outlines=self._s.outlines,
                status_display=self._s.status_display,
                audio=self._s.audio,
                remote=self._s.remote,
                pnp=self._s.pnp,
            )

    def is_enabled(self, category: str) -> bool:
        with self._lock:
            return bool(self._s.enabled.get(category, False))

    def set_enabled(self, category: str, on: bool) -> None:
        if category not in CATEGORIES:
            raise KeyError(f"Unknown detection category {category!r}")
        with self._lock:
            prev = self._s.enabled.get(category)
            self._s.enabled[category] = bool(on)
        if prev != bool(on):
            self._emit("enabled", (category, bool(on)))

    def set_many(self, mapping: dict[str, bool]) -> None:
        for k, v in mapping.items():
            self.set_enabled(k, v)

    def set_outlines(self, on: bool) -> None:
        with self._lock:
            prev = self._s.outlines
            self._s.outlines = bool(on)
        if prev != bool(on):
            self._emit("outlines", bool(on))

    def set_status_display(self, on: bool) -> None:
        with self._lock:
            prev = self._s.status_display
            self._s.status_display = bool(on)
        if prev != bool(on):
            self._emit("status_display", bool(on))

    def set_audio(self, on: bool) -> None:
        with self._lock:
            prev = self._s.audio
            self._s.audio = bool(on)
        if prev != bool(on):
            self._emit("audio", bool(on))

    def set_remote(self, on: bool) -> None:
        with self._lock:
            prev = self._s.remote
            self._s.remote = bool(on)
        if prev != bool(on):
            self._emit("remote", bool(on))

    def set_pnp(self, on: bool) -> None:
        with self._lock:
            prev = self._s.pnp
            self._s.pnp = bool(on)
        if prev != bool(on):
            self._emit("pnp", bool(on))

    def subscribe(self, fn: Listener) -> None:
        with self._lock:
            self._listeners.append(fn)

    def unsubscribe(self, fn: Listener) -> None:
        with self._lock:
            self._listeners = [x for x in self._listeners if x is not fn]

    def _emit(self, event: str, payload: object) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for fn in listeners:
            try:
                fn(event, payload)
            except Exception:
                pass

    # --- GPU skip helpers (pure functions of a snapshot) ---

    @staticmethod
    def need_person(s: ControlSettings) -> bool:
        return any(s.enabled.values())

    @staticmethod
    def need_wholebody(s: ControlSettings) -> bool:
        e = s.enabled
        return any(
            e.get(k)
            for k in ("head", "face", "eyes", "eyebrows", "arms", "hands", "fingers")
        )

    @staticmethod
    def need_face_model(s: ControlSettings) -> bool:
        e = s.enabled
        return bool(e.get("face") or e.get("eyes") or e.get("eyebrows"))

    @staticmethod
    def need_hand_model(s: ControlSettings) -> bool:
        """Dedicated RTMPose Hand — detailed fingers."""
        return bool(s.enabled.get("fingers"))

    @staticmethod
    def need_hands_coarse(s: ControlSettings) -> bool:
        """Whole-body 21 kpts only (no dedicated hand GPU pass)."""
        e = s.enabled
        return bool(e.get("hands") and not e.get("fingers"))
