"""Application entry: Control Center + detection + mapping."""

from __future__ import annotations

import sys

from ..control.api import DetectionAPI
from ..control.controller import DetectionController
from ..mapping.api import MappingAPI
from ..mapping.engine import MappingEngine
from .qt_compat import QApplication, QT_AVAILABLE, QT_ERROR


def run_app(
    camera: int = 0,
    width: int = 1280,
    height: int = 720,
    preset: str = "balanced",
    device: str = "auto",
    experience: str | None = None,
) -> int:
    if not QT_AVAILABLE:
        raise RuntimeError(
            f"Control Center requires PySide6 + Qt system libs. Import failed: {QT_ERROR}. "
            "On Windows: pip install PySide6. On Linux: apt install libxkbcommon0 libxcb-cursor0 etc. "
            "For headless testing, use webcam-detect map CLI."
        )
    qapp = QApplication.instance() or QApplication(sys.argv)
    qapp.setApplicationName("Webcam Detect")
    controller = DetectionController()
    det_api = DetectionAPI(controller)
    map_api = MappingAPI(MappingEngine())
    if experience:
        map_api.set_experience(experience)
    # Lazy import window to avoid early Qt failure
    from .window import ControlCenter

    win = ControlCenter(
        det_api,
        map_api,
        camera=camera,
        width=width,
        height=height,
        preset=preset,
        device=device,
    )
    win.show()
    return qapp.exec()
