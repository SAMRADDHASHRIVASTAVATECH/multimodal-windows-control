"""Structured Windows capability metadata used by the registry.

The mapping engine only sees BlockDef ids. This table documents API,
OS, elevation, UIAccess, and restrictions for each Windows output.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WinCapMeta:
    id: str
    api: str
    min_os: str
    admin: bool
    uiaccess: bool
    hardware: str
    restriction: str
    doc: str


def _m(bid, api, min_os="Win10", admin=False, uiaccess=False, hw="none", restriction="UIPI same-or-lower IL", doc="winuser.h SendInput"):
    return WinCapMeta(bid, api, min_os, admin, uiaccess, hw, restriction, doc)


# Metadata for core + extension outputs. Unknown ids still run if registered.
META: dict[str, WinCapMeta] = {}


def _load() -> None:
    rows = [
        _m("out.mouse.move.abs", "SendInput MOUSEINPUT ABSOLUTE|VIRTUALDESK"),
        _m("out.mouse.move.rel", "SendInput MOUSEINPUT MOVE"),
        _m("out.mouse.click.left", "SendInput MOUSEEVENTF_LEFT"),
        _m("out.mouse.click.right", "SendInput MOUSEEVENTF_RIGHT"),
        _m("out.mouse.click.middle", "SendInput MOUSEEVENTF_MIDDLE"),
        _m("out.mouse.down.left", "SendInput LEFTDOWN/UP"),
        _m("out.mouse.wheel", "SendInput WHEEL"),
        _m("out.mouse.wheelh", "SendInput HWHEEL"),
        _m("out.mouse.dbl", "SendInput double click"),
        _m("out.mouse.x1", "SendInput XBUTTON1"),
        _m("out.mouse.x2", "SendInput XBUTTON2"),
        _m("out.mouse.rhold", "SendInput RIGHTDOWN/UP"),
        _m("out.mouse.ctrlclick", "SendInput Ctrl+click"),
        _m("out.mouse.shiftclick", "SendInput Shift+click"),
        _m("out.mouse.altclick", "SendInput Alt+click"),
        _m("out.key.tap", "SendInput KEYBDINPUT"),
        _m("out.key.combo", "SendInput key sequence"),
        _m("out.key.type", "SendInput KEYEVENTF_UNICODE"),
        _m("out.key.hold", "SendInput key down/up"),
        _m("out.touch.tap", "InjectTouchInput or mouse fallback", "Win8"),
        _m("out.touch.hold", "InjectTouchInput or mouse fallback", "Win8"),
        _m("out.touch.pinch", "InjectTouchInput or Ctrl+wheel", "Win8"),
        _m("out.pen.tap", "InjectSyntheticPointerInput or mouse", "Win10"),
        _m("out.uia.invoke", "IUIAutomation Invoke", "Win7", restriction="Needs UIA provider; UIPI"),
        _m("out.uia.focus", "IUIAutomation SetFocus", "Win7"),
        _m("out.wnd.min", "ShowWindow SW_MINIMIZE"),
        _m("out.wnd.max", "ShowWindow SW_MAXIMIZE"),
        _m("out.wnd.close", "PostMessage WM_CLOSE"),
        _m("out.wnd.restore", "ShowWindow SW_RESTORE"),
        _m("out.wnd.focus", "SetForegroundWindow", restriction="Foreground lock; elevation helps vs High IL"),
        _m("out.wnd.desktop", "SendInput Win+D"),
        _m("out.wnd.snapl", "SendInput Win+Left"),
        _m("out.wnd.snapr", "SendInput Win+Right"),
        _m("out.wnd.snapu", "SendInput Win+Up"),
        _m("out.wnd.snapd", "SendInput Win+Down"),
        _m("out.wnd.alttab", "SendInput Alt+Tab"),
        _m("out.wnd.taskview", "SendInput Win+Tab"),
        _m("out.wnd.minall", "SendInput Win+M"),
        _m("out.wnd.newdesk", "SendInput Win+Ctrl+D"),
        _m("out.shell.open", "ShellExecute / os.startfile"),
        _m("out.shell.uri", "ShellExecute URI"),
        _m("out.shell.explorer", "SendInput Win+E"),
        _m("out.shell.run", "SendInput Win+R"),
        _m("out.shell.settings", "SendInput Win+I"),
        _m("out.shell.search", "SendInput Win+S"),
        _m("out.shell.snip", "SendInput Win+Shift+S"),
        _m("out.shell.emoji", "SendInput Win+."),
        _m("out.clip.copy", "SetClipboardData"),
        _m("out.clip.paste", "SendInput Ctrl+V"),
        _m("out.clip.history", "SendInput Win+V"),
        _m("out.vol.set", "IAudioEndpointVolume"),
        _m("out.vol.mute", "VK_VOLUME_MUTE"),
        _m("out.vol.up", "VK_VOLUME_UP"),
        _m("out.vol.down", "VK_VOLUME_DOWN"),
        _m("out.media.play", "VK_MEDIA_PLAY_PAUSE"),
        _m("out.media.next", "VK_MEDIA_NEXT_TRACK"),
        _m("out.media.prev", "VK_MEDIA_PREV_TRACK"),
        _m("out.media.stop", "VK_MEDIA_STOP"),
        _m("out.sys.lock", "LockWorkStation"),
        _m("out.notify", "MessageBeep"),
        _m("out.acc.narrator", "SendInput Win+Ctrl+Enter"),
        _m("out.acc.magnifier", "SendInput Win++"),
        _m("out.acc.osk", "ShellExecute osk.exe"),
        _m("out.acc.sticky", "SendInput Shift x5"),
        _m("out.sys.uac", "none", restriction="Secure Desktop — impossible"),
        _m("out.sys.cad", "none", restriction="Secure Desktop — impossible"),
    ]
    for r in rows:
        META[r.id] = r


_load()


def meta_for(bid: str) -> WinCapMeta | None:
    return META.get(bid)
