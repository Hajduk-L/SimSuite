# Cell

`Cell` is the immutable data block of one cell and the fixed interface between all blocks (D3, D6). Implemented in `simsuite-core` (`simsuite.cell`).

## Model

- Four groups: `structure` (required), `topology` (optional), `forcefield` (optional), `meta` (required). `None` always means "not present".
- Only what cannot be derived is stored. Derived quantities are computed attributes, marked `/` in the UML.
- All values in LAMMPS `metal` units ({doc}`units`). Tools convert only in their translator functions.
- Box in LAMMPS form: rows a = (lx, 0, 0), b = (xy, ly, 0), c = (xz, yz, lz), origin = (xlo, ylo, zlo).
- Elements as symbols (`"C"`), `head_tail` per atom: 0 none, 1 head, 2 tail.
- Reading is `const`: groups are frozen dataclasses, arrays are not writeable.
- Writing only through `CellDraft`. The result is a new `Cell` with `parent_id` pointing to the old one (cell history).
- Fields load lazily through a `FieldSource` and are checked against their hash on load.
- The core knows neither files nor tools: persistence through `CellStore`, every tool translates between cell and its own format.

| Element | Kind | Task |
|---|---|---|
| `ReadableCell` | protocol | Read interface without `edit()`, type of every function that only reads |
| `Cell` | frozen dataclass | `structure`, `topology`, `forcefield`, `meta`, internally `source` |
| `Structure`, `Topology`, `Meta` | frozen dataclass | Groups, fields in {doc}`../reference/hdf5-layout` |
| `ForceFieldParams`, `ForceFieldTerm` | frozen dataclass | Force field group, placeholder |
| `CellDraft` | builder | Mutable working copy of a cell |
| `hashing`, `derived` | utility | Hash functions, derived attributes |
| `CellStore`, `FieldSource` | abstract | Save and load, lazy loading of single fields |
| `HDF5CellStore`, `HDF5FieldSource` | specialization | HDF5 through h5py, the only place using h5py |

## Standard form

Which information does which tool need, and can it be derived without loss?

| Information | RDKit | Packmol | LAMMPS data | Z1+ | MLP | Derivable? |
|---|---|---|---|---|---|---|
| Positions | yes | yes | yes | yes | yes | no |
| Elements | yes | yes | indirectly (mass, type label) | no | yes | no |
| Box, PBC | no | yes (pack region) | yes | yes | yes | no |
| Bonds | yes | only in the molecule template | with `atom_style full` | as chain sequence | no | only unreliably from distances |
| Bond orders | yes | no | no | no | no | only unreliably (perception) |
| Formal charges | for charged species | no | no | no | no | only unreliably |
| Masses | | | yes | | | yes, from elements |
| Molecule IDs | | template assignment | with `atom_style full` | chain | | yes, from the bond graph |
| Angles, dihedrals (untyped) | | | with force field | | | yes, from the bond graph |
| Image flags | | | optional | for unwrapping | | yes, from bonds and box |
| Stereochemistry | yes | | | | | yes, from 3D and bonds |
| Monomer ID, head and tail | | | | backbone | | only expensively (substructure search), known at build time |
| Atom types, charges, parameters | | | with force field | | | only through a force field tool |
| Velocities | | | optional | | | no |

The true intersection is positions (and nearly always elements). The standard form therefore follows one rule: **what cannot be derived without loss is stored, what can be derived is computed and never stored twice.** No data contradicts itself and nothing has to be guessed later.

| Group | Required | Optional (`None` if missing) |
|---|---|---|
| `structure` | `positions`, `elements`, `box`, `origin`, `pbc` | `velocities`, `image_flags` |
| `topology` | `bonds`, `bond_orders` | `formal_charges`, `monomer_ids`, `head_tail` |
| `forcefield` | | whole group: `atom_types`, `charges`, terms with types and parameters, styles, `special_bonds` |
| `meta` | `format_version`, `cell_id`, `parent_id`, `input_hash`, `seed`, `recipe`, `spec`, `provenance` (tool versions, git commit), `created` | `properties`, `status`, `reason` (failed criteria), `run` (run directory) |

Bond orders are required: without them RDKit and force field tools would have to guess.

## Extensible HDF5

HDF5 is self-describing: fields are read by name, not position. An old reader reads a newer file and ignores additional fields, a new reader gets `None` for missing optional fields of an old file, and single fields or slices load without reading the whole file. Old files never break because changes are additive only, every file carries `format_version`, units are attributes of each field, and a breaking change needs a new version with a registered migration ({doc}`../reference/cell`).

## Hashes as IDs

A hash identifies, the metadata describe. Two hashes:

- `cell_id`: SHA-256 over the content (`structure`, `topology`, `forcefield`) in a fixed byte representation, not over the file. Built in layers: per field, per group over the field hashes, `cell_id` over the group hashes. Detects duplicates and verifies integrity on load. The topology hash, for example, stays the same through an equilibration.
- `input_hash`: SHA-256 over polymer spec, recipe, seed and tool versions. Identifies the production. Same `input_hash` with another `cell_id` means same recipe, different result (e.g. parallel MD that is not bitwise reproducible).
- `parent_id` chains the states into a history (build, equilibration, rework).

## Trajectories

Cells (HDF5 without trajectory) are small and always handed over. Trajectories stay where they were produced. `meta.run` names the run directory, analyzers fetch log and trajectory from there, so large files never travel between blocks.

## UML

![Cell UML](../uml/cell.svg)

Top to bottom: core, persistence, external libraries. Sizes: `N` atoms, `M` bonds, `K` entries of a term, `n` atoms per term, `T` types, `p` parameters per type. Notation in {doc}`../development/uml`.
