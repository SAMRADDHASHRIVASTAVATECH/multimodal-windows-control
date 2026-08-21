"""UAC elevation — request through Windows, never bypass."""

from __future__ import annotations

import os
import sys
from typing import Any


def is_elevated() -> bool:
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def elevation_status() -> dict[str, Any]:
    elevated = is_elevated()
    return {
        "elevated": elevated,
        "platform": sys.platform,
        "uipi": "same-or-lower integrity only",
        "secure_desktop": "UAC / Ctrl+Alt+Del cannot be driven even as admin",
        "why": (
            "Administrator lets injected input reach other elevated windows (UIPI). "
            "It does not unlock Secure Desktop or bypass Windows security."
        ),
        "needed_for": [
            "Clicking or typing into an already-elevated app from this process",
        ],
        "not_needed_for": [
            "Webcam detection",
            "Same-integrity mouse/keyboard",
            "Volume, lock, Explorer, most shell shortcuts",
        ],
    }


def request_elevation(extra_args: list[str] | None = None) -> dict[str, Any]:
    """Relaunch this process with a normal UAC prompt (runas). Does not bypass UAC."""
    if not sys.platform.startswith("win"):
        return {"ok": False, "reason": "Elevation is a Windows UAC feature."}
    if is_elevated():
        return {"ok": True, "already": True, "reason": "Already running as administrator."}
    try:
        import ctypes

        exe = sys.executable
        # Rebuild args: python -m webcam_detect …
        args = list(extra_args) if extra_args is not None else list(sys.argv[1:])
        params = " ".join(_quote(a) for a in ["-m", "webcam_detect", *args])
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, os.getcwd(), 1)
        # >32 means success (new process started)
        if rc <= 32:
            return {
                "ok": False,
                "reason": "The UAC prompt was cancelled or ShellExecute failed.",
                "code": int(rc),
            }
        return {"ok": True, "already": False, "reason": "UAC prompt shown. This window can be closed."}
    except Exception as exc:
        return {"ok": False, "reason": f"Could not request elevation: {exc}"}


def _quote(text: str) -> str:
    if not text:
        return '""'
    if any(c.isspace() or c in "&|^<>()" for c in text):
        return '"' + text.replace('"', '\\"') + '"'
    return text
