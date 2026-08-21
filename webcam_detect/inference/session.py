"""ONNX Runtime session helper.

Windows RTX 2050: DirectML GPU (no CUDA 13 toolkit).
Linux / CUDA-toolkit PCs: CUDA EP.
CPU is last resort only.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Sequence

import numpy as np

from .download import ensure_onnx
from .gpu import GpuInfo, cuda_toolkit_ok, detect_gpu

log = logging.getLogger(__name__)

_GPU_MARKERS = ("CUDA", "Tensorrt", "Dml", "DML")


def _ort():
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise ImportError(
            "onnxruntime is required. On Windows use: pip install onnxruntime-directml"
        ) from exc
    return ort


def available_providers() -> list[str]:
    return list(_ort().get_available_providers())


def _is_gpu_provider(name: str) -> bool:
    return any(m.lower() in name.lower() for m in ("cuda", "tensorrt", "dml"))


def pick_providers(
    device: str = "auto",
    prefer_tensorrt: bool = False,
    trt_cache_dir: str | None = None,
    gpu: GpuInfo | None = None,
) -> list:
    """GPU first. Skip CUDA if the toolkit DLLs are missing (avoids CPU fallback)."""
    ort = _ort()
    have = set(ort.get_available_providers())
    gpu = gpu or detect_gpu()
    device_id = int(gpu.device_id) if gpu.available else 0
    providers: list = []

    want_gpu = device not in ("cpu",)
    want_trt = prefer_tensorrt or device in ("tensorrt", "trt")
    want_dml = device in ("auto", "gpu", "cuda", "directml", "dml", "default") or want_gpu

    if want_gpu and want_trt and "TensorrtExecutionProvider" in have and gpu.cuda_usable:
        cache = trt_cache_dir or os.path.join(
            os.path.expanduser("~"), ".cache", "webcam_detect", "trt"
        )
        Path(cache).mkdir(parents=True, exist_ok=True)
        providers.append(
            (
                "TensorrtExecutionProvider",
                {
                    "device_id": device_id,
                    "trt_fp16_enable": True,
                    "trt_engine_cache_enable": True,
                    "trt_engine_cache_path": cache,
                    "trt_max_workspace_size": 1 << 30,
                },
            )
        )

    if want_gpu and "CUDAExecutionProvider" in have and cuda_toolkit_ok():
        providers.append(
            (
                "CUDAExecutionProvider",
                {
                    "device_id": device_id,
                    "arena_extend_strategy": "kSameAsRequested",
                    "cudnn_conv_algo_search": "HEURISTIC",
                    "do_copy_in_default_stream": True,
                },
            )
        )

    if want_dml and "DmlExecutionProvider" in have:
        providers.append(("DmlExecutionProvider", {"device_id": device_id}))

    providers.append("CPUExecutionProvider")

    gpu_names = {
        (p[0] if isinstance(p, tuple) else p)
        for p in providers
        if _is_gpu_provider(p[0] if isinstance(p, tuple) else p)
    }
    if want_gpu and gpu.available and not gpu_names:
        if device == "auto":
            log.warning(
                "NVIDIA GPU %s detected but no GPU EP loaded. Falling back to CPU. "
                "Install onnxruntime-directml (Windows) or onnxruntime-gpu (Linux) for GPU.",
                gpu.name or "NVIDIA",
            )
        else:
            raise RuntimeError(
                "NVIDIA GPU detected ({name}) but no working GPU execution provider "
                "is loaded.\n"
                "Windows (recommended, no CUDA toolkit):\n"
                "  pip uninstall -y onnxruntime onnxruntime-gpu\n"
                "  pip install onnxruntime-directml\n"
                "Then double-click run.bat again.".format(name=gpu.name or "NVIDIA")
            )
    if gpu_names:
        log.info("GPU providers: %s", sorted(gpu_names))
    return providers


class OrtSession:
    def __init__(
        self,
        onnx_url: str,
        providers: Sequence | None = None,
        device: str = "auto",
        prefer_tensorrt: bool = False,
        gpu: GpuInfo | None = None,
    ) -> None:
        ort = _ort()
        path = ensure_onnx(onnx_url)
        log.info("Using local model file %s", path)
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.enable_mem_pattern = True
        gpu = gpu or detect_gpu()
        on_gpu = device not in ("cpu",) and gpu.available
        so.intra_op_num_threads = 1 if on_gpu else 0
        so.inter_op_num_threads = 1
        if providers is None:
            providers = pick_providers(
                device=device, prefer_tensorrt=prefer_tensorrt, gpu=gpu
            )
        self.session = ort.InferenceSession(
            path, sess_options=so, providers=list(providers)
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]
        self.path = path
        used = self.session.get_providers()
        self.active = used[0] if used else "CPUExecutionProvider"
        log.info("Loaded %s  providers=%s", os.path.basename(path), used)
        if on_gpu and not _is_gpu_provider(self.active):
            if device == "auto":
                log.warning(
                    "GPU requested but session fell back to %s. Continuing on CPU.",
                    self.active,
                )
            else:
                raise RuntimeError(
                    f"ONNX Runtime loaded {self.active} even though a GPU was requested. "
                    "On Windows install DirectML:\n"
                    "  pip uninstall -y onnxruntime onnxruntime-gpu\n"
                    "  pip install onnxruntime-directml"
                )

    def run(self, chw: np.ndarray) -> list[np.ndarray]:
        if chw.ndim == 3:
            chw = chw[None, ...]
        chw = np.ascontiguousarray(chw, dtype=np.float32)
        return self.session.run(self.output_names, {self.input_name: chw})

    @property
    def providers(self) -> list[str]:
        return self.session.get_providers()
