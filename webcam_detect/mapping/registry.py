"""Live capability registry — core catalog + plugins. Engine never hardcodes blocks."""

from __future__ import annotations

from typing import Callable

from .types import BlockDef

Adapter = Callable[..., str]


class CapabilityRegistry:
    def __init__(self) -> None:
        self._blocks: dict[str, BlockDef] = {}
        self._core: set[str] = set()
        self._source: dict[str, str] = {}  # id -> core | plugin | extension
        self._loaded_core = False

    def load_core(self, blocks: tuple[BlockDef, ...] | list[BlockDef]) -> None:
        for b in blocks:
            self._blocks[b.id] = b
            self._core.add(b.id)
            self._source[b.id] = "core"
        self._loaded_core = True

    def register(self, block: BlockDef, source: str = "plugin") -> BlockDef:
        self._blocks[block.id] = block
        self._source[block.id] = source
        return block

    def get(self, bid: str) -> BlockDef | None:
        self._ensure()
        return self._blocks.get(bid)

    def all(self) -> list[BlockDef]:
        self._ensure()
        return list(self._blocks.values())

    def source_of(self, bid: str) -> str:
        return self._source.get(bid, "")

    def search(self, query: str = "", category: str | None = None, group: str | None = None) -> list[BlockDef]:
        q = query.strip().lower()
        out: list[BlockDef] = []
        for b in self.all():
            if category and b.category != category:
                continue
            if group and b.group != group:
                continue
            blob = " ".join([b.title, b.group, b.description, b.id, *b.tags]).lower()
            if q and q not in blob:
                continue
            out.append(b)
        return out

    def _ensure(self) -> None:
        if self._loaded_core:
            return
        from .catalog import CATALOG

        self.load_core(CATALOG)


registry = CapabilityRegistry()
