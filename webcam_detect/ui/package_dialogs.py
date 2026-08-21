"""Import preview, export confirm, and preset library dialogs."""

from __future__ import annotations

from .qt_compat import (
    QT_AVAILABLE,
    QT_ERROR,
    Qt,
    QPointF,
    QRectF,
    Signal,
    QThread,
    QImage,
    QPixmap,
    QColor,
    QPainter,
    QPainterPath,
    QPen,
    QBrush,
    QFont,
    QKeySequence,
    QShortcut,
    QMimeData,
    QDrag,
    QTimer,
    QUrl,
    QDesktopServices,
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QMenu,
    QDialog,
    QLineEdit,
    QComboBox,
    QDialogButtonBox,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QMessageBox,
    QToolButton,
    QFormLayout,
    QInputDialog,
    QSplitter,
    QDoubleSpinBox,
    QSpinBox,
)

from pathlib import Path


from ..mapping.api import MappingAPI
from ..mapping.package import ImportPreview


def _fmt_caps(ids: list[str], titles: list[str]) -> str:
    if not ids:
        return "(none)"
    lines = []
    for i, bid in enumerate(ids):
        title = titles[i] if i < len(titles) else bid
        lines.append(f"• {title}  ({bid})")
    return "\n".join(lines)


class ImportPreviewDialog(QDialog):
    def __init__(self, parent, preview: ImportPreview):
        super().__init__(parent)
        self.preview = preview
        self.policy = "keep_both"
        self.rename_to = ""
        self.setWindowTitle("Import mapping package")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)

        status = {
            "compatible": "Compatible — everything can be restored.",
            "partial": "Partial — some blocks or parameters are missing. Restorable parts are kept.",
            "incompatible": "Cannot import — see errors below.",
        }.get(preview.compatibility, preview.compatibility)
        head = QLabel(status)
        head.setObjectName("title")
        head.setWordWrap(True)
        layout.addWidget(head)

        form = QFormLayout()
        form.addRow("Package", QLabel(preview.name or "—"))
        form.addRow("Author", QLabel(preview.author or "—"))
        form.addRow("Version", QLabel(preview.version or "—"))
        form.addRow("Kind", QLabel(preview.kind or "—"))
        form.addRow("Mappings", QLabel(str(preview.mapping_count)))
        form.addRow("Presets", QLabel(str(preview.preset_count)))
        form.addRow("Profiles", QLabel(str(preview.profile_count)))
        layout.addLayout(form)

        layout.addWidget(_h("REQUIRED CAPABILITIES"))
        req = QTextEdit()
        req.setReadOnly(True)
        req.setMaximumHeight(90)
        req.setPlainText(_fmt_caps(preview.required, preview.required_titles))
        layout.addWidget(req)

        if preview.missing:
            layout.addWidget(_h("MISSING / UNSUPPORTED"))
            miss = QTextEdit()
            miss.setReadOnly(True)
            miss.setMaximumHeight(70)
            miss.setPlainText(_fmt_caps(preview.missing, preview.missing_titles))
            layout.addWidget(miss)

        notes = []
        if preview.migrated:
            notes.append("This file used an older schema and will be migrated.")
        notes.extend(preview.warnings)
        notes.extend(preview.errors)
        if preview.duplicate_names or preview.duplicate_preset_ids or preview.duplicate_mapping_ids:
            notes.append("Something with the same name or id already exists — choose how to handle duplicates.")
        if notes:
            layout.addWidget(_h("WARNINGS / ERRORS"))
            box = QTextEdit()
            box.setReadOnly(True)
            box.setMaximumHeight(90)
            box.setPlainText("\n".join(f"• {n}" for n in notes))
            layout.addWidget(box)

        layout.addWidget(_h("IF IT ALREADY EXISTS"))
        self.radios = {}
        for pid, label in (
            ("keep_both", "Keep both (rename the imported copy)"),
            ("replace", "Replace the existing one"),
            ("skip", "Skip duplicates"),
            ("rename", "Rename imported copy…"),
            ("merge", "Merge where safe (do not overwrite)"),
        ):
            r = QRadioButton(label)
            if pid == "keep_both":
                r.setChecked(True)
            layout.addWidget(r)
            self.radios[pid] = r

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("Import")
        btns.button(QDialogButtonBox.Ok).setObjectName("accent")
        btns.button(QDialogButtonBox.Ok).setEnabled(preview.ok or preview.compatibility == "partial")
        btns.accepted.connect(self._accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _accept(self):
        for pid, r in self.radios.items():
            if r.isChecked():
                self.policy = pid
                break
        if self.policy == "rename":
            text, ok = QInputDialog.getText(self, "Rename imported copy", "Name:")
            if not ok or not text.strip():
                return
            self.rename_to = text.strip()
        self.accept()


class ExportDialog(QDialog):
    def __init__(self, parent, api: MappingAPI):
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("Export")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.addWidget(_h("WHAT TO EXPORT"))
        self.kind_radios = {}
        for kid, label in (
            ("mapping", "This mapping (the canvas)"),
            ("preset", "This mapping as a preset package"),
            ("profile", "Current profile"),
            ("workspace", "Complete mapping workspace"),
            ("backup", "Full backup (profiles, presets, mappings)"),
        ):
            r = QRadioButton(label)
            if kid == "mapping":
                r.setChecked(True)
            r.toggled.connect(self._refresh)
            layout.addWidget(r)
            self.kind_radios[kid] = r

        form = QFormLayout()
        self.name = QLineEdit(api.doc.graph.name or "Untitled mapping")
        self.desc = QLineEdit(api.doc.description or "")
        form.addRow("Name", self.name)
        form.addRow("Description", self.desc)
        layout.addLayout(form)

        self.summary = QLabel("")
        self.summary.setObjectName("subtitle")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self._refresh()

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("Export…")
        btns.button(QDialogButtonBox.Ok).setObjectName("accent")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def kind(self) -> str:
        for k, r in self.kind_radios.items():
            if r.isChecked():
                return k
        return "mapping"

    def _refresh(self):
        prev = self.api.preview_export(self.kind(), name=self.name.text())
        caps = ", ".join(prev.required_titles[:8]) or "none"
        extra = f" +{len(prev.required_titles) - 8} more" if len(prev.required_titles) > 8 else ""
        self.summary.setText(
            f"{prev.mapping_count} mapping(s)  ·  {prev.preset_count} preset(s)  ·  "
            f"{prev.profile_count} profile(s)\nRequired: {caps}{extra}\nPackage version {prev.version}"
        )


class PresetLibraryDialog(QDialog):
    def __init__(self, parent, api: MappingAPI):
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("Presets")
        self.resize(720, 520)
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search presets…")
        self.search.textChanged.connect(self._refresh)
        top.addWidget(self.search, 1)
        layout.addLayout(top)

        self.tabs = QTabWidget()
        self.lists: dict[str, QListWidget] = {}
        for key, title in (
            ("builtin", "Built-in"),
            ("user", "My Presets"),
            ("imported", "Imported"),
            ("recent", "Recent"),
        ):
            lst = QListWidget()
            lst.currentItemChanged.connect(self._show)
            lst.itemDoubleClicked.connect(lambda *_: self._activate())
            self.lists[key] = lst
            self.tabs.addTab(lst, title)
        self.tabs.currentChanged.connect(self._refresh)
        layout.addWidget(self.tabs, 1)

        self.detail = QLabel("Select a preset.")
        self.detail.setObjectName("subtitle")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)

        row = QHBoxLayout()

        def b(text, slot, accent=False):
            btn = QPushButton(text)
            btn.setObjectName("accent" if accent else "ghost")
            btn.clicked.connect(slot)
            row.addWidget(btn)
            return btn

        b("Activate", self._activate, True)
        b("Save current as…", self._save_current)
        b("Duplicate", self._dup)
        b("Rename", self._rename)
        b("Delete", self._delete)
        b("Export", self._export)
        b("Reset", self._reset)
        row.addStretch(1)
        b("Backup…", self._backup)
        b("Restore…", self._restore)
        layout.addLayout(row)

        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        close.accepted.connect(self.accept)
        layout.addWidget(close)
        self._refresh()

    def _section(self) -> str:
        return ["builtin", "user", "imported", "recent"][self.tabs.currentIndex()]

    def _refresh(self):
        section = self._section()
        lst = self.lists[section]
        lst.clear()
        for p in self.api.list_presets(section, self.search.text()):
            it = QListWidgetItem(p["name"])
            it.setData(Qt.UserRole, p)
            mark = "built-in" if p["kind"] == "builtin" else p["kind"]
            it.setToolTip(f"{p['description']}\n({mark})")
            lst.addItem(it)

    def _current(self) -> dict | None:
        lst = self.lists[self._section()]
        it = lst.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _show(self):
        p = self._current()
        if not p:
            self.detail.setText("Select a preset.")
            return
        prot = "Protected built-in — editing creates a personal copy." if p["protected"] else ""
        self.detail.setText(
            f"{p['name']}\n{p['description']}\n{prot}\nId: {p['id']}"
        )

    def _activate(self):
        p = self._current()
        if not p:
            return
        if self.api.activate_preset(p["id"]):
            self.accept()
        else:
            QMessageBox.warning(self, "Preset", "Could not activate that preset.")

    def _save_current(self):
        name, ok = QInputDialog.getText(self, "Save preset", "Name:", text=self.api.doc.graph.name or "My preset")
        if not ok or not name.strip():
            return
        desc, _ = QInputDialog.getText(self, "Save preset", "Description (optional):")
        self.api.save_preset(name.strip(), desc)
        self.tabs.setCurrentIndex(1)
        self._refresh()

    def _dup(self):
        p = self._current()
        if not p:
            return
        rec = self.api.duplicate_preset(p["id"])
        if rec:
            self.tabs.setCurrentIndex(1)
            self._refresh()

    def _rename(self):
        p = self._current()
        if not p:
            return
        if p["protected"]:
            QMessageBox.information(
                self,
                "Built-in preset",
                "Built-in presets cannot be renamed. A personal copy will be created.",
            )
        name, ok = QInputDialog.getText(self, "Rename preset", "Name:", text=p["name"])
        if not ok or not name.strip():
            return
        self.api.rename_preset(p["id"], name.strip())
        self._refresh()

    def _delete(self):
        p = self._current()
        if not p:
            return
        if p["protected"]:
            QMessageBox.information(self, "Built-in preset", "Built-in presets cannot be deleted.")
            return
        if QMessageBox.question(self, "Delete preset", f"Delete “{p['name']}”?") != QMessageBox.Yes:
            return
        self.api.delete_preset(p["id"])
        self._refresh()

    def _export(self):
        p = self._current()
        if not p:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export preset",
            str(Path.home() / f"{p['name']}.wdmap.json"),
            "Mapping package (*.wdmap.json *.json)",
        )
        if path:
            self.api.export_preset(p["id"], path)

    def _reset(self):
        p = self._current()
        if not p:
            return
        if not p.get("origin_id") and p["kind"] != "builtin":
            QMessageBox.information(self, "Reset", "This preset has no original built-in to restore.")
            return
        self.api.reset_preset(p["id"] if p["kind"] != "builtin" else p["id"])
        self._refresh()

    def _backup(self):
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Backup mapping library",
            str(Path.home() / "webcam-detect-backup.json"),
            "Mapping package (*.json)",
        )
        if path:
            self.api.backup_library(path)
            QMessageBox.information(self, "Backup", "Backup saved.")

    def _restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "Restore backup", str(Path.home()), "Mapping package (*.json)")
        if not path:
            return
        preview = self.api.preview_import(path)
        dlg = ImportPreviewDialog(self, preview)
        if dlg.exec() != QDialog.Accepted:
            return
        self.api.restore_library(path, policy=dlg.policy)
        self._refresh()


