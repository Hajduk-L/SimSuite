from itertools import product
from pathlib import Path

import numpy as np
import pytest

from simsuite.build import RDKitFragmentBuilder
from simsuite.build.spec import PolymerSpec
from simsuite.cell import Cell, CellDraft, Structure
from simsuite.engine import lammps_io, valence
from simsuite.engine.base import Potential
from simsuite.engine.lammps_binding import LammpsBinding, guarded
from simsuite.engine.lammps_engine import LammpsEngine
from simsuite.site import Node
from simsuite.engine.protocol import GRAM_PER_CM3, Phase, Protocol

pytest.importorskip("lammps")


class LJ(Potential, name="lj-test"):
    """Lennard-Jones in metal."""

    units = "metal"


class ReversedLJ(LammpsBinding, potential=LJ):
    """Writes the atoms in reverse, so that order is checked."""

    def prepare(self, cell, prefix):
        order = np.arange(len(cell.structure.elements))[::-1]
        s = cell.structure
        flipped = Structure(positions=s.positions[order], elements=s.elements[order], box=s.box, origin=s.origin, pbc=s.pbc)
        lammps_io.write_atomic(Cell(flipped, None, None, None), prefix.with_suffix(".data"))
        return f"units metal\natom_style atomic\nboundary p p p\nread_data {prefix}.data\npair_style lj/cut 8.0\npair_coeff * * 0.0104 3.4\n", order


@pytest.fixture
def gas() -> Cell:
    pos = np.array(list(product(range(3), repeat=3)), dtype=float) * 4.0 + 1.0
    with CellDraft() as d:
        d.structure = Structure(positions=pos, elements=["Ar"] * 26 + ["Ne"], box=np.eye(3) * 12.0, origin=np.zeros(3), pbc=[True] * 3)
        d.meta.input_hash, d.meta.seed, d.meta.spec, d.meta.recipe, d.meta.provenance = "h", 1, {}, {}, {}
    return d.cell


def test_run_keeps_order_and_links_parent(gas: Cell, tmp_path: Path) -> None:
    protocol = Protocol((Phase("minimize", ftol=1e-4), Phase("nvt", steps=20, temp=50.0, seed=3)), timestep=0.002)
    out = LammpsEngine(LJ()).run(gas, protocol, tmp_path / "md")
    moved = np.linalg.norm(out.unwrapped - gas.structure.positions, axis=1)
    assert moved.max() < 1.0 and out.structure.elements.tolist() == gas.structure.elements.tolist()
    assert out.structure.velocities is not None and np.abs(out.structure.velocities).sum() > 0
    assert out.meta.parent_id == gas.meta.cell_id and out.meta.run == f"local:{tmp_path / 'md'}"
    assert (tmp_path / "md" / "run_out.data").exists() and (tmp_path / "md" / "run.in").exists()
    with pytest.raises(FileExistsError):
        LammpsEngine(LJ()).run(gas, protocol, tmp_path / "md")
    assert LammpsEngine(LJ(), Node("compute-1")).run(gas, protocol, tmp_path / "md2").meta.run == f"compute-1:{tmp_path / 'md2'}"


def test_deform_reaches_density(gas: Cell, tmp_path: Path) -> None:
    out = LammpsEngine(LJ()).run(gas, Protocol((Phase("deform", steps=200, temp=50.0, density=0.3, seed=1),), timestep=0.002), tmp_path / "d")
    edge = (gas.structure.masses.sum() / (0.3 * GRAM_PER_CM3)) ** (1 / 3)
    assert np.allclose(np.diag(out.structure.box), edge, atol=1e-6)


def without(cell: Cell, atoms: list[int]) -> Cell:
    """Cell without the given atoms and their bonds, indices renumbered."""
    keep = np.setdiff1d(np.arange(len(cell.structure.elements)), atoms)
    new = -np.ones(len(cell.structure.elements), dtype=int)
    new[keep] = np.arange(len(keep))
    rows = np.isin(cell.topology.bonds, keep).all(1)
    with cell.edit() as d:
        d.structure.positions, d.structure.elements = cell.structure.positions[keep], cell.structure.elements[keep]
        d.topology.bonds, d.topology.bond_orders = new[cell.topology.bonds[rows]], cell.topology.bond_orders[rows]
        d.topology.monomer_ids, d.topology.head_tail = cell.topology.monomer_ids[keep], cell.topology.head_tail[keep]
    return d.cell


def test_valence_and_multiplicity() -> None:
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=2, chains=1, p_r=0.77, density=1.18)
    cell = RDKitFragmentBuilder(length=2).build(spec, seed=1)[0]
    assert valence.charge(cell) == 0 and valence.unpaired(cell) == 0 and valence.multiplicity(cell) == 1
    el, ht = cell.structure.elements, cell.topology.head_tail
    caps = {}
    for i, j in cell.topology.bonds.tolist():
        for heavy, h in ((i, j), (j, i)):
            if el[h] == "H" and ht[heavy] > 0:
                caps.setdefault(heavy, h)
    first, second = list(caps.values())[:2]
    assert valence.unpaired(without(cell, [first])) == 1 and valence.multiplicity(without(cell, [first])) == 2
    assert valence.unpaired(without(cell, [first, second])) == 2 and valence.multiplicity(without(cell, [first, second])) == 1


def test_velocities_carry_over(gas: Cell, tmp_path: Path) -> None:
    hot = LammpsEngine(LJ()).run(gas, Protocol((Phase("nvt", steps=50, temp=80.0, seed=2),), timestep=0.002), tmp_path / "a")
    again = LammpsEngine(LJ()).run(hot, Protocol((Phase("nve", steps=0),), timestep=0.002), tmp_path / "b")
    assert np.allclose(again.structure.velocities, hot.structure.velocities)


