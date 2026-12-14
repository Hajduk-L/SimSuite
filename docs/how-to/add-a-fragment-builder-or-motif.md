# Add a fragment builder or motif

Both are registry roots in `simsuite.build` ({doc}`../reference/build`). A new specialization needs a unique lower case `name`, typed constructor arguments with defaults and the abstract methods.

## Fragment builder

```python
from dataclasses import dataclass

from simsuite.build import FragmentBuilder, PolymerSpec, new_cell
from simsuite.cell import Cell


@dataclass
class MyBuilder(FragmentBuilder, name="mybuilder"):
    length: int = 1

    def build(self, spec: PolymerSpec, seed: int) -> list[Cell]:
        structure, topology = ...                          # translate from your tool, metal units, H capped ends
        return [new_cell(structure, topology, spec, self, seed)]
```

- Fragments carry `topology` with bond orders, `monomer_ids` and `head_tail` (1 head C, 2 tail C), the packer and rewirer rely on them.
- `new_cell` fills `meta` from spec, `self.config` and seed, so the build stays reproducible.

## Motif

```python
from dataclasses import dataclass

import numpy as np

from simsuite.build import Motif
from simsuite.build.groups import Frame


@dataclass
class MyMotif(Motif, name="mymotif"):
    r_max: float = 6.0

    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        ...                                                # (P,) in [0, 1] for ester pairs (P, 2)

    def place(self, frame: Frame, target: int, local: np.ndarray, own: Frame, rng: np.random.Generator) -> np.ndarray | None:
        ...                                                # pose of the new fragment forming the motif with ester target, or None
```

- A motif knows neither packer nor analyzer: it scores pairs and proposes poses.
- Use `groups.outward` and `groups.minimum_image` for geometry under periodic boundaries.
- Calibrate defaults with control cells (`bias: 0`).

```yaml
generator: {type: biased, motifs: [{type: dipole}, {type: mymotif, r_max: 6.5}], weights: [1.0, 0.5]}
```

Register by importing the module in `simsuite/build/__init__.py`, or through a plugin ({doc}`write-a-plugin`).
