"""Mapping workspace: library + canvas + inspector."""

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
from ..mapping.catalog import block_by_id, search_blocks
from .mapping_canvas import MappingView
from .package_dialogs import CommandDialog, ExportDialog, ImportPreviewDialog, PresetLibraryDialog


class _DragList(QListWidget):
    def __init__(self):
        super().__init__()
        self.setDragEnabled(True)

    def startDrag(self, actions):
        it = self.currentItem()
        if not it:
            return
        drag = QDrag(self)
        md = QMimeData()
        md.setText(it.data(Qt.UserRole))
        drag.setMimeData(md)
        drag.exec(Qt.CopyAction)


class MappingPanel(QWidget):
    def __init__(self, api: MappingAPI):
        super().__init__()
        self.api = api
        split = QSplitter(Qt.Horizontal)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._toolbar())
        layout.addLayout(self._testbar())
        layout.addWidget(split, 1)

        # library
        lib = QFrame()
        lib.setObjectName("panel")
        lib.setMaximumWidth(280)
        lv = QVBoxLayout(lib)
        lv.addWidget(_h("BUILDING BLOCKS"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search capabilities…")
        self.search.textChanged.connect(self._refresh_lib)
        self.cat = QComboBox()
        self.cat.addItems(["All", "Detect", "Logic", "Do something"])
        self.cat.currentIndexChanged.connect(self._refresh_lib)
        lv.addWidget(self.search)
        lv.addWidget(self.cat)
        add_cap = QPushButton("Add capability…")
        add_cap.setObjectName("ghost")
        add_cap.setToolTip("If a block is missing, diagnose it. Register only if Windows actually supports it.")
        add_cap.clicked.connect(self._add_capability)
        lv.addWidget(add_cap)
        self.list = _DragList()
        lv.addWidget(self.list, 1)
        hint = QLabel("Drag a block onto the canvas, then connect the dots.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        lv.addWidget(hint)

        self.view = MappingView(api)
        self.view.msc.node_selected.connect(self._inspect)
        self.view.msc.status_msg.connect(self._toast)

        insp = QFrame()
        insp.setObjectName("panel")
        insp.setMaximumWidth(280)
        iv = QVBoxLayout(insp)
        iv.addWidget(_h("SETTINGS"))
        self.insp_title = QLabel("Select a block")
        self.insp_title.setObjectName("title")
        self.insp_desc = QLabel("Click a block on the canvas.")
        self.insp_desc.setObjectName("subtitle")
        self.insp_desc.setWordWrap(True)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        iv.addWidget(self.insp_title)
        iv.addWidget(self.insp_desc)
        iv.addWidget(self.form_host)
        self.dev_box = QTextEdit()
        self.dev_box.setReadOnly(True)
        self.dev_box.setPlaceholderText("Developer: live values, ids, Windows actions, JSON.")
        self.dev_box.setMaximumHeight(180)
        self.dev_box.hide()
        iv.addWidget(self.dev_box)
        iv.addStretch(1)
        self.live = QLabel("Mapping: Disabled")
        self.live.setObjectName("gpu")
        iv.addWidget(self.live)

        split.addWidget(lib)
        split.addWidget(self.view)
        split.addWidget(insp)
        split.setStretchFactor(1, 1)
        self._sel = None
        self._advanced = self.api.experience in {"advanced", "developer"}
        self._refresh_lib()
        self._apply_experience()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_live)
        self._timer.start(80)

    def _toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        def btn(text, slot, accent=False):
            b = QPushButton(text)
            b.setObjectName("accent" if accent else "ghost")
            b.clicked.connect(slot)
            row.addWidget(b)
            return b
        self.mode = QComboBox()
        self.mode.addItems(["Simple", "Advanced", "Developer"])
        idx = {"simple": 0, "advanced": 1, "developer": 2}.get(self.api.experience, 0)
        self.mode.setCurrentIndex(idx)
        self.mode.setToolTip("Same mapping engine. Simple hides extra detail; Developer shows ids and data flow.")
        self.mode.currentIndexChanged.connect(self._on_mode)
        row.addWidget(self.mode)
        btn("New", self._new)
        btn("Save", self._save, True)
        btn("Command", self._command)
        btn("Presets", self._presets)
        self._btn_export = btn("Export", self._export, True)
        self._btn_import = btn("Import", self._import, True)
        btn("Duplicate", lambda: (self.api.duplicate(), self.view.msc.rebuild()))
        btn("Undo", lambda: (self.api.undo(), self.view.msc.rebuild()))
        btn("Redo", lambda: (self.api.redo(), self.view.msc.rebuild()))
        btn("Guide", self._guide)
        row.addSpacing(12)
        self.enable = QCheckBox("Mapping on")
        self.enable.setChecked(True)
        self.enable.toggled.connect(self.api.set_enabled)
        self.test = QCheckBox("Test only (don't act)")
        self.test.toggled.connect(self.api.set_test_mode)
        row.addWidget(self.enable)
        row.addWidget(self.test)
        row.addStretch(1)
        self.toast = QLabel("")
        self.toast.setObjectName("subtitle")
        row.addWidget(self.toast)
        return row

    def _testbar(self) -> QHBoxLayout:
        row = QHBoxLayout()

        def btn(text, slot, accent=False):
            b = QPushButton(text)
            b.setObjectName("accent" if accent else "ghost")
            b.clicked.connect(slot)
            row.addWidget(b)
            return b

        btn("Test", self._test_run, True)
        self._btn_pause = btn("Pause", lambda: self.api.pause())
        self._btn_stop = btn("Stop", self._stop)
        self._btn_reset = btn("Reset", lambda: (self.api.reset_runtime(), self.toast.setText("Runtime reset.")))
        self.advanced = QCheckBox("Advanced")
        self.advanced.toggled.connect(self._on_advanced)
        row.addWidget(self.advanced)
        hint = QLabel("Test lights the path without clicking Windows.")
        hint.setObjectName("subtitle")
        row.addWidget(hint, 1)
        self.issues = QLabel("")
        self.issues.setObjectName("subtitle")
        self.issues.setWordWrap(True)
        row.addWidget(self.issues, 1)
        return row

    def _command(self):
        dlg = CommandDialog(self, self.api)
        if dlg.exec() == QDialog.Accepted:
            self.toast.setText(f"Command: {self.api.doc.graph.name}")

    def _test_run(self):
        self.api.start_test()
        self.test.blockSignals(True)
        self.test.setChecked(True)
        self.test.blockSignals(False)
        self.enable.blockSignals(True)
        self.enable.setChecked(True)
        self.enable.blockSignals(False)
        self.toast.setText("Test — path lights, Windows does not move.")

    def _stop(self):
        self.api.stop()
        self.enable.blockSignals(True)
        self.enable.setChecked(False)
        self.enable.blockSignals(False)
        self.toast.setText("Stopped.")

    def _on_advanced(self, on: bool):
        self._advanced = bool(on)
        if on and self.api.experience == "simple":
            self.mode.setCurrentIndex(1)
            return
        if self._sel:
            self._inspect(self._sel)

    def _on_mode(self, index: int):
        level = ["simple", "advanced", "developer"][max(0, min(2, index))]
        self.api.set_experience(level)
        self._apply_experience()
        self._refresh_lib()
        if self._sel:
            self._inspect(self._sel)

    def _apply_experience(self):
        level = self.api.experience
        self._advanced = level in {"advanced", "developer"}
        extra = level != "simple"
        for w in (self._btn_pause, self._btn_stop, self._btn_reset, self.advanced):
            w.setVisible(extra)
        self.advanced.blockSignals(True)
        self.advanced.setChecked(self._advanced)
        self.advanced.blockSignals(False)
        self.dev_box.setVisible(level == "developer")
        if level == "simple":
            self.toast.setText("Simple: drag or Presets. Export / Import one file. Same engine.")
        elif level == "developer":
            self.toast.setText("Developer: ids, Windows API, live data flow. CLI: webcam-detect map --help")

    def _refresh_lib(self):
        self.list.clear()
        idx = self.cat.currentIndex()
        cat = {1: "input", 2: "logic", 3: "output"}.get(idx)
        q = self.search.text()
        for b in search_blocks(q, cat):
            if self.api.experience == "developer":
                label = f"{b.title}    · {b.id}"
                tip = f"{b.description}\nid {b.id}" + (f"\nsignal {b.signal}" if b.signal else "") + (f"\naction {b.action}" if b.action else "")
            elif self.api.experience == "simple":
                label = b.title
                tip = b.description
            else:
                label = f"{b.title}    · {b.group}"
                tip = b.description
            it = QListWidgetItem(label)
            it.setData(Qt.UserRole, b.id)
            it.setToolTip(tip)
            self.list.addItem(it)

    def _inspect(self, nid: str):
        self._sel = nid
        n = self.api.doc.graph.node(nid)
        b = block_by_id(n.block) if n else None
        while self.form.rowCount():
            self.form.removeRow(0)
        if not n or not b:
            return
        self.insp_title.setText(b.title if self.api.experience != "developer" else f"{b.title}  [{b.id}]")
        desc = b.description
        if self._advanced or self.api.experience == "developer":
            extra = f"Id {b.id}"
            if b.signal:
                extra += f"  ·  signal {b.signal}"
            if b.action:
                extra += f"  ·  action {b.action}"
            ports = ", ".join(f"{p.title}:{p.kind}" for p in (*b.inputs, *b.outputs))
            desc = f"{b.description}\n{extra}\n{ports}"
        self.insp_desc.setText(desc)
        for prm in b.params:
            val = n.params.get(prm.id, prm.default)
            if prm.kind == "float":
                w = QDoubleSpinBox()
                w.setRange(prm.minimum if prm.minimum is not None else -1e6, prm.maximum if prm.maximum is not None else 1e6)
                w.setDecimals(3)
                w.setValue(float(val or 0))
                w.valueChanged.connect(lambda v, i=prm.id: self.api.set_params(nid, {i: v}))
            elif prm.kind == "int":
                w = QSpinBox()
                w.setRange(int(prm.minimum or 0), int(prm.maximum or 10000))
                w.setValue(int(val or 0))
                w.valueChanged.connect(lambda v, i=prm.id: self.api.set_params(nid, {i: v}))
            elif prm.kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(val))
                w.toggled.connect(lambda v, i=prm.id: self.api.set_params(nid, {i: v}))
            elif prm.kind == "choice" and prm.choices:
                w = QComboBox()
                w.addItems(list(prm.choices))
                w.setCurrentText(str(val))
                w.currentTextChanged.connect(lambda v, i=prm.id: self.api.set_params(nid, {i: v}))
            else:
                w = QLineEdit(str(val or ""))
                w.editingFinished.connect(lambda i=prm.id, box=w: self.api.set_params(nid, {i: box.text()}))
            self.form.addRow(prm.title, w)

    def _toast(self, msg: str):
        self.toast.setText(msg)

    def refresh_live(self):
        st = self.api.status()
        pause = "  ·  paused" if st.get("paused") else ""
        test = "  ·  test" if st.get("test_mode") else ""
        self.live.setText(f"Mapping: {st['status']}   ·   {st['name']}{pause}{test}")
        self.enable.blockSignals(True)
        self.enable.setChecked(bool(self.api.doc.graph.enabled))
        self.enable.blockSignals(False)
        issues = st.get("issues") or []
        self.issues.setText(issues[0] if issues else "")
        self.view.msc.update()
        for item in self.view.msc.nodes.values():
            item.update()

    def _new(self):
        self.api.new()
        self.view.msc.rebuild()
        self.toast.setText("Empty canvas — Presets, or drag a block. Discover → connect → test → save.")

    def _add_capability(self):
        text, ok = QInputDialog.getText(self, "Add capability", "Name or id (example: UIA, pinch zoom, focus window):")
        if not ok or not text.strip():
            return
        info = self.api.resolve_missing(text.strip())
        status = info.get("status")
        msg = f"{info.get('title') or info.get('id')}\n\n{info.get('reason') or ''}\n\nAPI: {info.get('api') or '—'}\n{info.get('how') or ''}"
        if status == "impossible":
            QMessageBox.warning(self, "Not available", msg)
            return
        if status == "unknown":
            extra = info.get("matches") or []
            if extra:
                msg += "\n\nNearby:\n" + "\n".join(f"• {m['title']} ({m['status']})" for m in extra[:5])
            QMessageBox.information(self, "Not in the library", msg)
            return
        if not info.get("can_register") and status != "registered":
            QMessageBox.information(self, "Capability", msg)
            return
        if status == "registered":
            QMessageBox.information(self, "Already available", msg)
            self._refresh_lib()
            return
        if QMessageBox.question(self, "Register capability", msg + "\n\nAdd it to the library now?") != QMessageBox.Yes:
            return
        result = self.api.register_extension(str(info.get("id") or text))
        if result.get("ok"):
            self._refresh_lib()
            self.toast.setText(f"Added {result.get('title')}. Drag it from the list.")
        else:
            QMessageBox.warning(self, "Could not add", result.get("reason") or str(result))

    def _save(self):
        p = self.api.save_profile()
        self.toast.setText(f"Saved {p.name}")

    def _presets(self):
        dlg = PresetLibraryDialog(self, self.api)
        if dlg.exec() == QDialog.Accepted:
            self.view.msc.rebuild()
            self.toast.setText(f"Preset: {self.api.doc.graph.name}")

    def _export(self):
        if self.api.experience == "simple":
            name = self.api.doc.graph.name or "mapping"
            path, _ = QFileDialog.getSaveFileName(
                self,
                "Export this mapping",
                str(Path.home() / f"{name}.wdmap.json"),
                "Mapping package (*.wdmap.json *.json)",
            )
            if not path:
                return
            self.api.export_package(path, kind="mapping", name=name, description=self.api.doc.description)
            QMessageBox.information(
                self,
                "Exported",
                "Saved as a mapping package.\nImport it later with Import — no code needed.",
            )
            self.toast.setText("Exported.")
            return
        dlg = ExportDialog(self, self.api)
        if dlg.exec() != QDialog.Accepted:
            return
        default = Path.home() / f"{dlg.name.text() or 'mapping'}.wdmap.json"
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export mapping package",
            str(default),
            "Mapping package (*.wdmap.json *.json)",
        )
        if not path:
            return
        self.api.export_package(path, kind=dlg.kind(), name=dlg.name.text(), description=dlg.desc.text())
        self.toast.setText("Exported package.")

    def _guide(self):

        root = Path(__file__).resolve().parents[2]
        path = root / "docs" / "MASTER_SYSTEM_GUIDE.md"
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import mapping package",
            str(Path.home()),
            "Mapping package (*.wdmap.json *.json)",
        )
        if not path:
            return
        preview = self.api.preview_import(path)
        dlg = ImportPreviewDialog(self, preview)
        if dlg.exec() != QDialog.Accepted:
            return
        result = self.api.import_package(path, policy=dlg.policy, rename_to=dlg.rename_to or None)
        self.view.msc.rebuild()
        if result.errors and not result.ok:
            QMessageBox.warning(self, "Import failed", "\n".join(result.errors))
            return
        notes = []
        if result.missing:
            notes.append("Missing capabilities (kept, will not run):\n" + "\n".join(result.missing))
        if result.warnings:
            notes.extend(result.warnings[:8])
        if notes:
            QMessageBox.warning(self, "Imported with warnings", "\n".join(notes))
        self.toast.setText("Imported.")


def _h(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("section")
    return lab