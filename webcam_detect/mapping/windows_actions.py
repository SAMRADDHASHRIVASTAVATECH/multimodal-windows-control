"""Legitimate Windows adapters. No-ops on non-Windows. Respects UIPI."""

from __future__ import annotations

import os
import sys
import threading
import subprocess
from typing import Any

_IS_WIN = sys.platform.startswith("win")

_hold_lock = threading.RLock()
_last_hold: dict[str, bool] = {}


def _user32():
    import ctypes

    return ctypes.windll.user32


def screen_size() -> tuple[int, int]:
    if not _IS_WIN:
        return 1920, 1080
    u = _user32()
    return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))


def mouse_move_abs(nx: float, ny: float) -> None:
    """nx, ny in 0–1 image/normalized space → virtual screen."""
    if not _IS_WIN:
        return
    import ctypes

    x = int(max(0.0, min(1.0, float(nx))) * 65535)
    y = int(max(0.0, min(1.0, float(ny))) * 65535)
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_ABSOLUTE = 0x8000
    MOUSEEVENTF_VIRTUALDESK = 0x4000
    _user32().mouse_event(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, x, y, 0, 0)


def mouse_move_rel(dx: float, dy: float, gain: float = 1.0) -> None:
    if not _IS_WIN:
        return
    _user32().mouse_event(0x0001, int(dx * gain * 40), int(dy * gain * 40), 0, 0)


def mouse_button(kind: str, down: bool | None = None) -> None:
    """kind: left/right/middle/x1/x2. down True/False or None = click."""
    if not _IS_WIN:
        return
    flags = {
        ("left", True): 0x0002,
        ("left", False): 0x0004,
        ("right", True): 0x0008,
        ("right", False): 0x0010,
        ("middle", True): 0x0020,
        ("middle", False): 0x0040,
        ("x1", True): 0x0080,
        ("x1", False): 0x0100,
        ("x2", True): 0x0080,
        ("x2", False): 0x0100,
    }
    u = _user32()
    extra = 1 if kind == "x1" else (2 if kind == "x2" else 0)
    if down is None:
        u.mouse_event(flags[(kind, True)], 0, 0, extra, 0)
        u.mouse_event(flags[(kind, False)], 0, 0, extra, 0)
    else:
        u.mouse_event(flags[(kind, bool(down))], 0, 0, extra, 0)


def mouse_double_click(kind: str = "left") -> None:
    mouse_button(kind)
    mouse_button(kind)


def mouse_wheel(amount: float) -> None:
    if not _IS_WIN:
        return
    _user32().mouse_event(0x0800, 0, 0, int(amount * 120), 0)


def mouse_wheel_h(amount: float) -> None:
    if not _IS_WIN:
        return
    _user32().mouse_event(0x1000, 0, 0, int(amount * 120), 0)


def modifier_click(modifier: str, button: str = "left") -> None:
    """Ctrl/Shift/Alt + click (guide § keyboard+mouse)."""
    if not _IS_WIN:
        return
    u = _user32()
    vk = _vk(modifier)
    u.keybd_event(vk, 0, 0, 0)
    mouse_button(button)
    u.keybd_event(vk, 0, 2, 0)


_VK = {
    "space": 0x20, "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "backspace": 0x08,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "win": 0x5B, "rwin": 0x5C, "apps": 0x5D,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "insert": 0x2D, "delete": 0x2E, "capslock": 0x14,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
    "media_play": 0xB3, "media_next": 0xB0, "media_prev": 0xB1, "media_stop": 0xB2,
    "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "browser_back": 0xA6, "browser_forward": 0xA7, "browser_refresh": 0xA8,
    "browser_stop": 0xA9, "browser_search": 0xAA, "browser_home": 0xAC,
    "launch_mail": 0xB4, "printscreen": 0x2C,
}


def _vk(name: str) -> int:
    n = name.strip().lower()
    if n in _VK:
        return _VK[n]
    if len(n) == 1:
        return ord(n.upper())
    return 0x20


def key_tap(name: str) -> None:
    if not _IS_WIN:
        return
    vk = _vk(name)
    u = _user32()
    u.keybd_event(vk, 0, 0, 0)
    u.keybd_event(vk, 0, 2, 0)


def key_combo(combo: str) -> None:
    if not _IS_WIN:
        return
    parts = [p.strip() for p in combo.replace("+", " ").split() if p.strip()]
    if not parts:
        return
    u = _user32()
    vks = [_vk(p) for p in parts]
    for vk in vks:
        u.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        u.keybd_event(vk, 0, 2, 0)


