# Engine

Signatures and rules of `simsuite.engine`. Concept in {doc}`../concepts/engine`.

## Functions

```python
Engine.run(self, cell: Cell, protocol: Protocol, workdir: Path) -> Cell
# LammpsEngine(Engine, name="lammps"): potential: Potential, node: Node = Node()   local = ("node",)

Potential.units: ClassVar[str]                                                   # native unit system: "metal" (eV, Å, ps) or "real" (kcal/mol, Å, fs)
Potential.groups: ClassVar[tuple[str, ...]]                                      # cell groups it reads, default ("structure",), openff ("structure", "topology")
Potential.check(self, cell: ReadableCell) -> None                                # ValueError if a group is missing

Binding.bindings: ClassVar[dict[type[Potential], type[Binding]]]                 # one table per binding root
Binding.__init_subclass__(cls, potential: type[Potential] | None = None) -> None # direct subclass: new root, potential: registers cls
Binding.of(cls, potential: Potential) -> Self                                    # binding of the potential class or its nearest parent, else KeyError
LammpsBinding.prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, ndarray] # writes the data file, returns header and cell index per LAMMPS ID
LammpsBinding.attach(self, lmp: lammps, cell: ReadableCell) -> None              # callback after the header, default: nothing
# OpenFFLammps, UMALammps, DPA4Lammps(LammpsBinding, potential=...)              # in lammps_binding.py, with guarded and default_plugin
# OpenFFPotential(Potential, name="openff"): force_field: str = "openff_unconstrained-2.2.1.offxml", charges: str = "openff-gnn-am1bcc-1.0.0.pt"
# UMAPotential(Potential, name="uma"): model: str = "uma-s-1p2p1", task: str = "omol", device: str = "cuda"   local = ("device",)
# DPA4Potential(Potential, name="dpa4"): model: Path, plugin: str | None = None, charge_spin: bool = True

Protocol(phases: tuple[Phase, ...], timestep: float = 0.0005, thermo: int = 100, dump_every: int = 100)   # timestep in ps
Phase(type: str, steps: int = 0, temp: float | None = None, press: float | None = None, couple: str = "iso",
      density: float | None = None, seed: int | None = None, etol: float = 0.0, ftol: float = 1e-3, maxiter: int = 1000,
      restraints: tuple[tuple[float, ...], ...] = (), k: float = 1.0, r0: float = 1.54)   # (i, j) or (i, j, start distance), k in eV/Å², r0 in Å
Protocol.load(path: Path) -> Protocol                                            # YAML

lammps_io.write_atomic(cell: ReadableCell, path: Path) -> None                    # data file for units metal, atom_style atomic, one type per element with mass
lammps_io.extract(lmp: lammps, order: ndarray, units: str) -> dict[str, ndarray]  # positions, velocities, box, origin, image_flags in metal, in cell order
valence.charge(cell: ReadableCell) -> int
valence.unpaired(cell: ReadableCell) -> int
```

Protocol files and stage examples: {doc}`configuration`.

## Protocol and phases

- Protocol values always in `metal`: temperature K, pressure bar, time ps, density g/cm³. For `real` the engine converts (fs = 1000 ps, atm = bar / 1.01325, Å/fs = Å/ps / 1000).
- Thermostat and barostat damp with a fixed 100 and 1000 time steps.
- `seed` creates start velocities at `temp`, without `seed` the cell velocities apply.
- `restraints`: harmonic pull per atom pair through `fix restrain bond` with `fix_modify energy yes`, only during this phase. The engine maps cell indices to LAMMPS IDs and `k` for `real` to kcal/mol/Å².
- Energy `k (r - r0)²`, force `2 k Δ`. With a start distance the target distance moves from the start to `r0` during an MD phase, so Δ stays small. Without a start distance `r0` applies at once.
- `fix restrain` always needs both `r0start` and `r0stop`, otherwise LAMMPS reads the next `bond` as a number.
- `deform`: box isotropically from the current edge to the edge from mass and `density`, NVT at `temp`, `remap x`.
- `write_data` after every phase, at the end `<name>_out.data` for inspection. The engine builds the new cell through `CellDraft` from the state of the running instance.
- `LammpsBinding.prepare` returns `order`, the cell index per LAMMPS ID (OpenFF sorts by molecule). The engine sets `atom_modify map yes sort 0 0` and reorders on extraction.
- Exceptions in the `fix external` callback are swallowed by ctypes. `guarded` (in `lammps_binding.py`) keeps the first one, the engine raises it after the run as `RuntimeError`.
- A missing LAMMPS, fairchem or OpenFF raises only on use, not on import of the suite.
- A run into an existing `workdir` does not overwrite but raises `FileExistsError`.

