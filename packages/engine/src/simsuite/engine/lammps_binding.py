"""LAMMPS bindings: how LammpsEngine runs each Potential (header, index order, optional callback)."""
from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from ..cell import ReadableCell
from . import lammps_io, valence
from .base import Binding
from .dpa4 import DPA4Potential
from .openff import OpenFFPotential, to_rdkit
from .uma import UMAPotential, predictor


def guarded(lmp: Any, callback: Callable) -> Callable:
    """Callback for fix external: ctypes swallows exceptions, so the first one is stored in lmp.callback_error."""
    def call(*args: Any) -> Any:
        try:
            return callback(*args)
        except BaseException as error:
            if getattr(lmp, "callback_error", None) is None:
                lmp.callback_error = error
    return call


class LammpsBinding(Binding, ABC):
    """Binding root of LammpsEngine."""

    @abstractmethod
    def prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, np.ndarray]:
        """Writes the data file, returns the LAMMPS header and the cell index per LAMMPS ID."""

    def attach(self, lmp: Any, cell: ReadableCell) -> None:
        """Callback after the header, e.g. fix external for UMA."""


class OpenFFLammps(LammpsBinding, potential=OpenFFPotential):
    """Sage without constraints, NAGL charges, export through Interchange, units real."""

    def prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, np.ndarray]:
        from openff.toolkit import ForceField, Molecule, Topology
        from openff.units import unit

        mols, order = to_rdkit(cell)
        molecules = [Molecule.from_rdkit(m, allow_undefined_stereo=True, hydrogens_are_explicit=True) for m in mols]
        for molecule in molecules:
            molecule.assign_partial_charges(self.potential.charges)
        topology = Topology.from_molecules(molecules)
        topology.box_vectors = cell.structure.box * unit.angstrom
        unique = [m for i, m in enumerate(molecules) if not any(m.is_isomorphic_with(u) for u in molecules[:i])]
        interchange = ForceField(self.potential.force_field).create_interchange(topology, charge_from_molecules=unique)
        interchange.positions = (cell.unwrapped[order] - cell.structure.origin) * unit.angstrom
        interchange.to_lammps(str(prefix))
        return Path(f"{prefix}_pointenergy.in").read_text().replace("run 0\n", ""), order


class UMALammps(LammpsBinding, potential=UMAPotential):
    """fairchem through fix external (fairchem-lammps), units metal, no pair_style."""

    def prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, np.ndarray]:
        lammps_io.write_atomic(cell, prefix.with_suffix(".data"))
        return f"units metal\natom_style atomic\nboundary p p p\nread_data {prefix}.data\n", np.arange(len(cell.structure.elements))

    def attach(self, lmp: Any, cell: ReadableCell) -> None:
        """Charge and spin from the topology, an even number of unpaired electrons counts as singlet."""
        from fairchem.lammps.lammps_fc import FIX_EXT_ID, FIX_EXTERNAL_CMD, FixExternalCallback

        p, charge, spin = self.potential, valence.charge(cell), valence.multiplicity(cell)
        composition = (tuple(sorted(Counter(cell.structure.elements.tolist()).items())), charge, spin)
        lmp._predictor, lmp._task_name = predictor(p.model, p.device, composition), p.task
        lmp.command(FIX_EXTERNAL_CMD)
        callback = FixExternalCallback(charge=charge, spin=spin)
        lmp.set_fix_external_callback(FIX_EXT_ID, guarded(lmp, callback), lmp)


class DPA4Lammps(LammpsBinding, potential=DPA4Potential):
    """pair_style deepmd with the frozen .pt2, plugin without value is the plugin of the installed deepmd-kit."""

    def prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, np.ndarray]:
        p = self.potential
        lammps_io.write_atomic(cell, prefix.with_suffix(".data"))
        elements = " ".join(sorted(set(cell.structure.elements.tolist())))
        extra = f" charge_spin {valence.charge(cell)} {valence.multiplicity(cell)}" if p.charge_spin else ""
        plugin = p.plugin or default_plugin()
        header = (f"plugin load {plugin}\n" if plugin else "") + "units metal\natom_style atomic\nboundary p p p\n"
        header += f"read_data {prefix}.data\npair_style deepmd {Path(p.model).resolve()}{extra}\npair_coeff * * {elements}\n"
        return header, np.arange(len(cell.structure.elements))


def default_plugin() -> str | None:
    """deepmd/lib/libdeepmd_lmpplugin.so of the installed deepmd-kit, None without deepmd or without plugin."""
    spec = importlib.util.find_spec("deepmd")
    path = Path(spec.origin).parent / "lib" / "libdeepmd_lmpplugin.so" if spec and spec.origin else None
    return str(path) if path and path.exists() else None
