"""Detect the NVIDIA GPU and pick a runtime that actually runs on it.

Windows note: latest ``onnxruntime-gpu`` needs CUDA 13 + cuDNN 9 DLLs
(``cublasLt64_13.dll``). Most laptops (including RTX 2050) do not have
that toolkit. DirectML uses the same GPU through the Game Ready driver
with no CUDA install.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

log = logging.getLogger(__name__)


@dataclass
class GpuInfo:
    available: bool
    name: str
    vram_mb: int
    device_id: int
    driver: str
    cuda_ep: bool
    cuda_usable: bool
    dml_ep: bool
    ort_device: str
    source: str

    def summary(self) -> str:
        if not self.available:
            return "GPU: none detected — CPU only"
        vram = f"{self.vram_mb} MB" if self.vram_mb else "VRAM unknown"
        if self.cuda_usable:
            ep = "CUDA ready"
        elif self.dml_ep:
            ep = "DirectML ready (GPU via Windows)"
        elif self.cuda_ep and not self.cuda_usable:
            ep = "CUDA listed but toolkit DLLs missing → will use DirectML"
        else:
            ep = "GPU found, installing DirectML runtime"
        return f"GPU: {self.name}  ({vram}, id={self.device_id})  {ep}"


def cuda_toolkit_ok() -> bool:
    """True only if the CUDA math DLLs ORT needs can actually load."""
    if os.name != "nt":
        try:
            import onnxruntime as ort

            return "CUDAExecutionProvider" in ort.get_available_providers()
        except Exception:
            return False
    import ctypes

    for dll in (
        "cublasLt64_12.dll",
        "cublasLt64_11.dll",
        "cublasLt64_13.dll",
        "cublas64_12.dll",
        "cublas64_11.dll",
        "cudart64_12.dll",
        "cudart64_110.dll",
    ):
        try:
            ctypes.WinDLL(dll)
            return True
        except OSError:
            continue
    return False


def _ort_status() -> tuple[bool, bool, str]:
    """(cuda_listed, dml_listed, ort_device)."""
    try:
        import onnxruntime as ort
    except ImportError:
        return False, False, "missing"
    have = list(ort.get_available_providers())
    cuda = "CUDAExecutionProvider" in have or "TensorrtExecutionProvider" in have
    dml = "DmlExecutionProvider" in have
    try:
        dev = str(ort.get_device())
    except Exception:
        dev = "unknown"
    return cuda, dml, dev


def _nvidia_smi() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return []
    try:
        proc = subprocess.run(
            [
                exe,
                "--query-gpu=index,name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    gpus = []
    for line in proc.stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        try:
            idx = int(parts[0])
        except ValueError:
            continue
        try:
            vram = int(float(parts[2]))
        except ValueError:
            vram = 0
        gpus.append(
            {
                "index": idx,
                "name": parts[1],
                "vram_mb": vram,
                "driver": parts[3] if len(parts) > 3 else "",
            }
        )
    return gpus


def detect_gpu() -> GpuInfo:
    cuda_ep, dml_ep, ort_dev = _ort_status()
    cuda_ok = bool(cuda_ep and cuda_toolkit_ok())
    smi = _nvidia_smi()
    if smi:
        g = smi[0]
        return GpuInfo(
            available=True,
            name=g["name"],
            vram_mb=int(g["vram_mb"]),
            device_id=int(g["index"]),
            driver=str(g.get("driver") or ""),
            cuda_ep=cuda_ep,
            cuda_usable=cuda_ok,
            dml_ep=dml_ep,
            ort_device=ort_dev,
            source="nvidia-smi",
        )
    if cuda_ok or dml_ep or ort_dev.upper() == "GPU":
        return GpuInfo(
            available=True,
            name="GPU",
            vram_mb=0,
            device_id=0,
            driver="",
            cuda_ep=cuda_ep,
            cuda_usable=cuda_ok,
            dml_ep=dml_ep,
            ort_device=ort_dev,
            source="onnxruntime",
        )
    return GpuInfo(
        available=False,
        name="",
        vram_mb=0,
        device_id=0,
        driver="",
        cuda_ep=False,
        cuda_usable=False,
        dml_ep=False,
        ort_device=ort_dev,
        source="none",
    )


def needed_ort_wheel() -> str:
    """Pip package that will actually run on this machine's GPU.

    ``directml`` — Windows GPU, no CUDA toolkit (correct for this RTX 2050).
    ``cuda``     — Linux / machines with CUDA 12+ toolkit installed.
    ``cpu``      — no NVIDIA GPU.
    """
    info = detect_gpu()
    if not info.available:
        return "cpu"
    if os.name == "nt":
        if info.cuda_usable:
            return "cuda"
        return "directml"
    return "cuda"


def apply_gpu_env(info: GpuInfo) -> None:
    if not info.available:
        return
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", str(info.device_id))
    os.environ.setdefault("CUDA_MODULE_LOADING", "LAZY")
    os.environ.setdefault("OMP_NUM_THREADS", "1")


def resolve_device(requested: str = "auto", info: GpuInfo | None = None) -> tuple[str, bool]:
    info = info or detect_gpu()
    req = (requested or "auto").strip().lower()
    if req in ("auto", "gpu", "default", ""):
        return ("cuda" if info.available else "cpu"), False
    if req in ("tensorrt", "trt"):
        return "cuda", True
    if req in ("directml", "dml"):
        return "directml", False
    if req == "cpu":
        return "cpu", False
    if req == "cuda":
        return "cuda", False
    return ("cuda" if info.available else "cpu"), False


def announce_gpu(info: GpuInfo) -> None:
    line = info.summary()
    log.info(line)
    print()
    print("=" * 62)
    print(line)
    if info.available:
        if info.cuda_usable:
            print("Inference device: CUDA GPU  (not CPU)")
        elif info.dml_ep or os.name == "nt":
            print("Inference device: DirectML GPU  (RTX via Windows, not CPU)")
            print("CUDA 13 toolkit is not installed — DirectML is the working GPU path.")
        else:
            print("Inference device: GPU")
        if info.vram_mb and info.vram_mb <= 4600:
            print("VRAM ≤ 4.6 GB → using the balanced 4 GB preset settings.")
    else:
        print("Inference device: CPU  (no NVIDIA GPU found)")
    print("=" * 62)
    print()


def ensure_gpu_runtime(info: GpuInfo | None = None) -> GpuInfo:
    """Install a GPU ORT wheel that can actually load on this PC."""
    info = info or detect_gpu()
    if not info.available:
        return info
    if info.cuda_usable or info.dml_ep:
        return info

    wheel = needed_ort_wheel()
    pkg = {
        "directml": "onnxruntime-directml",
        "cuda": "onnxruntime-gpu",
        "cpu": "onnxruntime",
    }[wheel]
    print(f"[gpu] Installing {pkg} so the RTX runs on the GPU...")
    import subprocess as sp

    uninstall = [
        sys.executable,
        "-m",
        "pip",
        "uninstall",
        "-y",
        "onnxruntime",
        "onnxruntime-gpu",
        "onnxruntime-directml",
    ]
    install = [sys.executable, "-m", "pip", "install", pkg]
    try:
        sp.run(uninstall, check=False)
        r = sp.run(install, check=False)
        if r.returncode != 0:
            print(f"[gpu] Could not install {pkg}.")
            return detect_gpu()
    except Exception as exc:
        print(f"[gpu] Auto-install failed: {exc}")
        return detect_gpu()
    print("[gpu] Installed. If CUDA/DirectML still missing, close this window and click run.bat again.")
    return detect_gpu()
