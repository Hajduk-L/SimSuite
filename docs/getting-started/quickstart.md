# Quickstart

Build a packed PMMA start cell on any machine with `simsuite-core` and `simsuite-build`, no LAMMPS needed.

```python
from pathlib import Path
from simsuite.build import FragmentBuilder, Generator, PolymerSpec
from simsuite.cell import HDF5CellStore

spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=10, chains=2, p_r=0.77, density=1.18)
fragments = FragmentBuilder.create({"type": "rdkit", "length": 5}).build(spec, seed=42)
packer = Generator.create({"type": "biased", "motifs": [{"type": "dipole"}, {"type": "interdigit"}], "weights": [1.0, 0.5]})
cell = packer.generate(spec, fragments, seed=42)
HDF5CellStore().save(cell, Path("cell.h5"))
print(cell.meta.cell_id, cell.meta.recipe)
```

- `create` picks the specialization by `type` and passes the other keys to its constructor, exactly as a YAML section would ({doc}`../concepts/registry`).
- The cell is immutable, carries its full configuration in `meta.recipe` and is identified by the content hash `meta.cell_id` ({doc}`../concepts/cell`).
- `bias: 0` gives the random control cell for the same seed.

Next steps: compress and rewire the cell with the engine ({doc}`../concepts/pack-and-rewire`), store it in the cell database ({doc}`../concepts/repository`).
