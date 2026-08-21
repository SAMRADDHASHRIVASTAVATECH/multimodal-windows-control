"""Declarative mapping graph (JSON). Not executable code."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FORMAT = "webcam-detect-mapping"
VERSION = 1

_NODE_KEYS = {"id", "block", "x", "y", "params"}
_EDGE_KEYS = {"src", "src_port", "dst", "dst_port"}
_DOC_KEYS = {
    "version",
    "format",
    "profile",
    "graph",
    "created",
    "modified",
    "description",
    "mapping_version",
    "author",
    "metadata",
    "required_capabilities",
    "id",
    "name",
    "enabled",
    "icon",
    "category",
    "tags",
    "shortcut",
}


def _uid() -> str:
    return uuid.uuid4().hex[:10]


def _now() -> float:
    return time.time()


@dataclass
class GraphNode:
    id: str
    block: str
    x: float = 80.0
    y: float = 80.0
    params: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "block": self.block,
            "x": self.x,
            "y": self.y,
            "params": dict(self.params),
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GraphNode":
        extras = {k: v for k, v in data.items() if k not in _NODE_KEYS}
        return cls(
            id=str(data.get("id") or _uid()),
            block=str(data.get("block") or ""),
            x=float(data.get("x") if data.get("x") is not None else 80.0),
            y=float(data.get("y") if data.get("y") is not None else 80.0),
            params=dict(data.get("params") or {}),
            extras=extras,
        )


@dataclass
class GraphEdge:
    src: str
    src_port: str
    dst: str
    dst_port: str
    extras: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "src": self.src,
            "src_port": self.src_port,
            "dst": self.dst,
            "dst_port": self.dst_port,
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GraphEdge":
        extras = {k: v for k, v in data.items() if k not in _EDGE_KEYS}
        return cls(
            src=str(data.get("src") or ""),
            src_port=str(data.get("src_port") or "out"),
            dst=str(data.get("dst") or ""),
            dst_port=str(data.get("dst_port") or "in"),
            extras=extras,
        )


@dataclass
class MappingGraph:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    enabled: bool = True
    name: str = "Untitled mapping"
    id: str = field(default_factory=_uid)

    def node(self, nid: str) -> GraphNode | None:
        for n in self.nodes:
            if n.id == nid:
                return n
        return None

    def add_node(self, block: str, x: float, y: float, params: dict | None = None) -> GraphNode:
        n = GraphNode(id=_uid(), block=block, x=x, y=y, params=dict(params or {}))
        self.nodes.append(n)
        return n

    def remove_node(self, nid: str) -> None:
        self.nodes = [n for n in self.nodes if n.id != nid]
        self.edges = [e for e in self.edges if e.src != nid and e.dst != nid]

    def add_edge(self, src: str, src_port: str, dst: str, dst_port: str) -> GraphEdge:
        self.edges = [e for e in self.edges if not (e.dst == dst and e.dst_port == dst_port)]
        e = GraphEdge(src, src_port, dst, dst_port)
        self.edges.append(e)
        return e

    def incoming(self, nid: str, port: str) -> GraphEdge | None:
        for e in self.edges:
            if e.dst == nid and e.dst_port == port:
                return e
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "enabled": self.enabled,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }

    @classmethod
    def from_dict(cls, g: dict[str, Any] | None) -> "MappingGraph":
        g = g or {}
        nodes = [GraphNode.from_dict(n) for n in g.get("nodes") or [] if isinstance(n, dict)]
        edges = [GraphEdge.from_dict(e) for e in g.get("edges") or [] if isinstance(e, dict)]
        return cls(
            id=str(g.get("id") or _uid()),
            name=str(g.get("name") or "Untitled mapping"),
            enabled=bool(g.get("enabled", True)),
            nodes=nodes,
            edges=edges,
        )


@dataclass
class MappingDocument:
    version: int = VERSION
    format: str = FORMAT
    profile: str = "Default"
    graph: MappingGraph = field(default_factory=MappingGraph)
    created: float = field(default_factory=_now)
    modified: float = field(default_factory=_now)
    description: str = ""
    mapping_version: str = "1.0.0"
    author: str = ""
    icon: str = ""
    category: str = "Custom"
    tags: list[str] = field(default_factory=list)
    shortcut: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def required_capabilities(self) -> list[str]:
        seen: list[str] = []
        for n in self.graph.nodes:
            bid = n.block
            if bid and bid not in seen:
                seen.append(bid)
        return seen

    def to_dict(self) -> dict[str, Any]:
        self.modified = _now()
        d: dict[str, Any] = {
            "version": self.version,
            "format": self.format,
            "id": self.graph.id,
            "name": self.graph.name,
            "description": self.description,
            "mapping_version": self.mapping_version,
            "author": self.author,
            "icon": self.icon,
            "category": self.category,
            "tags": list(self.tags),
            "shortcut": self.shortcut,
            "profile": self.profile,
            "created": self.created,
            "modified": self.modified,
            "enabled": self.graph.enabled,
            "required_capabilities": self.required_capabilities(),
            "metadata": dict(self.metadata),
            "graph": self.graph.to_dict(),
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MappingDocument":
        data = data or {}
        g = data.get("graph")
        if not isinstance(g, dict):
            g = {}
        if data.get("id") and not g.get("id"):
            g = dict(g)
            g["id"] = data["id"]
        if data.get("name") and not g.get("name"):
            g = dict(g)
            g["name"] = data["name"]
        if "enabled" in data and "enabled" not in g:
            g = dict(g)
            g["enabled"] = data["enabled"]
        graph = MappingGraph.from_dict(g)
        extras = {k: v for k, v in data.items() if k not in _DOC_KEYS}
        return cls(
            version=int(data.get("version") or VERSION),
            format=str(data.get("format") or FORMAT),
            profile=str(data.get("profile") or "Default"),
            graph=graph,
            created=_as_epoch(data.get("created")),
            modified=_as_epoch(data.get("modified")),
            description=str(data.get("description") or ""),
            mapping_version=str(data.get("mapping_version") or "1.0.0"),
            author=str(data.get("author") or ""),
            icon=str(data.get("icon") or ""),
            category=str(data.get("category") or "Custom"),
            tags=[str(t) for t in (data.get("tags") or [])],
            shortcut=str(data.get("shortcut") or ""),
            metadata=dict(data.get("metadata") or {}),
            extras=extras,
        )

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "MappingDocument":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Mapping file must be a JSON object.")
        return cls.from_dict(raw)

    def clone(self, new_name: str | None = None, new_ids: bool = True) -> "MappingDocument":
        doc = MappingDocument.from_dict(self.to_dict())
        if new_ids:
            remap: dict[str, str] = {}
            doc.graph.id = _uid()
            for n in doc.graph.nodes:
                nid = _uid()
                remap[n.id] = nid
                n.id = nid
            for e in doc.graph.edges:
                e.src = remap.get(e.src, e.src)
                e.dst = remap.get(e.dst, e.dst)
        if new_name:
            doc.graph.name = new_name
        doc.created = _now()
        doc.modified = _now()
        return doc


def _as_epoch(value: Any) -> float:
    if value is None:
        return _now()
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return _now()
        try:
            return float(text)
        except ValueError:
            pass
        for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
            try:
                from datetime import datetime, timezone

                dt = datetime.strptime(text.replace("Z", ""), fmt.replace("Z", ""))
                return dt.replace(tzinfo=timezone.utc).timestamp()
            except ValueError:
                continue
    return _now()
