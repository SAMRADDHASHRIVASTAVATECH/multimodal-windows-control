"""Mapping Package format — portable, declarative JSON. Never executable code.

Package = instructions. Application = capability engine.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from .catalog import block_by_id
from .graph import FORMAT as MAPPING_FORMAT
from .graph import VERSION as MAPPING_SCHEMA
from .graph import GraphEdge, GraphNode, MappingDocument

PACKAGE_FORMAT = "webcam-detect-package"
SCHEMA_VERSION = 1
APP_NAME = "webcam_detect"
APP_VERSION = "1.0.0"

PackageKind = Literal["mapping", "preset", "collection", "profile", "workspace", "backup"]
KINDS: tuple[str, ...] = ("mapping", "preset", "collection", "profile", "workspace", "backup")
DuplicatePolicy = Literal["replace", "keep_both", "rename", "skip", "merge"]
POLICIES: tuple[str, ...] = ("replace", "keep_both", "rename", "skip", "merge")

# Reject packages that look like code payloads. JSON config only.
_FORBIDDEN_ROOT = {
    "__code__",
    "__reduce__",
    "eval",
    "exec",
    "pickle",
    "bytecode",
    "marshal",
    "subprocess",
    "os.system",
    "py/object",
    "py/function",
    "py/type",
}
_CODE_HINT = re.compile(
    r"(__code__|__reduce__|py/object|py/function|bytecode|pickle\.loads)",
    re.IGNORECASE,
)


def _uid() -> str:
    return uuid.uuid4().hex


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_from(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    try:
        ts = float(value)
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OSError):
        return now_iso()


@dataclass
class Issue:
    level: str  # warning | error
    code: str
    message: str
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"level": self.level, "code": self.code, "message": self.message, "detail": self.detail}


@dataclass
class PresetRecord:
    id: str = field(default_factory=lambda: "preset." + uuid.uuid4().hex[:10])
    name: str = "Untitled preset"
    description: str = ""
    version: str = "1.0.0"
    kind: str = "user"  # builtin | user | imported
    protected: bool = False
    origin_id: str | None = None
    created: str = field(default_factory=now_iso)
    modified: str = field(default_factory=now_iso)
    tags: list[str] = field(default_factory=list)
    author: str = ""
    required_capabilities: list[str] = field(default_factory=list)
    mappings: list[MappingDocument] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def refresh_caps(self) -> list[str]:
        seen: list[str] = []
        for m in self.mappings:
            for c in m.required_capabilities():
                if c not in seen:
                    seen.append(c)
        self.required_capabilities = seen
        return seen

    def to_dict(self) -> dict[str, Any]:
        self.refresh_caps()
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "kind": self.kind,
            "protected": self.protected,
            "origin_id": self.origin_id,
            "created": self.created,
            "modified": self.modified,
            "tags": list(self.tags),
            "author": self.author,
            "required_capabilities": list(self.required_capabilities),
            "mappings": [m.to_dict() for m in self.mappings],
            "metadata": dict(self.metadata),
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PresetRecord":
        data = data or {}
        known = {
            "id",
            "name",
            "description",
            "version",
            "kind",
            "protected",
            "origin_id",
            "created",
            "modified",
            "tags",
            "author",
            "required_capabilities",
            "mappings",
            "mapping_ids",
            "metadata",
        }
        mappings = [_as_mapping(x) for x in data.get("mappings") or [] if isinstance(x, dict)]
        rec = cls(
            id=str(data.get("id") or "preset." + uuid.uuid4().hex[:10]),
            name=str(data.get("name") or "Untitled preset"),
            description=str(data.get("description") or ""),
            version=str(data.get("version") or "1.0.0"),
            kind=str(data.get("kind") or "user"),
            protected=bool(data.get("protected", False)),
            origin_id=str(data["origin_id"]) if data.get("origin_id") else None,
            created=iso_from(data.get("created")),
            modified=iso_from(data.get("modified")),
            tags=[str(t) for t in (data.get("tags") or [])],
            author=str(data.get("author") or ""),
            required_capabilities=[str(c) for c in (data.get("required_capabilities") or [])],
            mappings=mappings,
            metadata=dict(data.get("metadata") or {}),
            extras={k: v for k, v in data.items() if k not in known},
        )
        if not rec.required_capabilities:
            rec.refresh_caps()
        return rec


@dataclass
class ProfileRecord:
    id: str = field(default_factory=lambda: "profile." + uuid.uuid4().hex[:10])
    name: str = "Default"
    description: str = ""
    version: str = "1.0.0"
    active: bool = False
    created: str = field(default_factory=now_iso)
    modified: str = field(default_factory=now_iso)
    mappings: list[MappingDocument] = field(default_factory=list)
    presets: list[PresetRecord] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def required_capabilities(self) -> list[str]:
        seen: list[str] = []
        for m in self.mappings:
            for c in m.required_capabilities():
                if c not in seen:
                    seen.append(c)
        for p in self.presets:
            for c in p.required_capabilities:
                if c not in seen:
                    seen.append(c)
        return seen

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "active": self.active,
            "created": self.created,
            "modified": self.modified,
            "mappings": [m.to_dict() for m in self.mappings],
            "presets": [p.to_dict() for p in self.presets],
            "required_capabilities": self.required_capabilities(),
            "metadata": dict(self.metadata),
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProfileRecord":
        data = data or {}
        known = {
            "id",
            "name",
            "description",
            "version",
            "active",
            "created",
            "modified",
            "mappings",
            "presets",
            "mapping_ids",
            "preset_ids",
            "required_capabilities",
            "metadata",
        }
        return cls(
            id=str(data.get("id") or "profile." + uuid.uuid4().hex[:10]),
            name=str(data.get("name") or "Default"),
            description=str(data.get("description") or ""),
            version=str(data.get("version") or "1.0.0"),
            active=bool(data.get("active", False)),
            created=iso_from(data.get("created")),
            modified=iso_from(data.get("modified")),
            mappings=[_as_mapping(x) for x in data.get("mappings") or [] if isinstance(x, dict)],
            presets=[PresetRecord.from_dict(x) for x in data.get("presets") or [] if isinstance(x, dict)],
            metadata=dict(data.get("metadata") or {}),
            extras={k: v for k, v in data.items() if k not in known},
        )


@dataclass
class CollectionRecord:
    id: str = field(default_factory=lambda: "collection." + uuid.uuid4().hex[:10])
    name: str = "Untitled collection"
    description: str = ""
    version: str = "1.0.0"
    created: str = field(default_factory=now_iso)
    modified: str = field(default_factory=now_iso)
    mappings: list[MappingDocument] = field(default_factory=list)
    presets: list[PresetRecord] = field(default_factory=list)
    profile: ProfileRecord | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    extras: dict[str, Any] = field(default_factory=dict)

    def required_capabilities(self) -> list[str]:
        seen: list[str] = []
        for m in self.mappings:
            for c in m.required_capabilities():
                if c not in seen:
                    seen.append(c)
        for p in self.presets:
            p.refresh_caps()
            for c in p.required_capabilities:
                if c not in seen:
                    seen.append(c)
        if self.profile:
            for c in self.profile.required_capabilities():
                if c not in seen:
                    seen.append(c)
        return seen

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "created": self.created,
            "modified": self.modified,
            "mappings": [m.to_dict() for m in self.mappings],
            "presets": [p.to_dict() for p in self.presets],
            "profile": self.profile.to_dict() if self.profile else None,
            "required_capabilities": self.required_capabilities(),
            "metadata": dict(self.metadata),
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CollectionRecord":
        data = data or {}
        known = {
            "id",
            "name",
            "description",
            "version",
            "created",
            "modified",
            "mappings",
            "presets",
            "profile",
            "required_capabilities",
            "metadata",
        }
        prof = data.get("profile")
        return cls(
            id=str(data.get("id") or "collection." + uuid.uuid4().hex[:10]),
            name=str(data.get("name") or "Untitled collection"),
            description=str(data.get("description") or ""),
            version=str(data.get("version") or "1.0.0"),
            created=iso_from(data.get("created")),
            modified=iso_from(data.get("modified")),
            mappings=[_as_mapping(x) for x in data.get("mappings") or [] if isinstance(x, dict)],
            presets=[PresetRecord.from_dict(x) for x in data.get("presets") or [] if isinstance(x, dict)],
            profile=ProfileRecord.from_dict(prof) if isinstance(prof, dict) else None,
            metadata=dict(data.get("metadata") or {}),
            extras={k: v for k, v in data.items() if k not in known},
        )


@dataclass
class MappingPackage:
    format: str = PACKAGE_FORMAT
    schema_version: int = SCHEMA_VERSION
    kind: str = "mapping"
    package_id: str = field(default_factory=_uid)
    name: str = "Untitled package"
    description: str = ""
    version: str = "1.0.0"
    created: str = field(default_factory=now_iso)
    modified: str = field(default_factory=now_iso)
    author: str = ""
    application: dict[str, Any] = field(default_factory=dict)
    required_capabilities: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    mappings: list[MappingDocument] = field(default_factory=list)
    presets: list[PresetRecord] = field(default_factory=list)
    profiles: list[ProfileRecord] = field(default_factory=list)
    collections: list[CollectionRecord] = field(default_factory=list)
    active_mapping_id: str | None = None
    active_preset_id: str | None = None
    active_profile_id: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.application:
            self.application = {
                "name": APP_NAME,
                "min_app_version": APP_VERSION,
                "mapping_format": MAPPING_FORMAT,
                "mapping_schema": MAPPING_SCHEMA,
            }

    def refresh_caps(self) -> list[str]:
        seen: list[str] = []

        def add(items: list[str]) -> None:
            for c in items:
                if c and c not in seen:
                    seen.append(c)

        for m in self.mappings:
            add(m.required_capabilities())
        for p in self.presets:
            p.refresh_caps()
            add(p.required_capabilities)
        for pr in self.profiles:
            add(pr.required_capabilities())
        for c in self.collections:
            add(c.required_capabilities())
        self.required_capabilities = seen
        return seen

    def to_dict(self) -> dict[str, Any]:
        self.refresh_caps()
        self.modified = now_iso()
        d: dict[str, Any] = {
            "format": self.format,
            "schema_version": self.schema_version,
            "kind": self.kind,
            "package_id": self.package_id,
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "created": self.created,
            "modified": self.modified,
            "author": self.author,
            "application": dict(self.application),
            "required_capabilities": list(self.required_capabilities),
            "metadata": dict(self.metadata),
            "contents": {
                "mappings": [m.to_dict() for m in self.mappings],
                "presets": [p.to_dict() for p in self.presets],
                "profiles": [pr.to_dict() for pr in self.profiles],
                "collections": [c.to_dict() for c in self.collections],
                "active_mapping_id": self.active_mapping_id,
                "active_preset_id": self.active_preset_id,
                "active_profile_id": self.active_profile_id,
            },
        }
        for k, v in self.extras.items():
            if k not in d:
                d[k] = v
        return d

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return path

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MappingPackage":
        pkg, _issues = parse_any(data)
        return pkg

    @classmethod
    def load(cls, path: str | Path) -> "MappingPackage":
        pkg, _issues = load_any(path)
        return pkg


@dataclass
class ImportPreview:
    ok: bool
    name: str
    author: str
    version: str
    kind: str
    package_id: str
    mapping_count: int
    preset_count: int
    profile_count: int
    collection_count: int
    required: list[str]
    required_titles: list[str]
    missing: list[str]
    missing_titles: list[str]
    unsupported_blocks: list[str]
    incompatible_params: list[str]
    warnings: list[str]
    errors: list[str]
    issues: list[Issue]
    compatibility: str  # compatible | partial | incompatible
    migrated: bool
    schema_version: int
    duplicate_mapping_ids: list[str]
    duplicate_preset_ids: list[str]
    duplicate_names: list[str]
    package: MappingPackage | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "name": self.name,
            "author": self.author,
            "version": self.version,
            "kind": self.kind,
            "package_id": self.package_id,
            "mapping_count": self.mapping_count,
            "preset_count": self.preset_count,
            "profile_count": self.profile_count,
            "collection_count": self.collection_count,
            "required": self.required,
            "required_titles": self.required_titles,
            "missing": self.missing,
            "missing_titles": self.missing_titles,
            "unsupported_blocks": self.unsupported_blocks,
            "incompatible_params": self.incompatible_params,
            "warnings": self.warnings,
            "errors": self.errors,
            "compatibility": self.compatibility,
            "migrated": self.migrated,
            "schema_version": self.schema_version,
            "duplicate_mapping_ids": self.duplicate_mapping_ids,
            "duplicate_preset_ids": self.duplicate_preset_ids,
            "duplicate_names": self.duplicate_names,
        }


@dataclass
class ExportPreview:
    kind: str
    name: str
    version: str
    mapping_count: int
    preset_count: int
    profile_count: int
    required: list[str]
    required_titles: list[str]
    destination: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "version": self.version,
            "mapping_count": self.mapping_count,
            "preset_count": self.preset_count,
            "profile_count": self.profile_count,
            "required": self.required,
            "required_titles": self.required_titles,
            "destination": self.destination,
        }


@dataclass
class ImportResult:
    ok: bool
    warnings: list[str]
    errors: list[str]
    missing: list[str]
    imported_mappings: int = 0
    imported_presets: int = 0
    skipped: int = 0
    renamed: list[str] = field(default_factory=list)
    active: MappingDocument | None = None


def _as_mapping(data: dict[str, Any]) -> MappingDocument:
    if data.get("format") == PACKAGE_FORMAT:
        inner = ((data.get("contents") or {}).get("mappings") or [None])[0]
        if isinstance(inner, dict):
            return MappingDocument.from_dict(inner)
    return MappingDocument.from_dict(data)


def _title(bid: str) -> str:
    b = block_by_id(bid)
    return b.title if b else bid


def _scan_code(obj: Any, issues: list[Issue], path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = str(k)
            if key.lower() in _FORBIDDEN_ROOT or key in _FORBIDDEN_ROOT:
                issues.append(
                    Issue(
                        "error",
                        "forbidden_key",
                        f"Package contains a forbidden key “{key}”. Mapping packages cannot carry executable code.",
                        path,
                    )
                )
            _scan_code(v, issues, f"{path}.{key}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _scan_code(v, issues, f"{path}[{i}]")
    elif isinstance(obj, str) and _CODE_HINT.search(obj):
        issues.append(
            Issue(
                "error",
                "code_payload",
                "Package string looks like executable code and was rejected.",
                path,
            )
        )


def _json_only(obj: Any) -> Any:
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _json_only(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_only(v) for v in obj]
    return str(obj)


def migrate(data: dict[str, Any]) -> tuple[dict[str, Any], list[Issue], bool]:
    """Bring an older or legacy document up to schema_version 1."""
    issues: list[Issue] = []
    migrated = False
    data = dict(data)

    fmt = str(data.get("format") or "")
    if fmt == MAPPING_FORMAT or (fmt != PACKAGE_FORMAT and isinstance(data.get("graph"), dict)):
        # Legacy single-mapping document → wrap.
        doc = MappingDocument.from_dict(data)
        pkg = package_from_mapping(doc, name=doc.graph.name, description=doc.description)
        migrated = True
        issues.append(
            Issue(
                "warning",
                "legacy_wrapped",
                "Older mapping file was wrapped into a mapping package (schema 1).",
            )
        )
        return pkg.to_dict(), issues, migrated

    ver = data.get("schema_version", data.get("version"))
    try:
        ver_i = int(ver)
    except (TypeError, ValueError):
        ver_i = SCHEMA_VERSION
        migrated = True
        issues.append(Issue("warning", "version_assumed", "Package version was missing; assumed schema 1."))

    if ver_i > SCHEMA_VERSION:
        issues.append(
            Issue(
                "warning",
                "future_schema",
                f"Package schema {ver_i} is newer than this app ({SCHEMA_VERSION}). Restoring what is understood.",
            )
        )
        migrated = True
    elif ver_i < SCHEMA_VERSION:
        data["schema_version"] = SCHEMA_VERSION
        migrated = True
        issues.append(
            Issue(
                "warning",
                "migrated",
                f"Package schema {ver_i} was migrated to {SCHEMA_VERSION}.",
            )
        )
    else:
        data["schema_version"] = SCHEMA_VERSION

    if data.get("format") != PACKAGE_FORMAT:
        data["format"] = PACKAGE_FORMAT
        migrated = True
    return data, issues, migrated


def parse_any(data: Any) -> tuple[MappingPackage, list[Issue]]:
    issues: list[Issue] = []
    if not isinstance(data, dict):
        issues.append(Issue("error", "not_object", "File is not a JSON object."))
        return MappingPackage(), issues

    data = _json_only(data)
    _scan_code(data, issues)
    if any(i.level == "error" for i in issues):
        return MappingPackage(), issues

    data, mig_issues, migrated = migrate(data)
    issues.extend(mig_issues)

    contents = data.get("contents")
    if not isinstance(contents, dict):
        contents = {}
        # Tolerate flattened packages.
        for key in ("mappings", "presets", "profiles", "collections"):
            if key in data:
                contents[key] = data[key]

    mappings = [_as_mapping(x) for x in contents.get("mappings") or [] if isinstance(x, dict)]
    presets = [PresetRecord.from_dict(x) for x in contents.get("presets") or [] if isinstance(x, dict)]
    profiles = [ProfileRecord.from_dict(x) for x in contents.get("profiles") or [] if isinstance(x, dict)]
    collections = [CollectionRecord.from_dict(x) for x in contents.get("collections") or [] if isinstance(x, dict)]

    kind = str(data.get("kind") or "mapping")
    if kind not in KINDS:
        issues.append(Issue("warning", "unknown_kind", f"Unknown package kind “{kind}”; treated as mapping."))
        kind = "mapping"

    known = {
        "format",
        "schema_version",
        "kind",
        "package_id",
        "name",
        "description",
        "version",
        "created",
        "modified",
        "author",
        "application",
        "required_capabilities",
        "metadata",
        "contents",
        "mappings",
        "presets",
        "profiles",
        "collections",
    }
    pkg = MappingPackage(
        format=PACKAGE_FORMAT,
        schema_version=int(data.get("schema_version") or SCHEMA_VERSION),
        kind=kind,
        package_id=str(data.get("package_id") or _uid()),
        name=str(data.get("name") or "Untitled package"),
        description=str(data.get("description") or ""),
        version=str(data.get("version") or "1.0.0"),
        created=iso_from(data.get("created")),
        modified=iso_from(data.get("modified")),
        author=str(data.get("author") or ""),
        application=dict(data.get("application") or {}),
        required_capabilities=[str(c) for c in (data.get("required_capabilities") or [])],
        metadata=dict(data.get("metadata") or {}),
        mappings=mappings,
        presets=presets,
        profiles=profiles,
        collections=collections,
        active_mapping_id=_opt_str(contents.get("active_mapping_id")),
        active_preset_id=_opt_str(contents.get("active_preset_id")),
        active_profile_id=_opt_str(contents.get("active_profile_id")),
        extras={k: v for k, v in data.items() if k not in known},
    )
    if migrated:
        pkg.metadata = dict(pkg.metadata)
        pkg.metadata["migrated"] = True
    pkg.refresh_caps()
    issues.extend(validate_package(pkg))
    return pkg, issues


def _opt_str(v: Any) -> str | None:
    if v is None or v == "":
        return None
    return str(v)


def load_any(path: str | Path) -> tuple[MappingPackage, list[Issue]]:
    path = Path(path)
    issues: list[Issue] = []
    if not path.is_file():
        issues.append(Issue("error", "missing_file", f"File not found: {path}"))
        return MappingPackage(), issues
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        issues.append(Issue("error", "unreadable", f"Could not read file: {exc}"))
        return MappingPackage(), issues
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        issues.append(Issue("error", "invalid_json", f"Not valid JSON ({exc}). Mapping packages are JSON only."))
        return MappingPackage(), issues
    return parse_any(raw)


def validate_package(pkg: MappingPackage) -> list[Issue]:
    issues: list[Issue] = []
    if pkg.format != PACKAGE_FORMAT:
        issues.append(Issue("error", "bad_format", f"Unsupported format “{pkg.format}”."))
    if not pkg.mappings and not pkg.presets and not pkg.profiles and not pkg.collections:
        issues.append(Issue("warning", "empty", "Package contains no mappings, presets, profiles, or collections."))

    for m in _all_mappings(pkg):
        if not m.graph.id:
            issues.append(Issue("warning", "missing_id", f"Mapping “{m.graph.name}” has no id; one was generated."))
        for n in m.graph.nodes:
            if not n.block:
                issues.append(
                    Issue("error", "node_no_block", f"A block in “{m.graph.name}” has no capability id.", n.id)
                )
            bdef = block_by_id(n.block) if n.block else None
            if n.block and bdef is None:
                issues.append(
                    Issue(
                        "warning",
                        "unsupported_block",
                        f"Block “{n.block}” is not in this app’s capability library. It will be kept but will not run.",
                        n.block,
                    )
                )
                continue
            if bdef is None:
                continue
            allowed = {p.id for p in bdef.params}
            for pid, val in list(n.params.items()):
                if pid not in allowed:
                    issues.append(
                        Issue(
                            "warning",
                            "unknown_param",
                            f"Parameter “{pid}” on “{bdef.title}” is not in the registry. Kept, not executed as code.",
                            f"{n.block}.{pid}",
                        )
                    )
                    continue
                prm = next(p for p in bdef.params if p.id == pid)
                if prm.kind == "choice" and prm.choices and str(val) not in prm.choices:
                    issues.append(
                        Issue(
                            "warning",
                            "bad_choice",
                            f"“{bdef.title}” parameter “{prm.title}” value “{val}” is not a known choice.",
                            f"{n.block}.{pid}",
                        )
                    )
        for e in m.graph.edges:
            if not m.graph.node(e.src) or not m.graph.node(e.dst):
                issues.append(
                    Issue(
                        "warning",
                        "dangling_wire",
                        f"A connection in “{m.graph.name}” points at a missing block. Kept for repair.",
                    )
                )
    return issues


def _all_mappings(pkg: MappingPackage) -> list[MappingDocument]:
    out: list[MappingDocument] = list(pkg.mappings)
    for p in pkg.presets:
        out.extend(p.mappings)
    for pr in pkg.profiles:
        out.extend(pr.mappings)
        for p in pr.presets:
            out.extend(p.mappings)
    for c in pkg.collections:
        out.extend(c.mappings)
        for p in c.presets:
            out.extend(p.mappings)
        if c.profile:
            out.extend(c.profile.mappings)
            for p in c.profile.presets:
                out.extend(p.mappings)
    return out


def _all_presets(pkg: MappingPackage) -> list[PresetRecord]:
    out: list[PresetRecord] = list(pkg.presets)
    for pr in pkg.profiles:
        out.extend(pr.presets)
    for c in pkg.collections:
        out.extend(c.presets)
        if c.profile:
            out.extend(c.profile.presets)
    return out


def analyze_package(
    pkg: MappingPackage,
    issues: list[Issue] | None = None,
    existing_mapping_ids: set[str] | None = None,
    existing_preset_ids: set[str] | None = None,
    existing_names: set[str] | None = None,
) -> ImportPreview:
    issues = list(issues or [])
    extra = validate_package(pkg)
    seen = {(i.code, i.detail, i.message) for i in issues}
    for i in extra:
        key = (i.code, i.detail, i.message)
        if key not in seen:
            issues.append(i)
            seen.add(key)
    pkg.refresh_caps()
    required = list(pkg.required_capabilities)
    missing: list[str] = []
    unsupported: list[str] = []
    for bid in required:
        if block_by_id(bid) is None:
            missing.append(bid)
            unsupported.append(bid)
    incompat: list[str] = []
    for iss in issues:
        if iss.code in {"unknown_param", "bad_choice"}:
            incompat.append(iss.detail or iss.message)

    errors = [i.message for i in issues if i.level == "error"]
    warnings = [i.message for i in issues if i.level == "warning"]

    if errors:
        compat = "incompatible"
    elif missing or incompat:
        compat = "partial"
    else:
        compat = "compatible"

    maps = _all_mappings(pkg)
    presets = _all_presets(pkg)
    exist_m = existing_mapping_ids or set()
    exist_p = existing_preset_ids or set()
    exist_n = existing_names or set()
    dup_m = [m.graph.id for m in maps if m.graph.id in exist_m]
    dup_p = [p.id for p in presets if p.id in exist_p]
    dup_n = []
    for m in maps:
        if m.graph.name in exist_n:
            dup_n.append(m.graph.name)
    for p in presets:
        if p.name in exist_n:
            dup_n.append(p.name)

    ok = not errors
    return ImportPreview(
        ok=ok,
        name=pkg.name,
        author=pkg.author,
        version=pkg.version,
        kind=pkg.kind,
        package_id=pkg.package_id,
        mapping_count=len(maps),
        preset_count=len(presets),
        profile_count=len(pkg.profiles) + sum(1 for c in pkg.collections if c.profile),
        collection_count=len(pkg.collections),
        required=required,
        required_titles=[_title(c) for c in required],
        missing=missing,
        missing_titles=[_title(c) for c in missing],
        unsupported_blocks=unsupported,
        incompatible_params=incompat,
        warnings=warnings,
        errors=errors,
        issues=issues,
        compatibility=compat,
        migrated=bool((pkg.metadata or {}).get("migrated")),
        schema_version=pkg.schema_version,
        duplicate_mapping_ids=dup_m,
        duplicate_preset_ids=dup_p,
        duplicate_names=sorted(set(dup_n)),
        package=pkg,
    )


def preview_file(
    path: str | Path,
    existing_mapping_ids: set[str] | None = None,
    existing_preset_ids: set[str] | None = None,
    existing_names: set[str] | None = None,
) -> ImportPreview:
    pkg, issues = load_any(path)
    if any(i.level == "error" and i.code in {"missing_file", "unreadable", "invalid_json", "not_object", "forbidden_key", "code_payload"} for i in issues):
        return ImportPreview(
            ok=False,
            name=Path(path).name,
            author="",
            version="",
            kind="",
            package_id="",
            mapping_count=0,
            preset_count=0,
            profile_count=0,
            collection_count=0,
            required=[],
            required_titles=[],
            missing=[],
            missing_titles=[],
            unsupported_blocks=[],
            incompatible_params=[],
            warnings=[i.message for i in issues if i.level == "warning"],
            errors=[i.message for i in issues if i.level == "error"],
            issues=issues,
            compatibility="incompatible",
            migrated=False,
            schema_version=0,
            duplicate_mapping_ids=[],
            duplicate_preset_ids=[],
            duplicate_names=[],
            package=None,
        )
    return analyze_package(pkg, issues, existing_mapping_ids, existing_preset_ids, existing_names)


def package_from_mapping(
    doc: MappingDocument,
    name: str | None = None,
    description: str = "",
    author: str = "",
) -> MappingPackage:
    name = name or doc.graph.name or "Untitled mapping"
    pkg = MappingPackage(
        kind="mapping",
        name=name,
        description=description or doc.description,
        author=author or doc.author,
        mappings=[doc],
        active_mapping_id=doc.graph.id,
        metadata={"source": "canvas"},
    )
    pkg.refresh_caps()
    return pkg


def package_from_preset(preset: PresetRecord) -> MappingPackage:
    preset.refresh_caps()
    pkg = MappingPackage(
        kind="preset",
        name=preset.name,
        description=preset.description,
        author=preset.author,
        version=preset.version,
        mappings=list(preset.mappings),
        presets=[preset],
        active_preset_id=preset.id,
        metadata={"preset_id": preset.id},
    )
    pkg.refresh_caps()
    return pkg


def package_from_presets(presets: list[PresetRecord], name: str, description: str = "") -> MappingPackage:
    maps: list[MappingDocument] = []
    for p in presets:
        maps.extend(p.mappings)
    pkg = MappingPackage(
        kind="collection",
        name=name,
        description=description,
        mappings=maps,
        presets=list(presets),
        collections=[
            CollectionRecord(name=name, description=description, mappings=maps, presets=list(presets))
        ],
    )
    pkg.refresh_caps()
    return pkg


def package_from_profile(profile: ProfileRecord) -> MappingPackage:
    pkg = MappingPackage(
        kind="profile",
        name=profile.name,
        description=profile.description,
        version=profile.version,
        mappings=list(profile.mappings),
        presets=list(profile.presets),
        profiles=[profile],
        active_profile_id=profile.id,
    )
    pkg.refresh_caps()
    return pkg


def workspace_package(
    current: MappingDocument,
    presets: list[PresetRecord],
    profiles: list[ProfileRecord],
    name: str = "Workspace",
    description: str = "Complete mapping workspace",
) -> MappingPackage:
    pkg = MappingPackage(
        kind="workspace",
        name=name,
        description=description,
        mappings=[current],
        presets=list(presets),
        profiles=list(profiles),
        active_mapping_id=current.graph.id,
        metadata={"workspace": True},
    )
    pkg.refresh_caps()
    return pkg


def backup_package(
    mappings: list[MappingDocument],
    presets: list[PresetRecord],
    profiles: list[ProfileRecord],
    collections: list[CollectionRecord] | None = None,
) -> MappingPackage:
    return MappingPackage(
        kind="backup",
        name="Mapping backup",
        description="Complete backup of profiles, presets, and mappings.",
        version="1.0.0",
        mappings=list(mappings),
        presets=list(presets),
        profiles=list(profiles),
        collections=list(collections or []),
        metadata={"backup": True, "created_unix": time.time()},
    )


def apply_duplicate_policy(
    pkg: MappingPackage,
    policy: DuplicatePolicy,
    existing_mapping_ids: set[str],
    existing_preset_ids: set[str],
    rename_to: str | None = None,
) -> tuple[MappingPackage, list[str], int]:
    """Return a package ready to write. Never mutates the original in place."""
    notes: list[str] = []
    skipped = 0
    data = pkg.to_dict()
    clone, _ = parse_any(data)

    def map_keep(doc: MappingDocument) -> MappingDocument | None:
        nonlocal skipped
        if doc.graph.id not in existing_mapping_ids:
            return doc
        if policy == "skip":
            skipped += 1
            notes.append(f"Skipped mapping “{doc.graph.name}” (already exists).")
            return None
        if policy == "replace":
            notes.append(f"Replacing mapping “{doc.graph.name}”.")
            return doc
        if policy == "merge":
            notes.append(f"Merge: keeping existing mapping “{doc.graph.name}” (safe merge skips collisions).")
            skipped += 1
            return None
        # keep_both / rename
        new_name = rename_to or (doc.graph.name + " (imported)")
        out = doc.clone(new_name=new_name, new_ids=True)
        notes.append(f"Imported mapping kept as “{out.graph.name}”.")
        return out

    def preset_keep(pre: PresetRecord) -> PresetRecord | None:
        nonlocal skipped
        if pre.id not in existing_preset_ids:
            if policy == "rename" and rename_to:
                pre.name = rename_to
            return pre
        if policy == "skip":
            skipped += 1
            notes.append(f"Skipped preset “{pre.name}” (already exists).")
            return None
        if policy == "replace":
            notes.append(f"Replacing preset “{pre.name}”.")
            return pre
        if policy == "merge":
            notes.append(f"Merge: keeping existing preset “{pre.name}”.")
            skipped += 1
            return None
        new_name = rename_to or (pre.name + " (imported)")
        fresh = PresetRecord.from_dict(pre.to_dict())
        fresh.id = "preset." + uuid.uuid4().hex[:10]
        fresh.name = new_name
        fresh.kind = "imported"
        fresh.protected = False
        fresh.origin_id = pre.id
        fresh.mappings = [m.clone(new_ids=True) for m in pre.mappings]
        notes.append(f"Imported preset kept as “{fresh.name}”.")
        return fresh

    clone.mappings = [m for m in (map_keep(m) for m in clone.mappings) if m]
    clone.presets = [p for p in (preset_keep(p) for p in clone.presets) if p]
    for pr in clone.profiles:
        pr.mappings = [m for m in (map_keep(m) for m in pr.mappings) if m]
        pr.presets = [p for p in (preset_keep(p) for p in pr.presets) if p]
    for c in clone.collections:
        c.mappings = [m for m in (map_keep(m) for m in c.mappings) if m]
        c.presets = [p for p in (preset_keep(p) for p in c.presets) if p]
    if policy == "rename" and rename_to:
        clone.name = rename_to
        notes.append(f"Package renamed to “{rename_to}”.")
    return clone, notes, skipped


def first_mapping(pkg: MappingPackage) -> MappingDocument | None:
    maps = _all_mappings(pkg)
    if pkg.active_mapping_id:
        for m in maps:
            if m.graph.id == pkg.active_mapping_id:
                return m
    return maps[0] if maps else None


def merge_documents(docs: list[MappingDocument], name: str) -> MappingDocument:
    """Combine several mappings onto one canvas. Prefix ids on collision."""
    if not docs:
        doc = MappingDocument()
        doc.graph.name = name
        return doc
    if len(docs) == 1:
        return docs[0]
    base = MappingDocument()
    base.graph.name = name
    base.description = "Merged profile mappings"
    used: set[str] = set()
    for i, doc in enumerate(docs):
        remap: dict[str, str] = {}
        for n in doc.graph.nodes:
            nid = n.id
            if nid in used:
                nid = f"{n.id}_{i}_{uuid.uuid4().hex[:4]}"
            used.add(nid)
            remap[n.id] = nid
            node = GraphNode.from_dict(n.to_dict())
            node.id = nid
            base.graph.nodes.append(node)
        for e in doc.graph.edges:
            edge = GraphEdge.from_dict(e.to_dict())
            edge.src = remap.get(edge.src, edge.src)
            edge.dst = remap.get(edge.dst, edge.dst)
            base.graph.edges.append(edge)
    return base



