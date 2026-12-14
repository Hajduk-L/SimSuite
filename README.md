# Welcome to SimSuite

SimSuite runs molecular dynamics with LAMMPS and machine learning potentials (UMA, DPA4) next to classical force fields (OpenFF).
Its first block builds amorphous polymer cells: fragments are packed with a bias towards chosen structural motifs, rewired into chains and equilibrated, then checked and stored with their full provenance in a cell database.

Every building block is an abstract class, every tool a registered specialization that you pick by name from YAML or the terminal. Cells are immutable, content hashed HDF5 data blocks in `metal` units.

| Sub-package | Content |
|---|---|
| `simsuite-core` | Cell, registry, configuration, site |
| `simsuite-build` | Cell construction (Pack and Rewire) |
| `simsuite-engine` | LAMMPS engine with OpenFF, UMA and DPA4 |
| `simsuite-repository` | Cell database (PostgreSQL and blob store) |

## Install

Python 3.11 or newer, from a checkout:

```bash
pip install -e "packages/core[test]" -e packages/build -e packages/engine -e packages/repository
pytest
```

Compute nodes use the Docker image `docker/engine/Dockerfile`, which brings LAMMPS and the potentials.

## Documentation

```bash
pip install -r docs/requirements.txt && sphinx-build -W docs docs/_build
```

- [Installation per role](docs/getting-started/installation.md) and [quickstart](docs/getting-started/quickstart.md)
- [Architecture](docs/concepts/architecture.md), [cell](docs/concepts/cell.md), [site](docs/concepts/site.md), [packaging and versioning](docs/concepts/packaging.md)
- [How-to guides](docs/how-to/index.md) and [reference](docs/reference/index.md)
