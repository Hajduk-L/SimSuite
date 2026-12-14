import pytest

from simsuite.build.spec import PolymerSpec

PMMA = dict(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=10, chains=2, p_r=0.77, density=1.18)


def test_spec_rules() -> None:
    assert PolymerSpec(**PMMA, end_groups=["[H]", "[H]"]).end_groups == ("[H]", "[H]")
    for bad in ({"monomer": "CC(C)C(=O)OC"}, {"p_r": 1.5}, {"units": 0}, {"end_groups": ("[H]", "C")}):
        with pytest.raises(ValueError):
            PolymerSpec(**PMMA | bad)
