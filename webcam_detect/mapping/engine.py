"""Evaluate a mapping graph each frame. Detection never imported here."""

from __future__ import annotations

import threading
import time
from typing import Any

from ..signals.bus import SignalBus
from .catalog import block_by_id
from .graph import MappingGraph
from .types import coerce
from .windows_actions import dispatch

_state: dict[str, Any] = {}


def _bool(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return float(v) >= 0.5
    return bool(v)


def _float(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _ease(t: float, curve: str) -> float:
    t = max(0.0, min(1.0, t))
    c = (curve or "linear").lower()
    if c == "ease in":
        return t * t
    if c == "ease out":
        return 1 - (1 - t) * (1 - t)
    if c in {"ease in-out", "ease in out"}:
        return 2 * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 2 / 2
    return t


class MappingEngine:
    def __init__(self) -> None:
        self.graph = MappingGraph()
        self.live: dict[str, Any] = {}
        self.node_status: dict[str, str] = {}
        self.mapping_status: str = "disabled"
        self.test_mode: bool = False
        self.paused: bool = False
        self._armed: bool = True
        self.missing: dict[str, list[str]] = {}
        self.trace_enabled: bool = False
        self.trace: list[dict[str, Any]] = []
        self.on_command = None
        self._cmd_depth = 0
        self._state: dict[str, Any] = {}
        self._lock = threading.RLock()

    def set_graph(self, graph: MappingGraph) -> None:
        with self._lock:
            self.graph = graph

    def pause(self) -> None:
        with self._lock:
            self.paused = True
            if self.mapping_status not in {"disabled"}:
                self.mapping_status = "waiting"

    def resume(self) -> None:
        with self._lock:
            self.paused = False

    def stop(self) -> None:
        with self._lock:
            self.paused = False
            self.graph.enabled = False
            self.mapping_status = "disabled"

    def reset_state(self) -> None:
        with self._lock:
            ids = {n.id for n in self.graph.nodes}
            for k in list(self._state):
                if any(i in k for i in ids):
                    self._state.pop(k, None)
            if not ids:
                self._state.clear()
            self.live.clear()
            self.node_status = {n.id: "idle" for n in self.graph.nodes}

    def clear_all_state(self) -> None:
        with self._lock:
            self._state.clear()
            self.live.clear()
            self.node_status = {n.id: "idle" for n in self.graph.nodes}

    def tick(self, bus: SignalBus) -> None:
        with self._lock:
            g = self.graph
            if not g.enabled:
                self.mapping_status = "disabled"
                self.live.clear()
                self.node_status = {n.id: "idle" for n in g.nodes}
                return
            if self.paused:
                self.mapping_status = "waiting"
                return
            self.mapping_status = "running"
            values: dict[tuple[str, str], Any] = {}
            order = self._topo(g)
            now = time.monotonic()
            self.missing = {}

            for nid in order:
                node = g.node(nid)
                if node is None:
                    continue
                bdef = block_by_id(node.block)
                if bdef is None:
                    self.node_status[nid] = "invalid"
                    continue
                ports = {}
                miss: list[str] = []
                for p in bdef.inputs:
                    e = g.incoming(nid, p.id)
                    if e is None:
                        ports[p.id] = None
                        if not p.optional:
                            miss.append(p.title)
                        continue
                    raw = values.get((e.src, e.src_port))
                    src_node = g.node(e.src)
                    src_def = block_by_id(src_node.block) if src_node else None
                    src_kind = "any"
                    if src_def:
                        for sp in src_def.outputs:
                            if sp.id == e.src_port:
                                src_kind = sp.kind
                                break
                    ports[p.id] = coerce(raw, src_kind, p.kind)
                if miss:
                    self.missing[nid] = miss
                try:
                    out, status = self._eval_block(bdef, node.params, ports, bus, nid, now)
                except Exception:
                    self.node_status[nid] = "error"
                    continue
                self.node_status[nid] = status
                if isinstance(out, dict):
                    for k, v in out.items():
                        values[(nid, k)] = v
                    self.live[nid] = out
                elif bdef.outputs:
                    values[(nid, bdef.outputs[0].id)] = out
                    self.live[nid] = out
                else:
                    self.live[nid] = out
                if self.trace_enabled:
                    self.trace.append(
                        {
                            "id": nid,
                            "block": node.block,
                            "status": self.node_status.get(nid),
                            "live": self.live.get(nid),
                        }
                    )
                    if len(self.trace) > 160:
                        self.trace = self.trace[-160:]

            if any(s == "triggered" for s in self.node_status.values()):
                self.mapping_status = "triggered"
            elif any(s == "error" for s in self.node_status.values()):
                self.mapping_status = "error"
            elif any(s == "invalid" for s in self.node_status.values()):
                self.mapping_status = "invalid"
            elif any(s == "waiting" for s in self.node_status.values()):
                self.mapping_status = "waiting"

    def _eval_block(self, bdef, params, ports, bus: SignalBus, nid: str, now: float):
        bid = bdef.id
        s = self._state
        if bdef.category == "input":
            sig = bus.get(bdef.signal or "")
            if sig is None:
                if bdef.outputs and bdef.outputs[0].kind == "bool":
                    return False, "waiting"
                if bdef.outputs and bdef.outputs[0].kind == "str":
                    return "", "waiting"
                return 0.0, "waiting"
            val = sig.value
            active = bool(val) if sig.kind == "bool" else True
            return val, "triggered" if active else "idle"

        if bid == "logic.and":
            v = _bool(ports.get("a")) and _bool(ports.get("b"))
            return v, "triggered" if v else "idle"
        if bid == "logic.or":
            v = _bool(ports.get("a")) or _bool(ports.get("b"))
            return v, "triggered" if v else "idle"
        if bid == "logic.not":
            v = not _bool(ports.get("in"))
            return v, "triggered" if v else "idle"
        if bid == "logic.xor":
            v = _bool(ports.get("a")) ^ _bool(ports.get("b"))
            return v, "triggered" if v else "idle"
        if bid in {"logic.all", "logic.any"}:
            vals = [ports.get(k) for k in ("a", "b", "c", "d") if ports.get(k) is not None]
            if not vals:
                return False, "waiting"
            v = all(_bool(x) for x in vals) if bid == "logic.all" else any(_bool(x) for x in vals)
            return v, "triggered" if v else "idle"
        if bid == "logic.compare":
            a, b = _float(ports.get("a")), _float(ports.get("b"))
            op = params.get("op", "greater")
            v = {"greater": a > b, "less": a < b, "equal": abs(a - b) < 1e-4, "not equal": abs(a - b) >= 1e-4}[op]
            return v, "triggered" if v else "idle"
        if bid == "logic.equal":
            v = abs(_float(ports.get("a")) - _float(ports.get("b"))) < 1e-4
            return v, "triggered" if v else "idle"
        if bid == "logic.not_equal":
            v = abs(_float(ports.get("a")) - _float(ports.get("b"))) >= 1e-4
            return v, "triggered" if v else "idle"
        if bid == "logic.threshold":
            v = _float(ports.get("in"))
            thr = float(params.get("threshold", 0.5))
            above = bool(params.get("above", True))
            ok = v >= thr if above else v <= thr
            return ok, "triggered" if ok else "idle"
        if bid == "logic.range":
            v = _float(ports.get("in"))
            ok = float(params.get("lo", 0.2)) <= v <= float(params.get("hi", 0.8))
            return ok, "triggered" if ok else "idle"
        if bid == "logic.invert":
            return 1.0 - _float(ports.get("in")), "active"
        if bid == "logic.clamp":
            v = _float(ports.get("in"))
            return max(float(params.get("lo", 0)), min(float(params.get("hi", 1)), v)), "active"
        if bid == "logic.scale":
            return _float(ports.get("in")) * float(params.get("gain", 1)), "active"
        if bid == "logic.offset":
            return _float(ports.get("in")) + float(params.get("amount", 0)), "active"
        if bid == "logic.normalize":
            v = _float(ports.get("in"))
            in0, in1 = float(params.get("in0", 0)), float(params.get("in1", 1))
            out0, out1 = float(params.get("out0", 0)), float(params.get("out1", 1))
            t = 0 if in1 == in0 else (v - in0) / (in1 - in0)
            return out0 + t * (out1 - out0), "active"
        if bid == "logic.smooth":
            key = f"sm:{nid}"
            a = float(params.get("amount", 0.35))
            cur = _float(ports.get("in"))
            prev = float(s.get(key, cur))
            out = a * prev + (1 - a) * cur
            s[key] = out
            return out, "active"
        if bid == "logic.deadzone":
            v = _float(ports.get("in"))
            z = float(params.get("zone", 0.04))
            return 0.0 if abs(v) < z else v, "active"
        if bid == "logic.sensitivity":
            v = _float(ports.get("in")) * float(params.get("gain", 1))
            return _ease(v, str(params.get("curve", "linear"))), "active"
        if bid == "logic.curve":
            return _ease(_float(ports.get("in")), str(params.get("curve", "ease in-out"))), "active"
        if bid == "logic.const":
            return float(params.get("value", 0.5)), "active"
        if bid == "logic.to_bool":
            v = _float(ports.get("in")) >= float(params.get("threshold", 0.5))
            return v, "triggered" if v else "idle"
        if bid == "logic.to_number":
            return 1.0 if _bool(ports.get("in")) else 0.0, "active"
        if bid == "logic.split":
            pos = ports.get("in") or (0.0, 0.0)
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                return {"x": float(pos[0]), "y": float(pos[1])}, "active"
            return {"x": 0.0, "y": 0.0}, "waiting"
        if bid == "logic.join":
            return [_float(ports.get("x")), _float(ports.get("y"))], "active"
        if bid == "logic.switch":
            v = ports.get("a") if _bool(ports.get("cond")) else ports.get("b")
            return v, "active" if v is not None else "waiting"
        if bid == "logic.toggle":
            key = f"tg:{nid}"
            if _bool(ports.get("reset")):
                s[key] = False
                s[f"{key}:in"] = False
                return False, "idle"
            prev = bool(s.get(f"{key}:in", False))
            cur = _bool(ports.get("in"))
            val = bool(s.get(key, False))
            if cur and not prev:
                val = not val
                s[key] = val
            s[f"{key}:in"] = cur
            return val, "triggered" if val else "idle"
        if bid == "logic.latch":
            key = f"lt:{nid}"
            val = bool(s.get(key, False))
            if _bool(ports.get("reset")):
                val = False
            elif _bool(ports.get("set")):
                val = True
            s[key] = val
            return val, "triggered" if val else "idle"
        if bid == "logic.once":
            key = f"onc:{nid}"
            if _bool(ports.get("reset")):
                s[key] = False
            used = bool(s.get(key, False))
            cur = _bool(ports.get("in"))
            if cur and not used:
                s[key] = True
                return True, "triggered"
            return False, "idle"
        if bid == "logic.edge":
            key = f"ed:{nid}"
            prev = bool(s.get(key, False))
            cur = _bool(ports.get("in"))
            s[key] = cur
            edge = params.get("edge", "starts")
            fire = (cur and not prev) if edge == "starts" else ((not cur and prev) if edge == "stops" else cur != prev)
            return fire, "triggered" if fire else "idle"
        if bid == "logic.release":
            key = f"rel:{nid}"
            prev = bool(s.get(key, False))
            cur = _bool(ports.get("in"))
            s[key] = cur
            fire = (not cur) and prev
            return fire, "triggered" if fire else "idle"
        if bid == "logic.hold":
            key = f"hd:{nid}"
            cur = _bool(ports.get("in"))
            ms = float(params.get("ms", 200))
            if cur:
                s[key] = now
            last = float(s.get(key, 0))
            v = (now - last) * 1000.0 <= ms if last else False
            return v, "triggered" if v else "idle"
        if bid == "logic.hold_for" or bid == "logic.min_duration":
            key = f"hf:{nid}"
            cur = _bool(ports.get("in"))
            if not cur:
                s[key] = None
                return False, "idle"
            if s.get(key) is None:
                s[key] = now
            v = (now - float(s[key])) * 1000.0 >= float(params.get("ms", 200))
            return v, "triggered" if v else "waiting"
        if bid == "logic.max_duration":
            key = f"mx:{nid}"
            cur = _bool(ports.get("in"))
            if not cur:
                s[key] = None
                return False, "idle"
            if s.get(key) is None:
                s[key] = now
            v = (now - float(s[key])) * 1000.0 <= float(params.get("ms", 200))
            return v, "triggered" if v else "idle"
        if bid == "logic.delay":
            key = f"dl:{nid}"
            cur = _bool(ports.get("in"))
            q = s.setdefault(key, [])
            ms = float(params.get("ms", 200))
            q.append((now, cur))
            out = False
            keep = []
            for t0, val in q:
                if (now - t0) * 1000.0 >= ms:
                    out = val
                else:
                    keep.append((t0, val))
            s[key] = keep[-40:]
            return out, "triggered" if out else "idle"
        if bid == "logic.cooldown":
            key = f"cd:{nid}"
            cur = _bool(ports.get("in"))
            last = float(s.get(key, 0))
            ms = float(params.get("ms", 200))
            if cur and (now - last) * 1000.0 >= ms:
                s[key] = now
                return True, "triggered"
            return False, "idle"
        if bid == "logic.debounce":
            key = f"db:{nid}"
            cur = _bool(ports.get("in"))
            last_v, last_t = s.get(key, (cur, now))
            if cur != last_v:
                s[key] = (cur, now)
                return False, "waiting"
            if (now - last_t) * 1000.0 >= float(params.get("ms", 200)):
                return cur, "triggered" if cur else "idle"
            return False, "waiting"
        if bid == "logic.timer":
            key = f"tm:{nid}"
            if _bool(ports.get("reset")):
                s[key] = None
                return False, "idle"
            cur = _bool(ports.get("in"))
            st = s.get(key)
            if cur and st is None:
                s[key] = now
                st = now
            if st is None:
                return False, "idle"
            if st is True:
                return True, "triggered"
            if (now - float(st)) * 1000.0 >= float(params.get("ms", 200)):
                s[key] = True
                return True, "triggered"
            return False, "waiting"
        if bid == "logic.repeat":
            key = f"rp:{nid}"
            cur = _bool(ports.get("in"))
            if not cur:
                s[key] = 0
                return False, "idle"
            last = float(s.get(key, 0))
            ms = float(params.get("ms", 250))
            if last == 0 or (now - last) * 1000.0 >= ms:
                s[key] = now
                return True, "triggered"
            return False, "idle"
        if bid == "logic.pulse":
            key = f"pu:{nid}"
            prev = bool(s.get(f"{key}:in", False))
            cur = _bool(ports.get("in"))
            s[f"{key}:in"] = cur
            until = float(s.get(key, 0))
            if cur and not prev:
                until = now + float(params.get("ms", 80)) / 1000.0
                s[key] = until
            v = now <= until if until else False
            return v, "triggered" if v else "idle"
        if bid == "logic.timeout":
            key = f"to:{nid}"
            cur = _bool(ports.get("in"))
            if cur:
                s[key] = now
                return False, "idle"
            last = float(s.get(key, 0))
            if last == 0:
                s[key] = now
                last = now
            v = (now - last) * 1000.0 >= float(params.get("ms", 200))
            return v, "triggered" if v else "waiting"
        if bid == "logic.sequence":
            key = f"sq:{nid}"
            step = int(s.get(f"{key}:s", 0))
            t0 = float(s.get(f"{key}:t", now))
            window = float(params.get("ms", 800))
            a, b, c = _bool(ports.get("a")), _bool(ports.get("b")), _bool(ports.get("c"))
            pa, pb = bool(s.get(f"{key}:a", False)), bool(s.get(f"{key}:b", False))
            s[f"{key}:a"], s[f"{key}:b"] = a, b
            if step == 0 and a and not pa:
                step, t0 = 1, now
            elif step == 1:
                if (now - t0) * 1000.0 > window:
                    step = 0
                elif b and not pb:
                    step, t0 = 2, now
            elif step == 2:
                if (now - t0) * 1000.0 > window:
                    step = 0
                elif c or ports.get("c") is None:
                    if ports.get("c") is None or c:
                        s[f"{key}:s"] = 0
                        return True, "triggered"
            s[f"{key}:s"] = step
            s[f"{key}:t"] = t0
            return False, "waiting" if step else "idle"
        if bid == "logic.chain":
            key = f"ch:{nid}"
            if _bool(ports.get("reset")):
                s[key] = None
                return {"a": False, "b": False, "c": False, "done": False}, "idle"
            started = s.get(key)
            prev = bool(s.get(f"{key}:in", False))
            cur = _bool(ports.get("in"))
            s[f"{key}:in"] = cur
            if cur and not prev:
                started = now
                s[key] = started
            if started is None:
                return {"a": False, "b": False, "c": False, "done": False}, "idle"
            elapsed = (now - float(started)) * 1000.0
            w1 = float(params.get("wait1", 0))
            w2 = w1 + float(params.get("wait2", 200))
            w3 = w2 + float(params.get("wait3", 200))
            pulse = float(params.get("pulse", 80))
            a = w1 <= elapsed < w1 + pulse
            b = w2 <= elapsed < w2 + pulse
            c = w3 <= elapsed < w3 + pulse
            done = elapsed >= w3 + pulse
            if done:
                s[key] = None
            return {"a": a, "b": b, "c": c, "done": done}, "triggered" if a or b or c else ("waiting" if not done else "idle")
        if bid == "logic.gate":
            if not _bool(ports.get("gate")):
                return None, "waiting"
            return ports.get("value"), "active"
        if bid == "logic.counter":
            key = f"ct:{nid}"
            n = int(s.get(key, 0))
            if _bool(ports.get("reset")):
                n = 0
            elif _bool(ports.get("inc")):
                n += int(params.get("step", 1))
            s[key] = n
            return float(n), "triggered" if _bool(ports.get("inc")) else "idle"
        if bid == "logic.store":
            key = f"var:{nid}"
            if _bool(ports.get("set")) or ports.get("set") is None:
                if ports.get("value") is not None:
                    s[key] = ports.get("value")
            return s.get(key), "active" if key in s else "waiting"
        if bid == "logic.loop":
            key = f"lp:{nid}"
            cur = _bool(ports.get("in"))
            prev = bool(s.get(f"{key}:in", False))
            s[f"{key}:in"] = cur
            times = int(params.get("times", 3))
            interval = float(params.get("ms", 120)) / 1000.0
            if cur and not prev:
                s[key] = {"n": times, "t": now}
            st = s.get(key)
            if not st:
                return False, "idle"
            if st["n"] <= 0:
                return False, "idle"
            if now - float(st["t"]) >= interval:
                st["n"] -= 1
                st["t"] = now
                return True, "triggered"
            return False, "waiting"
        if bid == "logic.text_contains":
            hay = str(ports.get("in") or "")
            needle = str(params.get("needle") or "")
            v = bool(needle) and needle.lower() in hay.lower()
            return v, "triggered" if v else "idle"
        if bid == "logic.text_equals":
            v = str(ports.get("in") or "").lower() == str(params.get("value") or "").lower()
            return v, "triggered" if v else "idle"
        if bid == "logic.run_command":
            name = str(params.get("preset") or "")
            if not _bool(ports.get("in")) or not name or self.on_command is None:
                return False, "idle"
            if self._cmd_depth >= 3:
                return False, "error"
            self._cmd_depth += 1
            try:
                self.on_command(name, bus)
            finally:
                self._cmd_depth -= 1
            return True, "triggered"

        if bdef.category == "output":
            if self.test_mode:
                trig = _bool(ports.get("in") or ports.get("when") or ports.get("pos") is not None)
                return None, "triggered" if trig else "waiting"
            st = dispatch(bdef.action or "", params, ports)
            return None, st if st in ("ok", "waiting", "error") else "idle"

        return None, "idle"

    def _topo(self, g: MappingGraph) -> list[str]:
        incoming = {n.id: 0 for n in g.nodes}
        adj: dict[str, list[str]] = {n.id: [] for n in g.nodes}
        for e in g.edges:
            adj.setdefault(e.src, []).append(e.dst)
            incoming[e.dst] = incoming.get(e.dst, 0) + 1
            incoming.setdefault(e.src, 0)
        q = [nid for nid, c in incoming.items() if c == 0]
        out = []
        while q:
            n = q.pop()
            out.append(n)
            for m in adj.get(n, []):
                incoming[m] -= 1
                if incoming[m] == 0:
                    q.append(m)
        for n in g.nodes:
            if n.id not in out:
                out.append(n.id)
        return out
