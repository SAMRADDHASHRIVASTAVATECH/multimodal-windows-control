"""Display mirroring only. Detection coordinates stay in camera space.

The preview is flipped like a bathroom mirror. Landmark *labels* stay
anatomical (person's left remains left). We flip the pixels of an already
drawn overlay so we never swap left/right in the data.
"""

from __future__ import annotations

import cv2
import numpy as np


def mirror_x(x: float, width: int) -> float:
    return float(width - 1) - float(x)


def mirror_preview(bgr: np.ndarray) -> np.ndarray:
    return cv2.flip(bgr, 1)
