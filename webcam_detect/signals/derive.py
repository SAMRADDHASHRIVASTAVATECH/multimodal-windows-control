"""Turn a DetectionFrame into named signals for the mapping engine."""

from __future__ import annotations

import math
import threading
from typing import Any

import numpy as np

from ..schema.output import DetectionFrame
from .bus import SignalBus
from .hand3d import lift_hand_3d


class _DerivationState:
    """Holds temporal prev values (velocity, blink, enter) with thread safety."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._data: dict[str, Any] = {}

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value

    def pop(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def all(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)


# Global legacy state for backward compatibility, now thread-safe and resettable
_global_state = _DerivationState()
# Keep old name as alias for external debugging (was plain dict)
_prev: dict[str, Any] = _global_state._data


def reset_derive_state() -> None:
    """Clear temporal derivation state (call on tracking loss or new session)."""
    _global_state.clear()


class SignalDeriver:
    """Instance-based deriver to avoid cross-contamination between pipelines/tests."""

    def __init__(self) -> None:
        self._state = _DerivationState()

    def reset(self) -> None:
        self._state.clear()

    def derive(self, det: DetectionFrame, bus: SignalBus | None = None) -> SignalBus:
        return _derive_impl(det, bus, self._state)

    @property
    def prev(self) -> dict[str, Any]:
        return self._state.all()


def _derive_impl(det: DetectionFrame, bus: SignalBus | None, state: _DerivationState) -> SignalBus:
    bus = bus or SignalBus()
    bus.clear()
    bus.dt = 1.0 / max(det.fps, 1.0)
    w, h = max(det.image_width, 1), max(det.image_height, 1)

    def put(sid, title, kind, value, conf=1.0, vis=True):
        bus.set(sid, title, kind, value, conf, vis)

    def norm_xy(pt):
        if pt is None:
            return (0.0, 0.0)
        p = np.asarray(pt, dtype=np.float32).reshape(2)
        return (float(p[0] / w), float(p[1] / h))

    def vel(key, xy, dt):
        prev = state.get(key)
        state.set(key, xy)
        if prev is None:
            return (0.0, 0.0), 0.0, 0.0
        dx, dy = xy[0] - prev[0], xy[1] - prev[1]
        speed = math.hypot(dx, dy) / max(dt, 1e-3)
        ang = math.degrees(math.atan2(dy, dx))
        return (dx / max(dt, 1e-3), dy / max(dt, 1e-3)), speed, ang

    person = det.person_bbox_xyxy is not None and det.person_score > 0.2
    put("CV.PRESENCE.PERSON", "Person in view", "bool", person, det.person_score)

    if det.head is not None and det.head.visible:
        put("CV.PRESENCE.HEAD", "Head visible", "bool", True, det.head.score)
        put("CV.HEAD.YAW", "Head turn", "float", float(det.head.yaw_deg) / 90.0, det.head.score)
        put("CV.HEAD.PITCH", "Head nod", "float", float(det.head.pitch_deg) / 60.0, det.head.score)
        put("CV.HEAD.ROLL", "Head tilt", "float", float(det.head.roll_deg) / 45.0, det.head.score)
        c = norm_xy(det.head.center)
        put("CV.HEAD.XY", "Head position", "vec2", c, det.head.score)
        v, sp, ang = vel("head", c, bus.dt)
        put("CV.HEAD.SPEED", "Head speed", "float", min(sp / 2.0, 1.0), det.head.score)
        put("CV.HEAD.DIR", "Head movement direction", "float", ang / 180.0, det.head.score)
    else:
        put("CV.PRESENCE.HEAD", "Head visible", "bool", False, 0.0)

    if det.face is not None and det.face.visible:
        put("CV.PRESENCE.FACE", "Face visible", "bool", True, det.face.score)
        if det.face.bbox_xyxy is not None:
            b = det.face.bbox_xyxy
            put("CV.FACE.XY", "Face position", "vec2", ((b[0] + b[2]) * 0.5 / w, (b[1] + b[3]) * 0.5 / h), det.face.score)
    else:
        put("CV.PRESENCE.FACE", "Face visible", "bool", False, 0.0)

    if det.eyes is not None:
        ls, rs = det.eyes.left_score, det.eyes.right_score
        put("CV.PRESENCE.EYES", "Eyes visible", "bool", ls > 0.25 or rs > 0.25, max(ls, rs))
        put("CV.EYE.L.OPEN", "Left eye open", "float", min(ls / 0.8, 1.0), ls)
        put("CV.EYE.R.OPEN", "Right eye open", "float", min(rs / 0.8, 1.0), rs)
        blink_l = ls < 0.22 and state.get("eye_l", 1.0) > 0.35
        blink_r = rs < 0.22 and state.get("eye_r", 1.0) > 0.35
        state.set("eye_l", ls)
        state.set("eye_r", rs)
        put("CV.BLINK.L", "Left blink", "bool", bool(blink_l), ls)
        put("CV.BLINK.R", "Right blink", "bool", bool(blink_r), rs)
        put("CV.BLINK", "Blink", "bool", bool(blink_l or blink_r), max(ls, rs))
        if det.eyes.left_center is not None:
            put("CV.EYE.L.XY", "Left eye position", "vec2", norm_xy(det.eyes.left_center), ls)
        if det.eyes.right_center is not None:
            put("CV.EYE.R.XY", "Right eye position", "vec2", norm_xy(det.eyes.right_center), rs)
    else:
        put("CV.PRESENCE.EYES", "Eyes visible", "bool", False, 0.0)

    if det.eyebrows is not None:
        put(
            "CV.PRESENCE.EYEBROWS",
            "Eyebrows visible",
            "bool",
            det.eyebrows.left_score > 0.25 or det.eyebrows.right_score > 0.25,
            max(det.eyebrows.left_score, det.eyebrows.right_score),
        )
    else:
        put("CV.PRESENCE.EYEBROWS", "Eyebrows visible", "bool", False, 0.0)

    def arm_side(arm, label, sid):
        if arm is None or not arm.visible or arm.landmarks is None:
            put(f"CV.PRESENCE.ARM.{sid}", f"{label} arm visible", "bool", False, 0.0)
            return
        lm = arm.landmarks
        put(f"CV.PRESENCE.ARM.{sid}", f"{label} arm visible", "bool", True, arm.score)
        wrist = norm_xy(lm.xy[2])
        put(f"CV.ARM.{sid}.WRIST.XY", f"{label} wrist position", "vec2", wrist, float(lm.score[2]))
        v, sp, ang = vel(f"arm{sid}", wrist, bus.dt)
        put(f"CV.ARM.{sid}.SPEED", f"{label} arm speed", "float", min(sp / 2.0, 1.0), arm.score)
        put(f"CV.ARM.{sid}.DIR", f"{label} arm direction", "float", ang / 180.0, arm.score)
        sh, el, wr = lm.xy[0], lm.xy[1], lm.xy[2]
        v1, v2 = sh - el, wr - el
        cos = float(np.clip(np.dot(v1, v2) / ((np.linalg.norm(v1) + 1e-6) * (np.linalg.norm(v2) + 1e-6)), -1, 1))
        put(f"CV.ARM.{sid}.BEND", f"{label} elbow bend", "float", (180.0 - math.degrees(math.acos(cos))) / 180.0, arm.score)

    arm_side(det.left_arm, "Left", "L")
    arm_side(det.right_arm, "Right", "R")

    def hand_side(hand, label, sid):
        if hand is None or not hand.visible or hand.landmarks is None:
            put(f"CV.PRESENCE.HAND.{sid}", f"{label} hand visible", "bool", False, 0.0)
            put(f"CV.HAND.{sid}.PINCH", f"{label} pinch", "bool", False, 0.0)
            return
        lm = hand.landmarks
        put(f"CV.PRESENCE.HAND.{sid}", f"{label} hand visible", "bool", True, hand.score)
        wrist = norm_xy(lm.xy[0])
        index = norm_xy(lm.xy[8]) if lm.xy.shape[0] > 8 else wrist
        put(f"CV.HAND.{sid}.XY", f"{label} hand position", "vec2", wrist, hand.score)
        put(f"CV.HAND.{sid}.INDEX.XY", f"{label} index fingertip", "vec2", index, float(lm.score[min(8, len(lm.score) - 1)]))
        v, sp, ang = vel(f"hand{sid}", index, bus.dt)
        put(f"CV.HAND.{sid}.MOVEMENT", f"{label} hand movement", "vec2", (float(v[0]), float(v[1])), hand.score)
        put(f"CV.HAND.{sid}.SPEED", f"{label} hand speed", "float", min(sp / 2.5, 1.0), hand.score)
        put(f"CV.HAND.{sid}.DIR", f"{label} hand direction", "float", ang / 180.0, hand.score)

        topo = lift_hand_3d(lm.xy, lm.score)
        if topo is not None:
            put(f"CV.HAND.{sid}.PINCH", f"{label} pinch", "bool", topo.pinch < 0.35, hand.score)
            put(f"CV.HAND.{sid}.PINCH.AMOUNT", f"{label} pinch amount", "float", float(np.clip(1.0 - topo.pinch / 0.8, 0, 1)), hand.score)
            put(f"CV.HAND.{sid}.OPEN", f"{label} open palm", "bool", topo.open > 0.55, hand.score)
            put(f"CV.HAND.{sid}.FIST", f"{label} fist", "bool", topo.open < 0.28, hand.score)
            put(f"CV.HAND.{sid}.ROLL", f"{label} palm rotation", "float", topo.wrist_roll / 180.0, hand.score)
            for fname, curl in topo.curl.items():
                put(
                    f"CV.FINGER.{sid}.{fname.upper()}.CURL",
                    f"{label} {fname} curl",
                    "float",
                    curl,
                    hand.score,
                )
                put(
                    f"CV.FINGER.{sid}.{fname.upper()}.EXT",
                    f"{label} {fname} extended",
                    "bool",
                    curl < 0.35,
                    hand.score,
                )
            point = topo.curl.get("index", 1) < 0.35 and np.mean([topo.curl[k] for k in ("middle", "ring", "little")]) > 0.5
            put(f"CV.HAND.{sid}.POINT", f"{label} pointing", "bool", bool(point), hand.score)
        else:
            put(f"CV.HAND.{sid}.PINCH", f"{label} pinch", "bool", False, 0.0)

        prev_in = state.get(f"in{sid}", False)
        now_in = True
        put(f"CV.HAND.{sid}.ENTER", f"{label} hand entered", "bool", now_in and not prev_in, hand.score)
        state.set(f"in{sid}", True)

    left_visible = det.left_hand is not None and det.left_hand.visible
    right_visible = det.right_hand is not None and det.right_hand.visible
    if not left_visible:
        state.set("inL", False)
    if not right_visible:
        state.set("inR", False)

    hand_side(det.left_hand, "Left", "L")
    hand_side(det.right_hand, "Right", "R")

    lx = bus.value("CV.HAND.L.XY")
    rx = bus.value("CV.HAND.R.XY")
    if isinstance(lx, (list, tuple)) and isinstance(rx, (list, tuple)) and len(lx) >= 2 and len(rx) >= 2:
        dist = math.hypot(float(lx[0]) - float(rx[0]), float(lx[1]) - float(rx[1]))
        put("CV.HAND.DISTANCE", "Distance between hands", "float", float(min(dist / 0.8, 1.0)), 1.0)
    else:
        put("CV.HAND.DISTANCE", "Distance between hands", "float", 0.0, 0.0, False)

    if det.head is not None and det.head.visible:
        put("CV.GAZE.X", "Gaze left/right", "float", float(det.head.yaw_deg) / 90.0, det.head.score)
        put("CV.GAZE.Y", "Gaze up/down", "float", float(det.head.pitch_deg) / 60.0, det.head.score)
    else:
        put("CV.GAZE.X", "Gaze left/right", "float", 0.0, 0.0, False)
        put("CV.GAZE.Y", "Gaze up/down", "float", 0.0, 0.0, False)

    put("CV.CONF", "Detection confidence", "float", float(det.person_score), det.person_score)
    put("CV.TRACK.COAST", "Temporarily lost (holding)", "bool", bool(det.coasting), 1.0)
    return bus


def derive_signals(det: DetectionFrame, bus: SignalBus | None = None) -> SignalBus:
    """Legacy functional API - uses global thread-safe state."""
    return _derive_impl(det, bus, _global_state)
