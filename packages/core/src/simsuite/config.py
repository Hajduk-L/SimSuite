"""Configuration: read YAML and override values with --set, the only place that uses PyYAML."""
from __future__ import annotations

import copy
import functools
import operator
import os
from pathlib import Path

import yaml


def load(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text())


def dump(data: dict) -> str:
    """YAML text that load reads back unchanged, keys in their given order."""
    return yaml.safe_dump(data, sort_keys=False)


def load_env(path: Path) -> None:
    """KEY=VALUE per line, # for comments, sets only variables that are not set yet, nothing without a file."""
    if not Path(path).exists():
        return
    for line in Path(path).read_text().splitlines():
        if (line := line.strip()) and not line.startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def override(cfg: dict, sets: list[str]) -> dict:
    """["stages.2.t_max=650"] → cfg["stages"][2]["t_max"] = 650, intermediate levels must exist."""
    cfg = copy.deepcopy(cfg)
    for item in sets:
        path, value = item.split("=", 1)
        *keys, last = [int(k) if k.isdigit() else k for k in path.split(".")]
        functools.reduce(operator.getitem, keys, cfg)[last] = yaml.safe_load(value)
    return cfg
