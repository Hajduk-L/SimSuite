"""HDF5 specialization of CellStore and FieldSource, the only place that uses h5py."""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import h5py
import numpy as np

from .cell import Cell, ReadableCell, assemble
from .model import FORMAT_VERSION, Lazy, walk
from .store import CellStore, FieldSource

META_ATTRS = ("cell_id", "parent_id", "input_hash", "seed", "created", "status", "run")
META_JSON = ("field_hashes", "spec", "recipe", "provenance", "properties", "reason")


class HDF5FieldSource(FieldSource):
    """Reads single fields, the file is open only during an access."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def keys(self) -> set[str]:
        found: set[str] = set()
        with h5py.File(self.path, "r") as f:
            f.visititems(lambda k, o: found.add(k) if isinstance(o, h5py.Dataset) and not k.startswith("meta/") else None)
        return found

    def load(self, field: str) -> np.ndarray:
        with h5py.File(self.path, "r") as f:
            d = f[field]
            return np.array(d.asstr()[()], dtype=str) if h5py.check_string_dtype(d.dtype) else d[()]

    def shape(self, field: str) -> tuple[int, ...]:
        with h5py.File(self.path, "r") as f:
            return f[field].shape


class HDF5CellStore(CellStore, name="hdf5"):
    """Arrays as datasets with unit, strings as group attributes, meta as attributes and JSON."""

    package: ClassVar[str] = "h5py"
    migrations: ClassVar[dict[int, Callable[[dict[str, Any], dict[str, Any]], None]]] = {}

    def save(self, cell: ReadableCell, path: Path) -> Path:
        path = Path(path)
        cell.materialize()
        with h5py.File(path, "w") as f:
            f.attrs["format_version"], f.attrs["cell_id"] = cell.meta.format_version, cell.meta.cell_id
            for key, value, fd in walk(cell):
                group, name = key.rsplit("/", 1)
                if isinstance(value, str):
                    f.require_group(group).attrs[name] = value
                elif value is not None:
                    a = value.get() if isinstance(value, Lazy) else value
                    text = a.dtype.kind == "U"
                    d = f.create_dataset(key, data=a.astype(object) if text else a, dtype=h5py.string_dtype() if text else None)
                    if fd.metadata["unit"]:
                        d.attrs["unit"] = fd.metadata["unit"]
            m = f.create_group("meta")
            for k in META_ATTRS:
                if (v := getattr(cell.meta, k)) is not None:
                    m.attrs[k] = v
            for k in META_JSON:
                if (v := getattr(cell.meta, k)) is not None:
                    m[k] = json.dumps(v, sort_keys=True)
        return path

    def load(self, path: Path) -> Cell:
        source = HDF5FieldSource(path)
        texts: dict[str, str] = {}
        with h5py.File(source.path, "r") as f:
            version = int(f.attrs["format_version"])
            m = f["meta"]
            meta = {k: m.attrs[k].item() if isinstance(m.attrs.get(k), np.generic) else m.attrs.get(k) for k in META_ATTRS}
            meta |= {k: json.loads(m[k].asstr()[()]) if k in m else None for k in META_JSON}
            f.visititems(lambda k, o: texts.update({f"{k}/{a}": str(v) for a, v in o.attrs.items()}) if isinstance(o, h5py.Group) and k != "meta" else None)
        if version > FORMAT_VERSION:
            raise ValueError(f"{path}: format_version {version} is newer than {FORMAT_VERSION}")
        values: dict[str, Any] = {k: Lazy(source, k, meta["field_hashes"][k]) for k in source.keys()} | texts
        for v in range(version, FORMAT_VERSION):
            self.migrations[v](values, meta)
        return assemble(values, meta | {"format_version": FORMAT_VERSION}, source)
