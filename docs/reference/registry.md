# Registry

Signatures and rules of `simsuite.registry` and `simsuite.config`. Concept in {doc}`../concepts/registry`.

## Functions

```python
# Registered
Registered.registry: ClassVar[dict[str, type]]                     # one per root
Registered.name: ClassVar[str]                                     # name of the specialization, e.g. "lammps"
Registered.package: ClassVar[str]                                  # distribution of the tool, default "simsuite-core"
Registered.config: dict | None                                     # set by create: type and all arguments including defaults
Registered.__init_subclass__(cls, name: str | None = None) -> None # creates registry on roots, registers with name
Registered.create(cls, config: dict, local: dict | None = None) -> Self   # Engine.create({"type": "lammps", "binary": "lmp"})
Registered.local: ClassVar[tuple[str, ...]]                        # machine-bound arguments that do not change the result, default ()
Registered.available(cls) -> list[str]                             # names in the subtree of cls
Registered.version(cls) -> str                                     # importlib.metadata.version(cls.package)
from_config(t: type, value: dict) -> Any                           # root or dataclass from a dict, values converted as in create
load_plugins() -> None                                             # imports the entry points of simsuite.plugins once

# config
config.load(path: Path) -> dict                                    # YAML to dict
config.override(cfg: dict, sets: list[str]) -> dict                # ["stages.2.t_max=650"] → cfg["stages"][2]["t_max"] = 650
config.load_env(path: Path) -> None                                # KEY=VALUE lines, never overrides the environment
```

## Rules

- `name` is unique per root and lower case. A duplicate name raises `TypeError` on import.
- The same name in different roots is allowed (`rdkit` as fragment builder and as generator).
- `create` returns only classes from the subtree of `cls`. A foreign or unknown `type` is a `KeyError` listing `available()`.
- Unknown or missing arguments are reported by the constructor itself (`TypeError`).
- Nobody outside `Registered` touches `registry`, only `create` and `available`.
- Registration happens on import: every package imports its specializations in its `__init__.py`.
- `config` contains the constructor defaults, so a changed default changes `input_hash`.
- Nested objects appear in `config` as their own `config`, dataclasses without registry as `dict` of their fields.
- Type conversion: if a value does not match the annotation, `create` calls the type with the value. For `X | None`, `None` stays.
- A failed conversion names class, argument, expected type and value.
- Directly constructed objects (e.g. in tests) have `config = None`.
- Tools without Python package (e.g. a self-compiled binary) override `version()`.
- Every root of a sub-package sets `package` to its distribution (e.g. `Engine.package = "simsuite-engine"`), roots in the core inherit `simsuite-core`. All share one version ({doc}`../concepts/packaging`).

## `--set`

- Dots separate levels, numbers are list indices, the value is parsed as YAML (`0.4` → `float`).
- Intermediate levels must exist, only the last key may be new (e.g. a default not in the YAML).
- `override` checks neither names nor types, `create` and the constructor do that afterwards.
- `obj.config` contains the overridden values.
- Local arguments never enter `obj.config` and `input_hash`. `create(config, local)` fills those a config leaves out from `local`, in nested objects too, a value given in the config wins.
