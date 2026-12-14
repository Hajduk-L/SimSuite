"""Site: loading from site.yaml and .env, registered nodes, services with resolved nodes, transports direct and ssh."""
import os
import socket
import subprocess
from abc import ABC
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from simsuite import site
from simsuite.registry import Registered
from simsuite.site import Direct, Node, Site, Ssh

SITE = """
node: {name: compute-1, settings: {device: cuda, models: /srv/models, threads: 8}}
hub: {name: data-1, address: data.example.org, transport: {type: ssh, user: suite}}
services:
  store: {type: files, path: /srv/blobs, node: data-1}
"""


class Store(Registered, ABC):
    pass


@dataclass
class FileStore(Store, name="files"):
    path: str
    node: Node = field(default_factory=Node)


@pytest.fixture
def loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Site:
    (tmp_path / "site.yaml").write_text(SITE)
    (tmp_path / ".env").write_text("# Zugang\nSIMSUITE_TEST_SECRET='geheim'\n")
    monkeypatch.delenv("SIMSUITE_TEST_SECRET", raising=False)
    monkeypatch.setenv("SIMSUITE_SITE", str(tmp_path / "site.yaml"))
    yield Site.load()
    os.environ.pop("SIMSUITE_TEST_SECRET", None)


def test_load(loaded: Site) -> None:
    assert loaded.node == Node("compute-1", settings={"device": "cuda", "models": "/srv/models", "threads": 8})
    assert loaded.hub.address == "data.example.org" and loaded.hub.transport.user == "suite" and loaded.members == []
    assert os.environ["SIMSUITE_TEST_SECRET"] == "geheim"


def test_peer_only_registered(loaded: Site) -> None:
    assert loaded.peer("data-1") is loaded.hub and loaded.peer("compute-1") is loaded.node
    with pytest.raises(KeyError, match="data-2"):
        loaded.peer("data-2")


def test_service_resolves_node(loaded: Site) -> None:
    store = loaded.service("store", Store)
    assert store.node is loaded.hub and store.path == "/srv/blobs"
    assert store.config["node"]["address"] == "data.example.org" and store.config["node"]["transport"]["type"] == "ssh"
    with pytest.raises(KeyError, match="repository"):
        loaded.service("repository", Store)


@dataclass
class Tool(Store, name="tool"):
    model: Path
    threads: int = 1
    device: str = "cpu"
    node: Node = field(default_factory=Node)
    local = ("device", "node")


def test_expand(loaded: Site) -> None:
    assert loaded.expand("${node.models}/dpa4.pt2") == "/srv/models/dpa4.pt2" and loaded.expand("${node.threads}") == 8
    assert loaded.expand("${node.name}:${node.device}") == "compute-1:cuda" and loaded.expand("plain") == "plain"
    with pytest.raises(KeyError, match="scratch"):
        loaded.expand("${node.scratch}/run")


def test_create_on_node(loaded: Site) -> None:
    """References enter config, local arguments come from the node and stay out of config."""
    tool = loaded.create(Store, {"type": "tool", "model": "${node.models}/dpa4.pt2", "threads": "${node.threads}"})
    assert tool.model == Path("/srv/models/dpa4.pt2") and tool.threads == 8 and tool.device == "cuda" and tool.node is loaded.node
    assert tool.config == {"type": "tool", "model": Path("/srv/models/dpa4.pt2"), "threads": 8}
    plain = Store.create({"type": "tool", "model": "/srv/models/dpa4.pt2", "threads": 8})
    assert plain.config == tool.config and plain.device == "cpu" and plain.node.name == "local"
    assert loaded.create(Store, {"type": "tool", "model": "m", "device": "cpu"}).device == "cpu"


def test_direct(tmp_path: Path) -> None:
    node = Node()
    node.write(str(tmp_path / "ab" / "ab12.h5"), b"x")
    assert node.read(str(tmp_path / "ab" / "ab12.h5")) == b"x" and not list(tmp_path.rglob("*.part"))
    assert Direct().endpoint("db.example.org", 5432) == ("db.example.org", 5432)
    assert node.execute(["echo", "a b"]) == b"a b\n"
    with pytest.raises(subprocess.CalledProcessError):
        node.execute(["false"])


def test_ssh_files(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0, b"blob"))
    node = Node("data-1", "data.example.org", Ssh(user="suite", options=["-p", "2222"]))
    assert node.read("/srv/a b.h5") == b"blob"
    node.write("/srv/a b.h5", b"x")
    assert calls[0][0] == ["ssh", "-p", "2222", "suite@data.example.org", "cat -- '/srv/a b.h5'"]
    assert calls[1][0][-1] == "mkdir -p -- \"$(dirname -- '/srv/a b.h5')\" && cat > '/srv/a b.h5.part' && mv -- '/srv/a b.h5.part' '/srv/a b.h5'"
    assert calls[1][1]["input"] == b"x"
    assert node.execute(["python", "-m", "simsuite.engine.run", "/srv/job 1"]) == b"blob"
    assert calls[2][0] == ["ssh", "-p", "2222", "suite@data.example.org", "python -m simsuite.engine.run '/srv/job 1'"]


def test_ssh_tunnel_once(monkeypatch: pytest.MonkeyPatch) -> None:
    started, popen = [], subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda cmd: started.append(cmd) or popen(["true"]))
    monkeypatch.setattr(site, "wait_open", lambda port, process: None)
    transport = Ssh()
    host, port = transport.endpoint("data.example.org", 5432)
    assert transport.endpoint("data.example.org", 5432) == (host, port) and host == "localhost" and len(started) == 1
    assert started[0][-3:] == ["-L", f"{port}:localhost:5432", "data.example.org"]


def test_wait_open() -> None:
    with socket.socket() as server:
        server.bind(("localhost", 0))
        server.listen()
        site.wait_open(server.getsockname()[1], subprocess.Popen(["sleep", "5"]))
    with pytest.raises(ConnectionError):
        site.wait_open(site.free_port(), subprocess.Popen(["true"]), timeout=5)


def test_example_loads() -> None:
    """site.example.yaml in the root directory stays a valid site."""
    example = Site.load(Path(__file__).parents[3] / "site.example.yaml")
    assert example.peer(example.hub.name).transport.name == "ssh" and "repository" in example.services


def test_find(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIMSUITE_SITE", str(tmp_path / "site.yaml"))
    assert Site.find() is None
    (tmp_path / "site.yaml").write_text("node: {name: compute-1}\n")
    assert Site.find().node.name == "compute-1"
