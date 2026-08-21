"""Known capabilities beyond the core catalog.

status:
  available — can register now (adapter exists)
  partial — registerable with a documented fallback
  needs_elevation — works better / only vs elevated UI after UAC
  impossible — Windows security; never pretend it works
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .types import BlockDef, Param, Port


@dataclass(frozen=True)
class ExtensionSpec:
    id: str
    title: str
    category: str
    group: str
    description: str
    status: str
    reason: str
    api: str
    action: str | None = None
    how: str = ""
    tags: tuple[str, ...] = ()
    params: tuple[Param, ...] = ()
    inputs: tuple[Port, ...] = (Port("in", "When", "bool"),)


P_TRIG = Port("in", "When", "bool")

EXTENSIONS: dict[str, ExtensionSpec] = {
    "out.uia.invoke": ExtensionSpec(
        id="out.uia.invoke",
        title="Click named control (UIA)",
        category="output",
        group="UI Automation",
        description="Invoke a button/control by name via UI Automation. Needs a UI Automation provider.",
        status="available",
        reason="Uses IUIAutomation Invoke. Fails on games and owner-draw controls.",
        api="UIAutomationCore / IUIAutomation",
        action="WIN.UIA.INVOKE",
        how="Register this block; set Control name and optional window title.",
        tags=("uia", "accessibility"),
        params=(
            Param("name", "Control name", "str", "OK"),
            Param("title", "Window title contains", "str", ""),
        ),
    ),
    "out.uia.focus": ExtensionSpec(
        id="out.uia.focus",
        title="Focus named control (UIA)",
        category="output",
        group="UI Automation",
        description="Set focus to a control by name.",
        status="available",
        reason="IUIAutomation SetFocus. May fail across integrity levels.",
        api="IUIAutomation",
        action="WIN.UIA.FOCUS",
        params=(
            Param("name", "Control name", "str", ""),
            Param("title", "Window title contains", "str", ""),
        ),
    ),
    "out.wnd.focus": ExtensionSpec(
        id="out.wnd.focus",
        title="Focus window",
        category="output",
        group="Windows",
        description="Bring a window to the front by title. Windows may ignore this without elevation.",
        status="needs_elevation",
        reason="SetForegroundWindow is restricted. Elevation helps vs elevated apps; still not Secure Desktop.",
        api="SetForegroundWindow",
        action="WIN.WND.FOCUS",
        params=(Param("title", "Window title contains", "str", ""),),
    ),
    "out.shell.uri": ExtensionSpec(
        id="out.shell.uri",
        title="Open Settings URI",
        category="output",
        group="Shell",
        description="Open a ms-settings: or other URI with the shell.",
        status="available",
        reason="ShellExecute / os.startfile on a user-chosen URI.",
        api="ShellExecute",
        action="WIN.SHELL.URI",
        params=(Param("uri", "URI", "str", "ms-settings:display"),),
    ),
    "out.touch.pinch": ExtensionSpec(
        id="out.touch.pinch",
        title="Touch pinch (zoom)",
        category="output",
        group="Touch",
        description="Two-contact pinch. Real inject needs InjectTouchInput; otherwise Ctrl+wheel fallback.",
        status="partial",
        reason="Full multi-touch inject is Win8+ InjectTouchInput. Fallback is Ctrl+mouse wheel.",
        api="InjectTouchInput or SendInput wheel",
        action="WIN.TOUCH.PINCH",
        params=(Param("amount", "Zoom amount", "float", 1.0, -5.0, 5.0),),
        inputs=(Port("pos", "Position", "vec2", True), P_TRIG),
    ),
    "out.acc.sticky": ExtensionSpec(
        id="out.acc.sticky",
        title="Sticky Keys",
        category="output",
        group="Accessibility",
        description="Toggle Sticky Keys via its documented hotkey.",
        status="available",
        reason="Shift pressed five times is the OS shortcut; we send Shift five times.",
        api="SendInput",
        action="WIN.STICKYKEYS",
    ),
    "out.sys.uac": ExtensionSpec(
        id="out.sys.uac",
        title="Click UAC prompt",
        category="output",
        group="Security",
        description="Cannot click the UAC dialog.",
        status="impossible",
        reason="UAC runs on Secure Desktop. Administrator does not allow this.",
        api="none",
        how="Not implementable. Do not register.",
    ),
    "in.aud.keyword": ExtensionSpec(
        id="in.aud.keyword",
        title="Spoken keyword",
        category="input",
        group="Audio",
        description="Wake-word / keyword spotting.",
        status="partial",
        reason="Needs a speech/keyword model. Not bundled. Voice activity (AUD.VOICE) is energy-only.",
        api="optional ASR / keyword model",
        how="Register a plugin that emits AUD.KEYWORD when your model fires.",
        inputs=(),
    ),
    "out.sys.cad": ExtensionSpec(
        id="out.sys.cad",
        title="Ctrl+Alt+Del",
        category="output",
        group="Security",
        description="Cannot send Ctrl+Alt+Del to the secure attention sequence.",
        status="impossible",
        reason="Secure Desktop / SAS. Even admin cannot inject CAD.",
        api="none",
        how="Not implementable.",
    ),
}


def lookup_extension(bid: str) -> ExtensionSpec | None:
    if bid in EXTENSIONS:
        return EXTENSIONS[bid]
    q = bid.strip().lower()
    for spec in EXTENSIONS.values():
        if q in spec.id or q in spec.title.lower() or q in spec.action.lower() if spec.action else False:
            return spec
    return None


def search_extensions(query: str) -> list[ExtensionSpec]:
    q = query.strip().lower()
    if not q:
        return list(EXTENSIONS.values())
    out = []
    for spec in EXTENSIONS.values():
        blob = " ".join([spec.id, spec.title, spec.group, spec.description, spec.api, spec.status]).lower()
        if q in blob:
            out.append(spec)
    return out


def spec_to_block(spec: ExtensionSpec) -> BlockDef:
    return BlockDef(
        id=spec.id,
        title=spec.title,
        category=spec.category,
        group=spec.group,
        description=spec.description + "  [" + spec.status + "]",
        inputs=spec.inputs,
        outputs=(),
        params=spec.params,
        tags=spec.tags + ("extension",),
        action=spec.action,
    )


def diagnose_missing(bid: str) -> dict[str, Any]:
    from .registry import registry

    if registry.get(bid):
        return {"id": bid, "status": "registered", "reason": "Already in the capability library."}
    spec = lookup_extension(bid) or _fuzzy(bid)
    if spec is None:
        return {
            "id": bid,
            "status": "unknown",
            "reason": "Not in the core library or the extension catalog. Add a plugin BlockDef if the Windows API is documented and allowed.",
            "how": "webcam_detect.mapping.registry.registry.register(BlockDef(...)) then restart Mapping.",
        }
    return {
        "id": spec.id,
        "title": spec.title,
        "status": spec.status,
        "reason": spec.reason,
        "api": spec.api,
        "how": spec.how,
        "can_register": spec.status in {"available", "partial", "needs_elevation"},
        "action": spec.action,
    }


def _fuzzy(bid: str) -> ExtensionSpec | None:
    q = bid.lower()
    hits = search_extensions(q)
    return hits[0] if hits else None


def register_extension(bid: str) -> dict[str, Any]:
    from .registry import registry

    spec = lookup_extension(bid) or _fuzzy(bid)
    if spec is None:
        return diagnose_missing(bid)
    if spec.status == "impossible":
        return {
            "ok": False,
            "id": spec.id,
            "status": "impossible",
            "reason": spec.reason,
        }
    block = spec_to_block(spec)
    registry.register(block, source="extension")
    return {"ok": True, "id": block.id, "title": block.title, "status": spec.status, "reason": spec.reason}
