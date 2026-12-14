# Image of the compute node role: LAMMPS Python module (mpich), OpenFF, fairchem (UMA), deepmd-kit (DPA4) and SimSuite.
# Build in the SimSuite root directory:
#   docker build -f docker/engine/Dockerfile -t simsuite-engine .
# Pascal GPUs (sm_61) need torch with CUDA 12.6, newer cards: --build-arg TORCH_INDEX=.../cu128
FROM condaforge/miniforge3:latest

ENV PYTHONUNBUFFERED=1 \
    HF_HOME=/hf_cache

# mpich LAMMPS, because the deepmd plugin needs MPI symbols. Compilers for deepmd and AOTInductor (freezing on the CPU).
RUN mamba create -y -n simsuite -c conda-forge \
        python=3.12 "lammps=2025.07.22=*mpich*" openff-toolkit openff-interchange openff-nagl openff-nagl-models \
        rdkit ase scipy h5py pyyaml cxx-compiler cmake ninja \
 && mamba clean -afy

ENV PATH=/opt/conda/envs/simsuite/bin:$PATH

# fairchem pins the torch version, then the same version from TORCH_INDEX (conda brings a CPU torch through openff-nagl)
ARG TORCH_INDEX=https://download.pytorch.org/whl/cu126
RUN pip install --no-cache-dir fairchem-core fairchem-lammps \
 && pip install --no-cache-dir --force-reinstall "torch==$(python -c "import torch; print(torch.__version__.split('+')[0])")" --index-url ${TORCH_INDEX}

# deepmd-kit from source against the torch of fairchem (the PyPI wheel is built against another torch).
# DP_LAMMPS_VERSION must match the conda LAMMPS exactly ("22 Jul 2025 - Update 6"), otherwise "All pair coeffs are not set".
ARG DP_VARIANT=cpu
ARG DP_LAMMPS_VERSION=stable_22Jul2025_update6
ENV DP_VARIANT=${DP_VARIANT} DP_ENABLE_TENSORFLOW=0 DP_ENABLE_PYTORCH=1 DP_LAMMPS_VERSION=${DP_LAMMPS_VERSION}
RUN pip install --no-cache-dir dargs wcmatch einops ml_dtypes mendeleev array-api-compat msgpack mpich "vesin[torch]>=0.6" \
        "warp-lang<1.18" scikit-build-core setuptools_scm dependency_groups hatch-fancy-pypi-readme \
 && pip install --no-cache-dir --no-deps --no-build-isolation --no-binary deepmd-kit deepmd-kit==3.2.1

WORKDIR /simsuite
COPY packages/core ./packages/core
COPY packages/build ./packages/build
COPY packages/engine ./packages/engine
RUN pip install --no-cache-dir -e "packages/core[test]" -e packages/build -e packages/engine
COPY pyproject.toml ./

# Start: docker run --gpus all -it --env-file .env -v <models>:/models -v <models>/hf_cache:/hf_cache -v $(pwd)/runs:/runs simsuite-engine
# .env holds HF_TOKEN=<token> for the UMA weights, never in the repository
CMD ["bash"]