def type_text(text: str) -> None:
    if not _IS_WIN:
        return
    import ctypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = (("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_uint), ("time", ctypes.c_uint),
                    ("dwExtraInfo", ctypes.c_void_p))

    class INPUT(ctypes.Structure):
        _fields_ = (("type", ctypes.c_uint), ("ki", KEYBDINPUT))

    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002
    u = _user32()
    for ch in text:
        inp = INPUT(1, KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE, 0, None))
        u.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        inp = INPUT(1, KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None))
        u.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def lock_workstation() -> None:
    if _IS_WIN:
        _user32().LockWorkStation()


def show_window(cmd: int) -> None:
    if not _IS_WIN:
        return
    hwnd = _user32().GetForegroundWindow()
    if hwnd:
        _user32().ShowWindow(hwnd, cmd)


def close_foreground() -> None:
    if not _IS_WIN:
        return
    hwnd = _user32().GetForegroundWindow()
    if hwnd:
        _user32().PostMessageW(hwnd, 0x0010, 0, 0)


def show_desktop() -> None:
    key_combo("win d")


def shell_open(path: str) -> None:
    if not path:
        return
    if _IS_WIN:
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception:
            pass
    else:
        if any(c in path for c in [';', '&', '|', '`', '$', '(', ')', '\n', '\r']):
            return
        try:
            subprocess.run(["xdg-open", path], check=False, timeout=5)
        except Exception:
            pass


def clipboard_write(text: str) -> None:
    if not _IS_WIN:
        return
    try:
        import ctypes
        u = _user32()
        k = ctypes.windll.kernel32
        u.OpenClipboard(None)
        u.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        h = k.GlobalAlloc(0x0002, len(data))
        p = k.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        u.SetClipboardData(13, h)
        u.CloseClipboard()
    except Exception:
        pass


def beep() -> None:
    if _IS_WIN:
        _user32().MessageBeep(0)


def volume_set(level: float) -> None:
    if not _IS_WIN:
        return
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        volume.SetMasterVolumeLevelScalar(float(max(0.0, min(1.0, level))), None)
        return
    except Exception:
        pass


def volume_mute() -> None:
    key_tap("volume_mute")


def media(kind: str) -> None:
    key_tap({"play": "media_play", "next": "media_next", "prev": "media_prev"}.get(kind, "media_play"))


def focus_window(title_contains: str) -> str:
    if not _IS_WIN or not title_contains:
        return "error"
    import ctypes
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _l):
        length = _user32().GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        _user32().GetWindowTextW(hwnd, buf, length + 1)
        if title_contains.lower() in buf.value.lower() and _user32().IsWindowVisible(hwnd):
            found.append(hwnd)
            return False
        return True

    _user32().EnumWindows(cb, 0)
    if not found:
        return "error"
    hwnd = found[0]
    ok = _user32().SetForegroundWindow(hwnd)
    return "ok" if ok else "error"


def uia_invoke(name: str, title: str = "") -> str:
    if not _IS_WIN:
        return "error"
    try:
        import comtypes.client  # type: ignore
        uia = comtypes.client.CreateObject("CUIAutomation")
        root = uia.GetRootElement()
        cond = uia.CreatePropertyCondition(30005, name)
        el = root.FindFirst(4, cond)
        if not el:
            return "error"
        invoke = el.GetCurrentPattern(10000)
        if invoke:
            invoke.Invoke()
            return "ok"
        return "error"
    except Exception:
        return "error"


def uia_focus(name: str, title: str = "") -> str:
    if title:
        st = focus_window(title)
        if st != "ok" and not name:
            return st
    if not name:
        return "ok" if title else "error"
    try:
        import comtypes.client  # type: ignore
        uia = comtypes.client.CreateObject("CUIAutomation")
        root = uia.GetRootElement()
        cond = uia.CreatePropertyCondition(30005, name)
        el = root.FindFirst(4, cond)
        if el:
            el.SetFocus()
            return "ok"
    except Exception:
        pass
    return "error"


def _get_hold(key: str):
    with _hold_lock:
        return _last_hold.get(key)


def _set_hold(key: str, value: bool):
    with _hold_lock:
        _last_hold[key] = value


