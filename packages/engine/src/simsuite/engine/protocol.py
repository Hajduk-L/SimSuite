"""Protocol: phases of a simulation as data, always in metal (K, bar, ps, g/cm³), translation into LAMMPS commands."""
from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path

import numpy as np

from .. import config

BAR_PER_ATM = 1.01325
KCAL_PER_EV = 23.060548
GRAM_PER_CM3 = 0.602214076  # g/mol per Å³
NEEDS = {"minimize": (), "nve": (), "nvt": ("temp",), "npt": ("temp", "press"), "deform": ("temp", "density")}


@dataclass(frozen=True)
class Phase:
    type: str
    steps: int = 0
    temp: float | None = None
    press: float | None = None
    couple: str = "iso"
    density: float | None = None
    seed: int | None = None
    etol: float = 0.0
    ftol: float = 1e-3
    maxiter: int = 1000
    restraints: tuple[tuple[float, ...], ...] = ()
    k: float = 1.0
    r0: float = 1.54

    def __post_init__(self) -> None:
        object.__setattr__(self, "restraints", tuple((int(i), int(j), float(rest[0]) if rest else self.r0) for i, j, *rest in self.restraints))
        if self.type not in NEEDS:
            raise ValueError(f"phase {self.type!r} unknown, available: {list(NEEDS)}")
        missing = [k for k in NEEDS[self.type] + (("temp",) if self.seed is not None else ()) if getattr(self, k) is None]
        if missing:
            raise ValueError(f"phase {self.type}: missing {missing}")


@dataclass(frozen=True)
class Protocol:
    phases: tuple[Phase, ...]
    timestep: float = 0.0005
    thermo: int = 100
    dump_every: int = 100

    @classmethod
    def load(cls, path: Path) -> Protocol:
        data = config.load(path)
        return cls(phases=tuple(Phase(**p) for p in data.pop("phases")), **data)

    def commands(self, units: str, name: str, ids: np.ndarray | None = None) -> str:
        """LAMMPS commands of all phases in the units of the potential, intermediate state after each phase, ids = LAMMPS ID per cell index."""
        dt = self.timestep * (1000.0 if units == "real" else 1.0)
        text = (f"timestep {dt}\nthermo {self.thermo}\nthermo_style custom step temp pe ke etotal press vol density\n"
                f"dump traj all custom {self.dump_every} {name}.lammpstrj id type mass x y z\n\n")
        for i, phase in enumerate(self.phases):
            text += with_restraints(phase, units, ids, phase_commands(phase, units)) + f"write_data {name}_{i}_{phase.type}.data\n\n"
        return text + f"write_data {name}_out.data\n"


def with_restraints(p: Phase, units: str, ids: np.ndarray | None, text: str) -> str:
    """Harmonic pull per atom pair (i, j, start distance), the target distance moves to r0 during the phase, fix_modify energy yes for the minimization."""
    if not p.restraints:
        return text
    if ids is None:
        raise ValueError("restraints need the LAMMPS IDs of the cell atoms")
    k = p.k * (KCAL_PER_EV if units == "real" else 1.0)
    bonds = " ".join(f"bond {ids[i]} {ids[j]} {k} {k} {start} {p.r0}" for i, j, start in p.restraints)
    return f"fix pull all restrain {bonds}\nfix_modify pull energy yes\n" + text + "unfix pull\n"


def phase_commands(p: Phase, units: str) -> str:
    """Thermostat and barostat damp with 100 and 1000 time steps respectively, pressure and ftol in the units of the potential."""
    press = p.press / BAR_PER_ATM if units == "real" and p.press is not None else p.press
    text = f"velocity all create {p.temp} {p.seed} dist gaussian mom yes rot yes\n" if p.seed is not None else ""
    nvt = f"nvt temp {p.temp} {p.temp} $(100.0*dt)"
    if p.type == "minimize":
        return text + f"minimize {p.etol} {p.ftol * (KCAL_PER_EV if units == 'real' else 1.0)} {p.maxiter} {10 * p.maxiter}\n"
    if p.type == "deform":
        text += (f"variable edge equal (mass(all)/({p.density}*{GRAM_PER_CM3}))^(1.0/3.0)\n"
                 "fix shrink all deform 1 x final $(xlo) $(xlo+v_edge) y final $(ylo) $(ylo+v_edge) z final $(zlo) $(zlo+v_edge) remap x\n")
        return text + f"fix md all {nvt}\nrun {p.steps}\nunfix md\nunfix shrink\n"
    fix = {"nve": "nve", "nvt": nvt, "npt": f"npt temp {p.temp} {p.temp} $(100.0*dt) {p.couple} {press} {press} $(1000.0*dt)"}[p.type]
    return text + f"fix md all {fix}\nrun {p.steps}\nunfix md\n"
