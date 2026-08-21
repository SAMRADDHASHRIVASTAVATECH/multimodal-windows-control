"""Merge CV + audio + remote + PnP onto one SignalBus. Mapping engine is source-blind."""

from __future__ import annotations

from ..signals.bus import SignalBus
from .audio import AudioProvider
from .pnp import PnpProvider
from .remote import RemoteProvider


class InputHub:
    def __init__(self) -> None:
        self.audio = AudioProvider()
        self.remote = RemoteProvider()
        self.pnp = PnpProvider()
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self.audio.start()
        self.remote.start()
        self.pnp.start()
        self._started = True

    def stop(self) -> None:
        self.audio.stop()
        self.remote.stop()
        self.pnp.stop()
        self._started = False

    def merge(
        self,
        bus: SignalBus,
        audio: bool = True,
        remote: bool = True,
        pnp: bool = True,
    ) -> SignalBus:
        self.audio.enabled = bool(audio)
        self.remote.enabled = bool(remote)
        self.pnp.enabled = bool(pnp)
        if audio:
            self.audio.merge(bus)
        if remote:
            self.remote.merge(bus)
        if pnp:
            self.pnp.merge(bus)
        return bus
