"""1€ filter (Casiez et al.) — low lag at high speed, strong jitter cut at rest."""

from __future__ import annotations

import math


class LowPass:
    def __init__(self) -> None:
        self.hat = 0.0
        self.initialized = False

    def __call__(self, x: float, alpha: float) -> float:
        if not self.initialized:
            self.hat = x
            self.initialized = True
            return x
        self.hat = alpha * x + (1.0 - alpha) * self.hat
        return self.hat

    def reset(self) -> None:
        self.initialized = False


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2.0 * math.pi * max(cutoff, 1e-6))
    return 1.0 / (1.0 + tau / max(dt, 1e-6))


class OneEuroFilter:
    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        dcutoff: float = 1.0,
    ) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.dcutoff = dcutoff
        self._x = LowPass()
        self._dx = LowPass()
        self._last = 0.0

    def reset(self) -> None:
        self._x.reset()
        self._dx.reset()

    def __call__(self, x: float, dt: float) -> float:
        if not self._x.initialized:
            self._x(x, 1.0)
            self._dx(0.0, 1.0)
            self._last = x
            return x
        dx = (x - self._last) / max(dt, 1e-6)
        edx = self._dx(dx, _alpha(self.dcutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        self._last = x
        return self._x(x, _alpha(cutoff, dt))


class OneEuro2D:
    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.007) -> None:
        self.fx = OneEuroFilter(min_cutoff, beta)
        self.fy = OneEuroFilter(min_cutoff, beta)

    def reset(self) -> None:
        self.fx.reset()
        self.fy.reset()

    def __call__(self, x: float, y: float, dt: float) -> tuple[float, float]:
        return self.fx(x, dt), self.fy(y, dt)
