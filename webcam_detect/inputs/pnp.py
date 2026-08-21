"""Windows Plug and Play device events → PNP.* signals.

Uses WM_DEVICECHANGE + RegisterDeviceNotification (USB and Bluetooth
interfaces). No extra driver. Does not invent names Windows does not send.
Non-Windows: provider stays idle, PNP.READY is false.
"""

from __future__ import annotations

import re
import sys
import threading
from typing import Any

from ..signals.bus import SignalBus

_IS_WIN = sys.platform.startswith("win")

# winuser / dbt
WM_DEVICECHANGE = 0x0219
DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVNODES_CHANGED = 0x0007
DBT_DEVTYP_DEVICEINTERFACE = 0x00000005
DEVICE_NOTIFY_WINDOW_HANDLE = 0x00000000
HWND_MESSAGE = -3
WS_OVERLAPPED = 0x00000000

# GUID_DEVINTERFACE_USB_DEVICE
_USB = (0xA5DCBF10, 0x6530, 0x11D2, bytes([0x90, 0x1F, 0x00, 0xC0, 0x4F, 0xB9, 0x51, 0xED]))
# GUID_BTHPORT_DEVICE_INTERFACE
_BT = (0x0850302A, 0xB344, 0x4FDA, bytes([0x9B, 0xE9, 0x90, 0x57, 0x6B, 0x8D, 0x46, 0xF0]))

_VID = re.compile(r"VID[_]?([0-9A-Fa-f]{4})", re.I)
_PID = re.compile(r"PID[_]?([0-9A-Fa-f]{4})", re.I)


