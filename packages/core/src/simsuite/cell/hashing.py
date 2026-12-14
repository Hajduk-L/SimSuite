"""Hashes: SHA-256 per field, per group over the field hashes, cell_id over the group hashes."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import TYPE_CHECKING

import numpy as np

from . import model

if TYPE_CHECKING:
    from .cell import ReadableCell


def field_hash(key: str, value: np.ndarray | str) -> str:
    """Hash over key, data type, shape and bytes in little endian, strings as UTF-8 separated by a null byte."""
    a = np.asarray(value)
    if a.dtype.kind in "UO":
        dtype, data = "str", "\0".join(a.ravel().tolist()).encode()
    else:
        a = np.ascontiguousarray(a, dtype=a.dtype.newbyteorder("<"))
        dtype, data = a.dtype.name, a.tobytes()
    header = f"{key}\0{dtype}\0{','.join(map(str, a.shape))}\0".encode()
    return hashlib.sha256(header + data).hexdigest()


def fingerprint(cell: ReadableCell) -> dict[str, str]:
    """Hash per field, unloaded fields return their known hash without loading."""
    return {k: v.hash if isinstance(v, model.Lazy) else field_hash(k, v) for k, v, _ in model.walk(cell) if v is not None}


def combine(hashes: list[str]) -> str:
    return hashlib.sha256("\0".join(hashes).encode()).hexdigest()


def cell_id(field_hashes: dict[str, str]) -> str:
    groups: dict[str, list[str]] = defaultdict(list)
    for key in sorted(field_hashes):
        groups[key.split("/")[0]].append(field_hashes[key])
    return combine([combine(hashes) for _, hashes in sorted(groups.items())])


def input_hash(spec: dict, recipe: dict, seed: int, versions: dict) -> str:
    data = {"spec": spec, "recipe": recipe, "seed": seed, "versions": versions}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
