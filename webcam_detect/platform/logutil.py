"""Production logging to ~/.webcam_detect/logs/."""

from __future__ import annotations

import logging
from pathlib import Path

_configured = False


def log_dir() -> Path:
    root = Path.home() / ".webcam_detect" / "logs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def setup_logging(verbose: bool = False) -> Path:
    global _configured
    path = log_dir() / "webcam-detect.log"
    if _configured:
        return path
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    logging.basicConfig(level=level, format=fmt, force=True)
    fh = logging.FileHandler(path, encoding="utf-8")
    fh.setLevel(level)
    fh.setFormatter(logging.Formatter(fmt))
    logging.getLogger().addHandler(fh)
    _configured = True
    logging.getLogger("webcam_detect").info("Logging to %s", path)
    return path


def get_logger(name: str = "webcam_detect") -> logging.Logger:
    return logging.getLogger(name)
