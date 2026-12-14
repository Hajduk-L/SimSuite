"""Site: nodes, transports and services of an installation from site.yaml, credentials from .env next to it, both never in the repository."""
from __future__ import annotations

import atexit
import os
import re
import shlex
import socket
import subprocess
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config
from .registry import Registered, from_config

DEFAULT = "~/.config/simsuite/site.yaml"                             # otherwise path from SIMSUITE_SITE
REFERENCE = re.compile(r"\$\{node\.(\w+)\}")                         # ${node.name} or ${node.<setting>}


class Transport(Registered, ABC):
    """Transport to a node: makes a port reachable and reads and writes files there."""

    @abstractmethod
    def endpoint(self, address: str, port: int) -> tuple[str, int]:
        """Host and port under which port of the node is reachable from here."""

    @abstractmethod
    def read(self, address: str, path: str) -> bytes: ...

    @abstractmethod
    def write(self, address: str, path: str, data: bytes) -> None:
        """Writes completely or not at all, missing directories are created."""

    @abstractmethod
    def execute(self, address: str, command: list[str]) -> bytes:
        """Runs command on the node and returns its stdout, CalledProcessError on failure."""


@dataclass
class Direct(Transport, name="direct"):
    """Port directly over the network, paths readable locally (the same machine or a mount)."""

    def endpoint(self, address: str, port: int) -> tuple[str, int]:
        return address, port

    def read(self, address: str, path: str) -> bytes:
        return Path(path).read_bytes()

    def write(self, address: str, path: str, data: bytes) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        part.write_bytes(data)
        part.replace(target)

    def execute(self, address: str, command: list[str]) -> bytes:
        return subprocess.run(command, capture_output=True, check=True).stdout


@dataclass
class Ssh(Transport, name="ssh"):
    """Port through one ssh tunnel per target and process, files over ssh, login through the own ssh configuration."""

    user: str | None = None
    options: list[str] = field(default_factory=list)                 # e.g. ["-p", "2222", "-i", "~/.ssh/id_simsuite"]
    tunnels: dict[tuple[str, int], int] = field(default_factory=dict, init=False, repr=False)

    def _target(self, address: str) -> str:
        return f"{self.user}@{address}" if self.user else address

    def _run(self, address: str, command: str, data: bytes | None = None) -> bytes:
        return subprocess.run(["ssh", *self.options, self._target(address), command], input=data, capture_output=True, check=True).stdout

    def endpoint(self, address: str, port: int) -> tuple[str, int]:
        if (address, port) not in self.tunnels:
            local = free_port()
            tunnel = subprocess.Popen(["ssh", "-N", "-o", "ExitOnForwardFailure=yes", *self.options,
                                       "-L", f"{local}:localhost:{port}", self._target(address)])
            atexit.register(tunnel.terminate)
            wait_open(local, tunnel)
            self.tunnels[address, port] = local
        return "localhost", self.tunnels[address, port]

    def read(self, address: str, path: str) -> bytes:
        return self._run(address, f"cat -- {shlex.quote(path)}")

    def write(self, address: str, path: str, data: bytes) -> None:
        target, part = shlex.quote(path), shlex.quote(path + ".part")
        self._run(address, f"mkdir -p -- \"$(dirname -- {target})\" && cat > {part} && mv -- {part} {target}", data)

    def execute(self, address: str, command: list[str]) -> bytes:
        return self._run(address, shlex.join(command))


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("localhost", 0))
        return s.getsockname()[1]


def wait_open(port: int, process: subprocess.Popen, timeout: float = 15.0) -> None:
    """Waits until localhost:port accepts connections, error if process ends before or the time runs out."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if process.poll() is not None:
            raise ConnectionError(f"ssh tunnel exited with code {process.returncode}")
        try:
            socket.create_connection(("localhost", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.1)
    process.terminate()
    raise TimeoutError(f"ssh tunnel on port {port} not open after {timeout} s")


@dataclass(frozen=True)
class Node:
    """A machine of the installation. Services know only their Node, address and transport are only in site.yaml."""

    name: str = "local"
    address: str = "localhost"
    transport: Transport = field(default_factory=Direct)
    settings: dict[str, Any] = field(default_factory=dict)           # only for this node, e.g. device, paths

    def endpoint(self, port: int) -> tuple[str, int]:
        return self.transport.endpoint(self.address, port)

    def read(self, path: str) -> bytes:
        return self.transport.read(self.address, path)

    def write(self, path: str, data: bytes) -> None:
        self.transport.write(self.address, path, data)

    def execute(self, command: list[str]) -> bytes:
        return self.transport.execute(self.address, command)


@dataclass
class Site:
    """View of a node on the installation: itself, its central node (hub), the nodes registered with it (members)."""

    node: Node
    hub: Node | None = None
    members: list[Node] = field(default_factory=list)
    services: dict[str, dict] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> Site:
        """site.yaml from path, SIMSUITE_SITE or DEFAULT, before that .env from the same directory into the environment."""
        path = Path(path or os.environ.get("SIMSUITE_SITE", DEFAULT)).expanduser()
        config.load_env(path.with_name(".env"))
        return from_config(cls, config.load(path))

    @classmethod
    def find(cls) -> Site | None:
        """The site of this installation from SIMSUITE_SITE or DEFAULT, None without site.yaml."""
        path = Path(os.environ.get("SIMSUITE_SITE", DEFAULT)).expanduser()
        return cls.load(path) if path.exists() else None

    def peer(self, name: str) -> Node:
        """Node name, if it is registered here: this node, its hub or one of its members."""
        nodes = {n.name: n for n in [self.node, *([self.hub] if self.hub else []), *self.members]}
        if name not in nodes:
            raise KeyError(f"node {name!r} is not registered in this site, registered: {sorted(nodes)}")
        return nodes[name]

    def service(self, name: str, root: type[Registered]) -> Any:
        """Service name as specialization of root, every key node in the configuration becomes the registered node."""
        if name not in self.services:
            raise KeyError(f"service {name!r} is missing in site.yaml, present: {sorted(self.services)}")
        return self.create(root, self.services[name])

    def create(self, root: type[Registered], config: dict) -> Any:
        """config as a specialization of root on this node: references expanded, keys node resolved, local arguments from the node."""
        return root.create(self._resolve(config), {**self.node.settings, "node": self.node})

    def expand(self, text: str) -> Any:
        """${node.name} and ${node.<setting>} replaced by the values of this node, a text that is one reference keeps the type."""
        values = {**self.node.settings, "name": self.node.name}

        def value(match: re.Match) -> Any:
            if match[1] not in values:
                raise KeyError(f"{match[0]}: node {self.node.name!r} has no setting {match[1]!r}, settings: {sorted(values)}")
            return values[match[1]]

        return value(whole) if (whole := REFERENCE.fullmatch(text)) else REFERENCE.sub(lambda m: str(value(m)), text)

    def _resolve(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {k: self.peer(v) if k == "node" else self._resolve(v) for k, v in value.items()}
        if isinstance(value, str):
            return self.expand(value)
        return [self._resolve(v) for v in value] if isinstance(value, list) else value
