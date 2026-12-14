# HDF5 layout

Format version 1 of `cell.h5`, written by `HDF5CellStore`. All units `metal` ({doc}`../concepts/units`), rules for changes in {doc}`cell`.

```text
cell.h5
├── attrs: format_version = 1, cell_id
├── structure/
│   ├── positions      float64 (N, 3)   attrs: unit = "Å"
│   ├── elements       str     (N)
│   ├── box            float64 (3, 3)   attrs: unit = "Å"
│   ├── origin         float64 (3)      attrs: unit = "Å"
│   ├── pbc            bool    (3)
│   ├── velocities     float64 (N, 3)   attrs: unit = "Å/ps"   optional
│   └── image_flags    int32   (N, 3)                          optional
├── topology/                                                  optional
│   ├── bonds          int64   (M, 2)
│   ├── bond_orders    float64 (M)
│   ├── formal_charges int8    (N)                             optional
│   ├── monomer_ids    int64   (N)                             optional
│   └── head_tail      int8    (N)                             optional
├── forcefield/                                                optional, placeholder
│   ├── attrs: name
│   ├── atom_types     str     (N)
│   ├── charges        float64 (N)      attrs: unit = "e"
│   ├── special_bonds  float64 (2, 3)
│   └── terms/<kind>/  style, atoms, type_ids, coeffs (unit per style)
└── meta/
    ├── attrs: cell_id, parent_id, input_hash, seed, created, status, run
    └── field_hashes, spec, recipe, provenance, properties, reason   (JSON strings)
```

## Intermediate states

A build writes `workdir/NN_<stage>/cell.h5` after every stage, which allows resuming. A LAMMPS data file only exists in the run directory, written by the translator of the engine.