## Potentials

- `Potential` and its specializations import nothing engine-specific. Engine-neutral helpers stay with the potential: `openff.to_rdkit`, `uma.predictor`, `valence`.
- LAMMPS-specific code lives in `lammps_binding.py`: `LammpsBinding`, its three bindings, `guarded` and `default_plugin`.
- Every engine calls `potential.check(cell)` before it translates the cell, a missing group is a `ValueError` before the run starts.
- `Binding.of` raises `KeyError` naming the binding root and the potential when no binding exists, e.g. a potential from a plugin without a LAMMPS binding.
- Bindings are translators of their engine (D6), not registry entries: no `name`, no `config`, never in a recipe.
- Registry names and constructor arguments define `input_hash`. `device` of `uma` is a local argument and stays out of it.
- `openff` needs a topology with bond orders, the cell is translated into RDKit molecules (one per molecule). Charges go to Interchange only for isomorphically unique molecules, equal chains share their charges.
- `uma` needs only elements and positions, charge and spin through `valence`.
- `uma` below compute capability 7.0 (Pascal): no Triton, so `compile=False`, `execution_mode="umas_fast_pytorch"` and Triton overrides of torch off. Detected through `torch.cuda.get_device_capability()`.
- `uma`: the predictor is cached per composition (element counts, charge, spin), only the last one is kept. `merge_mole` fixes the model to one composition, another atom count (for example after the rewirer removes the capping H) needs a new one.
- `dpa4`: `pair_coeff * *` with the elements in the type order of `write_atomic` (alphabetical), `charge_spin` from `valence` as for UMA.
- `plugin` loads the deepmd plugin, by default `deepmd/lib/libdeepmd_lmpplugin.so` of the installed deepmd-kit. The plugin needs a LAMMPS with MPI (conda variant mpich).
- DPA4 on Pascal GPUs runs on the CPU only, because AOTInductor always generates Triton kernels for CUDA. Freezing for CPU: `CUDA_VISIBLE_DEVICES= DP_TRITON_INFER=0 DP_TF32_INFER=0 dp --pt freeze -c <ckpt>.pt -o <name>-cpu.pt2`.
- DPA4 and DPA4C both run through `DPA4Potential` and differ only in freezing: DPA4 with `dp --pt freeze`, DPA4C with `dp --pt-expt freeze`.
- Only `pair_style deepmd` for now, not `deepmd/kk`: according to deepmd-kit issue 5983 the global virial is missing there, pressure and NPT would be wrong.
- Standard valences: H 1, C 4, N 3, O 2, S 2, F 1, Cl 1, Br 1, I 1. Unpaired electrons per atom = valence adjusted by the formal charge minus the sum of bond orders.

## Executor

Concept in {doc}`../concepts/execution`.

```python
Job(cell: Cell, recipe: dict, workdir: str)                        # recipe = {"engine": {...}, "protocol": {...}}, workdir on the target node
Job.run(self) -> Cell                                              # here: Engine.create(engine).run(cell, protocol, <workdir>/run)
Job.files(self) -> dict[str, bytes]                                # {"cell.h5": ..., "recipe.yaml": ...}
Job.load(workdir: Path) -> Job                                     # from the files in workdir, on the target node
Executor.run(self, job: Job) -> Cell
# LocalExecutor(Executor, name="local")
# RemoteExecutor(Executor, name="remote"): node: Node = Node(), command: list[str] = ["python", "-m", "simsuite.engine.run"]
RemoteExecutor.launch(self, workdir: str) -> None                  # starts command + [workdir] on the node, seam for a batch system
run.main(argv: list[str] | None = None) -> None                    # loads the job from <job dir>, runs it, writes result.h5
Node.execute(self, command: list[str]) -> bytes                    # stdout, CalledProcessError on failure
Transport.execute(self, address: str, command: list[str]) -> bytes
config.dump(data: dict) -> str
```

