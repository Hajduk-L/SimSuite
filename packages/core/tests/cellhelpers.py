"""Shared test helpers of all sub-packages, loaded as a plugin (-p cellhelpers in the root pyproject.toml)."""
import numpy as np
import pytest

from simsuite.cell import model
from simsuite.cell.cell import Cell, CellDraft


class MemorySource:
    """FieldSource in memory, counts loads."""

    def __init__(self, data: dict[str, np.ndarray]) -> None:
        self.data, self.loads = data, []

    def keys(self) -> set[str]:
        return set(self.data)

    def load(self, field: str) -> np.ndarray:
        self.loads.append(field)
        return self.data[field].copy()

    def shape(self, field: str) -> tuple[int, ...]:
        return self.data[field].shape


@pytest.fixture
def butane() -> dict:
    """Butane chain across the periodic boundary, values as lists as if from a tool."""
    return {
        "structure": model.Structure(positions=[[9.0, 5, 5], [0.0, 5, 5], [1.0, 5, 5], [2.0, 5, 5]], elements=["C"] * 4,
                                     box=np.diag([10.0] * 3), origin=[0, 0, 0], pbc=[1, 1, 1]),
        "topology": model.Topology(bonds=[[0, 1], [1, 2], [2, 3]], bond_orders=[1, 1, 1]),
        "meta": {"input_hash": "abc", "seed": 42, "spec": {"n": 4}, "recipe": {"type": "test"}, "provenance": {"simsuite": "0.1.0"}},
    }


def new_cell(butane: dict) -> Cell:
    with CellDraft() as draft:
        draft.structure, draft.topology = butane["structure"], butane["topology"]
        for k, v in butane["meta"].items():
            setattr(draft.meta, k, v)
    return draft.cell
