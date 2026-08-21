"""Built-in presets — shipped with the application, never modified in place.

These are example mapping configurations (instructions), not hardcoded
detector behaviour. The visual mapper can load, duplicate, and export them.
"""

from __future__ import annotations

from .graph import GraphEdge, GraphNode, MappingDocument, MappingGraph
from .package import PresetRecord

CREATED = "2026-08-21T00:00:00Z"


def _doc(mid: str, name: str, description: str, nodes: list[GraphNode], edges: list[GraphEdge]) -> MappingDocument:
    g = MappingGraph(id=mid, name=name, enabled=True, nodes=nodes, edges=edges)
    return MappingDocument(
        graph=g,
        profile=name,
        description=description,
        mapping_version="1.0.0",
        author="Webcam Detect",
        created=0,
        modified=0,
        metadata={"builtin": True},
    )


def _n(nid: str, block: str, x: float, y: float, **params) -> GraphNode:
    return GraphNode(id=nid, block=block, x=x, y=y, params=dict(params))


def _e(src: str, dst: str, src_port: str = "out", dst_port: str = "in") -> GraphEdge:
    return GraphEdge(src=src, src_port=src_port, dst=dst, dst_port=dst_port)


def _preset(
    pid: str,
    name: str,
    description: str,
    tags: list[str],
    doc: MappingDocument,
) -> PresetRecord:
    rec = PresetRecord(
        id=pid,
        name=name,
        description=description,
        version="1.0.0",
        kind="builtin",
        protected=True,
        origin_id=None,
        created=CREATED,
        modified=CREATED,
        tags=tags,
        author="Webcam Detect",
        mappings=[doc],
        metadata={"builtin": True},
    )
    rec.refresh_caps()
    return rec


def preset_default() -> PresetRecord:
    return _preset(
        "preset.builtin.default",
        "Default",
        "Blank mapping workspace. Build your own connections from the library.",
        ["default", "blank"],
        _doc("map.builtin.default", "Default", "Blank mapping workspace.", [], []),
    )


def preset_mouse() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.hand.r.xy", 40, 80),
        _n("n2", "out.mouse.move.abs", 360, 80, smoothing=0.35),
        _n("n3", "in.cv.hand.r.pinch", 40, 220),
        _n("n4", "logic.edge", 240, 220, edge="starts"),
        _n("n5", "out.mouse.click.left", 440, 220),
        _n("n6", "in.cv.hand.r.fist", 40, 360),
        _n("n7", "logic.edge", 240, 360, edge="starts"),
        _n("n8", "out.mouse.click.right", 440, 360),
        _n("n9", "in.cv.hand.r.point", 40, 500),
        _n("n10", "logic.edge", 240, 500, edge="starts"),
        _n("n11", "out.mouse.dbl", 440, 500),
    ]
    edges = [
        _e("n1", "n2", "out", "pos"),
        _e("n3", "n4"),
        _e("n4", "n5"),
        _e("n6", "n7"),
        _e("n7", "n8"),
        _e("n9", "n10"),
        _e("n10", "n11"),
    ]
    return _preset(
        "preset.builtin.mouse",
        "Mouse Control",
        "Right hand moves the cursor. Pinch = left click, fist = right click, point = double click.",
        ["mouse", "hand", "pointer"],
        _doc(
            "map.builtin.mouse",
            "Mouse Control",
            "Right-hand position and gestures mapped to mouse.",
            nodes,
            edges,
        ),
    )


