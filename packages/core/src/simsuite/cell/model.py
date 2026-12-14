"""Groups of the cell: Structure, Topology, ForceFieldParams, Meta and lazily loaded fields."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import MISSING, Field, dataclass, field, fields
from functools import cached_property
from typing import TYPE_CHECKING, Any

import numpy as np

from . import derived, hashing

if TYPE_CHECKING:
    from .cell import ReadableCell
    from .store import FieldSource

FORMAT_VERSION = 1


def readonly(a: np.ndarray) -> np.ndarray:
    a.flags.writeable = False
    return a


@dataclass(eq=False)
class Lazy:
    """Unloaded field: loads on first access, checks against the hash and keeps the value."""

    source: FieldSource
    key: str
    hash: str
    value: np.ndarray | None = None

    def get(self) -> np.ndarray:
        if self.value is None:
            a = self.source.load(self.key)
            if hashing.field_hash(self.key, a) != self.hash:
                raise ValueError(f"{self.key}: Hash does not match field_hashes")
            self.value = readonly(a)
        return self.value

    @property
    def shape(self) -> tuple[int, ...]:
        return self.value.shape if self.value is not None else self.source.shape(self.key)


class Group:
    """Base of the groups: a lazy field is loaded when read."""

    def __getattribute__(self, name: str) -> Any:
        value = object.__getattribute__(self, name)
        return value.get() if type(value) is Lazy else value


def array(dtype: str, shape: tuple, unit: str | None = None, optional: bool = False) -> Any:
    """Field with fixed data type, shape (symbols such as "N" or numbers) and unit."""
    return field(default=None if optional else MISSING, metadata={"dtype": dtype, "shape": shape, "unit": unit})


@dataclass(frozen=True, eq=False)
class Structure(Group):
    positions: np.ndarray = array("float64", ("N", 3), "Å")
    elements: np.ndarray = array("str", ("N",))
    box: np.ndarray = array("float64", (3, 3), "Å")
    origin: np.ndarray = array("float64", (3,), "Å")
    pbc: np.ndarray = array("bool", (3,))
    velocities: np.ndarray | None = array("float64", ("N", 3), "Å/ps", optional=True)
    image_flags: np.ndarray | None = array("int32", ("N", 3), optional=True)

    @cached_property
    def masses(self) -> np.ndarray:
        return readonly(derived.masses(self))


@dataclass(frozen=True, eq=False)
class Topology(Group):
    bonds: np.ndarray = array("int64", ("M", 2))
    bond_orders: np.ndarray = array("float64", ("M",))
    formal_charges: np.ndarray | None = array("int8", ("N",), optional=True)
    monomer_ids: np.ndarray | None = array("int64", ("N",), optional=True)
    head_tail: np.ndarray | None = array("int8", ("N",), optional=True)

    @cached_property
    def angles(self) -> np.ndarray:
        return readonly(derived.angles(self))

    @cached_property
    def dihedrals(self) -> np.ndarray:
        return readonly(derived.dihedrals(self))


@dataclass(frozen=True, eq=False)
class ForceFieldTerm(Group):
    """Placeholder, defined together with the force field component."""

    style: str = array("str", ())
    atoms: np.ndarray = array("int64", ("K", "n"))
    type_ids: np.ndarray = array("int64", ("K",))
    coeffs: np.ndarray = array("float64", ("T", "p"))


@dataclass(frozen=True, eq=False)
class ForceFieldParams(Group):
    """Placeholder, defined together with the force field component."""

    name: str = array("str", ())
    atom_types: np.ndarray = array("str", ("N",))
    charges: np.ndarray = array("float64", ("N",), "e")
    terms: dict[str, ForceFieldTerm] = field(metadata={"of": ForceFieldTerm})
    special_bonds: np.ndarray = array("float64", (2, 3))


@dataclass(frozen=True)
class Meta:
    format_version: int
    cell_id: str
    field_hashes: dict[str, str]
    parent_id: str | None
    input_hash: str
    seed: int
    spec: dict
    recipe: dict
    provenance: dict
    created: str
    properties: dict[str, float] | None = None
    status: str | None = None
    reason: list[str] | None = None
    run: str | None = None

    def __post_init__(self) -> None:
        missing = [f.name for f in fields(self) if f.default is MISSING and f.name != "parent_id" and getattr(self, f.name) is None]
        if missing:
            raise ValueError(f"Meta: required fields missing: {missing}")
        if self.status not in (None, "accepted", "rejected"):
            raise ValueError(f"Meta: status {self.status!r} is not accepted, rejected or None")
        if (self.reason is not None) != (self.status == "rejected"):
            raise ValueError("Meta: reason belongs exactly to status rejected")


GROUPS: dict[str, type] = {"structure": Structure, "topology": Topology, "forcefield": ForceFieldParams}


def walk_group(obj: Group, prefix: str) -> Iterator[tuple[str, Any, Field]]:
    """Key, unloaded value and field description per field of a group, terms recursively."""
    for f in fields(obj):
        value = vars(obj)[f.name]
        if "of" in f.metadata:
            for name, sub in value.items():
                yield from walk_group(sub, f"{prefix}/{f.name}/{name}")
        else:
            yield f"{prefix}/{f.name}", value, f


def walk(cell: ReadableCell) -> Iterator[tuple[str, Any, Field]]:
    for name in GROUPS:
        if (group := getattr(cell, name)) is not None:
            yield from walk_group(group, name)


def build(kind: type, prefix: str, values: dict[str, Any]) -> Group:
    """Counterpart of walk: builds a group from key → value, missing fields are None."""
    kwargs = {}
    for f in fields(kind):
        key = f"{prefix}/{f.name}"
        if "of" in f.metadata:
            names = sorted({k[len(key) + 1:].split("/")[0] for k in values if k.startswith(key + "/")})
            kwargs[f.name] = {n: build(f.metadata["of"], f"{key}/{n}", values) for n in names}
        else:
            kwargs[f.name] = values.get(key)
    return kind(**kwargs)