class CommandDialog(QDialog):
    def __init__(self, parent, api: MappingAPI):
        super().__init__(parent)
        self.api = api
        self.setWindowTitle("Command")
        self.setMinimumWidth(420)
        info = api.command_info()
        layout = QVBoxLayout(self)
        layout.addWidget(_h("THIS COMMAND"))
        form = QFormLayout()
        self.name = QLineEdit(info["name"] or "Untitled mapping")
        self.desc = QLineEdit(info["description"] or "")
        self.cat = QLineEdit(info["category"] or "Custom")
        self.tags = QLineEdit(", ".join(info["tags"] or []))
        self.icon = QLineEdit(info["icon"] or "")
        self.ver = QLineEdit(info["version"] or "1.0.0")
        self.short = QLineEdit(info["shortcut"] or "")
        self.on = QCheckBox("Enabled")
        self.on.setChecked(bool(info["enabled"]))
        form.addRow("Name", self.name)
        form.addRow("Description", self.desc)
        form.addRow("Category", self.cat)
        form.addRow("Tags", self.tags)
        form.addRow("Icon", self.icon)
        form.addRow("Version", self.ver)
        form.addRow("Shortcut / id", self.short)
        form.addRow("", self.on)
        layout.addLayout(form)
        hint = QLabel("Saved with the mapping package. No code required.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setObjectName("accent")
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _save(self):
        tags = [t.strip() for t in self.tags.text().split(",") if t.strip()]
        self.api.set_command(
            name=self.name.text().strip() or "Untitled mapping",
            description=self.desc.text(),
            category=self.cat.text().strip() or "Custom",
            tags=tags,
            icon=self.icon.text().strip(),
            shortcut=self.short.text().strip(),
            version=self.ver.text().strip() or "1.0.0",
            enabled=self.on.isChecked(),
        )
        self.accept()


def _h(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("section")
    return lab