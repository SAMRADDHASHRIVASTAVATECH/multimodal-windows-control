"""External control layer.

The Control Center and any future caller use this API. The detection
engine is not imported here — no UI, no webcam, no models.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

from .controller import DetectionController
from .settings import CATEGORIES


class DetectionAPI:
    """Enable / disable detections, outlines, and status display."""

    def __init__(self, controller: DetectionController) -> None:
        self.controller = controller

    # --- detections ---

    def enable(self, category: str) -> None:
        self.controller.store.set_enabled(category, True)

    def disable(self, category: str) -> None:
        self.controller.store.set_enabled(category, False)

    def set_detection(self, category: str, on: bool) -> None:
        self.controller.store.set_enabled(category, bool(on))

    def enable_many(self, categories: Iterable[str]) -> None:
        self.controller.store.set_many({c: True for c in categories})

    def disable_many(self, categories: Iterable[str]) -> None:
        self.controller.store.set_many({c: False for c in categories})

    def enable_all(self) -> None:
        self.enable_many(CATEGORIES)

    def disable_all(self) -> None:
        self.disable_many(CATEGORIES)

    def is_enabled(self, category: str) -> bool:
        return self.controller.store.is_enabled(category)

    # --- outlines (visual only — never starts/stops models) ---

    def set_outlines(self, on: bool) -> None:
        self.controller.store.set_outlines(on)

    def outlines_on(self) -> None:
        self.set_outlines(True)

    def outlines_off(self) -> None:
        self.set_outlines(False)

    # --- status HUD ---

    def set_status_display(self, on: bool) -> None:
        self.controller.store.set_status_display(on)

    def set_audio(self, on: bool) -> None:
        self.controller.store.set_audio(on)

    def set_remote(self, on: bool) -> None:
        self.controller.store.set_remote(on)

    def set_pnp(self, on: bool) -> None:
        self.controller.store.set_pnp(on)

    # --- read ---

    def get_status(self) -> dict[str, Any]:
        return self.controller.status_dict()

    def snapshot(self) -> dict[str, Any] | None:
        frame = self.controller.last_frame()
        return None if frame is None else frame.to_dict()

    def subscribe(self, fn: Callable[[str, object], None]) -> None:
        self.controller.store.subscribe(fn)

    def apply(self, command: dict[str, Any]) -> dict[str, Any]:
        """Generic command dict for future callers.

        Examples::
            {"op": "enable", "category": "hands"}
            {"op": "disable", "category": "fingers"}
            {"op": "outlines", "on": false}
            {"op": "status_display", "on": true}
            {"op": "set", "enabled": {"eyes": true, "hands": false}}
        """
        op = str(command.get("op", "")).lower()
        if op == "enable":
            self.enable(str(command["category"]))
        elif op == "disable":
            self.disable(str(command["category"]))
        elif op == "set_detection":
            self.set_detection(str(command["category"]), bool(command.get("on", True)))
        elif op == "outlines":
            self.set_outlines(bool(command.get("on", True)))
        elif op == "status_display":
            self.set_status_display(bool(command.get("on", True)))
        elif op == "set":
            mapping = command.get("enabled") or {}
            self.controller.store.set_many({str(k): bool(v) for k, v in mapping.items()})
        elif op == "enable_all":
            self.enable_all()
        elif op == "disable_all":
            self.disable_all()
        elif op == "status":
            pass
        else:
            raise ValueError(f"Unknown control op {op!r}")
        return self.get_status()
