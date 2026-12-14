# Configuration files

All files are YAML, read by `config.load` and turned into objects by `Registered.create` ({doc}`registry`). Every value can be overridden with `--set path=value`. All values in `metal` units.

| Purpose | File |
|---|---|
| Polymer definition | `polymer.yaml`, fields of `PolymerSpec` ({doc}`build`) |
| Build method | `recipe.yaml`, below |
| MD protocol | `protocol.yaml`, below |
| Cell | `cell.h5` ({doc}`hdf5-layout`) |
| Installation | `site.yaml` and `.env` ({doc}`site-yaml`) |

## Recipe

Preliminary, the criteria format depends on D5. Numbers are placeholders.

```yaml
fragments: {type: rdkit}
generator: {type: rdkit, recipe: grow, initial_density: 0.3}
stages:
  - {type: gaff2}
  - {type: simulation, engine: {type: lammps}, protocol: minimize.yaml}
  - {type: simulation, engine: {type: lammps}, protocol: 21step.yaml, t_max: 600, p_max: 50000}
criteria:
  - {analyzer: {type: density}, key: rho, target: 1.20, tolerance: 2.0, window: 100.0}   # tolerance in %, window in ps
```

The cell database is not part of the recipe, it is a service of the site.
A complete Pack and Rewire recipe is in {doc}`build`.

## Protocol

Fields of `Protocol` and `Phase` ({doc}`engine`). Example `compress.yaml` (UMA, compression through `deform`):

```yaml
timestep: 0.0005
phases:
  - {type: minimize, ftol: 1.0e-3}
  - {type: nvt, steps: 2000, temp: 300.0, seed: 42}
  - {type: deform, steps: 20000, temp: 300.0, density: 1.18}
  - {type: nvt, steps: 5000, temp: 300.0}
```

Used from a recipe:

```yaml
stages:
  - {type: simulation, engine: {type: lammps, potential: {type: uma, device: cuda}}, protocol: compress.yaml}
  - {type: simulation, engine: {type: lammps, potential: {type: openff}}, protocol: compress_npt.yaml}
```

## CLI (planned)

```bash
simsuite cell tools                          # registered specializations per root
simsuite cell build polymer.yaml recipe.yaml --workdir run/ --seed 42
simsuite cell resume run/
simsuite cell check cell.h5 --criteria criteria.yaml
simsuite cell db list --where spec.name=PC --where "properties.rho>1.18"
simsuite cell db list --where status=rejected --where recipe.generator.recipe=grow
simsuite cell db history 3f9a1c2b            # IDs as a unique prefix of at least 8 characters
simsuite cell db export 3f9a1c2b cell.h5
```
