"""Executor: runs an engine job (cell, recipe, job directory) on a node of the site and returns the new cell."""
from __future__ import annotations

import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from .. import config
from ..cell import Cell, HDF5CellStore
from ..registry import Registered, from_config
from ..site import Node, Site
from .base import Engine
from .protocol import Protocol

CELL, RECIPE, RESULT, RUN = "cell.h5", "recipe.yaml", "result.h5", "run"     # layout of a job directory


@dataclass(frozen=True)
class Job:
    """One engine run: the cell, the recipe {"engine": ..., "protocol": ...} as plain YAML values and the job directory on its node."""

    cell: Cell
    recipe: dict
    workdir: str

    def run(self) -> Cell:
        """Runs the recipe here with the site of this node if there is one, the engine works in <workdir>/run."""
        engine = site.create(Engine, self.recipe["engine"]) if (site := Site.find()) else Engine.create(self.recipe["engine"])
        return engine.run(self.cell, from_config(Protocol, self.recipe["protocol"]), Path(self.workdir) / RUN)

    def files(self) -> dict[str, bytes]:
        """Input files of the job directory, cell as HDF5 and recipe as YAML."""
        return {CELL: cell_bytes(self.cell), RECIPE: config.dump(self.recipe).encode()}

    @classmethod
    def load(cls, workdir: Path) -> Job:
        return cls(HDF5CellStore().load(Path(workdir) / CELL), config.load(Path(workdir) / RECIPE), str(workdir))


def cell_bytes(cell: Cell) -> bytes:
    with TemporaryDirectory() as tmp:
        return HDF5CellStore().save(cell, Path(tmp) / CELL).read_bytes()


def cell_from_bytes(data: bytes) -> Cell:
    """Loads the cell completely, it does not depend on the temporary file afterwards."""
    with TemporaryDirectory() as tmp:
        (path := Path(tmp) / RESULT).write_bytes(data)
        return HDF5CellStore().load(path).materialize()


class Executor(Registered, ABC):
    """Runs a job on a node and returns the new cell."""

    package = "simsuite-engine"

    @abstractmethod
    def run(self, job: Job) -> Cell: ...


@dataclass
class LocalExecutor(Executor, name="local"):
    """Runs the job in this process, as calling the engine directly."""

    def run(self, job: Job) -> Cell:
        return job.run()


@dataclass
class RemoteExecutor(Executor, name="remote"):
    """Writes the job files to the node, runs command + [workdir] there and reads the result back."""

    node: Node = field(default_factory=Node)
    command: list[str] = field(default_factory=lambda: ["python", "-m", "simsuite.engine.run"])   # python of the simsuite on the node

    def run(self, job: Job) -> Cell:
        for name, data in job.files().items():
            self.node.write(f"{job.workdir}/{name}", data)
        try:
            self.launch(job.workdir)
        except subprocess.CalledProcessError as error:
            stderr = (error.stderr or b"").decode(errors="replace").strip()
            raise RuntimeError(f"job {job.workdir} failed on node {self.node.name}:\n{stderr}") from error
        return cell_from_bytes(self.node.read(f"{job.workdir}/{RESULT}"))

    def launch(self, workdir: str) -> None:
        """Starts the entry point on the node and waits for it, a batch system replaces only this."""
        self.node.execute([*self.command, workdir])
