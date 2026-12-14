import importlib.metadata
from abc import ABC
from dataclasses import dataclass
from pathlib import Path

import pytest

from simsuite import registry
from simsuite.registry import Registered


class Engine(Registered, ABC):
    pass


@dataclass
class FakeEngine(Engine, name="fake"):
    binary: Path
    threads: int = 1


@dataclass(frozen=True)
class Files:
    url: str
    folder: Path


class Stage(Registered, ABC):
    pass


@dataclass
class SimulationStage(Stage, name="simulation"):
    engine: Engine
    engines: list[Engine]
    t_max: float | None = None
    files: Files | None = None


def test_register_and_available() -> None:
    assert Engine.available() == ["device", "fake"]
    assert Stage.available() == ["simulation"]
    with pytest.raises(TypeError):
        class Twice(Engine, name="fake"):
            pass


def test_create_converts_nested_and_keeps_config() -> None:
    cfg = {"type": "simulation", "engine": {"type": "fake", "binary": "lmp"}, "engines": [{"type": "fake", "binary": "x"}], "t_max": 650}
    stage = Stage.create(cfg)
    assert isinstance(stage.engine.binary, Path) and stage.t_max == 650.0 and isinstance(stage.t_max, float)
    assert stage.config == {"type": "simulation", "engine": {"type": "fake", "binary": Path("lmp"), "threads": 1},
                            "engines": [{"type": "fake", "binary": Path("x"), "threads": 1}], "t_max": 650.0, "files": None}
    assert FakeEngine(Path("lmp")).config is None
    stage = Stage.create({**cfg, "files": {"url": "https://files.example.org", "folder": "simsuite/blobs"}})
    assert stage.files == Files("https://files.example.org", Path("simsuite/blobs"))
    assert stage.config["files"] == {"url": "https://files.example.org", "folder": Path("simsuite/blobs")}


@dataclass
class DeviceEngine(Engine, name="device"):
    binary: Path
    device: str = "cpu"
    local = ("device",)


def test_local_arguments_filled_and_kept_out_of_config() -> None:
    cfg = {"type": "simulation", "engine": {"type": "device", "binary": "lmp"}, "engines": [{"type": "device", "binary": "x", "device": "cpu"}]}
    stage = Stage.create(cfg, {"device": "cuda", "binary": "ignored"})
    assert stage.engine.device == "cuda" and stage.engine.binary == Path("lmp") and stage.engines[0].device == "cpu"
    assert stage.config["engine"] == {"type": "device", "binary": Path("lmp")} == Stage.create(cfg).config["engine"]
    assert stage.config["engines"] == [{"type": "device", "binary": Path("x")}]


def test_create_errors() -> None:
    with pytest.raises(KeyError, match="fake"):
        Engine.create({"type": "simulation"})
    with pytest.raises(TypeError, match="threads"):
        Engine.create({"type": "fake", "binary": "lmp", "threads": "viele"})
    with pytest.raises(TypeError):
        Engine.create({"type": "fake", "binray": "lmp"})


def test_version() -> None:
    assert Engine.version() == "0.1.0"


def test_plugins_from_entry_points(monkeypatch: pytest.MonkeyPatch) -> None:
    """A foreign package registers specializations through the group simsuite.plugins without SimSuite knowing it."""
    class Entry:
        def load(self) -> None:
            class PluginEngine(Engine, name="plugin"):
                pass

    monkeypatch.setattr(importlib.metadata, "entry_points", lambda group: [Entry()] if group == registry.PLUGINS else [])
    registry.load_plugins.cache_clear()
    try:
        assert Engine.available() == ["device", "fake", "plugin"]
    finally:
        Engine.registry.pop("plugin")
        registry.load_plugins.cache_clear()
