"""Executor: jobs from a recipe, local in this process, remote through the node with recorded commands."""
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest
from cellhelpers import new_cell

from simsuite.cell import Cell
from simsuite.engine import Engine, Executor, Job, LocalExecutor, Protocol, RemoteExecutor, run
from simsuite.site import Site

RECIPE = {"engine": {"type": "shift-test", "dx": 0.5}, "protocol": {"timestep": 0.001, "phases": [{"type": "nvt", "steps": 10, "temp": 300.0}]}}


@dataclass
class ShiftEngine(Engine, name="shift-test"):
    """Moves all atoms by dx along x per phase, writes a log into its workdir."""

    dx: float = 1.0

    def run(self, cell: Cell, protocol: Protocol, workdir: Path) -> Cell:
        workdir.mkdir(parents=True)
        (workdir / "log").write_text(f"{len(protocol.phases)} phases, timestep {protocol.timestep}")
        with cell.edit() as draft:
            draft.structure.positions = cell.structure.positions + [self.dx * len(protocol.phases), 0.0, 0.0]
            draft.meta.run = str(workdir)
        return draft.cell


SITE = """
node: {name: data-1}
members: [{name: compute-1, address: compute-1.example.org, transport: {type: ssh, user: simsuite}}]
services:
  compute-1: {type: remote, node: compute-1, command: [/opt/simsuite/bin/python, -m, simsuite.engine.run]}
"""


@pytest.fixture
def executor(tmp_path: Path) -> Executor:
    (tmp_path / "site.yaml").write_text(SITE)
    return Site.load(tmp_path / "site.yaml").service("compute-1", Executor)


def loopback(calls: list, real=subprocess.run):
    """Records ssh calls and runs the remote shell command here, the entry point in this process instead of a remote python."""
    def ssh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
        calls.append(cmd)
        if "simsuite.engine.run" in cmd[-1]:
            run.main(shlex.split(cmd[-1])[3:])
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        return real(["sh", "-c", cmd[-1]], **kw)
    return ssh


@pytest.fixture
def cell(butane: dict) -> Cell:
    return new_cell(butane)


def test_local(cell: Cell, tmp_path: Path) -> None:
    out = Executor.create({"type": "local"}).run(Job(cell, RECIPE, str(tmp_path / "job")))
    assert np.allclose(out.structure.positions - cell.structure.positions, [0.5, 0.0, 0.0])
    assert out.meta.parent_id == cell.meta.cell_id and out.meta.run == str(tmp_path / "job" / "run")
    assert (tmp_path / "job" / "run" / "log").read_text() == "1 phases, timestep 0.001"
    with pytest.raises(FileExistsError):
        LocalExecutor().run(Job(cell, RECIPE, str(tmp_path / "job")))


def test_job_uses_site_of_its_node(cell: Cell, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The recipe travels unresolved, the node that runs it fills in its own settings."""
    (tmp_path / "site.yaml").write_text("node: {name: compute-1, settings: {shift: 0.25}}\n")
    monkeypatch.setenv("SIMSUITE_SITE", str(tmp_path / "site.yaml"))
    recipe = {**RECIPE, "engine": {"type": "shift-test", "dx": "${node.shift}"}}
    out = LocalExecutor().run(Job(cell, recipe, str(tmp_path / "job")))
    assert np.allclose(out.structure.positions - cell.structure.positions, [0.25, 0.0, 0.0])


def test_job_files_roundtrip(cell: Cell, tmp_path: Path) -> None:
    for name, data in Job(cell, RECIPE, "/elsewhere").files().items():
        (tmp_path / name).write_bytes(data)
    job = Job.load(tmp_path)
    assert job.recipe == RECIPE and job.workdir == str(tmp_path) and job.cell.meta.cell_id == cell.meta.cell_id
    assert np.array_equal(job.cell.structure.positions, cell.structure.positions)


def test_remote_over_ssh(executor: Executor, cell: Cell, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls, workdir = [], str(tmp_path / "job 1")
    monkeypatch.setattr(subprocess, "run", loopback(calls))
    out = executor.run(Job(cell, RECIPE, workdir))
    assert np.allclose(out.structure.positions - cell.structure.positions, [0.5, 0.0, 0.0]) and out.meta.run == f"{workdir}/run"
    assert [c[:2] for c in calls] == [["ssh", "simsuite@compute-1.example.org"]] * 4
    assert calls[2][-1] == f"/opt/simsuite/bin/python -m simsuite.engine.run {shlex.quote(workdir)}"
    assert calls[3][-1] == f"cat -- {shlex.quote(workdir + '/result.h5')}"
    assert sorted(p.name for p in Path(workdir).iterdir()) == ["cell.h5", "recipe.yaml", "result.h5", "run"]


def test_remote_failure(executor: Executor, cell: Cell, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(cmd: list[str], **kw) -> subprocess.CompletedProcess:
        if "simsuite.engine.run" in cmd[-1]:
            raise subprocess.CalledProcessError(1, cmd, b"", b"Traceback ...\nKeyError: unknown type")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="(?s)job /scratch/job-1 failed on node compute-1.*unknown type"):
        executor.run(Job(cell, RECIPE, "/scratch/job-1"))


def test_remote_direct_runs_entry_point(cell: Cell, tmp_path: Path) -> None:
    """A direct node starts the real entry point as a process here, it does not know the engine of this test module."""
    executor = RemoteExecutor(command=[sys.executable, "-m", "simsuite.engine.run"])
    with pytest.raises(RuntimeError, match="(?s)failed on node local.*shift-test"):
        executor.run(Job(cell, RECIPE, str(tmp_path / "job")))
    assert (tmp_path / "job" / "recipe.yaml").exists() and not (tmp_path / "job" / "result.h5").exists()
