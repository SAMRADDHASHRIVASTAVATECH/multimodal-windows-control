"""Launch the Control Center (default) or a headless loop."""

from __future__ import annotations

import argparse
import logging
import sys

from ..control.api import DetectionAPI
from ..control.controller import DetectionController
from ..models.registry import list_presets


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="webcam-detect",
        description="Webcam detection with a Windows Control Center.",
    )
    p.add_argument("--preset", default="balanced", choices=list_presets() + ["rtx2050", "default"])
    p.add_argument(
        "--device",
        default="auto",
        choices=["auto", "cuda", "cpu", "tensorrt", "gpu", "directml"],
    )
    p.add_argument("--tensorrt", action="store_true")
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--no-window", action="store_true", help="Headless: no Control Center")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument(
        "--experience",
        choices=["simple", "advanced", "developer"],
        default=None,
        help="Mapping UI level (same engine). Power users: webcam-detect map --help",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "map":
        from ..mapping.cli import main as map_main

        return map_main(argv[1:])
    args = build_parser().parse_args(argv)
    from ..platform.logutil import setup_logging

    setup_logging(verbose=args.verbose)
    if args.no_window:
        return _headless(args)
    from ..ui.app import run_app

    try:
        return run_app(
            camera=args.camera,
            width=args.width,
            height=args.height,
            preset=args.preset,
            device=args.device,
            experience=args.experience,
        )
    except Exception:
        logging.getLogger("webcam_detect").exception("Control Center crashed")
        raise


def _headless(args) -> int:
    import cv2

    from ..capture.webcam import WebcamCapture
    from ..pipeline.engine import DetectionEngine
    from ..viz.mirror import mirror_preview
    from ..viz.overlay import draw_detection

    controller = DetectionController()
    api = DetectionAPI(controller)
    engine = DetectionEngine(
        preset=args.preset, device=args.device, controls=controller.store
    )
    cap = WebcamCapture(args.camera, args.width, args.height)
    cap.open()
    try:
        while True:
            frame = cap.read()
            settings = controller.settings()
            det = engine.process(frame, settings)
            status = controller.publish(det)
            vis = draw_detection(frame, det, settings=settings, status=status)
            cv2.imshow("Webcam Detect", mirror_preview(vis))
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    finally:
        cap.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
