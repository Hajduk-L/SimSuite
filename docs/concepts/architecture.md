# Architecture and blocks

## Blocks

The suite has three blocks: cell construction, simulation and analysis.
Cell construction depends on both others: Grow and Compress and Pack and Rewire need MD runs (block 2), storing a cell requires checked material properties (block 3).
These dependencies run only through abstract interfaces ("ports"). Cell construction never calls LAMMPS or a concrete analysis program directly.

```mermaid
flowchart LR
    subgraph B1["Block 1: cell construction"]
        P[PolymerSpec + recipe] --> PL[CellBuildPipeline]
        PL --> DB[(CellRepository)]
    end
    subgraph B2["Block 2: simulation"]
        EN[Engine]
        PR[Protocol]
    end
    subgraph B3["Block 3: analysis"]
        AN[Analyzer]
    end
    PL -- "port: Engine.run()" --> EN
    PL -- "port: Analyzer.compute()" --> AN
    DB -- "Cell (standard form), engine translates itself (D6)" --> EN
```

All sub-packages, their classes and the planned parts in one diagram:

![Overview UML](../uml/overview.svg)

## Requirements

| ID | Functional requirement |
|----|-------------|
| F1 | A polymer is described declaratively: monomer, degree of polymerization, number of chains, tacticity, end groups, target density, temperature, seed. |
| F2 | There are several build methods (Grow and Compress, Pack and Rewire), the user picks one per polymer. |
| F3 | A build method is composed of exchangeable tools. New methods are new combinations of existing blocks or new specializations. |
| F4 | Every build yields a LAMMPS compatible structure. |
| F5 | Every cell is checked against polymer specific criteria (density, characteristic ratio, entanglement mass, tacticity, ester groups, ...). |
| F6 | Only cells meeting the criteria are stored with full provenance in a cell database and can be queried there as simulation input. |
| F7 | Operation from the terminal (CLI and configuration files). |
| F8 | Graphical front ends are optional and call the same library functions. |

| ID | Non-functional requirement |
|----|-------------|
| N1 | Exchangeability: every role (packer, force field, engine, ...) is an abstract class, tools are specializations. |
| N2 | Extensibility: new specializations register themselves and are selectable by name from YAML and CLI without changing existing code. |
| N3 | Loose coupling: classes exchange only the standard form of the cell. Format conversion lives in translator functions of each tool (D6). |
| N4 | Fixed formats for input, intermediate states and database entries. |
| N5 | Reproducibility: seed, recipe, polymer definition and tool versions are stored with every cell. |
| N6 | Resumption: an intermediate state is written after every stage, an aborted run can continue. |
| N7 | Execution: external programs run through an exchangeable executor ({doc}`execution`). |

## Application focus

| | PC (bisphenol A polycarbonate) | PMMA |
|---|---|---|
| Presumed key quantity | Entanglement mass M_e (literature: order of 1 to 2 kg/mol) | Ester and carbonyl groups interlock like zippers, tacticity (literature M_e: order of 10 kg/mol) |
| Consequence for the build | Chains must be several M_e long so an entanglement network forms. The large scale chain conformation must be right. | Local structure and stereochemistry along the chain must be controlled. |
| Build method | Grow and Compress | Pack and Rewire ({doc}`pack-and-rewire`) |
| Criteria (proposal) | Density, characteristic ratio C∞, M_e from primitive path analysis (Z1+) | Density, tacticity triads (mm/mr/rr), zipper fraction of ester pairs, intact bonds |

Literature values are orders of magnitude and must be checked before criteria are fixed.

- **Grow and Compress relaxes density, not necessarily large scale chain statistics.** For PC, C∞ or internal distances along the chain must therefore be checked. A third method (e.g. coarse graining with backmapping) must fit in without redesign.
- **MLPs and topology.** MLPs need no topology, but the build needs bonds (rewiring, chain identity, C∞, M_e). The cell therefore always carries the topology, separate from force field parameters. A cell with bonds simulated with an MLP needs `special_bonds lj/coul 1 1 1`, otherwise bonded neighbours are missing from the MLP neighbour list.

## Tools

| Tool | Purpose | Role in the design |
|---|---|---|
| RDKit | SMILES to 3D fragment, stereochemistry, bond graph | `RDKitFragmentBuilder`, translator `Cell <-> Mol` |
| Packmol | Packs molecules into a box with distance constraints, no bonds between molecules | possible `Generator` |
| LAMMPS | Minimization, MD, 21-step protocol, `fix bond/react`, `bond/create`, `bond/swap` | block 2: `LammpsEngine` |
| Polymatic | Simulated polymerization and reference of the 21-step protocol | algorithmic template for `ProximityRewirer`, no dependency |
| OpenFF (Sage, NAGL, Interchange) | Classical force field with fast AM1-BCC charges, export to LAMMPS | `OpenFFPotential`, replaces AmberTools/GAFF2 |
| EMC | Polymer builder and typing (PCFF, OPLS) | optional, license to check |
| RadonPy, PSP, pysimm | Complete pipelines | monolithic, at most an optional `Generator` |
| moltemplate | Templating of LAMMPS input | not needed, the suite writes data files itself |
| Z1+ | Primitive path analysis | block 3: `PPAAnalyzer` |

