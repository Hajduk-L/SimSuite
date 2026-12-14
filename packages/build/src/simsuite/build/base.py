"""Roots of cell building and creation of new cells with full provenance."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ..cell import Cell, CellDraft, Structure, Topology
from ..cell import hashing
from ..registry import Registered
from .spec import PolymerSpec

if TYPE_CHECKING:
    from .groups import Frame


class FragmentBuilder(Registered, ABC):
    package = "simsuite-build"

    @abstractmethod
    def build(self, spec: PolymerSpec, seed: int) -> list[Cell]: ...


class Generator(Registered, ABC):
    package = "simsuite-build"

    @abstractmethod
    def generate(self, spec: PolymerSpec, fragments: list[Cell], seed: int) -> Cell: ...


class Transformer(Registered, ABC):
    """Everything after creation (D2): Cell -> Cell, run data in workdir."""

    package = "simsuite-build"

    @abstractmethod
    def apply(self, cell: Cell, workdir: Path) -> Cell: ...


class Motif(Registered, ABC):
    package = "simsuite-build"

    @abstractmethod
    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray: ...

    @abstractmethod
    def place(self, frame: Frame, target: int, local: np.ndarray, own: Frame, rng: np.random.Generator) -> np.ndarray | None:
        """Placement of the new fragment in which one of its esters forms the motif with ester target, None if that is not possible."""


def new_cell(structure: Structure, topology: Topology, spec: PolymerSpec, tool: Registered, seed: int) -> Cell:
    """New cell without parent cell, Meta from spec, configuration and version of the tool and seed."""
    recipe = tool.config or {"type": tool.name}
    versions = {"simsuite": Registered.version(), tool.package: tool.version()}
    with CellDraft() as draft:
        draft.structure, draft.topology = structure, topology
        draft.meta.input_hash = hashing.input_hash(asdict(spec), recipe, seed, versions)
        draft.meta.seed, draft.meta.spec, draft.meta.recipe, draft.meta.provenance = seed, asdict(spec), recipe, versions
    return draft.cell
