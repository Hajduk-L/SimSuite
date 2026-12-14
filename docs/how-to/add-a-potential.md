# Add a potential

A potential has two parts. The potential itself is a specialization of the engine-neutral root `Potential` in `simsuite.engine`: registry name, parameters, native unit system and the cell groups it reads. How LAMMPS runs it is a `LammpsBinding` registered for that potential class: `prepare` writes the data file and returns the LAMMPS header, `attach` hooks in after the header (e.g. `fix external`).

```python
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import numpy as np

from simsuite.cell import ReadableCell
from simsuite.engine import LammpsBinding, Potential, lammps_io


@dataclass
class MyPotential(Potential, name="mypot"):               # what the potential is
    package: ClassVar[str] = "my-mlp"                      # distribution whose version enters input_hash
    units: ClassVar[str] = "metal"
    local: ClassVar[tuple[str, ...]] = ("device",)         # from the node, not in input_hash
    model: Path = Path("model.pt")
    device: str = "cuda"


class MyPotentialLammps(LammpsBinding, potential=MyPotential):   # how LAMMPS runs it
    def prepare(self, cell: ReadableCell, prefix: Path) -> tuple[str, np.ndarray]:
        data = prefix.with_suffix(".data")
        lammps_io.write_atomic(cell, data)                # one type per element, alphabetical
        elements = " ".join(sorted(set(cell.structure.elements)))
        header = f"units metal\natom_style atomic\nread_data {data}\npair_style mypot {self.potential.model}\npair_coeff * * {elements}\n"
        return header, np.arange(len(cell.structure.elements))   # cell index per LAMMPS ID
```

```yaml
engine: {type: lammps, potential: {type: mypot, model: "${node.models}/my.pt"}}
```

Rules:

- The potential imports nothing engine-specific. LAMMPS code goes into the binding, which reaches the parameters through `self.potential`.
- Define potential and binding in the same module, so both register on import.
- Import heavy libraries inside the binding methods, never at module level, so the suite imports without them.
- Values arrive in `metal`. A potential with `units = "real"` lets the engine convert, its own data file must then be in `real` as well.
- Set `groups` if the potential reads more than `structure` (e.g. `("structure", "topology")`), the engine checks them before the run.
- Charge and spin from the cell come from `simsuite.engine.valence`.
- Machine-bound values that do not change the result (device) are local arguments, values that do (model files) are referenced from the node settings with `${node.<setting>}` ({doc}`../concepts/site`).
- Register by importing the module: inside SimSuite in `simsuite/engine/__init__.py`, outside through a plugin ({doc}`write-a-plugin`).
- Add tests that run without the library and mark tests that need it.

Existing potentials and their rules: {doc}`../reference/engine`.
