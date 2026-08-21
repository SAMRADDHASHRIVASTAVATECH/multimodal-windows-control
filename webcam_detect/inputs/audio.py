"""Microphone → standardized AUD.* signals. No speech model (keywords are an extension)."""

from __future__ import annotations

import math
import threading
import time
from typing import Any

import numpy as np

from ..signals.bus import SignalBus


class AudioProvider:
    def __init__(self) -> None:
        self.enabled = True
        self._lock = threading.Lock()
        self._rms = 0.0
        self._peak = 0.0
        self._ok = False
        self._stop = False
        self._thread: threading.Thread | None = None
        self._prev_rms = 0.0
        self._backend = "none"

    def start(self) -> None:
        if self._thread:
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True, name="audio-in")
        self._thread.start()

    def stop(self) -> None:
        self._stop = True

    def backend(self) -> str:
        return self._backend

    def _run(self) -> None:
        try:
            import sounddevice as sd  # type: ignore
        except Exception:
            self._backend = "none"
            self._ok = False
            return
        self._backend = "sounddevice"
        self._ok = True

        def cb(indata, frames, time_info, status):  # noqa: ARG001
            if not self.enabled:
                return
            x = np.asarray(indata, dtype=np.float32).reshape(-1)
            if x.size == 0:
                return
            rms = float(np.sqrt(np.mean(x * x)))
            peak = float(np.max(np.abs(x)))
            with self._lock:
                self._rms = rms
                self._peak = peak

        try:
            with sd.InputStream(channels=1, samplerate=16000, blocksize=1024, callback=cb):
                while not self._stop:
                    time.sleep(0.05)
        except Exception:
            self._ok = False
            self._backend = "none"

    def merge(self, bus: SignalBus) -> None:
        with self._lock:
            rms = self._rms
            peak = self._peak
            ok = self._ok and self.enabled
        vol = float(min(1.0, rms * 8.0))
        pk = float(min(1.0, peak))
        sound = vol > 0.08
        silence = vol < 0.04
        onset = vol > self._prev_rms + 0.12
        self._prev_rms = vol
        voice = vol > 0.12  # energy only — not ASR
        # Crude 3-band from volume (no FFT if we only have rms). Use peak vs rms as brightness.
        brightness = 0.0 if vol < 1e-6 else min(1.0, pk / max(vol, 1e-4) / 8.0)
        low, mid, high = vol * (1 - brightness), vol * 0.5, vol * brightness
        vis = bool(ok)
        conf = 1.0 if ok else 0.0

        def put(sid, title, kind, value):
            bus.set(sid, title, kind, value, conf, vis)

        put("AUD.SOUND", "Sound detected", "bool", sound and ok)
        put("AUD.SILENCE", "Silence", "bool", silence if ok else True)
        put("AUD.VOLUME", "Volume", "float", vol if ok else 0.0)
        put("AUD.LOUDNESS", "Loudness", "float", min(1.0, vol * 1.4) if ok else 0.0)
        put("AUD.PEAK", "Peak", "float", pk if ok else 0.0)
        put("AUD.ONSET", "Audio onset", "bool", onset and ok)
        put("AUD.VOICE", "Voice activity", "bool", voice and ok)
        put("AUD.FREQ.LOW", "Low frequency energy", "float", low if ok else 0.0)
        put("AUD.FREQ.MID", "Mid frequency energy", "float", mid if ok else 0.0)
        put("AUD.FREQ.HIGH", "High frequency energy", "float", high if ok else 0.0)
        put("AUD.READY", "Microphone ready", "bool", ok)
