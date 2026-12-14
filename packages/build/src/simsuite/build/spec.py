"""PolymerSpec: declarative description of a polymer (F1)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PolymerSpec:
    name: str
    monomer: str
    units: int
    chains: int
    p_r: float
    end_groups: tuple[str, str] = ("[H]", "[H]")
    density: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "end_groups", tuple(self.end_groups))
        if self.monomer.count("[*]") != 2:
            raise ValueError(f"monomer {self.monomer!r} needs exactly two [*], first = head")
        if not 0 <= self.p_r <= 1 or self.units < 1 or self.chains < 1 or self.density <= 0:
            raise ValueError(f"{self.name}: p_r in [0, 1], units and chains from 1, density positive")
        if self.end_groups != ("[H]", "[H]"):
            raise ValueError(f"{self.name}: only end groups [H] for now")
