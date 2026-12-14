"""Persistence: saving and loading cells, lazy loading of single fields."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ..registry import Registered

if TYPE_CHECKING:
    from .cell import Cell, ReadableCell


class FieldSource(ABC):
    @abstractmethod
    def keys(self) -> set[str]: ...

    @abstractmethod
    def load(self, field: str) -> np.ndarray: ...

    @abstractmethod
    def shape(self, field: str) -> tuple[int, ...]: ...


class CellStore(Registered, ABC):
    @abstractmethod
    def save(self, cell: ReadableCell, path: Path) -> Path: ...

    @abstractmethod
    def load(self, path: Path) -> Cell: ...
