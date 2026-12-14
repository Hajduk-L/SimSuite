"""Registry (D7): roots, specializations and creation from configurations."""
from __future__ import annotations

import importlib.metadata
import inspect
from functools import cache
from dataclasses import fields, is_dataclass
from types import UnionType
from typing import Any, ClassVar, Self, Union, get_args, get_origin, get_type_hints

PLUGINS = "simsuite.plugins"                                         # entry point group for specializations from other packages


@cache
def load_plugins() -> None:
    """Imports all modules of the group PLUGINS once, their specializations register themselves on import."""
    for entry in importlib.metadata.entry_points(group=PLUGINS):
        entry.load()


class Registered:
    """Base of all roots: registering, creating, listing."""

    registry: ClassVar[dict[str, type]]
    name: ClassVar[str]
    package: ClassVar[str] = "simsuite-core"
    local: ClassVar[tuple[str, ...]] = ()                            # arguments bound to the machine that do not change the result
    config: dict | None = None

    def __init_subclass__(cls, name: str | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if Registered in cls.__bases__:
            cls.registry = {}
        if name is None:
            return
        if name != name.lower() or name in cls.registry:
            raise TypeError(f"{cls.__name__}: name {name!r} is a duplicate or not lowercase")
        cls.name = name
        cls.registry[name] = cls

    @classmethod
    def available(cls) -> list[str]:
        load_plugins()
        return sorted(n for n, k in cls.registry.items() if issubclass(k, cls))

    @classmethod
    def create(cls, config: dict, local: dict | None = None) -> Self:
        """local fills the local arguments the config leaves out, in nested objects too, local arguments never enter config."""
        args = dict(config)
        kind = args.pop("type")
        if kind not in cls.available():
            raise KeyError(f"{cls.__name__}: unknown type {kind!r}, available: {cls.available()}")
        klass = cls.registry[kind]
        hints = get_type_hints(klass.__init__)
        args = {k: v for k, v in (local or {}).items() if k in klass.local} | args
        args = {k: _convert(klass, k, hints.get(k, Any), v, local) for k, v in args.items()}
        obj = klass(**args)
        bound = inspect.signature(klass).bind(**args)
        bound.apply_defaults()
        object.__setattr__(obj, "config", {"type": kind, **{k: _plain(v) for k, v in bound.arguments.items() if k not in klass.local}})
        return obj

    @classmethod
    def version(cls) -> str:
        return importlib.metadata.version(cls.package)


def from_config(t: type, value: dict) -> Any:
    """Root or dataclass from a dict, values converted to the annotated types as in create."""
    return _nest(t, value)


def _nested(t: Any) -> bool:
    """Root of the registry or dataclass without registry, both are created from a dict."""
    return isinstance(t, type) and (issubclass(t, Registered) or is_dataclass(t))


def _nest(t: type, value: dict, local: dict | None = None) -> Any:
    if issubclass(t, Registered):
        return t.create(value, local)
    hints = get_type_hints(t)
    return t(**{k: _convert(t, k, hints.get(k, Any), v, local) for k, v in value.items()})


def _convert(owner: type, arg: str, typ: Any, value: Any, local: dict | None = None) -> Any:
    """Converts a value from YAML to the annotated type, nested roots are created."""
    if value is None or typ is Any:
        return value
    options = [a for a in get_args(typ) if a is not type(None)] if get_origin(typ) in (Union, UnionType) else [typ]
    for t in options:
        base, inner = get_origin(t) or t, get_args(t)
        if _nested(base) and isinstance(value, dict):
            return _nest(base, value, local)
        if base in (list, tuple) and inner and _nested(inner[0]):
            return base(_nest(inner[0], v, local) if isinstance(v, dict) else v for v in value)
    if any(isinstance(value, get_origin(t) or t) for t in options):
        return value
    try:
        return (get_origin(options[0]) or options[0])(value)
    except (TypeError, ValueError) as e:
        raise TypeError(f"{owner.__name__}.{arg}: expected {typ}, value {value!r}") from e


def _plain(value: Any) -> Any:
    """Nested objects appear in config as their own config, dataclasses as a dict of their fields."""
    if isinstance(value, Registered):
        return value.config
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value)}
    return [_plain(v) for v in value] if isinstance(value, (list, tuple)) else value
