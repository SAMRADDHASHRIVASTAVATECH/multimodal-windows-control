"""First-run model bootstrap. Downloads once, then always loads the cache."""

from __future__ import annotations

from pathlib import Path
from ..inference.download import default_cache_dir, ensure_onnx, _announce
from .registry import ModelSpec, Preset, resolve_preset


def iter_specs(preset: Preset, include_optional: bool = True) -> list[tuple[str, ModelSpec]]:
    items = [
        ("person", preset.person),
        ("wholebody", preset.wholebody),
        ("face", preset.face),
        ("hand", preset.hand),
    ]
    if include_optional and preset.hand_det is not None and preset.run_hand_det:
        items.append(("hand_det", preset.hand_det))
    return items


def prepare_preset(
    preset: str | Preset,
    cache_dir: Path | None = None,
    include_optional: bool = True,
) -> dict[str, str]:
    """Make sure every model for ``preset`` is on disk and return local paths.

    Missing files are downloaded from official OpenMMLab URLs (Hugging Face
    mirror on failure). Files already in the cache are reused as-is.
    """
    if isinstance(preset, str):
        preset = resolve_preset(preset)
    cache = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    cache.mkdir(parents=True, exist_ok=True)

    specs = iter_specs(preset, include_optional=include_optional)
    _announce("")
    _announce("=" * 62)
    _announce(f"Webcam Detect — models for preset '{preset.name}'")
    _announce(f"Local cache: {cache}")
    _announce("First run downloads official ONNX packs; later runs load them.")
    _announce("=" * 62)

    paths: dict[str, str] = {}
    n = len(specs)
    for i, (key, spec) in enumerate(specs, 1):
        _announce(f"[{i}/{n}] {spec.kind:<10}  {spec.name}")
        paths[key] = ensure_onnx(
            spec.url,
            cache_dir=cache,
            stable_name=f"{spec.name}.onnx",
        )
    _announce("All required models are ready on disk.")
    _announce("")
    return paths


def cached_path(spec: ModelSpec, cache_dir: Path | None = None) -> Path | None:
    cache = Path(cache_dir) if cache_dir is not None else default_cache_dir()
    dest = cache / f"{spec.name}.onnx"
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    return None
