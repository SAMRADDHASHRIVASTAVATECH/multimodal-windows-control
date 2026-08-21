"""Mapping API — same engine the GUI uses."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .catalog import block_by_id, search_blocks
from .registry import registry as _registry
from .engine import MappingEngine
from .graph import MappingDocument, MappingGraph
from .package import (
    DuplicatePolicy,
    ExportPreview,
    ImportPreview,
    ImportResult,
    MappingPackage,
    PresetRecord,
    ProfileRecord,
    backup_package,
    first_mapping,
    package_from_mapping,
    package_from_preset,
    package_from_presets,
    package_from_profile,
    workspace_package,
)
from .store import MappingStore
from .types import kinds_compatible as _kc


class MappingAPI:
    def __init__(self, engine: MappingEngine, profiles_dir: str | Path | None = None) -> None:
        self.engine = engine
        root = None
        if profiles_dir is not None:
            p = Path(profiles_dir)
            root = p.parent if p.name == "mappings" else p
        self.store = MappingStore(root)
        self.profiles_dir = self.store.mappings_dir
        self.doc = MappingDocument()
        self.engine.set_graph(self.doc.graph)
        self._undo: list[str] = []
        self._redo: list[str] = []
        self.active_preset_id: str | None = None
        self.active_profile_id: str | None = None
        self.experience = self._load_experience()
        self.engine.trace_enabled = self.experience == "developer"
        self.engine.on_command = self.run_named_command

    # --- catalog ---

    def capabilities(self) -> list[dict[str, Any]]:
        return [
            {
                "id": b.id,
                "title": b.title,
                "category": b.category,
                "group": b.group,
                "description": b.description,
                "inputs": [{"id": p.id, "title": p.title, "kind": p.kind} for p in b.inputs],
                "outputs": [{"id": p.id, "title": p.title, "kind": p.kind} for p in b.outputs],
                "params": [
                    {"id": p.id, "title": p.title, "kind": p.kind, "default": p.default, "choices": p.choices}
                    for p in b.params
                ],
                "signal": b.signal,
                "action": b.action,
            }
            for b in _registry.all()
        ]

    def search(self, query: str = "", category: str | None = None) -> list[dict[str, Any]]:
        return [
            {"id": b.id, "title": b.title, "category": b.category, "group": b.group, "description": b.description}
            for b in search_blocks(query, category)
        ]

    def can_connect(self, src_block: str, src_port: str, dst_block: str, dst_port: str) -> tuple[bool, str]:
        a, b = block_by_id(src_block), block_by_id(dst_block)
        if a is None or b is None:
            return False, "Unknown building block."
        sp = next((p for p in a.outputs if p.id == src_port), None)
        dp = next((p for p in b.inputs if p.id == dst_port), None)
        if sp is None or dp is None:
            return False, "Those points cannot connect."
        if _kc(sp.kind, dp.kind):
            return True, "Looks good."
        return False, f"“{sp.title}” does not fit “{dp.title}”."

    # --- graph ---

    def snapshot(self) -> dict[str, Any]:
        return self.doc.to_dict()

    def _push_undo(self) -> None:
        self._undo.append(json.dumps(self.doc.to_dict()))
        self._redo.clear()
        if len(self._undo) > 80:
            self._undo.pop(0)

    def _load_doc(self, doc: MappingDocument) -> None:
        self.doc = doc
        self.engine.set_graph(self.doc.graph)

    def undo(self) -> None:
        if not self._undo:
            return
        self._redo.append(json.dumps(self.doc.to_dict()))
        self._load_doc(MappingDocument.from_dict(json.loads(self._undo.pop())))

    def redo(self) -> None:
        if not self._redo:
            return
        self._undo.append(json.dumps(self.doc.to_dict()))
        self._load_doc(MappingDocument.from_dict(json.loads(self._redo.pop())))

    def add_block(self, block_id: str, x: float, y: float, params: dict[str, Any] | None = None) -> str:
        if block_by_id(block_id) is None:
            raise KeyError(block_id)
        self._push_undo()
        n = self.doc.graph.add_node(block_id, x, y, params=params)
        return n.id

    def remove_block(self, node_id: str) -> None:
        self._push_undo()
        self.doc.graph.remove_node(node_id)

    def move_block(self, node_id: str, x: float, y: float) -> None:
        n = self.doc.graph.node(node_id)
        if n:
            n.x, n.y = x, y

    def connect(self, src: str, src_port: str, dst: str, dst_port: str) -> tuple[bool, str]:
        sn, dn = self.doc.graph.node(src), self.doc.graph.node(dst)
        if not sn or not dn:
            return False, "Missing block."
        ok, why = self.can_connect(sn.block, src_port, dn.block, dst_port)
        if not ok:
            return False, why
        self._push_undo()
        self.doc.graph.add_edge(src, src_port, dst, dst_port)
        return True, "Connected."

    def disconnect(self, dst: str, dst_port: str) -> None:
        self._push_undo()
        self.doc.graph.edges = [e for e in self.doc.graph.edges if not (e.dst == dst and e.dst_port == dst_port)]

    def set_params(self, node_id: str, params: dict[str, Any]) -> None:
        n = self.doc.graph.node(node_id)
        if not n:
            return
        self._push_undo()
        n.params.update(params)

    def set_enabled(self, on: bool) -> None:
        self.doc.graph.enabled = bool(on)

    def set_test_mode(self, on: bool) -> None:
        self.engine.test_mode = bool(on)

    def set_name(self, name: str) -> None:
        self.doc.graph.name = name
        self.doc.profile = name

    def set_description(self, text: str) -> None:
        self.doc.description = text

    def set_command(
        self,
        name: str | None = None,
        description: str | None = None,
        category: str | None = None,
        tags: list[str] | None = None,
        icon: str | None = None,
        shortcut: str | None = None,
        version: str | None = None,
        enabled: bool | None = None,
    ) -> None:
        if name is not None:
            self.set_name(name)
        if description is not None:
            self.doc.description = description
        if category is not None:
            self.doc.category = category
        if tags is not None:
            self.doc.tags = list(tags)
        if icon is not None:
            self.doc.icon = icon
        if shortcut is not None:
            self.doc.shortcut = shortcut
        if version is not None:
            self.doc.mapping_version = version
        if enabled is not None:
            self.set_enabled(enabled)

    def command_info(self) -> dict[str, Any]:
        return {
            "id": self.doc.graph.id,
            "name": self.doc.graph.name,
            "description": self.doc.description,
            "category": self.doc.category,
            "tags": list(self.doc.tags),
            "icon": self.doc.icon,
            "shortcut": self.doc.shortcut,
            "version": self.doc.mapping_version,
            "enabled": self.doc.graph.enabled,
        }

    def pause(self) -> None:
        self.engine.pause()

    def resume(self) -> None:
        self.engine.resume()

    def stop(self) -> None:
        self.engine.stop()
        self.doc.graph.enabled = False

    def reset_runtime(self) -> None:
        self.engine.reset_state()

    def start_test(self) -> None:
        self.engine.paused = False
        self.engine.test_mode = True
        self.doc.graph.enabled = True

    def run_named_command(self, name: str, bus) -> None:
        """Run a saved preset as a nested command on the same signal bus."""
        rec = self.store.get_preset(name)
        if rec is None or not rec.mappings:
            return
        from .engine import MappingEngine

        sub = MappingEngine()
        sub.test_mode = self.engine.test_mode
        sub.set_graph(rec.mappings[0].graph)
        sub.tick(bus)

    def set_experience(self, level: str) -> str:
        level = (level or "simple").strip().lower()
        if level not in {"simple", "advanced", "developer"}:
            level = "simple"
        self.experience = level
        self.engine.trace_enabled = level == "developer"
        path = self.store.root / "experience.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"experience": level}), encoding="utf-8")
        return level

    def _load_experience(self) -> str:
        path = self.store.root / "experience.json"
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                level = str((data or {}).get("experience") or "simple")
                if level in {"simple", "advanced", "developer"}:
                    return level
            except (OSError, json.JSONDecodeError):
                pass
        return "simple"

    def load_dict(self, data: dict[str, Any]) -> None:
        self._push_undo()
        self._load_doc(MappingDocument.from_dict(data))

    def dataflow(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for n in self.doc.graph.nodes:
            b = block_by_id(n.block)
            rows.append(
                {
                    "node": n.id,
                    "block": n.block,
                    "title": b.title if b else n.block,
                    "category": b.category if b else "",
                    "signal": b.signal if b else None,
                    "action": b.action if b else None,
                    "params": dict(n.params),
                    "x": n.x,
                    "y": n.y,
                    "status": self.engine.node_status.get(n.id),
                    "live": _jsonish(self.engine.live.get(n.id)),
                    "missing": list(self.engine.missing.get(n.id) or []),
                }
            )
        return rows

    def inspect_node(self, node_id: str) -> dict[str, Any] | None:
        n = self.doc.graph.node(node_id)
        if n is None:
            return None
        b = block_by_id(n.block)
        return {
            "node": n.id,
            "block": n.block,
            "title": b.title if b else n.block,
            "description": b.description if b else "",
            "category": b.category if b else "",
            "group": b.group if b else "",
            "signal": b.signal if b else None,
            "action": b.action if b else None,
            "params": dict(n.params),
            "ports": {
                "in": [{"id": p.id, "title": p.title, "kind": p.kind, "optional": p.optional} for p in (b.inputs if b else ())],
                "out": [{"id": p.id, "title": p.title, "kind": p.kind} for p in (b.outputs if b else ())],
            },
            "status": self.engine.node_status.get(n.id),
            "live": _jsonish(self.engine.live.get(n.id)),
            "missing": list(self.engine.missing.get(n.id) or []),
        }

    def resolve_missing(self, query: str) -> dict[str, Any]:
        from .extensions import diagnose_missing, search_extensions

        hit = diagnose_missing(query)
        extras = [
            {
                "id": s.id,
                "title": s.title,
                "status": s.status,
                "reason": s.reason,
                "api": s.api,
            }
            for s in search_extensions(query)[:8]
        ]
        hit["matches"] = extras
        return hit

    def register_extension(self, bid: str) -> dict[str, Any]:
        from .extensions import register_extension as _reg

        return _reg(bid)

    def health(self) -> dict[str, Any]:
        from ..platform.elevation import elevation_status
        from .registry import registry

        from ..platform.windows_native import native_status

        return {
            "blocks": len(registry.all()),
            "experience": self.experience,
            "mapping": self.status(),
            "elevation": elevation_status(),
            "windows_native": native_status(),
            "issues": self.diagnostics(),
        }

    def diagnostics(self) -> list[str]:
        notes: list[str] = []
        g = self.doc.graph
        if not g.nodes:
            notes.append("Empty canvas — drag blocks from the library to build a command.")
            return notes
        outputs = [n for n in g.nodes if (b := block_by_id(n.block)) is not None and b.category == "output"]
        if not outputs:
            notes.append("No Windows action yet. Add a block from Do something.")
        for n in g.nodes:
            b = block_by_id(n.block)
            if b is None:
                notes.append(f"Unknown block “{n.block}”.")
                continue
            for p in b.inputs:
                if p.optional:
                    continue
                if g.incoming(n.id, p.id) is None:
                    notes.append(f"“{b.title}” needs “{p.title}”.")
        for nid, ports in self.engine.missing.items():
            n = g.node(nid)
            b = block_by_id(n.block) if n else None
            title = b.title if b else nid
            for p in ports:
                msg = f"“{title}” needs “{p}”."
                if msg not in notes:
                    notes.append(msg)
        return notes[:12]

    def duplicate(self) -> None:
        self._push_undo()
        data = self.doc.to_dict()
        self.doc = MappingDocument.from_dict(data)
        self.doc.graph.id = MappingGraph().id
        self.doc.graph.name = self.doc.graph.name + " copy"
        self.engine.set_graph(self.doc.graph)
        self.active_preset_id = None

    def new(self) -> None:
        self._push_undo()
        self.doc = MappingDocument()
        self.engine.set_graph(self.doc.graph)
        self.active_preset_id = None

    def status(self) -> dict[str, Any]:
        return {
            "name": self.doc.graph.name,
            "enabled": self.doc.graph.enabled,
            "status": self.engine.mapping_status,
            "test_mode": self.engine.test_mode,
            "nodes": dict(self.engine.node_status),
            "live": {k: _jsonish(v) for k, v in self.engine.live.items()},
            "preset": self.active_preset_id,
            "profile": self.active_profile_id or self.doc.profile,
            "paused": self.engine.paused,
            "category": self.doc.category,
            "issues": self.diagnostics(),
            "experience": self.experience,
        }

    # --- export / import (legacy wrappers) ---

    def export_file(self, path: str | Path) -> None:
        self.export_package(path, kind="mapping")

    def import_file(self, path: str | Path) -> list[str]:
        result = self.import_package(path, policy="keep_both")
        return list(result.missing) + list(result.warnings) + list(result.errors)

    # --- packages ---

    def build_package(self, kind: str = "mapping", name: str | None = None, description: str = "") -> MappingPackage:
        title = name or self.doc.graph.name or "Untitled"
        if kind == "mapping":
            return package_from_mapping(self.doc, name=title, description=description or self.doc.description)
        if kind == "preset":
            rec = PresetRecord(
                name=title,
                description=description or self.doc.description,
                kind="user",
                mappings=[self.doc],
            )
            rec.refresh_caps()
            return package_from_preset(rec)
        if kind == "profile":
            rec = ProfileRecord(name=title, description=description, mappings=[self.doc])
            return package_from_profile(rec)
        if kind == "workspace":
            return workspace_package(
                self.doc,
                self.store.list_user_presets() + self.store.list_imported_presets(),
                [p for p in self.store.list_profiles() if not (p.metadata or {}).get("legacy")],
                name=title,
                description=description or "Complete mapping workspace",
            )
        if kind == "backup":
            mappings = []
            for n in self.store.list_legacy_mapping_names():
                p = self.store.mappings_dir / f"{self.store.safe_name(n)}.json"
                if p.is_file():
                    try:
                        mappings.append(MappingDocument.load(p))
                    except (OSError, ValueError, json.JSONDecodeError):
                        pass
            mappings.append(self.doc)
            return backup_package(
                mappings,
                self.store.list_user_presets() + self.store.list_imported_presets(),
                [p for p in self.store.list_profiles() if not (p.metadata or {}).get("legacy")],
                self.store.list_collections(),
            )
        if kind == "collection":
            presets = self.store.list_user_presets()
            return package_from_presets(presets, title, description)
        return package_from_mapping(self.doc, name=title, description=description)

    def preview_export(self, kind: str = "mapping", name: str | None = None, destination: str = "") -> ExportPreview:
        pkg = self.build_package(kind, name=name)
        from .catalog import block_by_id as _bb

        titles = []
        for c in pkg.required_capabilities:
            b = _bb(c)
            titles.append(b.title if b else c)
        return ExportPreview(
            kind=pkg.kind,
            name=pkg.name,
            version=pkg.version,
            mapping_count=len(pkg.mappings) + sum(len(p.mappings) for p in pkg.presets),
            preset_count=len(pkg.presets),
            profile_count=len(pkg.profiles),
            required=list(pkg.required_capabilities),
            required_titles=titles,
            destination=destination,
        )

    def export_package(
        self,
        path: str | Path,
        kind: str = "mapping",
        name: str | None = None,
        description: str = "",
    ) -> Path:
        pkg = self.build_package(kind, name=name, description=description)
        dest = Path(path)
        pkg.save(dest)
        self.store.copy_to_packages(pkg)
        return dest

    def export_preset(self, preset_id: str, path: str | Path) -> Path | None:
        rec = self.store.get_preset(preset_id)
        if rec is None:
            return None
        pkg = package_from_preset(rec)
        return pkg.save(path)

    def export_presets(self, preset_ids: list[str], path: str | Path, name: str = "Preset collection") -> Path:
        recs = [self.store.get_preset(i) for i in preset_ids]
        recs = [r for r in recs if r is not None]
        pkg = package_from_presets(recs, name)
        return pkg.save(path)

    def preview_import(self, path: str | Path) -> ImportPreview:
        return self.store.preview_import(path)

    def import_package(
        self,
        path: str | Path,
        policy: DuplicatePolicy = "keep_both",
        rename_to: str | None = None,
        activate: bool = True,
    ) -> ImportResult:
        preview = self.preview_import(path)
        if preview.package is None:
            return ImportResult(ok=False, warnings=preview.warnings, errors=preview.errors, missing=preview.missing)
        if not preview.ok and preview.errors:
            return ImportResult(ok=False, warnings=preview.warnings, errors=preview.errors, missing=preview.missing)

        adjusted, notes, skipped = self.store.absorb_package(preview.package, policy=policy, rename_to=rename_to)
        self.store.persist_imported(adjusted)
        warnings = list(preview.warnings) + notes
        if preview.missing:
            warnings.append(
                "Missing capabilities (kept on the canvas, will not run): " + ", ".join(preview.missing_titles or preview.missing)
            )
        if preview.incompatible_params:
            warnings.append("Some parameters are not in the current registry and were kept without executing.")

        active = first_mapping(adjusted)
        if activate and active is not None:
            self._push_undo()
            self._load_doc(active)
            if adjusted.presets:
                self.active_preset_id = adjusted.presets[0].id
            if adjusted.profiles:
                self.active_profile_id = adjusted.profiles[0].id

        return ImportResult(
            ok=True,
            warnings=warnings,
            errors=preview.errors,
            missing=preview.missing,
            imported_mappings=len(adjusted.mappings),
            imported_presets=len(adjusted.presets),
            skipped=skipped,
            renamed=[n for n in notes if "kept as" in n],
            active=active,
        )

    # --- profiles (legacy + records) ---

    def save_profile(self, name: str | None = None) -> Path:
        name = name or self.doc.profile or self.doc.graph.name or "Default"
        self.doc.profile = name
        self.doc.graph.name = name
        path = self.store.save_legacy_mapping(self.doc, name)
        rec = ProfileRecord(name=name, description=self.doc.description, mappings=[self.doc], active=True)
        self.store.save_profile_record(rec)
        self.active_profile_id = rec.id
        return path

    def list_profiles(self) -> list[str]:
        names = {p.name for p in self.store.list_profiles()}
        names.update(self.store.list_legacy_mapping_names())
        return sorted(names)

    def activate_profile(self, name: str) -> None:
        doc = self.store.activate_profile(name)
        if doc is None:
            path = self.store.mappings_dir / f"{self.store.safe_name(name)}.json"
            if path.is_file():
                self.import_file(path)
                self.active_profile_id = name
            return
        self._push_undo()
        self._load_doc(doc)
        self.active_profile_id = name

    def delete_profile(self, name: str) -> None:
        self.store.delete_profile(name)

    def rename_profile(self, name: str, new_name: str) -> None:
        rec = self.store.get_profile(name)
        if rec is None:
            return
        rec.name = new_name
        self.store.save_profile_record(rec)

    def duplicate_profile(self, name: str) -> ProfileRecord | None:
        rec = self.store.get_profile(name)
        if rec is None:
            return None
        copy = ProfileRecord.from_dict(rec.to_dict())
        copy.id = ProfileRecord().id
        copy.name = rec.name + " copy"
        copy.active = False
        copy.mappings = [m.clone(new_ids=True) for m in rec.mappings]
        self.store.save_profile_record(copy)
        return copy

    # --- presets ---

    def list_presets(self, section: str | None = None, query: str = "") -> list[dict[str, Any]]:
        items = self.store.search_presets(query, section)
        return [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "kind": p.kind,
                "protected": p.protected,
                "tags": list(p.tags),
                "required": list(p.required_capabilities),
                "origin_id": p.origin_id,
            }
            for p in items
        ]

    def save_preset(self, name: str | None = None, description: str = "") -> PresetRecord:
        name = name or self.doc.graph.name or "My preset"
        rec = self.store.create_preset_from_mapping(self.doc, name, description or self.doc.description)
        self.active_preset_id = rec.id
        return rec

    def activate_preset(self, preset_id: str) -> bool:
        doc = self.store.activate_preset(preset_id)
        if doc is None:
            return False
        self._push_undo()
        self._load_doc(doc)
        self.active_preset_id = preset_id
        return True

    def deactivate_preset(self) -> None:
        self.active_preset_id = None

    def duplicate_preset(self, preset_id: str, new_name: str | None = None) -> PresetRecord | None:
        return self.store.duplicate_preset(preset_id, new_name)

    def rename_preset(self, preset_id: str, new_name: str) -> PresetRecord | None:
        return self.store.rename_preset(preset_id, new_name)

    def delete_preset(self, preset_id: str) -> bool:
        rec = self.store.get_preset(preset_id)
        if rec and (rec.protected or rec.kind == "builtin"):
            return False
        return self.store.delete_preset(preset_id)

    def edit_preset(self, preset_id: str) -> PresetRecord | None:
        """Activate for editing. Built-in presets are forked to a user copy."""
        rec = self.store.get_preset(preset_id)
        if rec is None:
            return None
        if rec.protected or rec.kind == "builtin":
            rec = self.store.fork_if_builtin(preset_id)
        if rec is None:
            return None
        self.activate_preset(rec.id)
        return rec

    def reset_preset(self, preset_id: str) -> bool:
        rec = self.store.reset_preset(preset_id)
        if rec is None:
            return False
        if self.active_preset_id in {preset_id, rec.id}:
            self.activate_preset(rec.id)
        return True

    def restore_preset(self, preset_id: str) -> bool:
        rec = self.store.get_preset(preset_id)
        if rec is None:
            return False
        return self.activate_preset(rec.id)

    # --- backup ---

    def backup_library(self, dest: str | Path | None = None) -> Path:
        return self.store.backup(dest)

    def restore_library(self, path: str | Path, policy: DuplicatePolicy = "keep_both") -> ImportPreview:
        return self.store.restore_backup(path, policy=policy)

    def apply(self, command: dict[str, Any]) -> dict[str, Any]:
        op = str(command.get("op", "")).lower()
        if op == "add_block":
            nid = self.add_block(command["block"], float(command.get("x", 80)), float(command.get("y", 80)))
            return {"id": nid}
        if op == "remove_block":
            self.remove_block(str(command["id"]))
        elif op == "connect":
            ok, why = self.connect(
                command["src"], command.get("src_port", "out"), command["dst"], command.get("dst_port", "in")
            )
            return {"ok": ok, "message": why}
        elif op == "enable":
            self.set_enabled(True)
        elif op == "disable":
            self.set_enabled(False)
        elif op == "export":
            self.export_package(command["path"], kind=str(command.get("kind") or "mapping"))
        elif op == "import":
            result = self.import_package(command["path"], policy=str(command.get("policy") or "keep_both"))  # type: ignore[arg-type]
            return {"missing": result.missing, "warnings": result.warnings, "errors": result.errors, "ok": result.ok}
        elif op == "preview_import":
            return self.preview_import(command["path"]).to_dict()
        elif op == "status":
            return self.status()
        elif op == "new":
            self.new()
        elif op == "save_profile":
            p = self.save_profile(command.get("name"))
            return {"path": str(p)}
        elif op == "activate_profile":
            self.activate_profile(str(command["name"]))
        elif op == "save_preset":
            rec = self.save_preset(command.get("name"), str(command.get("description") or ""))
            return {"id": rec.id, "name": rec.name}
        elif op == "activate_preset":
            ok = self.activate_preset(str(command["id"]))
            return {"ok": ok}
        elif op == "list_presets":
            return {"presets": self.list_presets(command.get("section"), str(command.get("query") or ""))}
        elif op == "backup":
            return {"path": str(self.backup_library(command.get("path")))}
        elif op == "restore":
            prev = self.restore_library(command["path"], policy=str(command.get("policy") or "keep_both"))  # type: ignore[arg-type]
            return prev.to_dict()
        elif op == "pause":
            self.pause()
        elif op == "resume":
            self.resume()
        elif op == "stop":
            self.stop()
        elif op == "reset":
            self.reset_runtime()
        elif op == "test":
            self.start_test()
        elif op == "experience":
            return {"experience": self.set_experience(str(command.get("level") or "simple"))}
        elif op == "dump":
            return self.snapshot()
        elif op == "dataflow":
            return {"nodes": self.dataflow()}
        elif op == "load":
            if "data" in command:
                self.load_dict(command["data"])
            else:
                self.load_dict(json.loads(Path(command["path"]).read_text(encoding="utf-8")))
        elif op == "missing":
            return self.resolve_missing(str(command.get("id") or ""))
        elif op == "register":
            return self.register_extension(str(command.get("id") or ""))
        elif op == "health":
            return self.health()
        return self.status()


def _jsonish(v: Any) -> Any:
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonish(x) for x in v]
    return str(v)
