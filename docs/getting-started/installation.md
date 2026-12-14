# Installation

Requirements: Python 3.11 or newer, pip and a checkout of the repository.
Each machine installs only the sub-packages of its role (see {doc}`../concepts/packaging`).

| Role | Sub-packages | Typical use |
|---|---|---|
| Compute node | core, build, engine | Builds cells and runs LAMMPS, usually from the Docker image |
| Data node | core, repository | Hosts the cell database, analysis and front ends |
| Development | all, editable | Local work and tests |

## Release checkout

```bash
git clone <repository-url> simsuite && cd simsuite
git checkout vX.Y.Z
```

All sub-packages of one role come from the checkout in one pip call, otherwise pip looks for the `==` pins on PyPI.
Without a checkout, install from a tag only: `simsuite-<name> @ git+<repository-url>@vX.Y.Z#subdirectory=packages/<name>`, never with `--extra-index-url`.

## Compute node with Docker

The image `docker/engine/Dockerfile` brings the LAMMPS Python module (MPICH build), OpenFF, fairchem (UMA), deepmd-kit (DPA4) and SimSuite.
OpenFF is only available from conda-forge, the image therefore builds on miniforge.

```bash
docker build -f docker/engine/Dockerfile -t simsuite-engine .
docker build -f docker/engine/Dockerfile --build-arg TORCH_INDEX=https://download.pytorch.org/whl/cu128 -t simsuite-engine .   # GPUs newer than Pascal
docker run --gpus all -it --env-file .env -v <models>:/models -v <models>/hf_cache:/hf_cache -v $(pwd)/runs:/runs simsuite-engine
```

- Pascal GPUs (compute capability 6.1) need torch wheels for CUDA 12.6, which is the default `TORCH_INDEX`.
- `.env` holds `HF_TOKEN` for the UMA weights. It never enters the repository.

## Compute node with pip

```bash
pip install packages/core packages/build packages/engine
```

LAMMPS, OpenFF, fairchem and deepmd-kit are not pip dependencies. The engine imports them only when a potential is used, so install them yourself as in the Dockerfile.

## Data node

```bash
pip install packages/core packages/repository
```

## Development

```bash
pip install -e "packages/core[test]" -e packages/build -e packages/engine -e packages/repository
pytest                                                     # all installed sub-packages
pytest packages/core/tests packages/repository/tests       # tests of one role, here the data node
```

## After installing

Every installation gets its own `site.yaml` and `.env` from the templates in the repository root: {doc}`../how-to/set-up-a-site`.
