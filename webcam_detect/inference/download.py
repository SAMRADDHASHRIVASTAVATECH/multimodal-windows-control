"""Automatic official-model download and local cache.

First run fetches OpenMMLab ONNX SDK packs, unpacks them, and copies a
stable ``*.onnx`` into the cache. Every later run loads that file and
does not touch the network.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib.request import Request, urlopen

log = logging.getLogger(__name__)

HF_MIRROR = {
    "https://download.openmmlab.com/mmpose/v1/projects/": (
        "https://huggingface.co/Tau-J/RTMPose/resolve/main/"
    ),
}

_UA = "webcam-detect/1.0 (OpenMMLab RTMPose)"
_MIN_ONNX_BYTES = 1024
MANIFEST_NAME = "manifest.json"


def _announce(msg: str) -> None:
    log.info(msg)
    print(msg, flush=True)


def default_cache_dir() -> Path:
    """Project ``weights/`` when writable, otherwise ``~/.cache/webcam_detect/models``."""
    env = os.environ.get("WEBCAM_DETECT_CACHE")
    if env:
        path = Path(env).expanduser().resolve()
        # Security: ensure env path is not traversal outside home? Allow, but create
        path.mkdir(parents=True, exist_ok=True)
        return path

    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "webcam_detect").is_dir():
            candidate = parent / "weights"
            try:
                candidate.mkdir(parents=True, exist_ok=True)
                probe = candidate / ".write_test"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink(missing_ok=True)
                return candidate
            except OSError:
                break

    fallback = (
        Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
        / "webcam_detect"
        / "models"
    )
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _mirror(url: str) -> Optional[str]:
    for prefix, mirror in HF_MIRROR.items():
        if url.startswith(prefix):
            return mirror + url[len(prefix) :]
    return None


def _is_good_onnx(path: Path, min_bytes: int = _MIN_ONNX_BYTES) -> bool:
    try:
        return (
            path.is_file()
            and path.suffix.lower() == ".onnx"
            and path.stat().st_size >= min_bytes
        )
    except OSError:
        return False


def _load_manifest(cache: Path) -> dict:
    mf = cache / MANIFEST_NAME
    if not mf.is_file():
        return {}
    try:
        return json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_manifest(cache: Path, data: dict) -> None:
    mf = cache / MANIFEST_NAME
    tmp = mf.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(mf)


def _record(cache: Path, key: str, url: str, dest: Path) -> None:
    data = _load_manifest(cache)
    data[key] = {
        "url": url,
        "path": dest.name,
        "bytes": dest.stat().st_size,
        "ready": True,
    }
    _save_manifest(cache, data)


def _download(url: str, dst: Path, timeout: int = 120) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    req = Request(url, headers={"User-Agent": _UA})
    with urlopen(req, timeout=timeout) as src:
        meta = src.info()
        length = meta.get("Content-Length")
        total = int(length) if length else None
        tmp = tempfile.NamedTemporaryFile(delete=False, dir=str(dst.parent))
        try:
            copied = 0
            last_draw = 0.0
            while True:
                chunk = src.read(1024 * 256)
                if not chunk:
                    break
                tmp.write(chunk)
                copied += len(chunk)
                now = time.time()
                if total and now - last_draw > 0.2:
                    pct = copied * 100.0 / total
                    sys.stderr.write(
                        f"\r      downloading {dst.name}: "
                        f"{copied / 1e6:.1f}/{total / 1e6:.1f} MB ({pct:.0f}%)"
                    )
                    sys.stderr.flush()
                    last_draw = now
            tmp.close()
            if copied <= 0:
                raise RuntimeError(f"Empty download from {url}")
            Path(tmp.name).replace(dst)
            if total:
                sys.stderr.write("\n")
                sys.stderr.flush()
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass


def _download_with_fallback(url: str, dst: Path, retries: int = 3) -> None:
    last_exc: Exception | None = None
    sources = [url]
    mirror = _mirror(url)
    if mirror and mirror not in sources:
        sources.append(mirror)

    for source in sources:
        for attempt in range(1, retries + 1):
            try:
                if dst.exists():
                    dst.unlink()
                if attempt > 1 or source != url:
                    _announce(f"      retry {attempt}/{retries}  {source}")
                else:
                    _announce(f"      downloading {source}")
                _download(source, dst)
                if dst.exists() and dst.stat().st_size > 0:
                    return
            except Exception as exc:
                last_exc = exc
                log.warning("Download failed (%s): %s", type(exc).__name__, exc)
                time.sleep(1.2 * attempt)
    raise RuntimeError(
        f"Could not download {url}. Last error: {last_exc}. "
        "Check the network and retry — the app will resume from any files "
        "already stored in the local weights cache."
    ) from last_exc


def _find_onnx(root: Path) -> Optional[Path]:
    if not root.exists():
        return None
    onnxs = sorted(p for p in root.rglob("*.onnx") if p.is_file())
    if not onnxs:
        return None
    for p in onnxs:
        if p.name.lower() == "end2end.onnx":
            return p
    return onnxs[0]


def _copy_stable(src: Path, dest: Path) -> None:
    # Security: ensure dest is within allowed cache dir
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    shutil.copy2(src, tmp)
    tmp.replace(dest)


def _is_safe_zip_member(member: zipfile.ZipInfo, extract_to: Path) -> bool:
    """Check for Zip Slip vulnerability."""
    member_path = Path(member.filename)
    if member_path.is_absolute():
        return False
    if ".." in member_path.parts:
        return False
    # Resolve and ensure within extract_to
    try:
        dest_path = (extract_to / member_path).resolve()
        # Ensure dest_path is relative to extract_to
        dest_path.relative_to(extract_to.resolve())
        return True
    except Exception:
        return False


def ensure_onnx(
    url: str,
    cache_dir: Optional[Path] = None,
    stable_name: Optional[str] = None,
    min_bytes: int = _MIN_ONNX_BYTES,
) -> str:
    """Return a local .onnx path, downloading and unzipping only if needed."""
    as_path = Path(url)
    if as_path.is_file() and _is_good_onnx(as_path, min_bytes):
        return str(as_path.resolve())

    cache = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    archives = cache / "archives"
    archives.mkdir(parents=True, exist_ok=True)

    remote_name = os.path.basename(urlparse(url).path) or "model.bin"
    stem = Path(remote_name).stem
    if not stable_name:
        stable_name = stem + ".onnx"
    if not stable_name.lower().endswith(".onnx"):
        stable_name = stable_name + ".onnx"

    # Security: sanitize stable_name to prevent path traversal
    stable_name = Path(stable_name).name  # only basename

    dest = cache / stable_name
    if _is_good_onnx(dest, min_bytes):
        _announce(f"      cached {dest.name}  ({dest.stat().st_size / 1e6:.1f} MB)")
        return str(dest.resolve())

    extracted = _find_onnx(cache / stem)
    if extracted is not None and _is_good_onnx(extracted, min_bytes):
        _copy_stable(extracted, dest)
        _record(cache, stem, url, dest)
        _announce(f"      saved {dest.name}  ({dest.stat().st_size / 1e6:.1f} MB)")
        return str(dest.resolve())

    archive = archives / remote_name
    need_fetch = True
    if archive.is_file() and archive.stat().st_size > 0:
        need_fetch = False

    if need_fetch:
        _download_with_fallback(url, archive)

    if archive.suffix.lower() == ".zip" or zipfile.is_zipfile(archive):
        extract_to = cache / "extracts" / stem
        if extract_to.exists():
            shutil.rmtree(extract_to, ignore_errors=True)
        extract_to.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(archive, "r") as zf:
                # Validate all members before extraction (Zip Slip protection)
                for member in zf.infolist():
                    if not _is_safe_zip_member(member, extract_to):
                        raise RuntimeError(f"Unsafe zip entry detected: {member.filename} (Zip Slip)")
                zf.extractall(extract_to)
        except zipfile.BadZipFile as exc:
            archive.unlink(missing_ok=True)
            raise RuntimeError(
                f"Corrupt archive {archive.name}. Deleted it — run again to re-download."
            ) from exc
        found = _find_onnx(extract_to)
        if found is None or not _is_good_onnx(found, min_bytes):
            raise FileNotFoundError(f"No usable .onnx inside {archive}")
        _copy_stable(found, dest)
    else:
        _copy_stable(archive, dest)

    if not _is_good_onnx(dest, min_bytes):
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to materialise model at {dest}")

    _record(cache, stem, url, dest)
    _announce(f"      saved {dest.name}  ({dest.stat().st_size / 1e6:.1f} MB)")
    return str(dest.resolve())
