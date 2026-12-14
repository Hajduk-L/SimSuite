# Registry

Every tool is selected by name from YAML or the terminal (D7). Implemented in `simsuite-core` (`simsuite.registry`, `simsuite.config`).

- Every abstract class of a block is a **root** with its own `registry` (name → class). A root is any direct subclass of `Registered`: `class Engine(Registered, ABC)`.
- A **specialization** registers itself on import: `class LammpsEngine(Engine, name="lammps")`. Without `name` nothing is registered, so abstract intermediate classes stay invisible.
- `create(config)` instantiates: `type` picks the class, all other keys go to the constructor.
- The typed constructor is the schema of the configuration, there is no separate schema file. `create` converts YAML values into the annotated type (`str` → `Path`, `str` → enum, `list` → `tuple`).
- Nested configurations are created recursively when the argument is a root or a `list` of a root. A dataclass argument without registry gets the `dict` as keyword arguments, without `type`.
- The registry knows neither YAML nor CLI, it only gets `dict`. `config` reads YAML and applies `--set` overrides through one generic function, without logic per file.
- Recipes within a tool (D1) are constructor arguments, translators are functions of their tool, neither is a registry entry.
- `create` stores the complete configuration, defaults included, on the object (`obj.config`). It enters `meta.recipe` and `input_hash`, so every run stays reproducible.
- Local arguments (`local`, e.g. `device` of `uma`) are bound to the machine but do not change the result. `create(config, local)` fills those a config leaves out, in nested objects too, and keeps them out of `obj.config`. `Site.create` passes the settings of its node ({doc}`site`).
- Specializations from other packages register through the entry point group `simsuite.plugins` ({doc}`../how-to/write-a-plugin`).

```yaml
stages:
  - {type: gaff2}
  - {type: simulation, engine: {type: lammps, binary: lmp}, protocol: 21step.yaml}
```

```python
@dataclass
class SimulationStage(Transformer, name="simulation"):
    engine: Engine        # the dict is created through Engine.create
    protocol: Path

stages = [Transformer.create(c) for c in config.load(path)["stages"]]
```

```bash
simsuite cell build polymer.yaml recipe.yaml --set generator.initial_density=0.4 --set stages.2.t_max=650
```

![Registry UML](../uml/registry.svg)

Top to bottom: configuration, core, roots, specializations. Roots and specializations are examples. Signatures and rules: {doc}`../reference/registry`.
