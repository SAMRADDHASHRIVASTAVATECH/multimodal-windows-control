"""Temporal landmark smoother.

Combines:
  - 1€ filter (jitter vs lag)
  - confidence gating
  - jump rejection (one-frame outliers)
  - hold-last coasting when a part briefly disappears

Does not run on raw model output; the engine always goes through this.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .one_euro import OneEuro2D


@dataclass
class _Track:
    filters: list[OneEuro2D]
    xy: np.ndarray
    score: np.ndarray
    hold: int
    alive: bool
    confirm: np.ndarray  # last raw xy, for two-frame jump confirm


class LandmarkSmoother:
    def __init__(
        self,
        n: int,
        min_cutoff: float = 1.2,
        beta: float = 0.007,
        score_on: float = 0.35,
        score_off: float = 0.18,
        max_jump: float = 80.0,
        hold_frames: int = 8,
        jump_confirm: int = 2,
    ) -> None:
        self.n = n
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.score_on = score_on
        self.score_off = score_off
        self.max_jump = max_jump
        self.hold_frames = hold_frames
        self.jump_confirm = jump_confirm
        self._t: _Track | None = None

    def reset(self) -> None:
        self._t = None

    def _new(self, xy: np.ndarray, score: np.ndarray) -> _Track:
        filters = [OneEuro2D(self.min_cutoff, self.beta) for _ in range(self.n)]
        return _Track(
            filters=filters,
            xy=xy.copy(),
            score=score.copy(),
            hold=0,
            alive=True,
            confirm=xy.copy(),
        )

    def update(
        self, xy: np.ndarray | None, score: np.ndarray | None, dt: float, scale: float = 1.0
    ) -> tuple[np.ndarray | None, np.ndarray | None, bool]:
        """Returns (smoothed_xy, smoothed_score, coasting)."""
        if xy is None or score is None:
            if self._t is None:
                return None, None, False
            self._t.hold += 1
            if self._t.hold > self.hold_frames:
                self._t.alive = False
                return None, None, False
            decay = np.clip(self._t.score * 0.92, 0, 1)
            self._t.score = decay
            return self._t.xy.copy(), decay, True

        xy = np.asarray(xy, dtype=np.float32).reshape(self.n, 2)
        score = np.asarray(score, dtype=np.float32).reshape(self.n)

        if self._t is None:
            self._t = self._new(xy, score)
            # Prime filters.
            for i, f in enumerate(self._t.filters):
                f(float(xy[i, 0]), float(xy[i, 1]), dt)
            return self._t.xy.copy(), self._t.score.copy(), False

        jump_px = self.max_jump * max(scale, 0.4)
        out = self._t.xy.copy()
        out_s = self._t.score.copy()
        any_valid = False

        for i in range(self.n):
            s = float(score[i])
            if s < self.score_off:
                out_s[i] = max(out_s[i] * 0.85, 0.0)
                continue
            prev = self._t.xy[i]
            raw = xy[i]
            dist = float(np.linalg.norm(raw - prev))
            if dist > jump_px and s < 0.85:
                # Require two consecutive similar raw samples before accepting.
                conf_dist = float(np.linalg.norm(raw - self._t.confirm[i]))
                self._t.confirm[i] = raw
                if conf_dist > jump_px * 0.5:
                    out_s[i] = max(out_s[i] * 0.9, s * 0.5)
                    continue
            sx, sy = self._t.filters[i](float(raw[0]), float(raw[1]), dt)
            out[i] = (sx, sy)
            out_s[i] = 0.6 * out_s[i] + 0.4 * s if s >= self.score_on else max(out_s[i], s)
            any_valid = True

        if not any_valid:
            self._t.hold += 1
            if self._t.hold > self.hold_frames:
                self._t.alive = False
                return None, None, False
            return self._t.xy.copy(), self._t.score * 0.9, True

        self._t.xy = out
        self._t.score = out_s
        self._t.hold = 0
        self._t.alive = True
        return out.copy(), out_s.copy(), False
