"""Detection engine: webcam frame → models → smooth tracking → DetectionFrame.

Modules stay decoupled:
  capture  → person detector → RTMW whole-body
           → dedicated face crop → dedicated hand crops
           → landmark smoother → DetectionFrame

The preview flip happens only in viz. Internal coordinates stay camera-space.
"""

from __future__ import annotations

import logging
import time
import numpy as np

from ..control.settings import ControlSettings, ControlStore
from ..inference.gpu import (
    announce_gpu,
    apply_gpu_env,
    detect_gpu,
    ensure_gpu_runtime,
    resolve_device,
)
from ..inference.hand_detector import HandDetector
from ..inference.person_detector import PersonDetector
from ..inference.pose_estimator import PoseEstimator
from ..inference.session import pick_providers
from ..models.bootstrap import prepare_preset
from ..models.registry import Preset, resolve_preset
from ..schema.keypoints import WHOLEBODY
from ..schema.output import DetectionFrame, HeadState
from ..tracking.bbox_tracker import PersonTracker
from ..tracking.landmark_filter import LandmarkSmoother
from .geometry import (
    assign_hand_boxes,
    empty_face,
    face_crop_box,
    hand_crop_box,
    head_from_body,
    pack_arm,
    pack_face,
    pack_hand,
)

log = logging.getLogger(__name__)


