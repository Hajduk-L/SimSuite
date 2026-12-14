from pathlib import Path

import pytest

from simsuite import config


def test_load_and_override(tmp_path: Path) -> None:
    path = tmp_path / "recipe.yaml"
    path.write_text("generator: {initial_density: 0.1}\nstages:\n  - {type: gaff2}\n  - {type: simulation, t_max: 600}\n")
    cfg = config.load(path)
    new = config.override(cfg, ["generator.initial_density=0.4", "stages.1.t_max=650", "stages.0.name=x"])
    assert new["generator"]["initial_density"] == 0.4 and new["stages"][1]["t_max"] == 650 and new["stages"][0]["name"] == "x"
    assert cfg["stages"][1]["t_max"] == 600
    path.write_text(config.dump(new))
    assert config.load(path) == new
    with pytest.raises(KeyError):
        config.override(cfg, ["missing.value=1"])
