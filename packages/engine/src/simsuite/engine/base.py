"""Roots of block 2: Engine, Potential and Binding."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar, Self

from ..cell import Cell, ReadableCell
from ..registry import Registered
from .protocol import Protocol


class Engine(Registered, ABC):
    package = "simsuite-engine"

    @abstractmethod
    def run(self, cell: Cell, protocol: Protocol, workdir: Path) -> Cell: ...


class Potential(Registered, ABC):
    """Engine-neutral description of a potential: name, parameters, native unit system and the cell groups it reads."""

    package = "simsuite-engine"
    units: ClassVar[str]
    groups: ClassVar[tuple[str, ...]] = ("structure",)

    def check(self, cell: ReadableCell) -> None:
        """ValueError if the cell lacks a group the potential reads."""
        if missing := [g for g in self.groups if getattr(cell, g) is None]:
            raise ValueError(f"{type(self).__name__} needs the cell groups {missing}")


class Binding:
    """How one engine runs a potential. Each direct subclass is the binding root of one engine, keyed by potential class."""

    bindings: ClassVar[dict[type[Potential], type[Binding]]]

    def __init_subclass__(cls, potential: type[Potential] | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if Binding in cls.__bases__:
            cls.bindings = {}
        if potential is not None:
            cls.bindings[potential] = cls

    def __init__(self, potential: Potential) -> None:
        self.potential = potential

    @classmethod
    def of(cls, potential: Potential) -> Self:
        """Binding of the potential class or of its nearest parent."""
        klass = next((cls.bindings[k] for k in type(potential).__mro__ if k in cls.bindings), None)
        if klass is None:
            raise KeyError(f"{cls.__name__}: no binding for potential {type(potential).__name__}, available: "
                           f"{sorted(k.__name__ for k in cls.bindings)}")
        return klass(potential)
