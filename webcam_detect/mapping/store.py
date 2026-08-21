"""On-disk mapping library: presets, profiles, packages, backups.

User data lives under ~/.webcam_detect/ (override WEBCAM_DETECT_HOME).
Built-in presets live in the application package and are never overwritten.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Iterable

from .builtin import all_builtin, get_builtin
from .graph import MappingDocument
from .package import (
    CollectionRecord,
    ImportPreview,
    MappingPackage,
    PresetRecord,
    ProfileRecord,
    apply_duplicate_policy,
    backup_package,
    first_mapping,
    merge_documents,
    now_iso,
    preview_file,
)


def user_root() -> Path:
    env = os.environ.get("WEBCAM_DETECT_HOME")
    if env:
        return Path(env)
    return Path.home() / ".webcam_detect"


def builtin_dir() -> Path:
    return Path(__file__).resolve().parent / "builtin"


class MappingStore:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root else user_root()
        self.mappings_dir = self.root / "mappings"
        self.presets_user = self.root / "presets" / "user"
        self.presets_imported = self.root / "presets" / "imported"
        self.profiles_dir = self.root / "profiles"
        self.collections_dir = self.root / "collections"
        self.packages_dir = self.root / "packages"
        self.backups_dir = self.root / "backups"
        self.staging_dir = self.root / "imports" / "staging"
        self.recent_path = self.root / "presets" / "recent.json"
        self.ensure()

    def ensure(self) -> None:
        for p in (
            self.mappings_dir,
            self.presets_user,
            self.presets_imported,
            self.profiles_dir,
            self.collections_dir,
            self.packages_dir,
            self.backups_dir,
            self.staging_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)

    def safe_name(self, name: str) -> str:
        text = "".join(c if c.isalnum() or c in "-_ " else "_" for c in name).strip()
        return text or "item"

    # ----- listings -----

    def list_builtin(self) -> list[PresetRecord]:
        return all_builtin()

    def _load_preset_dir(self, folder: Path, kind: str) -> list[PresetRecord]:
        out: list[PresetRecord] = []
        if not folder.is_dir():
            return out
        for path in sorted(folder.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            rec = PresetRecord.from_dict(data)
            rec.kind = kind
            rec.protected = False
            out.append(rec)
        return out

    def list_user_presets(self) -> list[PresetRecord]:
        return self._load_preset_dir(self.presets_user, "user")

    def list_imported_presets(self) -> list[PresetRecord]:
        return self._load_preset_dir(self.presets_imported, "imported")

    def list_all_presets(self) -> list[PresetRecord]:
        return self.list_builtin() + self.list_user_presets() + self.list_imported_presets()

    def search_presets(self, query: str = "", section: str | None = None) -> list[PresetRecord]:
        q = query.strip().lower()
        if section == "builtin":
            items = self.list_builtin()
        elif section in {"user", "my"}:
            items = self.list_user_presets()
        elif section == "imported":
            items = self.list_imported_presets()
        elif section == "recent":
            items = self.recent_presets()
        else:
            items = self.list_all_presets()
        if not q:
            return items
        out = []
        for p in items:
            blob = " ".join([p.name, p.description, p.id, " ".join(p.tags)]).lower()
            if q in blob:
                out.append(p)
        return out

    def get_preset(self, preset_id: str) -> PresetRecord | None:
        b = get_builtin(preset_id)
        if b:
            return b
        for p in self.list_user_presets() + self.list_imported_presets():
            if p.id == preset_id:
                return p
        return None

    def existing_preset_ids(self) -> set[str]:
        return {p.id for p in self.list_all_presets()}

    def existing_preset_names(self) -> set[str]:
        return {p.name for p in self.list_all_presets()}

    def existing_mapping_ids(self) -> set[str]:
        ids: set[str] = set()
        for p in self.list_all_presets():
            for m in p.mappings:
                ids.add(m.graph.id)
        for path in self.mappings_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                gid = ((data.get("graph") or {}) if isinstance(data, dict) else {}).get("id")
                if gid:
                    ids.add(str(gid))
            except (OSError, json.JSONDecodeError):
                continue
        return ids

    def existing_names(self) -> set[str]:
        names = self.existing_preset_names()
        for path in self.mappings_dir.glob("*.json"):
            names.add(path.stem)
        return names

    # ----- preset CRUD -----

    def save_preset(self, preset: PresetRecord, imported: bool = False) -> Path:
        if preset.protected or preset.kind == "builtin":
            # Never write over a built-in. Fork to user.
            fork = PresetRecord.from_dict(preset.to_dict())
            fork.id = preset.id if not str(preset.id).startswith("preset.builtin.") else "preset.user." + self.safe_name(preset.name).replace(" ", "_").lower()
            if fork.id.startswith("preset.builtin."):
                fork.id = "preset.user." + fork.id.split(".")[-1]
            fork.kind = "user"
            fork.protected = False
            fork.origin_id = preset.id
            fork.modified = now_iso()
            preset = fork
        else:
            preset.modified = now_iso()
            if imported:
                preset.kind = "imported"
            elif preset.kind not in {"user", "imported"}:
                preset.kind = "user"
            preset.protected = False
        folder = self.presets_imported if preset.kind == "imported" else self.presets_user
        path = folder / f"{self.safe_name(preset.id)}.json"
        path.write_text(json.dumps(preset.to_dict(), indent=2), encoding="utf-8")
        return path

    def create_preset_from_mapping(
        self,
        doc: MappingDocument,
        name: str,
        description: str = "",
        tags: Iterable[str] = (),
    ) -> PresetRecord:
        rec = PresetRecord(
            name=name,
            description=description,
            kind="user",
            protected=False,
            tags=list(tags),
            mappings=[doc.clone(new_ids=False)],
        )
        rec.refresh_caps()
        self.save_preset(rec)
        self.touch_recent(rec)
        return rec

    def rename_preset(self, preset_id: str, new_name: str) -> PresetRecord | None:
        rec = self.get_preset(preset_id)
        if rec is None:
            return None
        if rec.protected or rec.kind == "builtin":
            rec = self._fork_builtin(rec)
        rec.name = new_name
        rec.modified = now_iso()
        self.save_preset(rec)
        return rec

    def duplicate_preset(self, preset_id: str, new_name: str | None = None) -> PresetRecord | None:
        rec = self.get_preset(preset_id)
        if rec is None:
            return None
        copy = PresetRecord.from_dict(rec.to_dict())
        copy.id = "preset.user." + os.urandom(5).hex()
        copy.name = new_name or (rec.name + " copy")
        copy.kind = "user"
        copy.protected = False
        copy.origin_id = rec.id
        copy.created = now_iso()
        copy.modified = now_iso()
        copy.mappings = [m.clone(new_ids=True) for m in rec.mappings]
        self.save_preset(copy)
        return copy

    def delete_preset(self, preset_id: str) -> bool:
        rec = self.get_preset(preset_id)
        if rec is None:
            return False
        if rec.protected or rec.kind == "builtin":
            return False
        for folder in (self.presets_user, self.presets_imported):
            path = folder / f"{self.safe_name(preset_id)}.json"
            if path.is_file():
                path.unlink()
                return True
            # filename may be based on older id
            for p in folder.glob("*.json"):
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(data, dict) and data.get("id") == preset_id:
                    p.unlink()
                    return True
        return False

    def reset_preset(self, preset_id: str) -> PresetRecord | None:
        rec = self.get_preset(preset_id)
        if rec is None:
            return None
        origin = rec.origin_id or rec.id
        builtin = get_builtin(origin)
        if builtin is None and rec.kind == "builtin":
            builtin = rec
        if builtin is None:
            return rec
        # Drop user override with the same origin
        for p in self.list_user_presets():
            if p.origin_id == builtin.id or p.id == rec.id:
                self.delete_preset(p.id)
        return builtin

    def _fork_builtin(self, rec: PresetRecord) -> PresetRecord:
        copy = PresetRecord.from_dict(rec.to_dict())
        copy.id = "preset.user." + rec.id.split(".")[-1]
        copy.kind = "user"
        copy.protected = False
        copy.origin_id = rec.id
        copy.modified = now_iso()
        self.save_preset(copy)
        return copy

    def fork_if_builtin(self, preset_id: str) -> PresetRecord | None:
        rec = self.get_preset(preset_id)
        if rec is None:
            return None
        if rec.protected or rec.kind == "builtin":
            return self._fork_builtin(rec)
        return rec

    # ----- recent -----

    def _recent_raw(self) -> list[dict[str, Any]]:
        if not self.recent_path.is_file():
            return []
        try:
            data = json.loads(self.recent_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return list(data) if isinstance(data, list) else []

    def touch_recent(self, preset: PresetRecord) -> None:
        items = [x for x in self._recent_raw() if x.get("id") != preset.id]
        items.insert(0, {"id": preset.id, "name": preset.name, "kind": preset.kind, "used_at": time.time()})
        self.recent_path.parent.mkdir(parents=True, exist_ok=True)
        self.recent_path.write_text(json.dumps(items[:20], indent=2), encoding="utf-8")

    def recent_presets(self) -> list[PresetRecord]:
        out: list[PresetRecord] = []
        seen: set[str] = set()
        for row in self._recent_raw():
            pid = str(row.get("id") or "")
            if not pid or pid in seen:
                continue
            rec = self.get_preset(pid)
            if rec:
                out.append(rec)
                seen.add(pid)
        return out

    # ----- profiles -----

    def list_profiles(self) -> list[ProfileRecord]:
        out: list[ProfileRecord] = []
        for path in sorted(self.profiles_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict):
                out.append(ProfileRecord.from_dict(data))
        # Legacy mapping documents in mappings/
        have = {p.name for p in out}
        for path in sorted(self.mappings_dir.glob("*.json")):
            if path.stem in have:
                continue
            try:
                doc = MappingDocument.load(path)
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            out.append(
                ProfileRecord(
                    id="profile.legacy." + self.safe_name(path.stem),
                    name=doc.profile or path.stem,
                    description=doc.description,
                    mappings=[doc],
                    metadata={"legacy": True, "path": str(path)},
                )
            )
        return out

    def save_profile_record(self, profile: ProfileRecord) -> Path:
        profile.modified = now_iso()
        path = self.profiles_dir / f"{self.safe_name(profile.name)}.json"
        path.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
        return path

    def get_profile(self, name_or_id: str) -> ProfileRecord | None:
        for p in self.list_profiles():
            if p.id == name_or_id or p.name == name_or_id:
                return p
        return None

    def delete_profile(self, name_or_id: str) -> bool:
        rec = self.get_profile(name_or_id)
        if rec is None:
            return False
        path = self.profiles_dir / f"{self.safe_name(rec.name)}.json"
        if path.is_file():
            path.unlink()
            return True
        legacy = self.mappings_dir / f"{self.safe_name(rec.name)}.json"
        if legacy.is_file():
            legacy.unlink()
            return True
        return False

    def save_legacy_mapping(self, doc: MappingDocument, name: str | None = None) -> Path:
        name = name or doc.profile or doc.graph.name or "Default"
        doc.profile = name
        doc.graph.name = name
        path = self.mappings_dir / f"{self.safe_name(name)}.json"
        doc.save(path)
        return path

    def list_legacy_mapping_names(self) -> list[str]:
        return sorted(p.stem for p in self.mappings_dir.glob("*.json"))

    # ----- collections -----

    def save_collection(self, col: CollectionRecord) -> Path:
        col.modified = now_iso()
        path = self.collections_dir / f"{self.safe_name(col.name)}.json"
        path.write_text(json.dumps(col.to_dict(), indent=2), encoding="utf-8")
        return path

    def list_collections(self) -> list[CollectionRecord]:
        out: list[CollectionRecord] = []
        for path in sorted(self.collections_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict):
                out.append(CollectionRecord.from_dict(data))
        return out

    # ----- import / backup -----

    def preview_import(self, path: str | Path) -> ImportPreview:
        return preview_file(
            path,
            existing_mapping_ids=self.existing_mapping_ids(),
            existing_preset_ids=self.existing_preset_ids(),
            existing_names=self.existing_names(),
        )

    def absorb_package(
        self,
        pkg: MappingPackage,
        policy: str = "keep_both",
        rename_to: str | None = None,
    ) -> tuple[MappingPackage, list[str], int]:
        return apply_duplicate_policy(
            pkg,
            policy,  # type: ignore[arg-type]
            self.existing_mapping_ids(),
            self.existing_preset_ids(),
            rename_to=rename_to,
        )

    def persist_imported(self, pkg: MappingPackage) -> list[Path]:
        written: list[Path] = []
        # Stage a copy of the original-shaped package.
        stage = self.staging_dir / f"{self.safe_name(pkg.package_id)}.json"
        pkg.save(stage)
        written.append(stage)
        for pre in pkg.presets:
            if pre.protected or pre.kind == "builtin" or str(pre.id).startswith("preset.builtin."):
                pre.origin_id = pre.origin_id or pre.id
                pre.id = "preset.imported." + uuid.uuid4().hex[:10]
            pre.kind = "imported"
            pre.protected = False
            written.append(self.save_preset(pre, imported=True))
            self.touch_recent(pre)
        for pr in pkg.profiles:
            written.append(self.save_profile_record(pr))
        for c in pkg.collections:
            written.append(self.save_collection(c))
            for pre in c.presets:
                if pre.protected or pre.kind == "builtin" or str(pre.id).startswith("preset.builtin."):
                    pre.origin_id = pre.origin_id or pre.id
                    pre.id = "preset.imported." + uuid.uuid4().hex[:10]
                pre.kind = "imported"
                pre.protected = False
                written.append(self.save_preset(pre, imported=True))
        if pkg.kind == "mapping" and pkg.mappings:
            for m in pkg.mappings:
                written.append(self.save_legacy_mapping(m, m.graph.name))
        return written

    def activate_preset(self, preset_id: str) -> MappingDocument | None:
        rec = self.get_preset(preset_id)
        if rec is None:
            return None
        self.touch_recent(rec)
        if not rec.mappings:
            doc = MappingDocument()
            doc.graph.name = rec.name
            doc.description = rec.description
            return doc
        if len(rec.mappings) == 1:
            return rec.mappings[0]
        return merge_documents(rec.mappings, rec.name)

    def activate_profile(self, name_or_id: str) -> MappingDocument | None:
        rec = self.get_profile(name_or_id)
        if rec is None:
            return None
        maps = list(rec.mappings)
        for p in rec.presets:
            maps.extend(p.mappings)
        if not maps:
            return MappingDocument()
        if len(maps) == 1:
            return maps[0]
        return merge_documents(maps, rec.name)

    def backup(self, dest: str | Path | None = None) -> Path:
        mappings: list[MappingDocument] = []
        for path in self.mappings_dir.glob("*.json"):
            try:
                mappings.append(MappingDocument.load(path))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
        pkg = backup_package(
            mappings=mappings,
            presets=self.list_user_presets() + self.list_imported_presets(),
            profiles=[p for p in self.list_profiles() if not (p.metadata or {}).get("legacy")],
            collections=self.list_collections(),
        )
        dest_path = Path(dest) if dest else self.backups_dir / f"backup-{time.strftime('%Y%m%d-%H%M%S')}.json"
        pkg.save(dest_path)
        return dest_path

    def restore_backup(self, path: str | Path, policy: str = "keep_both") -> ImportPreview:
        preview = self.preview_import(path)
        if not preview.ok or preview.package is None:
            return preview
        adjusted, _notes, _skipped = self.absorb_package(preview.package, policy=policy)
        self.persist_imported(adjusted)
        return preview

    def copy_to_packages(self, pkg: MappingPackage) -> Path:
        path = self.packages_dir / f"{self.safe_name(pkg.name)}-{pkg.package_id[:8]}.json"
        pkg.save(path)
        return path


def document_from_package(pkg: MappingPackage) -> MappingDocument:
    doc = first_mapping(pkg)
    if doc:
        return doc
    empty = MappingDocument()
    empty.graph.name = pkg.name
    empty.description = pkg.description
    return empty
