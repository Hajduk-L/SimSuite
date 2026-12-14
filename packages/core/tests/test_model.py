import numpy as np
import pytest
from cellhelpers import MemorySource

from simsuite.cell import hashing, model


def test_lazy_loads_once_and_checks_hash() -> None:
    a = np.arange(6.0).reshape(2, 3)
    src = MemorySource({"structure/positions": a})
    lazy = model.Lazy(src, "structure/positions", hashing.field_hash("structure/positions", a))
    assert lazy.shape == (2, 3) and src.loads == []
    assert np.array_equal(lazy.get(), a) and lazy.get() is lazy.get() and src.loads == ["structure/positions"]
    assert not lazy.get().flags.writeable
    with pytest.raises(ValueError, match="Hash"):
        model.Lazy(src, "structure/positions", "falsch").get()


def test_group_resolves_lazy_and_walk_build_roundtrip(butane: dict) -> None:
    s = butane["structure"]
    values = {k: v for k, v, _ in model.walk_group(s, "structure") if v is not None}
    src = MemorySource({k: np.asarray(v) for k, v in values.items()})
    lazy = {k: model.Lazy(src, k, hashing.field_hash(k, np.asarray(v))) for k, v in values.items()}
    rebuilt = model.build(model.Structure, "structure", lazy)
    assert rebuilt.velocities is None and src.loads == []
    assert rebuilt.elements.tolist() == ["C"] * 4 and src.loads == ["structure/elements"]
    assert np.allclose(rebuilt.masses, 12.011) and not rebuilt.masses.flags.writeable


def test_forcefield_terms_walk_and_build() -> None:
    term = model.ForceFieldTerm(style="harmonic", atoms=np.array([[0, 1]]), type_ids=np.array([0]), coeffs=np.array([[300.0, 1.5]]))
    ff = model.ForceFieldParams(name="gaff2", atom_types=np.array(["c3", "c3"]), charges=np.zeros(2), terms={"bond": term}, special_bonds=np.zeros((2, 3)))
    values = {k: v for k, v, _ in model.walk_group(ff, "forcefield")}
    assert "forcefield/terms/bond/coeffs" in values and values["forcefield/name"] == "gaff2"
    rebuilt = model.build(model.ForceFieldParams, "forcefield", values)
    assert rebuilt.terms["bond"].style == "harmonic"


def test_meta_rules() -> None:
    base = dict(format_version=1, cell_id="x", field_hashes={}, parent_id=None, input_hash="h", seed=1, spec={}, recipe={}, provenance={}, created="t")
    assert model.Meta(**base, status="rejected", reason=["density"]).reason == ["density"]
    with pytest.raises(ValueError, match="reason"):
        model.Meta(**base, status="rejected")
    with pytest.raises(ValueError, match="status"):
        model.Meta(**base, status="maybe")
    with pytest.raises(ValueError, match="seed"):
        model.Meta(**{**base, "seed": None})
