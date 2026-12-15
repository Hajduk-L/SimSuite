"""Engine-neutral Potential root and per-engine bindings, runs without LAMMPS."""
from abc import ABC

import numpy as np
import pytest

from simsuite.cell import Cell, CellDraft, Structure, hashing
from simsuite.engine import Binding, DPA4Potential, Engine, LammpsBinding, OpenFFPotential, Potential, UMAPotential
from simsuite.engine.lammps_binding import DPA4Lammps, OpenFFLammps, UMALammps

# input_hash of {"spec": {}, "recipe": engine.config, "seed": 1, "versions": {"simsuite": "0.1.0"}} before the split,
# uma changed on purpose: device is a local argument of the node and no longer part of the recipe, default model uma-s-1p2p1
HASHES = {"uma": ({"type": "uma", "device": "cuda"}, "75a8b2a3b82dee8554f120215cb563e142c00dd76d702a71240aedda8964e1a4"),
          "openff": ({"type": "openff"}, "7331cadcf70d1f618729bb877d79dea4f3f6e3a623812279248e0f48f15365ea"),
          "dpa4": ({"type": "dpa4", "model": "m.pt2"}, "1618adf358b42d77b1fac0ddce48fa9e334c5ae10ad73851c75aa450258e19c9")}


@pytest.mark.parametrize("name", sorted(HASHES))
def test_registry_names_and_input_hash_unchanged(name: str) -> None:
    potential, expected = HASHES[name]
    engine = Engine.create({"type": "lammps", "potential": potential})
    assert engine.potential.name == name and engine.config["potential"]["type"] == name
    assert hashing.input_hash({}, engine.config, 1, {"simsuite": "0.1.0"}) == expected


class Tuned(UMAPotential, name="uma-tuned-test"):
    """A potential derived from UMA, without its own binding."""


class Bare(Potential, name="bare-test"):
    units = "metal"


class OtherBinding(Binding, ABC):
    """Binding root of a second engine."""


class UMAOther(OtherBinding, potential=UMAPotential):
    pass


def test_binding_lookup() -> None:
    pairs = ((OpenFFPotential(), OpenFFLammps), (UMAPotential(), UMALammps), (DPA4Potential(model="m.pt2"), DPA4Lammps))
    for potential, binding in pairs:
        found = LammpsBinding.of(potential)
        assert type(found) is binding and found.potential is potential
    assert type(LammpsBinding.of(Tuned())) is UMALammps and type(OtherBinding.of(Tuned())) is UMAOther
    with pytest.raises(KeyError, match="Bare"):
        LammpsBinding.of(Bare())
    with pytest.raises(KeyError, match="OtherBinding"):
        OtherBinding.of(OpenFFPotential())
    assert not hasattr(Binding, "bindings") and LammpsBinding.bindings is not OtherBinding.bindings


def test_check_cell_groups() -> None:
    with CellDraft() as d:
        d.structure = Structure(positions=np.zeros((1, 3)), elements=["Ar"], box=np.eye(3) * 5.0, origin=np.zeros(3), pbc=[True] * 3)
        d.meta.input_hash, d.meta.seed, d.meta.spec, d.meta.recipe, d.meta.provenance = "h", 1, {}, {}, {}
    cell: Cell = d.cell
    UMAPotential().check(cell)
    assert OpenFFPotential.groups == ("structure", "topology") and UMAPotential.groups == ("structure",)
    with pytest.raises(ValueError, match="topology"):
        OpenFFPotential().check(cell)


def test_uma_predictor_per_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    """merge_mole fixes the predictor to one composition: reuse it for the same cell, load a new one after the atom count changes."""
    import sys
    import types
    from simsuite.build import BiasedPacker, RDKitFragmentBuilder, groups
    from simsuite.build.rewire import connect
    from simsuite.build.spec import PolymerSpec
    from simsuite.engine.uma import predictor
    monkeypatch.setitem(sys.modules, "fairchem.core", types.SimpleNamespace(pretrained_mlip=types.SimpleNamespace(get_predict_unit=lambda *a, **kw: object())))
    monkeypatch.setitem(sys.modules, "fairchem.lammps.lammps_fc", types.SimpleNamespace(FIX_EXT_ID="ext", FIX_EXTERNAL_CMD="", FixExternalCallback=lambda **kw: None))
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=4, chains=2, p_r=0.77, density=1.18)
    cell = BiasedPacker().generate(spec, RDKitFragmentBuilder(length=2).build(spec, seed=1), seed=1)
    heads, tails = groups.ends(cell)
    joined = connect(cell, [(int(next(t for t in tails if cell.molecule_ids[t] != cell.molecule_ids[heads[0]])), int(heads[0]))])[0]
    lmp, loaded = types.SimpleNamespace(command=lambda c: None, set_fix_external_callback=lambda *a: None), []
    predictor.cache_clear()
    for c in (cell, cell, joined):
        UMALammps(UMAPotential(device="cpu")).attach(lmp, c)
        loaded.append(lmp._predictor)
    predictor.cache_clear()
    assert loaded[0] is loaded[1] and loaded[2] is not loaded[0]
