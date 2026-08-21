"""Background capture + inference. Never touches Qt widgets."""

from __future__ import annotations

import traceback

import cv2
import numpy as np

from .qt_compat import QThread, Signal, QT_AVAILABLE, QT_ERROR

from ..capture.webcam import WebcamCapture
from ..control.controller import DetectionController
from ..inputs.hub import InputHub
from ..mapping.api import MappingAPI
from ..pipeline.engine import DetectionEngine
from ..signals.derive import derive_signals
from ..viz.mirror import mirror_preview
from ..viz.overlay import draw_detection


class DetectWorker(QThread):
    frame_ready = Signal(object, object)  # rgb ndarray, status dict
    loading = Signal(str)
    failed = Signal(str)
    camera_ready = Signal(str)
    remote_ready = Signal(str)

    def __init__(
        self,
        controller: DetectionController,
        camera: int = 0,
        width: int = 1280,
        height: int = 720,
        preset: str = "balanced",
        device: str = "auto",
        mapping: MappingAPI | None = None,
        parent=None,
    ) -> None:
        # If Qt not available, raise informative error only when actually trying to start thread
        if not QT_AVAILABLE:
            # Allow init in headless tests but fail on run
            pass
        super().__init__(parent)
        self.controller = controller
        self.mapping = mapping
        self.camera = camera
        self.width = width
        self.height = height
        self.preset = preset
        self.device = device
        self._stop = False
        self.hub = InputHub()

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        if not QT_AVAILABLE:
            self.failed.emit(f"Qt unavailable: {QT_ERROR}")
            return
        cap = None
        try:
            self.loading.emit("Detecting GPU and loading models…")
            engine = DetectionEngine(
                preset=self.preset,
                device=self.device,
                controls=self.controller.store,
            )
            self.loading.emit("Opening webcam…")
            cap = WebcamCapture(self.camera, self.width, self.height)
            cap.open()
            props = cap.properties()
            self.camera_ready.emit(
                f"Camera: {props.get('backend') or 'Default'}  {int(props.get('width') or 0)}×{int(props.get('height') or 0)}"
            )
            self.hub.start()
            self.remote_ready.emit(self.hub.remote.url)
            if self.mapping is not None:
                self.mapping.engine.on_command = self.mapping.run_named_command
            self.loading.emit("")
            while not self._stop:
                frame = cap.read()
                settings = self.controller.settings()
                det = engine.process(frame, settings)
                status = self.controller.publish(det)
                bus = derive_signals(det)
                self.hub.merge(bus, audio=settings.audio, remote=settings.remote, pnp=settings.pnp)
                if self.mapping is not None:
                    self.mapping.engine.tick(bus)
                vis = draw_detection(frame, det, settings=settings, status=status)
                preview = mirror_preview(vis)
                rgb = np.ascontiguousarray(cv2.cvtColor(preview, cv2.COLOR_BGR2RGB))
                self.frame_ready.emit(rgb.copy(), status)
        except Exception:
            self.failed.emit(traceback.format_exc())
        finally:
            self.hub.stop()
            if cap is not None:
                cap.close()