def dispatch(action: str, params: dict[str, Any], ports: dict[str, Any]) -> str:
    """Run a Windows action. Returns status: ok | skipped | error."""
    try:
        when = ports.get("when", ports.get("in", True))
        if action == "WIN.MOUSE.MOVE.ABS":
            if when is False:
                return "waiting"
            pos = ports.get("pos") or (0.5, 0.5)
            mouse_move_abs(float(pos[0]), float(pos[1]))
        elif action == "WIN.MOUSE.MOVE.REL":
            if when is False:
                return "waiting"
            d = ports.get("delta") or (0.0, 0.0)
            mouse_move_rel(float(d[0]), float(d[1]), float(params.get("gain", 1.0)))
        elif action == "WIN.MOUSE.BTN.L.CLICK" and when:
            mouse_button("left")
        elif action == "WIN.MOUSE.BTN.R.CLICK" and when:
            mouse_button("right")
        elif action == "WIN.MOUSE.BTN.M.CLICK" and when:
            mouse_button("middle")
        elif action == "WIN.MOUSE.BTN.L.HOLD":
            down = bool(when)
            prev = _get_hold("lmb")
            if prev is None or prev != down:
                mouse_button("left", down)
                _set_hold("lmb", down)
        elif action == "WIN.MOUSE.WHEEL.V":
            if when is False:
                return "waiting"
            mouse_wheel(float(ports.get("amount") or 0.0) * float(params.get("gain", 1.0)))
        elif action == "WIN.KEY.TAP" and when:
            key_tap(str(params.get("key") or "space"))
        elif action == "WIN.KEY.COMBO" and when:
            key_combo(str(params.get("combo") or params.get("text") or "ctrl+c"))
        elif action == "WIN.KEY.UNICODE" and when:
            type_text(str(params.get("text") or ""))
        elif action == "SYS.MEDIA.PLAY" and when:
            media("play")
        elif action == "SYS.MEDIA.NEXT" and when:
            media("next")
        elif action == "SYS.MEDIA.PREV" and when:
            media("prev")
        elif action == "SYS.VOL.SET":
            if when is False:
                return "waiting"
            volume_set(float(ports.get("level") or 0.5))
        elif action == "SYS.VOL.MUTE" and when:
            volume_mute()
        elif action == "SYS.LOCK" and when:
            lock_workstation()
        elif action == "WIN.WND.MIN" and when:
            show_window(6)
        elif action == "WIN.WND.MAX" and when:
            show_window(3)
        elif action == "WIN.WND.RESTORE" and when:
            show_window(9)
        elif action == "WIN.WND.CLOSE" and when:
            close_foreground()
        elif action == "WIN.DESK.SHOW" and when:
            show_desktop()
        elif action == "WIN.SNAP.LEFT" and when:
            key_combo("win left")
        elif action == "WIN.SNAP.RIGHT" and when:
            key_combo("win right")
        elif action == "WIN.SNAP.UP" and when:
            key_combo("win up")
        elif action == "WIN.SNAP.DOWN" and when:
            key_combo("win down")
        elif action == "WIN.ALTTAB" and when:
            key_combo("alt tab")
        elif action == "WIN.TASKVIEW" and when:
            key_combo("win tab")
        elif action == "WIN.EXPLORER" and when:
            key_combo("win e")
        elif action == "WIN.RUN" and when:
            key_combo("win r")
        elif action == "WIN.SETTINGS" and when:
            key_combo("win i")
        elif action == "WIN.SEARCH" and when:
            key_combo("win s")
        elif action == "WIN.SNIP" and when:
            key_combo("win shift s")
        elif action == "WIN.EMOJI" and when:
            key_combo("win .")
        elif action == "WIN.CLIP.HISTORY" and when:
            key_combo("win v")
        elif action == "WIN.COPY" and when:
            key_combo("ctrl c")
        elif action == "WIN.CUT" and when:
            key_combo("ctrl x")
        elif action == "WIN.PASTE" and when:
            key_combo("ctrl v")
        elif action == "WIN.UNDO" and when:
            key_combo("ctrl z")
        elif action == "WIN.SELECTALL" and when:
            key_combo("ctrl a")
        elif action == "WIN.KEY.BROWSER.BACK" and when:
            key_tap("browser_back")
        elif action == "WIN.KEY.BROWSER.FORWARD" and when:
            key_tap("browser_forward")
        elif action == "SYS.VOL.UP" and when:
            key_tap("volume_up")
        elif action == "SYS.VOL.DOWN" and when:
            key_tap("volume_down")
        elif action == "WIN.SHELL.EXEC" and when:
            shell_open(str(params.get("path") or ""))
        elif action == "SYS.CLIP.WRITE" and when:
            clipboard_write(str(params.get("text") or ""))
        elif action == "SYS.NOTIFY.BEEP" and when:
            beep()
        elif action == "WIN.TOUCH.TAP" and when:
            pos = ports.get("pos") or (0.5, 0.5)
            mouse_move_abs(float(pos[0]), float(pos[1]))
            mouse_button("left")
        elif action == "WIN.PEN.TAP" and when:
            pos = ports.get("pos") or (0.5, 0.5)
            mouse_move_abs(float(pos[0]), float(pos[1]))
            mouse_button("left")
        elif action == "WIN.TOUCH.HOLD":
            pos = ports.get("pos") or (0.5, 0.5)
            mouse_move_abs(float(pos[0]), float(pos[1]))
            down = bool(when)
            prev = _get_hold("touch")
            if prev is None or prev != down:
                mouse_button("left", down)
                _set_hold("touch", down)
        elif action == "WIN.MINALL" and when:
            key_combo("win m")
        elif action == "WIN.NEWDESK" and when:
            key_combo("win ctrl d")
        elif action == "WIN.NARRATOR" and when:
            key_combo("win ctrl enter")
        elif action == "WIN.MAGNIFIER" and when:
            key_combo("win +")
        elif action == "WIN.OSK" and when:
            shell_open("osk.exe")
        elif action == "SYS.MEDIA.STOP" and when:
            key_tap("media_stop")
        elif action == "WIN.KEY.DOWN":
            name = str(params.get("key") or "shift")
            down = bool(when)
            prev = _get_hold(f"key:{name}")
            if prev is None or prev != down:
                if _IS_WIN:
                    vk = _vk(name)
                    _user32().keybd_event(vk, 0, 0 if down else 2, 0)
                _set_hold(f"key:{name}", down)
        elif action == "WIN.MOUSE.DBLCLICK" and when:
            mouse_double_click("left")
        elif action == "WIN.MOUSE.BTN.X1.CLICK" and when:
            mouse_button("x1")
        elif action == "WIN.MOUSE.BTN.X2.CLICK" and when:
            mouse_button("x2")
        elif action == "WIN.MOUSE.BTN.R.HOLD":
            down = bool(when)
            prev = _get_hold("rmb")
            if prev is None or prev != down:
                mouse_button("right", down)
                _set_hold("rmb", down)
        elif action == "WIN.MOUSE.WHEEL.H":
            if when is False:
                return "waiting"
            mouse_wheel_h(float(ports.get("amount") or 0.0) * float(params.get("gain", 1.0)))
        elif action == "WIN.MOUSE.CTRLCLICK" and when:
            modifier_click("ctrl")
        elif action == "WIN.MOUSE.SHIFTCLICK" and when:
            modifier_click("shift")
        elif action == "WIN.MOUSE.ALTCLICK" and when:
            modifier_click("alt")
        elif action == "WIN.UIA.INVOKE" and when:
            return uia_invoke(str(params.get("name") or "OK"), str(params.get("title") or ""))
        elif action == "WIN.UIA.FOCUS" and when:
            return uia_focus(str(params.get("name") or ""), str(params.get("title") or ""))
        elif action == "WIN.WND.FOCUS" and when:
            return focus_window(str(params.get("title") or ""))
        elif action == "WIN.SHELL.URI" and when:
            shell_open(str(params.get("uri") or params.get("path") or "ms-settings:"))
        elif action == "WIN.TOUCH.PINCH" and when:
            u = _user32() if _IS_WIN else None
            if u:
                u.keybd_event(_vk("ctrl"), 0, 0, 0)
                mouse_wheel(float(params.get("amount") or 1.0))
                u.keybd_event(_vk("ctrl"), 0, 2, 0)
        elif action == "WIN.STICKYKEYS" and when:
            for _ in range(5):
                key_tap("shift")
        elif action == "WIN.REDO" and when:
            key_combo("ctrl y")
        elif action == "WIN.SAVE" and when:
            key_combo("ctrl s")
        elif action == "WIN.FIND" and when:
            key_combo("ctrl f")
        elif action == "WIN.CLOSETAB" and when:
            key_combo("ctrl w")
        elif action == "WIN.ALTF4" and when:
            key_combo("alt f4")
        elif action == "WIN.VD.LEFT" and when:
            key_combo("win ctrl left")
        elif action == "WIN.VD.RIGHT" and when:
            key_combo("win ctrl right")
        elif action == "WIN.TASKBAR" and when:
            key_combo("win t")
        elif action == "WIN.NOTIF" and when:
            key_combo("win n")
        elif action == "WIN.ACTION" and when:
            key_combo("win a")
        elif action == "WIN.PROJECT" and when:
            key_combo("win p")
        elif action == "WIN.VOICE" and when:
            key_combo("win h")
        elif action == "WIN.PRINTSCREEN" and when:
            key_tap("printscreen")
        elif action == "WIN.APPS" and when:
            key_tap("apps")
        else:
            if not when:
                return "waiting"
            return "ok"
        return "ok" if when else "waiting"
    except Exception:
        return "error"
