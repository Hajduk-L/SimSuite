from pathlib import Path

import numpy as np
import pytest
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from simsuite.build import BiasedPacker, Motif, ProximityRewirer, RDKitFragmentBuilder, groups
from simsuite.build.rewire import connect, contacts, length
from simsuite.build.groups import Frame, minimum_image
from simsuite.build.spec import PolymerSpec
from simsuite.cell import Cell
from simsuite.engine import Engine, Phase, Protocol, valence


class Snap(Engine, name="snap-test"):
    """Stand-in engine: on every pull places the head part so that the new bond is 1.54 Å long."""

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        pull = [(i, j) for i, j, _ in protocol.phases[0].restraints]
        pos, n = cell.unwrapped.copy(), len(cell.structure.elements)
        bonds = [b for b in cell.topology.bonds.tolist() if tuple(b) not in pull]
        labels = connected_components(coo_matrix((np.ones(len(bonds)), tuple(np.array(bonds).T)), shape=(n, n)), directed=False)[1]
        for i, j in pull:
            u = (pos[j] - pos[i]) / np.linalg.norm(pos[j] - pos[i])
            pos[labels == labels[j]] += pos[i] + 1.54 * u - pos[j]
        with cell.edit() as d:
            d.structure.positions, d.structure.image_flags = pos, None
        return d.cell


class Stuck(Engine, name="stuck-test"):
    """Stand-in engine with which no bond forms."""

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        return cell


class Everything(Motif, name="everything-test"):
    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        return np.ones(len(pairs))

    def place(self, frame, target, local, own, rng):
        return None


def packed(p_r: float = 0.77) -> Cell:
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=6, chains=2, p_r=p_r, density=1.18)
    return BiasedPacker(bias=0.0).generate(spec, RDKitFragmentBuilder(length=2).build(spec, seed=1), seed=2)


def test_rewire_builds_target_chains(tmp_path: Path) -> None:
    cell = packed()
    out = ProximityRewirer(Snap(), cutoff=4.0, step=4.0, max_cutoff=24.0, min_contact=0.0).apply(cell, tmp_path)
    mol, pos, unit = out.molecule_ids, groups.chain_position(out), out.topology.monomer_ids
    assert len(np.unique(mol)) == 2 and len(out.structure.elements) == len(cell.structure.elements) - 8
    for m in np.unique(mol):
        assert sorted(set(pos[mol == m].tolist())) == list(range(len(np.unique(unit[mol == m]))))
    assert len(np.unique(unit)) == 12
    assert valence.unpaired(out) == 0 and (out.topology.head_tail == 1).sum() == 12
    lengths = np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1)
    assert lengths.max() < 2.0 and out.meta.parent_id is not None


def test_failed_bonds_are_locked_and_cell_kept(tmp_path: Path) -> None:
    cell = packed()
    out = ProximityRewirer(Stuck(), cutoff=30.0, max_cutoff=30.0, max_cycles=10).apply(cell, tmp_path)
    assert out.meta.cell_id == cell.meta.cell_id


def test_junction_dyads_follow_p_r() -> None:
    cell = packed(p_r=1.0)
    signs, unit = groups.stereo(cell, ends=True), cell.topology.monomer_ids
    pairs = ProximityRewirer(Stuck()).candidates(cell, 30.0, set(), np.random.default_rng(0))
    assert pairs and all(signs[unit[t]] != signs[unit[h]] for t, h in pairs)


def test_zipper_pairs_block_short_separation() -> None:
    cell = packed()
    rng = np.random.default_rng(0)
    assert not ProximityRewirer(Stuck(), motifs=[Everything()], weights=[1.0], min_separation=100).candidates(cell, 30.0, set(), rng)
    assert ProximityRewirer(Stuck(), motifs=[Everything()], weights=[1.0], min_separation=0).candidates(cell, 30.0, set(), rng)