class PnpProvider:
    def __init__(self) -> None:
        self.enabled = True
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []
        self._last: dict[str, Any] = {}
        self._ok = False
        self._thread: threading.Thread | None = None
        self._stop = False
        self.api = "WM_DEVICECHANGE + RegisterDeviceNotification" if _IS_WIN else "none"
        self.note = (
            "Session 0 / services do not receive these. No admin required for user-session USB/BT interface notices. "
            "Secure Desktop still blocks nothing here — this is notification only."
        )

    def start(self) -> None:
        if not _IS_WIN or self._thread:
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True, name="pnp-in")
        self._thread.start()

    def stop(self) -> None:
        self._stop = True

    def _push(self, kind: str, path: str, cls: str) -> None:
        vid = _VID.search(path)
        pid = _PID.search(path)
        rec = {
            "kind": kind,  # connect | remove | nodes
            "class": cls,
            "path": path,
            "vid": vid.group(1).upper() if vid else "",
            "pid": pid.group(1).upper() if pid else "",
        }
        with self._lock:
            self._events.append(rec)
            self._last = rec
            if len(self._events) > 32:
                self._events = self._events[-32:]

    def _run(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_long, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", ctypes.c_ulong),
                    ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            class DEV_BROADCAST_DEVICEINTERFACE(ctypes.Structure):
                _fields_ = [
                    ("dbcc_size", wintypes.DWORD),
                    ("dbcc_devicetype", wintypes.DWORD),
                    ("dbcc_reserved", wintypes.DWORD),
                    ("dbcc_classguid", GUID),
                    ("dbcc_name", wintypes.WCHAR * 260),
                ]

            class WNDCLASS(ctypes.Structure):
                _fields_ = [
                    ("style", ctypes.c_uint),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HCURSOR),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            provider = self

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_DEVICECHANGE:
                    if wparam in (DBT_DEVICEARRIVAL, DBT_DEVICEREMOVECOMPLETE) and lparam:
                        try:
                            hdr = DEV_BROADCAST_DEVICEINTERFACE.from_address(int(lparam))
                            if hdr.dbcc_devicetype == DBT_DEVTYP_DEVICEINTERFACE:
                                name = hdr.dbcc_name
                                g = hdr.dbcc_classguid
                                cls = "usb" if g.Data1 == _USB[0] else ("bluetooth" if g.Data1 == _BT[0] else "other")
                                kind = "connect" if wparam == DBT_DEVICEARRIVAL else "remove"
                                provider._push(kind, name or "", cls)
                        except Exception:
                            pass
                    elif wparam == DBT_DEVNODES_CHANGED:
                        provider._push("nodes", "", "other")
                    return 1
                return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

            proc = WNDPROC(wndproc)
            wc = WNDCLASS()
            wc.lpfnWndProc = proc
            wc.lpszClassName = "WebcamDetectPnp"
            wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
            if not user32.RegisterClassW(ctypes.byref(wc)):
                # already registered
                pass
            hwnd = user32.CreateWindowExW(0, wc.lpszClassName, "", WS_OVERLAPPED, 0, 0, 0, 0, HWND_MESSAGE, None, wc.hInstance, None)
            if not hwnd:
                return
            self._ok = True

            def _reg(guid_t):
                filt = DEV_BROADCAST_DEVICEINTERFACE()
                filt.dbcc_size = ctypes.sizeof(DEV_BROADCAST_DEVICEINTERFACE)
                filt.dbcc_devicetype = DBT_DEVTYP_DEVICEINTERFACE
                filt.dbcc_classguid = GUID(guid_t[0], guid_t[1], guid_t[2], (ctypes.c_ubyte * 8).from_buffer_copy(guid_t[3]))
                user32.RegisterDeviceNotificationW(hwnd, ctypes.byref(filt), DEVICE_NOTIFY_WINDOW_HANDLE)

            _reg(_USB)
            _reg(_BT)

            msg = wintypes.MSG()
            while not self._stop:
                ret = user32.GetMessageW(ctypes.byref(msg), hwnd, 0, 0)
                if ret == 0 or ret == -1:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            self._ok = False

    def merge(self, bus: SignalBus) -> None:
        with self._lock:
            evs = list(self._events)
            self._events.clear()
            last = dict(self._last)
        vis = bool(self.enabled)
        ok = bool(self._ok and _IS_WIN)
        connect = any(e.get("kind") == "connect" for e in evs)
        remove = any(e.get("kind") == "remove" for e in evs)
        nodes = any(e.get("kind") == "nodes" for e in evs)
        usb_c = any(e.get("kind") == "connect" and e.get("class") == "usb" for e in evs)
        usb_r = any(e.get("kind") == "remove" and e.get("class") == "usb" for e in evs)
        bt_c = any(e.get("kind") == "connect" and e.get("class") == "bluetooth" for e in evs)
        bt_r = any(e.get("kind") == "remove" and e.get("class") == "bluetooth" for e in evs)
        newest = evs[-1] if evs else last
        path = str(newest.get("path") or "")
        cls = str(newest.get("class") or "")
        vid = str(newest.get("vid") or "")
        pid = str(newest.get("pid") or "")
        conf = 1.0 if vis and ok else 0.0

        def put(sid, title, kind, value):
            bus.set(sid, title, kind, value, conf, vis and ok)

        put("PNP.READY", "PnP listener ready", "bool", ok and vis)
        put("PNP.CONNECT", "Device connected", "bool", connect and vis)
        put("PNP.REMOVE", "Device disconnected", "bool", remove and vis)
        put("PNP.NODES", "Device tree changed", "bool", nodes and vis)
        put("PNP.USB.CONNECT", "USB device connected", "bool", usb_c and vis)
        put("PNP.USB.REMOVE", "USB device disconnected", "bool", usb_r and vis)
        put("PNP.BT.CONNECT", "Bluetooth device connected", "bool", bt_c and vis)
        put("PNP.BT.REMOVE", "Bluetooth device disconnected", "bool", bt_r and vis)
        put("PNP.PATH", "Device path", "str", path)
        put("PNP.CLASS", "Device class", "str", cls)
        put("PNP.VID", "USB vendor ID", "str", vid)
        put("PNP.PID", "USB product ID", "str", pid)