def preset_keyboard() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.hand.r.pinch", 40, 80),
        _n("n2", "logic.edge", 240, 80, edge="starts"),
        _n("n3", "out.key.tap", 440, 80, key="space"),
        _n("n4", "in.cv.hand.l.pinch", 40, 220),
        _n("n5", "logic.edge", 240, 220, edge="starts"),
        _n("n6", "out.key.copy", 440, 220),
        _n("n7", "in.cv.hand.r.fist", 40, 360),
        _n("n8", "logic.edge", 240, 360, edge="starts"),
        _n("n9", "out.key.paste2", 440, 360),
        _n("n10", "in.cv.hand.l.fist", 40, 500),
        _n("n11", "logic.edge", 240, 500, edge="starts"),
        _n("n12", "out.key.combo", 440, 500, combo="ctrl+z"),
    ]
    edges = [
        _e("n1", "n2"),
        _e("n2", "n3"),
        _e("n4", "n5"),
        _e("n5", "n6"),
        _e("n7", "n8"),
        _e("n8", "n9"),
        _e("n10", "n11"),
        _e("n11", "n12"),
    ]
    return _preset(
        "preset.builtin.keyboard",
        "Keyboard Control",
        "Right pinch = Space, left pinch = Copy, right fist = Paste, left fist = Undo.",
        ["keyboard", "shortcut"],
        _doc(
            "map.builtin.keyboard",
            "Keyboard Control",
            "Hand gestures mapped to keys and shortcuts.",
            nodes,
            edges,
        ),
    )


def preset_touch() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.hand.r.index.xy", 40, 80),
        _n("n2", "in.cv.hand.r.pinch", 40, 220),
        _n("n3", "logic.edge", 240, 220, edge="starts"),
        _n("n4", "out.touch.tap", 440, 160),
        _n("n5", "in.cv.hand.l.pinch", 40, 380),
        _n("n6", "out.mouse.down.left", 440, 380),
    ]
    edges = [
        _e("n1", "n4", "out", "pos"),
        _e("n3", "n4", "out", "in"),
        _e("n2", "n3"),
        _e("n5", "n6"),
    ]
    return _preset(
        "preset.builtin.touch",
        "Touch-style Control",
        "Right index aims a tap; right pinch taps; left pinch holds the left button (drag).",
        ["touch", "pointer"],
        _doc(
            "map.builtin.touch",
            "Touch-style Control",
            "Index position and pinch mapped to touch-tap / drag.",
            nodes,
            edges,
        ),
    )


def preset_navigation() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.hand.r.fist", 40, 80),
        _n("n2", "logic.edge", 240, 80, edge="starts"),
        _n("n3", "out.wnd.alttab", 440, 80),
        _n("n4", "in.cv.hand.r.point", 40, 220),
        _n("n5", "logic.edge", 240, 220, edge="starts"),
        _n("n6", "out.wnd.taskview", 440, 220),
        _n("n7", "in.cv.hand.l.fist", 40, 360),
        _n("n8", "logic.edge", 240, 360, edge="starts"),
        _n("n9", "out.wnd.desktop", 440, 360),
        _n("n10", "in.cv.hand.l.point", 40, 500),
        _n("n11", "logic.edge", 240, 500, edge="starts"),
        _n("n12", "out.shell.explorer", 440, 500),
    ]
    edges = [
        _e("n1", "n2"),
        _e("n2", "n3"),
        _e("n4", "n5"),
        _e("n5", "n6"),
        _e("n7", "n8"),
        _e("n8", "n9"),
        _e("n10", "n11"),
        _e("n11", "n12"),
    ]
    return _preset(
        "preset.builtin.navigation",
        "Navigation",
        "Right fist = Switch window, right point = Task View, left fist = Show desktop, left point = Explorer.",
        ["windows", "shell", "navigation"],
        _doc(
            "map.builtin.navigation",
            "Navigation",
            "Gestures mapped to window switching and shell shortcuts.",
            nodes,
            edges,
        ),
    )


def preset_accessibility() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.head.xy", 40, 80),
        _n("n2", "out.mouse.move.abs", 360, 80, smoothing=0.45),
        _n("n3", "in.cv.blink", 40, 240),
        _n("n4", "logic.edge", 240, 240, edge="starts"),
        _n("n5", "logic.cooldown", 400, 240, ms=400),
        _n("n6", "out.mouse.click.left", 560, 240),
        _n("n7", "in.cv.blink.r", 40, 400),
        _n("n8", "logic.edge", 240, 400, edge="starts"),
        _n("n9", "logic.cooldown", 400, 400, ms=500),
        _n("n10", "out.mouse.dbl", 560, 400),
    ]
    edges = [
        _e("n1", "n2", "out", "pos"),
        _e("n3", "n4"),
        _e("n4", "n5"),
        _e("n5", "n6"),
        _e("n7", "n8"),
        _e("n8", "n9"),
        _e("n9", "n10"),
    ]
    return _preset(
        "preset.builtin.accessibility",
        "Accessibility",
        "Head position moves the mouse. Blink = left click (with cooldown). Right blink = double click.",
        ["accessibility", "head", "blink"],
        _doc(
            "map.builtin.accessibility",
            "Accessibility",
            "Head pointing and blink clicks.",
            nodes,
            edges,
        ),
    )