**21-step protocol** (Larsen et al., Abbott, Hart, Colina 2013): seven cycles of NVT at T_max, NVT at T_final and NPT at rising, then falling pressure up to P_max (typically 600 K and about 50,000 bar), finished by NPT at 1 atm. It is pure data, a step table with four parameters, and is a configuration of a generic protocol, not a class.

## Decisions

| ID | Decision | Reason |
|----|---|---|
| D1 | **One tool is one class, variants within a tool are recipes.** Different tools (Packmol, RDKit) are separate `Generator` specializations, their features are not mixed in one build. Different builds with the same tool are recipes of that class. Preparing fragments stays a separate role, because every generator needs ready molecule coordinates. | Clear separation of tools, reuse within a tool. |
| D2 | **Everything after generation is a `Transformer`** (`Cell -> Cell`): force field assignment, rewiring and MD stages share one interface. | Easy exchange of tools and communication between blocks. |
| D3 | **Topology and force field separate, in one data block.** Missing parts are `None`. Stored as HDF5 with one group per part ({doc}`cell`). | One hand-over object for all blocks, classical and MLP. |
| D4 | **Separate classes, MD only through the port `Engine`.** Build, hand to the engine, check properties, then discard, rework or store. | LAMMPS stays exchangeable, protocols are reusable. |
| D5 | **Criteria use the analyzers of block 3.** The analyzer computes, the criterion judges. Partly decided, see below. | No duplicated analysis code. |
| D6 | **Translators are functions of their tool**, without translator class or registry entry. | Translators are tailored to their tool, only the standard form travels between tools. |
| D7 | **One registry per abstract class** ({doc}`registry`), plugins through entry points ({doc}`site`). | Selection by name, extension without touching the core. |
| D8 | **All logic in the library.** CLI and front ends call the same functions, everything works in the terminal. | No duplicated code, the terminal stays complete. |

## Build flow

```mermaid
flowchart TB
    S[PolymerSpec + recipe + seed] --> H{"input_hash rejected before?"}
    H -- yes --> SK[skipped]
    H -- no --> F[FragmentBuilder<br/>monomer or oligomer in 3D]
    F --> G
    subgraph G["Generator: one class per tool"]
        G1["RDKit based generator<br/>recipes: grow, ..."]
        G2["Packmol generator<br/>recipes: pack, ..."]
    end
    G --> T["Transformer chain<br/>force field, rewiring, ..."]
    T --> E["SimulationStage through Engine (block 2)<br/>e.g. 21-step equilibration"]
    E --> K{property check}
    K -- met --> DB[("cell database<br/>accepted: blobs and row")]
    K -- rework --> T
    K -- not met --> X["rejected<br/>row with input_hash and reason only"]
    X --> DB
```

The recipe format is in {doc}`../reference/configuration`.

## Criteria (D5)

Decided:

- A single cell is judged. Values are time averages over a window of a run, the window length is set per criterion.
- Every criterion has a target value and an allowed relative deviation.
- All criteria must be met. If one fails, the cell is reworked, even if others are met.
- Rejected cells are logged with properties, recipe and reason to learn what leads to bad cells.

Open:

- Which rework follows which failed criterion and when a cell is finally rejected. This depends on criterion and process and is decided after first simulations, so the rule must be configurable.
- Time averages need run output (thermo log, trajectory), not only the final cell. Analyzers therefore need access to run data through `meta.run`.

## Planned interfaces

Implemented interfaces are in the {doc}`../reference/api/index`. Still to come, each a registry root:

```python
class Criterion(Registered, ABC):
    def check(self, cell: Cell) -> tuple[bool, dict[str, float]]: ...

class Analyzer(Registered, ABC):                      # block 3
    def compute(self, cell: Cell) -> dict[str, float]: ...
```

## Open questions

1. **Criteria and limits** per polymer: which properties, which ranges, which literature?
2. **PMMA zipper geometry:** three motifs are tested and combined, their geometry is open ({doc}`pack-and-rewire`).
3. **System size:** limited only by run time and GPU memory, with UMA-S on one GPU about 1000 atoms, with DPA4 possibly more. Open for PC: the number of M_e per chain.
4. **Execution:** runs on own nodes with few parallel jobs, no HPC scratch. LAMMPS is always the calculator, also for MLPs ({doc}`execution`).
5. **Further systems:** copolymers, blends, additives, crosslinked systems define the scope of `PolymerSpec`.

## Sources

- Abbott, Hart, Colina: Polymatic, a generalized simulated polymerization algorithm for amorphous polymers, Theor. Chem. Acc. 132 (2013) 1334
- RadonPy: <https://arxiv.org/abs/2203.14090>
- LAMMPS fix bond/react: <https://docs.lammps.org/fix_bond_react.html>
- Comparison of polymer builders: <https://pmc.ncbi.nlm.nih.gov/articles/PMC10302471/>
- PSP (Polymer Structure Predictor): <https://ramprasad.mse.gatech.edu/wp-content/uploads/2022/03/Hari_psp-paper_22-03.pdf>
- 21-step protocol as an implementation: <https://docs.quantumatk.com/manual/Types/PolymerEquilibration/PolymerEquilibration.html>
