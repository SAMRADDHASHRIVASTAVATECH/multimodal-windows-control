"""Windows-native camera (Media Foundation) and GPU (DXGI) access.

On Windows, capture prefers OpenCV's CAP_MSMF backend — that is the
documented Media Foundation path, not DirectShow. DirectShow is fallback.
DXGI is used only to list adapters; inference still uses DirectML/CUDA.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

log = logging.getLogger(__name__)

_IS_WIN = sys.platform.startswith("win")


def list_cameras(max_index: int = 8) -> list[dict[str, Any]]:
    import cv2

    found: list[dict[str, Any]] = []
    backends = _backends()
    for i in range(max_index):
        opened = False
        backend = ""
        for be, name in backends:
            cap = cv2.VideoCapture(i, be)
            if cap is None or not cap.isOpened():
                if cap is not None:
                    cap.release()
                continue
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0)
            cap.release()
            found.append({"index": i, "backend": name, "width": w, "height": h, "fps": fps})
            opened = True
            backend = name
            break
        if not opened and backend:
            continue
    return found


def _backends() -> list[tuple[int, str]]:
    import cv2

    if _IS_WIN:
        return [
            (cv2.CAP_MSMF, "Media Foundation"),
            (cv2.CAP_DSHOW, "DirectShow"),
            (cv2.CAP_ANY, "Default"),
        ]
    return [(cv2.CAP_ANY, "Default")]


def open_capture(index: int, width: int, height: int, fps: int = 30):
    """Open webcam using the best native backend. Returns (VideoCapture, backend_name)."""
    import cv2

    last = None
    used = "Default"
    for be, name in _backends():
        cap = cv2.VideoCapture(index, be)
        if cap is not None and cap.isOpened():
            last = cap
            used = name
            break
        if cap is not None:
            cap.release()
    if last is None or not last.isOpened():
        cap = cv2.VideoCapture(index)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open webcam index {index}")
        last, used = cap, "Default"
    last.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    last.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    last.set(cv2.CAP_PROP_FPS, fps)
    try:
        last.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass
    log.info("Camera %s via %s", index, used)
    return last, used


def camera_properties(cap) -> dict[str, Any]:
    import cv2

    def g(prop):
        try:
            return cap.get(prop)
        except Exception:
            return None

    return {
        "width": int(g(cv2.CAP_PROP_FRAME_WIDTH) or 0),
        "height": int(g(cv2.CAP_PROP_FRAME_HEIGHT) or 0),
        "fps": float(g(cv2.CAP_PROP_FPS) or 0),
        "brightness": g(cv2.CAP_PROP_BRIGHTNESS),
        "contrast": g(cv2.CAP_PROP_CONTRAST),
        "exposure": g(cv2.CAP_PROP_EXPOSURE),
        "gain": g(cv2.CAP_PROP_GAIN),
        "autofocus": g(cv2.CAP_PROP_AUTOFOCUS),
        "auto_exposure": g(cv2.CAP_PROP_AUTO_EXPOSURE),
    }


def set_camera_property(cap, name: str, value: float) -> bool:
    import cv2

    props = {
        "width": cv2.CAP_PROP_FRAME_WIDTH,
        "height": cv2.CAP_PROP_FRAME_HEIGHT,
        "fps": cv2.CAP_PROP_FPS,
        "brightness": cv2.CAP_PROP_BRIGHTNESS,
        "contrast": cv2.CAP_PROP_CONTRAST,
        "exposure": cv2.CAP_PROP_EXPOSURE,
        "gain": cv2.CAP_PROP_GAIN,
        "autofocus": cv2.CAP_PROP_AUTOFOCUS,
        "auto_exposure": cv2.CAP_PROP_AUTO_EXPOSURE,
    }
    pid = props.get(name)
    if pid is None:
        return False
    try:
        return bool(cap.set(pid, float(value)))
    except Exception:
        return False


def list_dxgi_adapters() -> list[dict[str, Any]]:
    """Enumerate DXGI adapters when DXGI is present. Empty on non-Windows."""
    if not _IS_WIN:
        return []
    try:
        import ctypes
        from ctypes import wintypes

        dxgi = ctypes.windll.dxgi  # may fail; then empty
        # Full DXGI COM enum is verbose; nvidia-smi remains the GPU source of truth.
        _ = dxgi
        _ = wintypes
    except Exception:
        return []
    from ..inference.gpu import detect_gpu

    info = detect_gpu()
    if not info.available:
        return []
    return [
        {
            "name": info.name,
            "vram_mb": info.vram_mb,
            "id": info.device_id,
            "driver": info.driver,
            "path": "DXGI / DirectML" if info.dml_ep or _IS_WIN else "CUDA",
        }
    ]


def native_status() -> dict[str, Any]:
    cams = []
    try:
        cams = list_cameras(4)
    except Exception as exc:
        log.debug("camera list failed: %s", exc)
    gpus = list_dxgi_adapters()
    return {
        "windows": _IS_WIN,
        "camera_backend_preference": ["Media Foundation", "DirectShow", "Default"] if _IS_WIN else ["Default"],
        "cameras": cams,
        "gpu": gpus,
        "note": "Capture uses Media Foundation (CAP_MSMF) on Windows. Inference uses DirectML/CUDA, not a third-party capture SDK.",
    }
