# Packaging and versioning

- One repository, one `main`, several installable sub-packages, so every node gets only the code it needs.
- The import stays `simsuite.<module>`: `simsuite` is a PEP 420 namespace package, every sub-package contributes sub-packages to it.
- One shared version for all sub-packages. A release is a git tag `vX.Y.Z` on `main`.

| Sub-package | Directory | Modules | Dependencies (pyproject) |
|---|---|---|---|
| `simsuite-core` | `packages/core` | `registry`, `config`, `site`, `cell` | numpy, h5py, scipy, ase, pyyaml |
| `simsuite-build` | `packages/build` | `build` | core, engine, numpy, scipy, ase, rdkit |
| `simsuite-engine` | `packages/engine` | `engine` | core, numpy, ase, rdkit |
| `simsuite-repository` | `packages/repository` | `repository` | core, numpy, h5py, psycopg[binary] |

```text
pyproject.toml                      # pytest configuration for all sub-packages only
packages/<name>/pyproject.toml      # distribution simsuite-<name>
packages/<name>/src/simsuite/<module>/
packages/<name>/tests/
packages/core/tests/cellhelpers.py  # shared test helpers (butane, MemorySource, new_cell)
```

Roles and their sub-packages: {doc}`../getting-started/installation`.

## Versioning

- `version` is set in every `packages/*/pyproject.toml`, all carry the same value.
- Sub-packages pin each other with `==` to this version, so an installation always matches exactly one tag.
- `packages/core/tests/test_versions.py` checks equal versions and matching pins of all present sub-packages.
- `Registered.version()` is the version of the distribution in `Registered.package` ({doc}`registry`). Both enter `input_hash`.

Release steps: {doc}`../how-to/make-a-release`.

## Rules

- No `src/simsuite/__init__.py` in a sub-package, it would hide the others.
- Every module belongs to exactly one sub-package. Imports only along build → engine → core and repository → core.
- The dependencies of a sub-package follow from its own imports, even if core already brings them.
- Heavy runtime dependencies (lammps, openff, fairchem, deepmd) are imported by engine only when used and are not in pyproject.
- The names `simsuite-<name>` are never published on PyPI, not even as placeholders.
- `testpaths` in the root `pyproject.toml` collects all tests, `pythonpath` and `-p cellhelpers` make the shared helpers available everywhere.
- The engine tests build fragments with build and therefore run only in the compute node role.
- A new sub-package (e.g. `simsuite-analysis`) gets `packages/<name>/` after the same pattern and an entry in the roles.
- Node specific things (addresses, transports, device, paths) never go into the sub-packages, they belong in `site.yaml` ({doc}`site`).
- Connectors to specific platforms are separate packages and register through the entry point group `simsuite.plugins`.

## Open

- Sub-package `simsuite-analysis` and its role.
- CI with protected branches and a check of the release tag against the version.
- An own package index (e.g. devpi on the data node, installed with uv and `index-strategy = "first-index"`) once there are more nodes.
