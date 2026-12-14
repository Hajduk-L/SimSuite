from pathlib import Path

import pytest

from simsuite.engine.protocol import Phase, Protocol, phase_commands


def test_phase_rules() -> None:
    with pytest.raises(ValueError, match="temp"):
        Phase("nvt", steps=10)
    with pytest.raises(ValueError, match="unknown"):
        Phase("anneal")
    with pytest.raises(ValueError, match="density"):
        Phase("deform", steps=10, temp=300.0)


def test_units_and_commands(tmp_path: Path) -> None:
    path = tmp_path / "compress.yaml"
    path.write_text("timestep: 0.0005\nphases:\n  - {type: minimize, ftol: 1.0e-3}\n  - {type: npt, steps: 100, temp: 300.0, press: 1.01325, seed: 4}\n"
                    "  - {type: deform, steps: 50, temp: 300.0, density: 1.18}\n")
    protocol = Protocol.load(path)
    real, metal = protocol.commands("real", "run"), protocol.commands("metal", "run")
    assert "timestep 0.5\n" in real and "timestep 0.0005\n" in metal
    assert "npt temp 300.0 300.0 $(100.0*dt) iso 1.0 1.0" in real and "iso 1.01325 1.01325" in metal
    assert "minimize 0.0 0.023060548" in real and "velocity all create 300.0 4" in metal
    assert "write_data run_2_deform.data" in metal and metal.endswith("write_data run_out.data\n")
    assert "fix shrink all deform" in phase_commands(protocol.phases[2], "metal")