class DetectionEngine:
    def __init__(
        self,
        preset: str | Preset = "balanced",
        device: str = "auto",
        prefer_tensorrt: bool = False,
        det_interval: int | None = None,
        run_hand_det: bool | None = None,
        kpt_thr: float = 0.3,
        controls: ControlStore | None = None,
    ) -> None:
        self.preset = resolve_preset(preset) if isinstance(preset, str) else preset
        self.kpt_thr = kpt_thr
        self.det_interval = (
            det_interval if det_interval is not None else self.preset.det_interval
        )
        self.run_hand_det = (
            self.preset.run_hand_det if run_hand_det is None else run_hand_det
        )

        self.gpu = detect_gpu()
        if self.gpu.available and not self.gpu.cuda_usable and not self.gpu.dml_ep:
            self.gpu = ensure_gpu_runtime(self.gpu)
        apply_gpu_env(self.gpu)
        resolved, trt = resolve_device(device, self.gpu)
        self.device = resolved
        prefer_tensorrt = prefer_tensorrt or trt
        announce_gpu(self.gpu)
        if self.device == "cuda" and not self.gpu.available:
            log.warning("CUDA requested but no NVIDIA GPU was found. Using CPU.")
            self.device = "cpu"

        self.providers = pick_providers(
            device=self.device,
            prefer_tensorrt=prefer_tensorrt,
            gpu=self.gpu,
        )
        self.backend_name = self._backend_label()
        log.info(
            "Preset=%s  device=%s  %s",
            self.preset.name,
            self.device,
            self.preset.description,
        )
        # Download any missing official ONNX files into the local cache, then
        # always load those files (no network on subsequent runs).
        self.local_models = prepare_preset(
            self.preset, include_optional=bool(self.run_hand_det)
        )
        try:
            self._load_models(self.device, prefer_tensorrt)
        except Exception as exc:
            msg = str(exc).lower()
            if "out of memory" in msg or "oom" in msg or "cudnn_status_alloc" in msg:
                raise RuntimeError(
                    "CUDA out of memory while loading models on the RTX 2050 4 GB. "
                    "Retry with --preset balanced or --preset speed, close other GPU apps, "
                    "or use --device tensorrt for FP16."
                ) from exc
            raise

        self.controls = controls
        self.tracker = PersonTracker()
        self.filt_body = LandmarkSmoother(17, min_cutoff=1.0, beta=0.008, max_jump=90)
        self.filt_face = LandmarkSmoother(106, min_cutoff=1.4, beta=0.004, max_jump=40)
        self.filt_face68 = LandmarkSmoother(68, min_cutoff=1.4, beta=0.004, max_jump=40)
        self.filt_lhand = LandmarkSmoother(21, min_cutoff=1.15, beta=0.012, max_jump=70)
        self.filt_rhand = LandmarkSmoother(21, min_cutoff=1.15, beta=0.012, max_jump=70)
        self.filt_head_angles = LandmarkSmoother(3, min_cutoff=0.8, beta=0.003, max_jump=25)

        self.frame_index = 0
        self._last_t = time.perf_counter()
        self._fps_ema = 0.0
        self._wb_xy: np.ndarray | None = None
        self._wb_sc: np.ndarray | None = None

    def _load_models(self, device: str, prefer_tensorrt: bool) -> None:
        p = self.preset
        paths = self.local_models
        self.person_det = PersonDetector(
            paths["person"],
            input_size=p.person.input_size,
            providers=self.providers,
            device=device,
            prefer_tensorrt=prefer_tensorrt,
        )
        self.wholebody = PoseEstimator(
            paths["wholebody"],
            input_wh=p.wholebody.input_size,
            providers=self.providers,
            device=device,
            prefer_tensorrt=prefer_tensorrt,
        )
        self.face_pose = PoseEstimator(
            paths["face"],
            input_wh=p.face.input_size,
            padding=1.3,
            providers=self.providers,
            device=device,
            prefer_tensorrt=prefer_tensorrt,
        )
        self.hand_pose = PoseEstimator(
            paths["hand"],
            input_wh=p.hand.input_size,
            padding=1.3,
            providers=self.providers,
            device=device,
            prefer_tensorrt=prefer_tensorrt,
        )
        self.hand_det: HandDetector | None = None
        if self.run_hand_det and "hand_det" in paths and p.hand_det is not None:
            self.hand_det = HandDetector(
                paths["hand_det"],
                input_size=p.hand_det.input_size,
                providers=self.providers,
                device=device,
                prefer_tensorrt=prefer_tensorrt,
            )

    def _backend_label(self) -> str:
        names = [
            p[0] if isinstance(p, tuple) else p for p in self.providers
        ]
        gpu_name = ""
        if getattr(self, "gpu", None) is not None and self.gpu.available:
            gpu_name = self.gpu.name
        if "TensorrtExecutionProvider" in names:
            tag = "tensorrt"
        elif "CUDAExecutionProvider" in names:
            tag = "cuda"
        elif "DmlExecutionProvider" in names:
            tag = "directml"
        else:
            tag = "cpu"
        if gpu_name and tag != "cpu":
            return f"{tag} | {gpu_name}"
        return tag

    def reset(self) -> None:
        self.tracker.reset()
        for f in (
            self.filt_body,
            self.filt_face,
            self.filt_face68,
            self.filt_lhand,
            self.filt_rhand,
            self.filt_head_angles,
        ):
            f.reset()
        self._wb_xy = None
        self._wb_sc = None

    def process(
        self, frame_bgr: np.ndarray, settings: ControlSettings | None = None
    ) -> DetectionFrame:
        t0 = time.perf_counter()
        h, w = frame_bgr.shape[:2]
        now = t0
        dt = max(now - self._last_t, 1e-3)
        self._last_t = now
        inst: dict[str, float] = {}
        if settings is None:
            settings = (
                self.controls.snapshot()
                if self.controls is not None
                else ControlSettings()
            )
        e = settings.enabled
        need_person = ControlStore.need_person(settings)
        need_wb = ControlStore.need_wholebody(settings)
        need_face = ControlStore.need_face_model(settings)
        need_hand_hi = ControlStore.need_hand_model(settings)
        need_hand_lo = ControlStore.need_hands_coarse(settings)

        # --- person ---
        t = time.perf_counter()
        bbox = None
        if need_person:
            if self.frame_index % self.det_interval == 0 or self.tracker.bbox is None:
                boxes = self.person_det(frame_bgr)
                self.tracker.update(boxes, image_size=(w, h))
            bbox = self.tracker.bbox
        inst["person_ms"] = (time.perf_counter() - t) * 1000.0

        coasting = False
        if bbox is not None:
            bbox = bbox.copy()
            bbox[0] = float(np.clip(bbox[0], 0, w - 1))
            bbox[1] = float(np.clip(bbox[1], 0, h - 1))
            bbox[2] = float(np.clip(bbox[2], 0, w - 1))
            bbox[3] = float(np.clip(bbox[3], 0, h - 1))
            if (bbox[2] - bbox[0]) < 24 or (bbox[3] - bbox[1]) < 24:
                bbox = None

        if bbox is None:
            out = self._empty(w, h, inst, t0)
            self.frame_index += 1
            return out

        # --- whole-body RTMW ---
        t = time.perf_counter()
        wb_xy = wb_sc = None
        if need_wb:
            kpts, scores = self.wholebody(frame_bgr, [bbox])
            wb_xy, wb_sc = kpts[0], scores[0]
            body_xy, body_sc, body_coast = self.filt_body.update(
                wb_xy[:17], wb_sc[:17], dt, scale=(bbox[2] - bbox[0]) / 200.0
            )
            if body_xy is not None:
                wb_xy = wb_xy.copy()
                wb_sc = wb_sc.copy()
                wb_xy[:17] = body_xy
                wb_sc[:17] = body_sc
            coasting = coasting or body_coast
            self._wb_xy, self._wb_sc = wb_xy, wb_sc
        else:
            inst["wholebody_ms"] = 0.0
        inst["wholebody_ms"] = inst.get("wholebody_ms") or (time.perf_counter() - t) * 1000.0

        # --- dedicated face (eyes / eyebrows / face mesh) ---
        t = time.perf_counter()
        face106_xy = face106_sc = None
        if need_face and wb_xy is not None:
            fbox = face_crop_box(wb_xy, wb_sc, (w, h))
            if fbox is not None:
                fk, fs = self.face_pose(frame_bgr, [fbox])
                face106_xy, face106_sc, fcoast = self.filt_face.update(
                    fk[0], fs[0], dt, scale=(fbox[2] - fbox[0]) / 120.0
                )
                coasting = coasting or fcoast
            else:
                face106_xy, face106_sc, fcoast = self.filt_face.update(None, None, dt)
                coasting = coasting or fcoast
        inst["face_ms"] = (time.perf_counter() - t) * 1000.0

        # --- dedicated hands / fingers ---
        t = time.perf_counter()
        hands_raw: dict[str, tuple[np.ndarray | None, np.ndarray | None, str]] = {
            "left": (None, None, "none"),
            "right": (None, None, "none"),
        }
        if (need_hand_hi or need_hand_lo) and wb_xy is not None:
            extra_boxes = None
            if (
                need_hand_hi
                and self.hand_det is not None
                and self.frame_index % max(self.det_interval * 2, 8) == 0
            ):
                extra_boxes = self.hand_det(frame_bgr)
            assigned = (
                assign_hand_boxes(extra_boxes, wb_xy, wb_sc)
                if extra_boxes is not None
                else {}
            )
            for side, filt in (("left", self.filt_lhand), ("right", self.filt_rhand)):
                box = assigned.get(side)
                if box is None:
                    box = hand_crop_box(wb_xy, wb_sc, side, (w, h))
                source = "none"
                raw_xy = raw_sc = None
                if need_hand_hi and box is not None:
                    hk, hs = self.hand_pose(frame_bgr, [box])
                    raw_xy, raw_sc = hk[0], hs[0]
                    source = "rtmpose_hand21"
                sm_xy, sm_sc, hcoast = filt.update(
                    raw_xy,
                    raw_sc,
                    dt,
                    scale=((box[2] - box[0]) / 80.0) if box is not None else 1.0,
                )
                coasting = coasting or hcoast
                if sm_xy is None:
                    sl = WHOLEBODY.LEFT_HAND if side == "left" else WHOLEBODY.RIGHT_HAND
                    if float(np.mean(wb_sc[sl])) > 0.28:
                        sm_xy, sm_sc = wb_xy[sl], wb_sc[sl]
                        source = "rtmw_hand21"
                hands_raw[side] = (sm_xy, sm_sc, source if sm_xy is not None else "none")
        inst["hand_ms"] = (time.perf_counter() - t) * 1000.0

        head = None
        if e.get("head") and wb_xy is not None:
            head = head_from_body(wb_xy[:17], wb_sc[:17], (w, h))
        if head is not None:
            ang = np.array(
                [[head.yaw_deg, 0], [head.pitch_deg, 0], [head.roll_deg, 0]], np.float32
            )
            sca = np.array([head.score, head.score, head.score], np.float32)
            sm, sm_s, acoast = self.filt_head_angles.update(ang, sca, dt, scale=1.0)
            coasting = coasting or acoast
            if sm is not None:
                head = HeadState(
                    center=head.center,
                    bbox_xyxy=head.bbox_xyxy,
                    yaw_deg=float(sm[0, 0]),
                    pitch_deg=float(sm[1, 0]),
                    roll_deg=float(sm[2, 0]),
                    score=head.score,
                    visible=head.visible,
                )

        face = eyes = brows = None
        left_arm = right_arm = None
        left_hand = right_hand = None
        if wb_xy is not None:
            if e.get("face") or e.get("eyes") or e.get("eyebrows"):
                face, eyes, brows = pack_face(face106_xy, face106_sc, wb_xy, wb_sc, (w, h))
                if not e.get("face"):
                    face = None
                if not e.get("eyes"):
                    eyes = None
                if not e.get("eyebrows"):
                    brows = None
            if e.get("arms"):
                left_arm = pack_arm(wb_xy, wb_sc, "left")
                right_arm = pack_arm(wb_xy, wb_sc, "right")
            if e.get("hands") or e.get("fingers"):
                lxy, lsc, lsrc = hands_raw["left"]
                rxy, rsc, rsrc = hands_raw["right"]
                left_hand = pack_hand(lxy, lsc, "left", lsrc, (w, h))
                right_hand = pack_hand(rxy, rsc, "right", rsrc, (w, h))
                if not e.get("hands") and not e.get("fingers"):
                    left_hand = right_hand = None

        latency = (time.perf_counter() - t0) * 1000.0
        inst["total_ms"] = latency
        fps_inst = 1000.0 / max(latency, 1.0)
        self._fps_ema = fps_inst if self._fps_ema == 0 else 0.85 * self._fps_ema + 0.15 * fps_inst

        out = DetectionFrame(
            frame_index=self.frame_index,
            timestamp_s=time.time(),
            image_width=w,
            image_height=h,
            person_bbox_xyxy=bbox.astype(np.float32),
            person_score=float(self.tracker.score),
            head=head,
            face=face,
            eyes=eyes,
            eyebrows=brows,
            left_arm=left_arm,
            right_arm=right_arm,
            left_hand=left_hand,
            right_hand=right_hand,
            fps=self._fps_ema,
            latency_ms=latency,
            infer_ms=inst,
            coasting=coasting,
            backend=self.backend_name,
            preset=self.preset.name,
        )
        self.frame_index += 1
        return out

    def _empty(self, w: int, h: int, inst: dict[str, float], t0: float) -> DetectionFrame:
        face, eyes, brows = empty_face()
        latency = (time.perf_counter() - t0) * 1000.0
        inst["total_ms"] = latency
        return DetectionFrame(
            frame_index=self.frame_index,
            timestamp_s=time.time(),
            image_width=w,
            image_height=h,
            person_bbox_xyxy=None,
            person_score=0.0,
            head=None,
            face=face,
            eyes=eyes,
            eyebrows=brows,
            left_arm=None,
            right_arm=None,
            left_hand=pack_hand(None, None, "left", "none", (w, h)),
            right_hand=pack_hand(None, None, "right", "none", (w, h)),
            fps=self._fps_ema,
            latency_ms=latency,
            infer_ms=inst,
            coasting=True,
            backend=self.backend_name,
            preset=self.preset.name,
        )
