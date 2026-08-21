"""Modern Windows Control Center (Qt / PySide6 — not Tkinter)."""

from __future__ import annotations

import numpy as np

from .qt_compat import (
    QT_AVAILABLE,
    QT_ERROR,
    Qt,
    QImage,
    QPixmap,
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
)

from ..control.api import DetectionAPI
from ..control.settings import CATEGORIES
from ..mapping.api import MappingAPI
from .styles import QSS

_TITLES = {
    "head": "Head",
    "face": "Face",
    "eyes": "Eyes",
    "eyebrows": "Eyebrows",
    "arms": "Arms",
    "hands": "Hands",
    "fingers": "Fingers",
}


class ControlCenter(QMainWindow):
    def __init__(
        self,
        api: DetectionAPI,
        mapping: MappingAPI,
        camera: int = 0,
        width: int = 1280,
        height: int = 720,
        preset: str = "balanced",
        device: str = "auto",
    ) -> None:
        if not QT_AVAILABLE:
            raise RuntimeError(f"Qt unavailable: {QT_ERROR}")
        super().__init__()
        self.api = api
        self.mapping = mapping
        self.setWindowTitle("Webcam Detect — Control Center")
        self.setMinimumSize(1280, 760)
        self.setStyleSheet(QSS)

        # Lazy imports to keep top-level import safe
        from .mapping_panel import MappingPanel
        from .worker import DetectWorker

        tabs = QTabWidget()
        self.setCentralWidget(tabs)
        tabs.addTab(self._detect_tab(), "Detection")
        self.map_panel = MappingPanel(mapping)
        tabs.addTab(self.map_panel, "Mapping")

        self.worker = DetectWorker(
            api.controller,
            camera=camera,
            width=width,
            height=height,
            preset=preset,
            device=device,
            mapping=mapping,
        )
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.loading.connect(self._on_loading)
        self.worker.failed.connect(self._on_fail)
        self.worker.camera_ready.connect(self._on_camera)
        self.worker.remote_ready.connect(self._on_remote)
        self.worker.start()
        self.api.subscribe(self._on_api_event)

    def _detect_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        left = QVBoxLayout()
        title = QLabel("WEBCAM DETECT")
        title.setObjectName("title")
        sub = QLabel("Mirrored preview  ·  anatomical L/R  ·  mapping is a separate tab")
        sub.setObjectName("subtitle")
        self.gpu_label = QLabel("")
        self.gpu_label.setObjectName("gpu")
        self.cam_label = QLabel("")
        self.cam_label.setObjectName("gpu")
        self.preview = QLabel("Loading…")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(640, 480)
        self.preview.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        left.addWidget(title)
        left.addWidget(sub)
        left.addWidget(self.gpu_label)
        left.addWidget(self.cam_label)
        self.remote_label = QLabel("")
        self.remote_label.setObjectName("gpu")
        self.remote_label.setWordWrap(True)
        self.remote_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        left.addWidget(self.remote_label)
        left.addWidget(self.preview, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(340)
        col = QVBoxLayout(panel)
        col.setContentsMargins(18, 16, 18, 16)
        col.setSpacing(6)
        col.addWidget(_section("DETECTION CONTROLS"))
        self.toggles: dict[str, QCheckBox] = {}
        for name in CATEGORIES:
            box = QCheckBox(_TITLES[name])
            box.setChecked(self.api.is_enabled(name))
            box.toggled.connect(lambda on, n=name: self.api.set_detection(n, on))
            self.toggles[name] = box
            col.addWidget(box)

        row = QHBoxLayout()
        all_on = QPushButton("All on")
        all_on.setObjectName("accent")
        all_on.clicked.connect(self.api.enable_all)
        all_off = QPushButton("All off")
        all_off.setObjectName("ghost")
        all_off.clicked.connect(self.api.disable_all)
        row.addWidget(all_on)
        row.addWidget(all_off)
        col.addLayout(row)

        col.addWidget(_section("OTHER INPUTS"))
        self.audio_box = QCheckBox("Microphone (audio signals)")
        self.audio_box.setChecked(True)
        self.audio_box.toggled.connect(self.api.set_audio)
        self.remote_box = QCheckBox("Phone pad (wireless)")
        self.remote_box.setChecked(True)
        self.remote_box.toggled.connect(self.api.set_remote)
        self.pnp_box = QCheckBox("Windows devices (PnP)")
        self.pnp_box.setChecked(True)
        self.pnp_box.toggled.connect(self.api.set_pnp)
        ah = QLabel("Same mapping engine as the webcam. Plug in USB/Bluetooth → Device connected.")
        ah.setObjectName("subtitle")
        ah.setWordWrap(True)
        col.addWidget(self.audio_box)
        col.addWidget(self.remote_box)
        col.addWidget(ah)

        col.addWidget(_section("OUTLINE VISIBILITY"))
        self.outlines = QCheckBox("Outlines")
        self.outlines.setChecked(True)
        self.outlines.toggled.connect(self.api.set_outlines)
        hint = QLabel("Detection keeps running when outlines are off.")
        hint.setObjectName("subtitle")
        hint.setWordWrap(True)
        col.addWidget(self.outlines)
        col.addWidget(hint)

        col.addWidget(_section("STATUS DISPLAY"))
        self.status_vis = QCheckBox("Show status on preview")
        self.status_vis.setChecked(True)
        self.status_vis.toggled.connect(self.api.set_status_display)
        col.addWidget(self.status_vis)

        col.addWidget(_section("DETECTION STATUS"))
        self.status_labels: dict[str, QLabel] = {}
        for name in CATEGORIES:
            lab = QLabel(f"{_TITLES[name]} — Enabled / Not Detected")
            lab.setObjectName("liveMiss")
            self.status_labels[name] = lab
            col.addWidget(lab)
        col.addStretch(1)
        col.addWidget(_section("THIS PC"))
        from ..platform.elevation import elevation_status, request_elevation

        st = elevation_status()
        self.elev_label = QLabel("Administrator — Yes" if st["elevated"] else "Administrator — No")
        self.elev_label.setObjectName("gpu")
        self.elev_label.setWordWrap(True)
        why = QLabel(st["why"])
        why.setObjectName("subtitle")
        why.setWordWrap(True)
        col.addWidget(self.elev_label)
        col.addWidget(why)
        if not st["elevated"]:
            elev = QPushButton("Request administrator (UAC)")
            elev.setObjectName("ghost")
            elev.setToolTip("Normal Windows UAC prompt. Does not bypass security. Needed only to drive already-elevated windows.")

            def _elev():
                from .qt_compat import QMessageBox
                res = request_elevation()
                QMessageBox.information(self, "Administrator", res.get("reason") or str(res))

            elev.clicked.connect(_elev)
            col.addWidget(elev)
        self.fps_label = QLabel("FPS —")
        self.fps_label.setObjectName("gpu")
        col.addWidget(self.fps_label)

        layout.addLayout(left, 1)
        layout.addWidget(panel)
        return page

    def _on_loading(self, msg: str) -> None:
        if msg:
            self.preview.setText(msg)

    def _on_camera(self, msg: str) -> None:
        self.cam_label.setText(msg)

    def _on_remote(self, url: str) -> None:
        self.remote_label.setText(f"Phone pad: {url}" if url else "")

    def _on_fail(self, tb: str) -> None:
        self.preview.setText("Failed to start\n\n" + tb[:1200])
        self.preview.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def _on_frame(self, rgb: np.ndarray, status: dict) -> None:
        h, w, _ = rgb.shape
        qimg = QImage(rgb.data, w, h, rgb.strides[0], QImage.Format_RGB888)
        pix = QPixmap.fromImage(qimg.copy())
        self.preview.setPixmap(
            pix.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )
        for name, st in status.items():
            lab = self.status_labels.get(name)
            if lab is None:
                continue
            lab.setText(st.label)
            if not st.enabled:
                lab.setObjectName("liveOff")
            elif st.detected:
                lab.setObjectName("liveOn")
            else:
                lab.setObjectName("liveMiss")
            lab.style().unpolish(lab)
            lab.style().polish(lab)
        snap = self.api.get_status()
        fps = snap.get("fps")
        lat = snap.get("latency_ms")
        backend = snap.get("backend") or ""
        if fps is not None:
            self.fps_label.setText(f"{fps:.1f} FPS   {lat:.0f} ms")
        if backend:
            self.gpu_label.setText(backend)
        for name, box in self.toggles.items():
            on = self.api.is_enabled(name)
            if box.isChecked() != on:
                box.blockSignals(True)
                box.setChecked(on)
                box.blockSignals(False)

    def _on_api_event(self, event: str, payload) -> None:
        if event == "outlines":
            if self.outlines.isChecked() != bool(payload):
                self.outlines.blockSignals(True)
                self.outlines.setChecked(bool(payload))
                self.outlines.blockSignals(False)
        elif event == "status_display":
            if self.status_vis.isChecked() != bool(payload):
                self.status_vis.blockSignals(True)
                self.status_vis.setChecked(bool(payload))
                self.status_vis.blockSignals(False)

    def closeEvent(self, event) -> None:
        self.worker.stop()
        self.worker.wait(4000)
        event.accept()


def _section(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("section")
    return lab
