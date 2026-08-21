"""SIMCC decode used by official RTMPose / RTMW ONNX exports."""

from __future__ import annotations

import numpy as np


def get_simcc_maximum(
    simcc_x: np.ndarray, simcc_y: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Locations and scores from SimCC x/y maps.

    simcc_x: (N, K, Wx) or (K, Wx)
    simcc_y: (N, K, Wy) or (K, Wy)
    returns locs (N, K, 2), vals (N, K)
    """
    if simcc_x.ndim == 2:
        simcc_x = simcc_x[None, ...]
        simcc_y = simcc_y[None, ...]
    n, k, _ = simcc_x.shape
    sx = simcc_x.reshape(n * k, -1)
    sy = simcc_y.reshape(n * k, -1)
    x_locs = np.argmax(sx, axis=1)
    y_locs = np.argmax(sy, axis=1)
    locs = np.stack((x_locs, y_locs), axis=-1).astype(np.float32)
    max_x = np.amax(sx, axis=1)
    max_y = np.amax(sy, axis=1)
    vals = 0.5 * (max_x + max_y)
    locs[vals <= 0.0] = -1
    return locs.reshape(n, k, 2), vals.reshape(n, k)