def test_rewire_with_real_potential(tmp_path: Path) -> None:
    """On a GPU node: SIMSUITE_TEST_REWIRE=uma (with SIMSUITE_TEST_DEVICE) or dpa4 (with SIMSUITE_TEST_DPA4_MODEL).
    With SIMSUITE_TEST_COMPRESS=<g/cm³> (and SIMSUITE_TEST_COMPRESS_STEPS) compress first, then rewire."""
    import os
    if not (kind := os.environ.get("SIMSUITE_TEST_REWIRE")):
        pytest.skip("SIMSUITE_TEST_REWIRE not set")
    from simsuite.engine import DPA4Potential, LammpsEngine, UMAPotential
    potential = UMAPotential(model=os.environ.get("SIMSUITE_TEST_UMA_MODEL", UMAPotential.model), device=os.environ.get("SIMSUITE_TEST_DEVICE", "cpu")) if kind == "uma" else DPA4Potential(model=Path(os.environ["SIMSUITE_TEST_DPA4_MODEL"]))
    cell, engine = packed(), LammpsEngine(potential)
    if density := os.environ.get("SIMSUITE_TEST_COMPRESS"):
        steps = int(os.environ.get("SIMSUITE_TEST_COMPRESS_STEPS", "10000"))
        cell = engine.run(cell, Protocol((Phase("minimize", maxiter=200), Phase("deform", steps=steps, temp=300.0, density=float(density), seed=1),
                                          Phase("minimize", maxiter=200))), tmp_path / "compress")
        heads, tails = groups.ends(cell)
        d = np.linalg.norm(minimum_image(cell.structure.positions[heads][None] - cell.structure.positions[tails][:, None], cell.structure.box), axis=2)
        print(f"\ncompressed to {density} g/cm³, pairs below 6 Å: {(d < 6.0).sum()} of {d.size}")
    out = ProximityRewirer(engine, step=1.0, max_cycles=30).apply(cell, tmp_path / "rewire")
    lengths = np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1)
    assert np.allclose(lengths, [length(out, b) for b in out.topology.bonds.tolist()], atol=1e-6)
    cycles = sorted(p.name for p in (tmp_path / "rewire").iterdir()) if (tmp_path / "rewire").exists() else []
    print(f"\n{kind}: molecules {len(np.unique(cell.molecule_ids))} -> {len(np.unique(out.molecule_ids))}, "
          f"cycles {len(cycles)}, longest bond {lengths.max():.2f} Å, unpaired {valence.unpaired(out)}, workdir {tmp_path}")
    assert len(np.unique(out.molecule_ids)) < len(np.unique(cell.molecule_ids))
    assert lengths.max() < 2.0 and valence.unpaired(out) == 0 and len(contacts(out, 1.8)) == 0


def test_connect_keeps_chains_whole_across_the_boundary() -> None:
    cell = packed()
    pairs = ProximityRewirer(Stuck()).candidates(cell, 30.0, set(), np.random.default_rng(3))
    trial, bonds = connect(cell, pairs)
    for b in trial.topology.bonds.tolist():
        assert abs(np.linalg.norm(trial.unwrapped[b[1]] - trial.unwrapped[b[0]]) - length(trial, b)) < 1e-6
    assert any(length(trial, b) > 4.0 for b in bonds)


def test_contacts_reject_overlaps(tmp_path: Path) -> None:
    cell = packed()
    assert len(contacts(cell, 1.8)) == 0
    rewirer = ProximityRewirer(Snap())
    pairs = rewirer.candidates(cell, 24.0, set(), np.random.default_rng(0))
    out, failed = rewirer.attempt(cell, pairs, 1, tmp_path / "a")
    assert out is None and failed == pairs
    with cell.edit() as d:
        pos = cell.structure.positions.copy()
        pos[cell.molecule_ids == 1] = pos[cell.molecule_ids == 0][: (cell.molecule_ids == 1).sum()] + 0.3
        d.structure.positions = pos
    assert len(contacts(d.cell, 1.8)) > 0


class FirstFails(Snap, name="first-fails-test"):
    """Like Snap, but in both runs of the first attempt (pull, bond) the first pair stays open."""

    calls = 0

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        FirstFails.calls += 1
        if FirstFails.calls > 2:
            return super().run(cell, protocol, workdir)
        first, *rest = protocol.phases[0].restraints
        phase = type("Phase", (), {"restraints": rest})()
        return super().run(cell, type("Protocol", (), {"phases": [phase]})(), workdir)


def test_failed_pairs_are_retried_without_them(tmp_path: Path) -> None:
    cell, FirstFails.calls = packed(), 0
    out = ProximityRewirer(FirstFails(), cutoff=24.0, max_cutoff=24.0, max_cycles=1, min_contact=0.0).apply(cell, tmp_path)
    assert FirstFails.calls == 4
    assert len(np.unique(cell.molecule_ids)) - len(np.unique(out.molecule_ids)) == 2


class Recorder(Snap, name="recorder-test"):
    """Like Snap, records folder, atom count and target distances of every run."""

    runs: list = []

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        Recorder.runs.append((workdir.name, len(cell.structure.elements), [p.r0 for p in protocol.phases if p.restraints]))
        return super().run(cell, protocol, workdir)


def test_pull_with_caps_before_bonding(tmp_path: Path) -> None:
    cell, Recorder.runs = packed(), []
    ProximityRewirer(Recorder(), cutoff=24.0, max_cutoff=24.0, max_cycles=1, min_contact=0.0).apply(cell, tmp_path)
    (pull, n_pull, r_pull), (bond, n_bond, r_bond) = Recorder.runs
    assert (pull, bond) == ("pull", "bond") and r_pull == [3.0] and r_bond == [1.54, 1.54]
    assert n_pull == len(cell.structure.elements) and n_bond < n_pull


def test_lost_draw_is_redrawn(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """If the draw rejects all pairs at max_cutoff, apply does not stop but draws again."""
    cell, draws, real = packed(), [], ProximityRewirer.candidates

    def first_lost(self: ProximityRewirer, *args) -> list[tuple[int, int]]:
        draws.append(1)
        return [] if len(draws) == 1 else real(self, *args)

    monkeypatch.setattr(ProximityRewirer, "candidates", first_lost)
    out = ProximityRewirer(Snap(), cutoff=24.0, max_cutoff=24.0, max_cycles=2, min_contact=0.0).apply(cell, tmp_path)
    assert len(draws) == 2 and len(np.unique(out.molecule_ids)) < len(np.unique(cell.molecule_ids))