def pmma_pair() -> Cell:
    from simsuite.build import BiasedPacker
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=4, chains=2, p_r=0.77, density=1.18)
    return BiasedPacker().generate(spec, RDKitFragmentBuilder(length=2).build(spec, seed=1), seed=1)


def test_openff_to_rdkit_and_minimize(tmp_path: Path) -> None:
    from simsuite.engine.openff import to_rdkit
    cell = pmma_pair()
    mols, order = to_rdkit(cell)
    assert len(mols) == 4 and sorted(order.tolist()) == list(range(len(cell.structure.elements)))
    pytest.importorskip("openff.toolkit")
    from simsuite.engine import OpenFFPotential
    out = LammpsEngine(OpenFFPotential()).run(cell, Protocol((Phase("minimize", maxiter=200), Phase("nvt", steps=100, temp=300.0, seed=1))), tmp_path / "ff")
    assert np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1).max() < 1.8


def test_uma_minimize(tmp_path: Path) -> None:
    pytest.importorskip("fairchem.lammps")
    import os
    from simsuite.engine import UMAPotential
    cell = pmma_pair()
    out = LammpsEngine(UMAPotential(model=os.environ.get("SIMSUITE_TEST_UMA_MODEL", UMAPotential.model), device=os.environ.get("SIMSUITE_TEST_DEVICE", "cpu"))).run(cell, Protocol((Phase("minimize", maxiter=100),)), tmp_path / "uma")
    assert np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1).max() < 1.8
    assert np.abs(out.unwrapped - cell.unwrapped).max() > 1e-3


def test_dpa4_header(tmp_path: Path) -> None:
    from simsuite.engine import DPA4Potential
    cell = pmma_pair()
    header, order = LammpsBinding.of(DPA4Potential(model=tmp_path / "dpa4.pt2", plugin="libdeepmd_lmp.so")).prepare(cell, tmp_path / "run")
    assert header.startswith("plugin load libdeepmd_lmp.so\nunits metal\n")
    assert f"pair_style deepmd {tmp_path / 'dpa4.pt2'} charge_spin 0 1\n" in header and header.endswith("pair_coeff * * C H O\n")
    assert (tmp_path / "run.data").exists() and order.tolist() == list(range(len(cell.structure.elements)))


def test_dpa4_minimize(tmp_path: Path) -> None:
    import os
    if not (model := os.environ.get("SIMSUITE_TEST_DPA4_MODEL")):
        pytest.skip("SIMSUITE_TEST_DPA4_MODEL (frozen .pt2) not set")
    from simsuite.engine import DPA4Potential
    from simsuite.engine.lammps_binding import default_plugin
    cell = pmma_pair()
    potential = DPA4Potential(model=Path(model), plugin=os.environ.get("SIMSUITE_TEST_DPA4_PLUGIN"))
    assert potential.plugin or default_plugin()
    out = LammpsEngine(potential).run(cell, Protocol((Phase("minimize", maxiter=100),)), tmp_path / "dpa4")
    assert np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1).max() < 1.8
    assert np.abs(out.unwrapped - cell.unwrapped).max() > 1e-3


class Crash(LJ, name="crash-test"):
    """LJ whose binding adds a failing fix external callback."""


class Crashing(ReversedLJ, potential=Crash):
    """fix external with a callback that raises: the engine must report it instead of running on without forces."""

    def attach(self, lmp, cell):
        def boom(*args):
            raise ValueError("GPU zu alt")
        lmp.command("fix ext all external pf/callback 1 1")
        lmp.set_fix_external_callback("ext", guarded(lmp, boom), lmp)


def test_callback_errors_are_raised(gas: Cell, tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Callback") as info:
        LammpsEngine(Crash()).run(gas, Protocol((Phase("nve", steps=5),), timestep=0.002), tmp_path / "c")
    assert isinstance(info.value.__cause__, ValueError)


def test_restraint_pulls_pair_together(gas: Cell, tmp_path: Path) -> None:
    protocol = Protocol((Phase("minimize", restraints=[(0, 26), (1, 25)], k=20.0, r0=3.8, maxiter=2000, ftol=1e-6), Phase("minimize", maxiter=10)), timestep=0.002)
    out = LammpsEngine(LJ()).run(gas, protocol, tmp_path / "pull")
    def mic(c: Cell) -> float:
        d = c.structure.positions[26] - c.structure.positions[0]
        return float(np.linalg.norm(d - np.rint(d / 12.0) * 12.0))
    assert abs(mic(out) - 3.8) < 0.3 and mic(gas) > 6.0
    with pytest.raises(ValueError, match="IDs"):
        Protocol((Phase("minimize", restraints=[(0, 1)]),)).commands("metal", "x")


def test_restraint_ramps_from_start_distance(gas: Cell, tmp_path: Path) -> None:
    d = gas.structure.positions[26] - gas.structure.positions[0]
    start = float(np.linalg.norm(d - np.rint(d / 12.0) * 12.0))
    pull = Phase("nvt", steps=3000, temp=5.0, seed=1, restraints=[(0, 26, start)], k=1.0, r0=3.8)
    assert pull.restraints == ((0, 26, start),) and Phase("minimize", restraints=[(0, 26)]).restraints == ((0, 26, 1.54),)
    assert f"bond 27 1 1.0 1.0 {start} 3.8" in Protocol((pull,)).commands("metal", "x", np.arange(27)[::-1] + 1)
    out = LammpsEngine(LJ()).run(gas, Protocol((pull, Phase("minimize", maxiter=50)), timestep=0.002), tmp_path / "ramp")
    e = out.structure.positions[26] - out.structure.positions[0]
    assert abs(float(np.linalg.norm(e - np.rint(e / 12.0) * 12.0)) - 3.8) < 0.4
