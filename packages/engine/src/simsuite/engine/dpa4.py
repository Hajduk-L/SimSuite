"""DPA4Potential: DeePMD-kit (3.2 or later, PyTorch) with a frozen .pt2, units metal. LAMMPS binding in lammps_binding.py."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from .base import Potential


@dataclass
class DPA4Potential(Potential, name="dpa4"):
    """model is the .pt2 frozen on the compute node, plugin defaults to the plugin of the installed deepmd, otherwise none."""

    package: ClassVar[str] = "deepmd-kit"
    units: ClassVar[str] = "metal"
    model: Path
    plugin: str | None = None
    charge_spin: bool = True
