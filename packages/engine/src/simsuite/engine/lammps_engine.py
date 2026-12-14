"""LammpsEngine: LAMMPS through the Python module, all phases of a protocol in one instance (adapted from an earlier UMA project)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

import numpy as np

from ..cell import Cell
from ..site import Node
from . import lammps_io
from .base import Engine, Potential
from .lammps_binding import LammpsBinding
from .protocol import Protocol


@dataclass
class LammpsEngine(Engine, name="lammps"):
    package = "lammps"
    local: ClassVar[tuple[str, ...]] = ("node",)
    potential: Potential
    node: Node = field(default_factory=Node)                         # node running the engine, only its name goes into meta.run

    def run(self, cell: Cell, protocol: Protocol, workdir: Path) -> Cell:
        from lammps import lammps

        self.potential.check(cell)
        binding = LammpsBinding.of(self.potential)
        workdir = Path(workdir).resolve()
        workdir.mkdir(parents=True)
        prefix = workdir / "run"
        header, order = binding.prepare(cell, prefix)
        header = "atom_modify map yes sort 0 0\n" + header
        ids = np.empty(len(order), dtype=np.int64)
        ids[order] = np.arange(1, len(order) + 1)
        body = protocol.commands(self.potential.units, str(prefix), ids)
        prefix.with_suffix(".in").write_text(header + body)
        lmp = lammps(cmdargs=["-nocite", "-log", f"{prefix}.log", "-screen", "none"])
        try:
            lmp.commands_string(header)
            if cell.structure.velocities is not None:
                lammps_io.inject_velocities(lmp, cell.structure.velocities, order, self.potential.units)
            binding.attach(lmp, cell)
            lmp.commands_string(body)
            if (error := getattr(lmp, "callback_error", None)) is not None:
                raise RuntimeError(f"Callback of the potential failed in {workdir}") from error
            state = lammps_io.extract(lmp, order, self.potential.units)
        finally:
            lmp.close()
        with cell.edit() as draft:
            for key, value in state.items():
                setattr(draft.structure, key, value)
            draft.meta.run = f"{self.node.name}:{workdir}"
        return draft.cell
