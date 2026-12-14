"""Cell: immutable cell, read interface and CellDraft as the only way to new cells."""
from __future__ import annotations

from dataclasses import MISSING, Field, dataclass, field, fields, replace
from datetime import UTC, datetime
from functools import cached_property
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np

from . import derived, hashing
from .model import FORMAT_VERSION, GROUPS, ForceFieldParams, Group, Lazy, Meta, Structure, Topology, build, readonly, walk

if TYPE_CHECKING:
    from .store import FieldSource

RESET = ("properties", "status", "reason", "run")


class ReadableCell(Protocol):
    """Read interface without edit(), the type of every function that only reads."""

    @property
    def structure(self) -> Structure: ...
    @property
    def topology(self) -> Topology | None: ...
    @property
    def forcefield(self) -> ForceFieldParams | None: ...
    @property
    def meta(self) -> Meta: ...
    def materialize(self) -> ReadableCell: ...


@dataclass(frozen=True, eq=False)
class Cell:
    structure: Structure
    topology: Topology | None
    forcefield: ForceFieldParams | None
    meta: Meta
    source: FieldSource | None = field(default=None, repr=False)

    @cached_property
    def molecule_ids(self) -> np.ndarray:
        return readonly(derived.molecule_ids(self))

    @cached_property
    def unwrapped(self) -> np.ndarray:
        return readonly(derived.unwrap(self))

    def materialize(self) -> Cell:
        for _, value, _ in walk(self):
            if isinstance(value, Lazy):
                value.get()
        return self

    def edit(self) -> CellDraft:
        return CellDraft(self)


class Editable:
    """Mutable working copy of a group or of Meta, lazy fields stay unloaded until they are read."""

    def __init__(self, kind: type, values: dict[str, Any]) -> None:
        object.__setattr__(self, "_kind", kind)
        object.__setattr__(self, "_values", {k: dict(v) if isinstance(v, dict) else v for k, v in values.items()})

    @classmethod
    def of(cls, obj: Group | Meta) -> Editable:
        return cls(type(obj), {f.name: vars(obj)[f.name] for f in fields(obj)})

    def __getattr__(self, name: str) -> Any:
        if name not in self._values:
            raise AttributeError(f"{self._kind.__name__} has no field {name!r}")
        value = self._values[name]
        return value.get() if isinstance(value, Lazy) else value

    def __setattr__(self, name: str, value: Any) -> None:
        if name not in self._values:
            raise AttributeError(f"{self._kind.__name__} has no field {name!r}")
        self._values[name] = value


class CellDraft:
    """with cell.edit() as draft: draft.structure.positions = x, afterwards draft.cell is a new cell."""

    def __init__(self, parent: Cell | None = None) -> None:
        self.parent, self.cell = parent, None
        for name in GROUPS:
            setattr(self, name, getattr(parent, name) if parent else None)
        self.meta = parent.meta if parent else Editable(Meta, dict.fromkeys(f.name for f in fields(Meta)))

    def __setattr__(self, name: str, value: Any) -> None:
        object.__setattr__(self, name, Editable.of(value) if isinstance(value, (Group, Meta)) else value)

    def __enter__(self) -> CellDraft:
        return self

    def __exit__(self, exc_type: type | None, *_: Any) -> None:
        if exc_type is None:
            self.cell = self._build()

    def _build(self) -> Cell:
        parent = self.parent
        cell = Cell(**{n: _freeze(getattr(self, n)) for n in GROUPS}, meta=None, source=parent.source if parent else None)
        _validate(cell)
        hashes = hashing.fingerprint(cell)
        cid = hashing.cell_id(hashes)
        meta = dict(self.meta._values)
        if parent is None or cid != parent.meta.cell_id:
            meta |= {k: None for k in RESET if parent and meta[k] == getattr(parent.meta, k)}
            meta |= {"parent_id": parent.meta.cell_id if parent else None, "created": datetime.now(UTC).isoformat(timespec="seconds")}
        meta |= {"format_version": FORMAT_VERSION, "cell_id": cid, "field_hashes": hashes}
        return replace(cell, meta=Meta(**meta))


def assemble(values: dict[str, Any], meta: dict[str, Any], source: FieldSource | None) -> Cell:
    """Builds a loaded cell from key → value (Lazy, array or string) and the columns of Meta."""
    groups = {n: build(kind, n, values) if any(k.startswith(n + "/") for k in values) else None for n, kind in GROUPS.items()}
    return Cell(**groups, meta=Meta(**meta), source=source)


def _cast(f: Field, value: Any) -> Any:
    """Fixed data type and read-only, unchanged fields are not copied."""
    want = f.metadata["dtype"]
    if value is None or isinstance(value, Lazy):
        return value
    if f.metadata["shape"] == ():
        return str(value)
    if isinstance(value, np.ndarray) and not value.flags.writeable and (value.dtype.kind == "U" if want == "str" else value.dtype == want):
        return value
    return readonly(np.array(value, dtype=str if want == "str" else want))


def _freeze(obj: Editable | Group | None) -> Group | None:
    if obj is None:
        return None
    kind, values = (obj._kind, obj._values) if isinstance(obj, Editable) else (type(obj), vars(obj))
    return kind(**{f.name: {k: _freeze(t) for k, t in values[f.name].items()} if "of" in f.metadata else _cast(f, values[f.name]) for f in fields(kind)})


def _validate(cell: Cell) -> None:
    """Required fields, shapes with the same N in all fields, bond indices in [0, N)."""
    if cell.structure is None or vars(cell.structure)["positions"] is None:
        raise ValueError("structure/positions is missing")
    n = vars(cell.structure)["positions"].shape[0]
    scopes: dict[str, dict] = {}
    for key, value, f in walk(cell):
        spec = f.metadata["shape"]
        if value is None:
            if f.default is MISSING:
                raise ValueError(f"{key} is missing")
            continue
        if spec == ():
            continue
        scope = scopes.setdefault(key.rsplit("/", 1)[0], {"N": n})
        shape = value.shape
        if len(shape) != len(spec) or any(d != (s if isinstance(s, int) else scope.setdefault(s, d)) for s, d in zip(spec, shape)):
            raise ValueError(f"{key}: shape {shape} does not match {spec} with {scope}")
    bonds = cell.topology.bonds if cell.topology is not None else np.zeros((0, 2))
    if bonds.size and (bonds.min() < 0 or bonds.max() >= n):
        raise ValueError(f"topology/bonds: indices outside [0, {n})")