Job directory on the target node:

```text
<workdir>/cell.h5          # input cell, HDF5CellStore
<workdir>/recipe.yaml      # engine and protocol
<workdir>/run/             # workdir of the engine (data files, log, trajectory)
<workdir>/result.h5        # new cell, HDF5CellStore
```

Example: the hub dispatches a run to `compute-1`.

```yaml
# site.yaml of the hub
node: {name: data-1}
members:
  - {name: compute-1, address: compute-1.example.org, transport: {type: ssh, user: simsuite}}
services:
  compute-1:
    type: remote
    node: compute-1
    command: [/opt/simsuite/bin/python, -m, simsuite.engine.run]
```

```python
executor = Site.load().service("compute-1", Executor)
recipe = {"engine": {"type": "lammps", "potential": {"type": "uma"}}, "protocol": config.load(Path("compress.yaml"))}
new = executor.run(Job(cell, recipe, "/scratch/simsuite/job-0001"))
```

### Rules

- The recipe holds plain YAML values only. `Job.run` creates the engine through the registry and the protocol with `from_config`, so a recipe that runs locally runs remotely unchanged.
- The recipe travels unresolved. `Job.run` creates the engine through `Site.create` of the node that runs it (`Site.find`), so `${node.<setting>}`, local arguments such as `device` and the node name in `meta.run` are those of that node.
- `workdir` is a path on the node that runs the job, also for `local`. The engine always works in `<workdir>/run`, so `meta.run` looks the same for every executor.
- A job directory is used once. The engine raises `FileExistsError` for an existing `run`, the executor does not check beforehand.
- `remote` sees neither address nor transport. It writes and reads through `node.write` and `node.read` and starts the entry point through `node.execute`.
- `command` is the interpreter with the module on the target node (e.g. the python of a venv), the job directory is appended. The node runs the `simsuite` installed there, its version must match the hub ({doc}`../concepts/packaging`).
- A failed run raises `RuntimeError` with the node, the job directory and the stderr of the entry point. Run data stays in the job directory on the node.
- The result is loaded completely before it is returned, the cell does not depend on a file of the transfer.
- `run` is the only entry point on the target node. It reads and writes only inside the job directory and prints nothing on success.
- `Transport.execute` passes the command as a list. `ssh` quotes every element for the remote shell, `direct` runs it without a shell.

## Image

- fairchem pins torch, then the same version is reinstalled from `TORCH_INDEX` (cu126 for Pascal, otherwise sm_61 is missing).
- deepmd-kit 3.2.1 is built from source against the torch of fairchem, `DP_LAMMPS_VERSION` must match the conda LAMMPS exactly (`stable_22Jul2025_update6`), LAMMPS variant mpich.

## Reference measurement

128 atoms, minimization to a force norm below 0.4 eV/Å, all three with nearly equal energy:

| Potential | Device | Time per force evaluation | Memory |
|---|---|---|---|
| UMA-S 1.1 | Pascal workstation GPU | 92 ms | 1.3 GB VRAM |
| DPA4-Nano | CPU, 8 threads | 27 ms | 425 MiB RAM |
| DPA4C-Nano | CPU, 8 threads | 3.7 ms | 301 MiB RAM |

## Open

1. DPA4C with nonzero charge: deepmd-kit PR 6217 (folded charge conditioning in `pt_expt`) is open, until then check charged systems with DPA4C. `charge_spin 0 1` works with both models.
2. Check the formula for unpaired electrons on charged atoms against RDKit.
3. Model identity in `meta.provenance` (e.g. checksum of the frozen `.pt2`, versions of fairchem and deepmd-kit): a potential could expose it, the engine would write it.
4. `Protocol.commands` still translates phases into LAMMPS commands and `units` into LAMMPS unit styles. A second engine needs its own translation of `Protocol`, analogous to the bindings.
