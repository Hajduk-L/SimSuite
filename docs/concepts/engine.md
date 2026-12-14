# Engine and potentials

Block 2 runs MD. Implemented in `simsuite-engine` (`simsuite.engine`), image `docker/engine/Dockerfile`, tested with OpenFF, UMA on GPU, DPA4 and DPA4C on CPU.

## Engine

- Port `Engine`: `run(cell, protocol, workdir) -> Cell`. The only specialization for now is `LammpsEngine`.
- LAMMPS runs through its Python module, not a binary. All phases of a protocol run in one LAMMPS instance.
- The engine translates itself (D6): cell to data file and back, units into those of the potential (`real`: fs, atm).
- The topology is never changed by the engine. Bond breaking by MLPs is checked afterwards by the `BondAnalyzer`.
- Every run writes into `workdir`, `meta.run` of the new cell is `<node>:<workdir>` with the node name of the site, `local:<workdir>` without a site. Real host names never enter a cell.

## Protocol

- `Protocol` is pure data: time step, output and a list of phases, always in `metal` (K, bar, ps, g/cm³).
- Phases: `minimize`, `nve`, `nvt`, `npt`, `deform` (shrink the box at NVT to a target density, without stress).

## Potentials

The potential is exchangeable and a root of its own, `Potential`, passed as constructor argument of the engine. `Potential` is engine-neutral: it describes what a potential is (registry name, parameters, native unit system `units`, the cell groups it reads). How an engine runs it is a binding of that engine: `LammpsBinding` holds the LAMMPS code, one binding per potential class (`class UMALammps(LammpsBinding, potential=UMAPotential)`), found along the class hierarchy. A second engine adds its own binding root and leaves the potentials untouched. The force field group of the cell stays empty for now, versions of force field and charge model go into `meta.provenance`.

| Potential | Kind | LAMMPS coupling | Units, atom style |
|---|---|---|---|
| `openff` | classical: OpenFF Sage without constraints, NAGL (AM1-BCC) charges, parametrized from the cell topology on every run through Interchange | data file and styles | `real`, `full` |
| `uma` | MLP: fairchem | `fix external` (fairchem-lammps), elements via masses | `metal`, `atomic` |
| `dpa4` | MLP: DeePMD-kit 3.2 or newer, PyTorch backend, frozen `.pt2` | `pair_style deepmd` with `charge_spin` | `metal`, `atomic` |

- `deform` is needed for UMA because `omol` is trained without stress, so NPT is not possible.
- Charge and spin for the MLPs come from the cell: charge = sum of `formal_charges`, unpaired electrons from standard valences and bond orders. An even number of unpaired electrons gives a singlet so radical ends can bond during the rewire, an odd number a doublet.
- The device (`cuda`, `cpu`) of `uma` is a local argument: it comes from the setting `device` of the node and does not change `input_hash` ({doc}`site`).
- The frozen `.pt2` (AOTInductor) is bound to GPU architecture and libtorch, so it is frozen per node and its path is a parameter. Recipes name it through the node, e.g. `model: ${node.models}/dpa4.pt2`.


![Engine UML](../uml/engine.svg)

Signatures, rules and measurements: {doc}`../reference/engine`. Running engines on other nodes: {doc}`execution`.
