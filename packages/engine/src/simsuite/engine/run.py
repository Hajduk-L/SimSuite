"""Entry point on the target node: python -m simsuite.engine.run <job dir>, runs the job and writes result.h5 into its directory."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..cell import HDF5CellStore
from .executor import RESULT, Job


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m simsuite.engine.run", description=__doc__)
    parser.add_argument("workdir", type=Path, help="job directory with cell.h5 and recipe.yaml")
    workdir = parser.parse_args(argv).workdir
    HDF5CellStore().save(Job.load(workdir).run(), workdir / RESULT)


if __name__ == "__main__":
    main()