def preset_gesture() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.hand.r.fist", 40, 80),
        _n("n2", "logic.edge", 240, 80, edge="starts"),
        _n("n3", "out.media.play", 440, 80),
        _n("n4", "in.cv.hand.l.fist", 40, 220),
        _n("n5", "logic.edge", 240, 220, edge="starts"),
        _n("n6", "out.media.next", 440, 220),
        _n("n7", "in.cv.hand.r.pinch", 40, 360),
        _n("n8", "logic.edge", 240, 360, edge="starts"),
        _n("n9", "out.vol.mute", 440, 360),
        _n("n10", "in.cv.hand.r.open", 40, 500),
        _n("n11", "logic.edge", 240, 500, edge="starts"),
        _n("n12", "out.vol.up", 440, 500),
    ]
    edges = [
        _e("n1", "n2"),
        _e("n2", "n3"),
        _e("n4", "n5"),
        _e("n5", "n6"),
        _e("n7", "n8"),
        _e("n8", "n9"),
        _e("n10", "n11"),
        _e("n11", "n12"),
    ]
    return _preset(
        "preset.builtin.gesture",
        "Gesture",
        "Right fist = Play/pause, left fist = Next track, right pinch = Mute, open palm = Volume up.",
        ["media", "gesture", "volume"],
        _doc(
            "map.builtin.gesture",
            "Gesture",
            "Hand gestures mapped to media and volume.",
            nodes,
            edges,
        ),
    )


def preset_custom() -> PresetRecord:
    nodes = [
        _n("n1", "in.cv.presence.person", 40, 80),
        _n("n2", "in.cv.hand.r.pinch", 40, 180),
        _n("n3", "logic.and", 260, 120),
        _n("n4", "logic.edge", 420, 120, edge="starts"),
        _n("n5", "logic.cooldown", 560, 120, ms=350),
        _n("n6", "out.mouse.click.left", 720, 120),
        _n("n7", "in.cv.hand.r.xy", 40, 340),
        _n("n8", "out.mouse.move.abs", 360, 340, smoothing=0.35),
        _n("n9", "in.cv.hand.r.fist", 40, 500),
        _n("n10", "logic.hold_for", 260, 500, ms=400),
        _n("n11", "logic.edge", 440, 500, edge="starts"),
        _n("n12", "out.media.play", 620, 500),
    ]
    edges = [
        _e("n1", "n3", "out", "a"),
        _e("n2", "n3", "out", "b"),
        _e("n3", "n4"),
        _e("n4", "n5"),
        _e("n5", "n6"),
        _e("n7", "n8", "out", "pos"),
        _e("n9", "n10"),
        _e("n10", "n11"),
        _e("n11", "n12"),
    ]
    return _preset(
        "preset.builtin.custom",
        "Custom",
        "Person present AND right pinch (edge + cooldown) clicks. Right hand moves the mouse. Hold a fist 400 ms to play/pause.",
        ["custom", "condition", "multi"],
        _doc(
            "map.builtin.custom",
            "Custom",
            "Multi-block mapping with AND, edge, cooldown, hold-for, and two outputs.",
            nodes,
            edges,
        ),
    )


_BUILDERS = (
    preset_default,
    preset_mouse,
    preset_keyboard,
    preset_touch,
    preset_navigation,
    preset_accessibility,
    preset_gesture,
    preset_custom,
)


def all_builtin() -> list[PresetRecord]:
    return [fn() for fn in _BUILDERS]


def get_builtin(preset_id: str) -> PresetRecord | None:
    for fn in _BUILDERS:
        rec = fn()
        if rec.id == preset_id or rec.name.lower() == preset_id.lower():
            return rec
    return None
