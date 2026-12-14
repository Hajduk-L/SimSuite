# Cell

Signatures and rules of `simsuite.cell`. Concept in {doc}`../concepts/cell`, file layout in {doc}`hdf5-layout`.

## Functions

```python
# Core
Cell.materialize(self) -> Cell                                   # loads all fields now
Cell.edit(self) -> CellDraft                                     # with cell.edit() as draft: draft.structure.positions = x
CellDraft(parent: Cell | None = None)                            # without parent: new cell, groups via draft.structure = Structure(...)
CellDraft.cell -> Cell                                           # after the with block: validated, hashed, parent_id set
assemble(values: dict, meta: dict, source: FieldSource | None) -> Cell  # builds a loaded cell, for every CellStore and CellRepository

# Derived attributes (computed in derived, cached, never stored)
Structure.masses -> ndarray                                      # derived.masses(s: Structure), from elements via ase.data
Topology.angles -> ndarray                                       # derived.angles(t: Topology), (A, 3) from bonds
Topology.dihedrals -> ndarray                                    # derived.dihedrals(t: Topology), (D, 4) from bonds
Cell.molecule_ids -> ndarray                                     # derived.molecule_ids(c: ReadableCell), from bonds
Cell.unwrapped -> ndarray                                        # derived.unwrap(c: ReadableCell), via image_flags, else along bonds

# hashing
field_hash(key: str, value: ndarray | str) -> str               # hash of one field, key e.g. "structure/positions"
fingerprint(cell: ReadableCell) -> dict[str, str]                # hash per field, unloaded fields without loading
combine(hashes: list[str]) -> str                                # hash over hashes in fixed order
cell_id(field_hashes: dict[str, str]) -> str                     # combine per group, then over the groups
input_hash(spec: dict, recipe: dict, seed: int, versions: dict) -> str  # hash of the production

# Persistence
CellStore.save(cell: ReadableCell, path: Path) -> Path           # writes all fields with unit attribute
CellStore.load(path: Path) -> Cell                               # reads meta and table of contents, migrates old format_version
FieldSource.keys(self) -> set[str]                               # table of contents of the source
FieldSource.load(self, field: str) -> ndarray                    # reads one field
FieldSource.shape(self, field: str) -> tuple[int, ...]           # shape of a field without loading, for validation
```

## Validation

- On creation in `CellDraft.cell`: same `N` in all fields, bond indices in `[0, N)`, required fields present.
- Shapes are checked through `FieldSource.shape`, unloaded fields stay unloaded. Loaded cells are checked by the hash.
- If `topology` is present, `bonds` and `bond_orders` are required.

## Hashes

- Field hash: SHA-256 over key, dtype, shape and little endian bytes, never over file bytes.
- Strings in the field hash: dtype `str`, values as UTF-8 separated by a null byte.
- Group hash over the field hashes sorted by key, `cell_id` over the group hashes sorted by group name.
- `meta` does not enter `cell_id`.
- `input_hash` over spec, recipe, seed and tool versions.

## Loading and drafting

- A field missing from the table of contents is `None` at once, without file access.
- A lazily loaded field is checked against its hash, made read-only and kept in memory.
- `CellDraft` takes over unchanged fields without loading or copying them. New values are copied into the fixed dtype.
- If the draft changes content: `parent_id` = old `cell_id`, new `created`, `properties`, `status`, `reason`, `run` reset to `None` unless set in the draft.
- If the draft changes only `meta`: `cell_id`, `parent_id` and `created` stay.
- A cell only in memory has `source = None`.

## Format changes

- Additive only: never rename, never change meaning, unit or dtype.
- A breaking change needs a new `format_version` and a migration in `HDF5CellStore.migrations`.
- Migration n → n+1 changes fields and meta in memory (`Callable[[dict, dict], None]`), the file stays unchanged.
- Strings of a group (`forcefield.name`, `style` per term) are HDF5 attributes of the group.

## Field semantics

- `masses` from `ase.data.atomic_masses`. `unwrap`: with `image_flags` exactly `positions + image_flags @ box`, otherwise minimum image along bonds, unchanged without topology.
- `meta.status` is `accepted`, `rejected` or `None` (not judged yet), `meta.reason` lists the failed criteria of a rejected cell.
- `meta.run` is the run directory that produced the cell, prefixed with the producing machine (`compute-1:/runs/abc/03_21step`), `None` without run. Analyzers find log and trajectory through it.
- Tools without origin set `origin = (0, 0, 0)`, tools with another box orientation rotate in their translator function.

## Open

- Force field group: fixed together with the force field block, depends on the force field used.
