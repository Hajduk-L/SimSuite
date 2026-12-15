# Build (Pack and Rewire)

Signatures and rules of `simsuite.build`. Concept in {doc}`../concepts/pack-and-rewire`.

## Elements

| Element | Kind | Task |
|---|---|---|
| `PolymerSpec` | frozen dataclass | Monomer, units per chain, chains, `p_r`, end groups, density |
| `FragmentBuilder` | abstract, root | Builds fragments as `Cell` |
| `RDKitFragmentBuilder` | specialization `rdkit` | Oligomers with stereochemistry from `p_r`, 3D through RDKit |
| `Generator` | abstract, root | Start cell from fragments |
| `BiasedPacker` | specialization `biased` | Monte Carlo packing with motif bias |
| `Motif` | abstract, root | Score per ester pair |
| `DipolePair`, `Interdigitation`, `Stereocomplex` | specializations `dipole`, `interdigit`, `stereocomplex` | Variants a, b, c (c planned) |
| `Frame` | frozen dataclass | Geometry for motifs: positions, box, esters, following ester along the chain |
| `groups` | utility | Ester groups, stereo signs and `Frame` from the topology |
| `Transformer` | abstract, root | `Cell -> Cell` |
| `ProximityRewirer` | specialization `proximity` | Connects head and tail step by step: gentle pull, bond, hold and minimization through the engine |
| `Engine` | port (block 2) | Minimization and MD |
| `Analyzer` | port (block 3, planned) | `DensityAnalyzer`, `TacticityAnalyzer`, `ZipperAnalyzer`, `BondAnalyzer` |

## Functions

```python
PolymerSpec(name: str, monomer: str, units: int, chains: int, p_r: float, end_groups: tuple[str, str] = ("[H]", "[H]"), density: float = 1.0)
# monomer as SMILES with two [*], the first is the head, e.g. "[*]CC([*])(C)C(=O)OC", density in g/cm³

FragmentBuilder.build(self, spec: PolymerSpec, seed: int) -> list[Cell]          # chains * units / length fragments
# RDKitFragmentBuilder(FragmentBuilder, name="rdkit"): length: int

Generator.generate(self, spec: PolymerSpec, fragments: list[Cell], seed: int) -> Cell
# BiasedPacker(Generator, name="biased"): motifs: list[Motif], weights: list[float], bias: float = 1.0, trials: int = 200,
#     min_distance: float = 2.0, initial_density: float = 0.3, directed: float = 0.5

Motif.score(self, frame: Frame, pairs: ndarray) -> ndarray                       # pairs (P, 2) ester indices, result (P,) in [0, 1]
Motif.place(self, frame: Frame, target: int, local: ndarray, own: Frame, rng: Generator) -> ndarray | None
# pose of the new fragment in which one of its esters forms the motif with ester target, None if impossible
Frame(positions: ndarray, box: ndarray, esters: ndarray, following: ndarray)     # following (E,): next ester of the chain, -1 if none
# DipolePair(Motif, name="dipole"): r_max: float = 5.0, angle_min: float = 140.0, separation: float = 4.0, spread: float = 30.0
# Interdigitation(Motif, name="interdigit"): r_max: float = 7.0, offset: float = 5.5
# Stereocomplex(Motif, name="stereocomplex"): geometry open

groups.esters(cell: ReadableCell) -> ndarray                                     # (E, 4): C=O carbon, C=O oxygen, ester O, methyl C
groups.stereo(cell: ReadableCell, ends: bool = False) -> ndarray                 # (U,) sign per unit, 0 without stereocentre, ends: also at chain start
groups.frame(cell: ReadableCell) -> Frame
groups.outward(positions: ndarray, esters: ndarray, box: ndarray) -> ndarray    # (E, 3) outward direction per ester
groups.chain_position(cell: ReadableCell) -> ndarray                             # (N,) index of the unit along its chain
groups.ends(cell: ReadableCell) -> tuple[ndarray, ndarray]                       # free head C and free tail C
new_cell(structure: Structure, topology: Topology, spec: PolymerSpec, tool: Registered, seed: int) -> Cell  # meta from spec, tool.config, seed

Transformer.apply(self, cell: Cell, workdir: Path) -> Cell
# ProximityRewirer(Transformer, name="proximity"): engine: Engine, cutoff: float = 4.0, step: float = 0.5, max_cutoff: float = 6.0,
#     max_cycles: int = 50, min_separation: int = 30, motifs: list[Motif] = [], weights: list[float] = [], threshold: float = 0.5,
#     k: float = 1.0, pull_steps: int = 4000, join_distance: float = 3.0, bond_steps: int = 500, hold_k: float = 2.0,
#     hold_steps: int = 500, pull_temp: float = 300.0, min_contact: float = 1.8, maxiter: int = 500, seed: int = 0   # k, hold_k in eV/Å²

Analyzer.compute(self, cell: Cell) -> dict[str, float]                           # planned
# DensityAnalyzer -> rho, TacticityAnalyzer -> mm, mr, rr
# ZipperAnalyzer(motifs, weights, threshold, min_separation) -> zipper_fraction, zipper_length
# BondAnalyzer -> broken_bonds, new_bonds (distances against topology)
```

## Example recipe

`bias=0` gives the control cell:

```yaml
spec: {name: PMMA, monomer: "[*]CC([*])(C)C(=O)OC", units: 30, chains: 2, p_r: 0.77, end_groups: ["[H]", "[H]"], density: 1.18}
fragments: {type: rdkit, length: 5}
generator: {type: biased, motifs: [{type: dipole}, {type: interdigit}], weights: [1.0, 0.5], bias: 1.0, trials: 200, min_distance: 2.0}
stages:
  - {type: simulation, engine: {type: lammps, potential: {type: uma}}, protocol: compress.yaml}     # or openff with compress_npt.yaml
  - {type: proximity, engine: {type: lammps, potential: {type: uma}}, cutoff: 4.0, step: 0.5, max_cutoff: 6.0, max_cycles: 50, min_separation: 30}
  - {type: simulation, engine: {type: lammps, potential: {type: openff}}, protocol: 21step.yaml}
  - {type: simulation, engine: {type: lammps, potential: {type: uma}}, protocol: relax.yaml}
criteria:
  - {analyzer: {type: density}, key: rho, target: 1.18, tolerance: 2.0, window: 100.0}
  - {analyzer: {type: bonds}, key: broken_bonds, target: 0}
```

```bash
simsuite cell build pmma.yaml --set generator.bias=0
```

## Fragments

- `p_r` lies in `[0, 1]`, the dyads within a fragment are drawn with the seed after Bernoulli.
- End groups only `[H]` for now, others raise `ValueError`.
- Stereo sign of unit k: sign of `det[P - T, N - T, E - T]` with tail C `T`, head C `P` of the same unit, head C of the next unit or capping H `N`, and heaviest side group `E`.
- Equal signs of neighbouring units are meso, different signs racemo. The first unit of a fragment has sign 0 (its head is CH3).
- The fragment builder sets chirality tags, embeds, checks the signs geometrically, flips deviations and embeds again.
- The first unit of a fragment becomes a stereocentre only after connecting (head CH3 and α-methyl are equal). The builder picks the methyl C as head that gives the wanted sign, so all dyads of a fragment follow `p_r`.
- Fragments are not periodic (`pbc` false), box with 5 Å margin around the molecule.

## Packing

- `chains * units` must be divisible by `length`, otherwise `ValueError`.
- Box: cubic, edge from total mass and `initial_density` (default 0.3 g/cm³), periodic in all directions.
- Per fragment `trials` random poses and orientations, rejected at an atom distance below `min_distance` (with PBC).
- From the valid poses one is drawn with weight `exp(bias * S)`, `S` = weighted sum of the motif scores of all new ester pairs. This is a build rule, not Boltzmann statistics.
- A share `directed` of the trials calls `place` of a motif drawn by `weights` with a uniformly drawn target ester. On `None` a random pose is used.
- With `bias = 0` there are no directed trials, the control cell stays purely random.
- If a fragment finds no valid pose, the packer raises `RuntimeError` and no cell is built.
- Packed positions lie inside the box, `image_flags` keep molecules whole.

## Motifs

- A motif gets ester pairs and returns scores, it knows neither packer nor analyzer.
- Outward direction of an ester: bisector from the carbonyl C to its two O, pointing away from the backbone.
- `DipolePair.score`: 1 up to `r_max / 2`, then linear to 0 at `r_max`, times 0 below `angle_min`.
- `DipolePair.place`: stacked, C=O of a random new ester exactly antiparallel to the target, carbonyl C at `C_a + (O_a - C_a) + separation * n`. `n` is the normal of the target ester plane with random sign, spread around the C=O axis up to `spread` degrees. The outward direction of the new ester is parallel or antiparallel to the target's (random). Coplanar side by side is impossible: the O-CH3 group of each ester would point at the partner's C=O.
- `Interdigitation.place`: carbonyl C of a new ester midway between target and following ester plus `offset` along their outward direction, own outward direction exactly into the target chain, random rotation around it. Without following ester `None`.
- Defaults are placeable without collision (rigid fragments, 2 Å minimum distance), not physically calibrated. Share of successful directed placements:

| Pose | Monomer | Dimer | 5-mer |
|---|---|---|---|
| `dipole`, `separation` 3.2 Å | 0 % | 0 % | 0 % |
| `dipole`, `separation` 3.6 Å | 2.7 % | 1.0 % | 0.4 % |
| `dipole`, `separation` 4.0 Å | 14 % | 9 % | 2.6 % |
| `dipole`, `separation` 4.5 Å | 37 % | 23 % | 6.9 % |
| `interdigit`, `offset` 1 to 4 Å | 0 % | 0 % | 0 % |
| `interdigit`, `offset` 5.5 Å | 14 % | 16 % | 13 % |

## Rewire

- Candidates of a cycle: head-tail pairs with C-C distance below `cutoff`, shortest first, at most one bond per end.
- Forbidden: rings and zipper pairs of the same chain closer than `min_separation`. Chain lengths are free (the user decides when the final cell has good values), the run stops at `chains` molecules.
- A fixed upper limit `units` per chain led into a dead end in tests: 3 molecules of 4 units each with `units = 6`.
- Zipper pairs for `min_separation` are judged with `motifs`, `weights` and `threshold` like the `ZipperAnalyzer`. Without motifs this rule does not apply.
- The dyad at the junction is taken as racemo with probability `p_r`, otherwise meso. Both signs are known from the geometry before connecting (`stereo(ends=True)`).
- First an NVT run (`pull_steps`, `pull_temp`, `k`) pulls tail C and head C with their capping H together to `join_distance`, without radicals (engine run `pull`).
- Then per bond the capping H closest to the partner is removed (one of three at the head, the only one at the tail) and the bond is entered.
- Then, in the engine run `bond`: a short NVT run (`bond_steps`, `k`) with the target distance moving from there to 1.54 Å, holding at 1.54 Å with `hold_k` (`hold_steps`), minimization without pull. Radicals exist only for about 1000 steps.
- Reason: pulling the radical ends together over 2 ps let UMA transfer an H from the neighbour C of the tail to the head (disproportionation, the preferred termination of two PMMA radicals). DPA4 and DPA4C did not show this.
- Without the hold phase many pairs stop at about 2.5 Å (spring and repulsion in balance) and spring back to 3 Å without pull. Bonds hold from about 2.1 Å. With the hold phase 3 of 3 held in a test with DPA4C.
- Check per cycle: new bonds below 1.8 Å, no old bond above 2.0 Å, no atom pair below `min_contact` that is bonded neither directly nor through one atom (H2, H transfer, overlap).
- If single pairs fail, the cycle is repeated once with the same seed and only the successful pairs. Failed pairs are locked. A pure MLP minimization rarely brings ends 4 to 8 Å apart together, Polymatic uses the bond term of the force field for that.
- The spring force `2 k Δ` must stay well below the holding force of a C-C bond (dissociation energy about 3.6 eV, holding force roughly 3 to 4 eV/Å). A hard pull with `k = 5` at 4 Å (about 25 eV/Å) tore the head C out of the chain with DPA4C in a test and released H2.
- A cycle counts only if all new bonds are below 1.8 Å and no old bond is stretched beyond 2.0 Å. Otherwise the cell before the cycle stays, the failed pairs are locked (as pairs of units).
- If no eligible pair is left below `cutoff` (`eligible`), `cutoff` grows by `step` up to `max_cutoff`. Stop at the target number of chains or after `max_cycles`.
- If only the `p_r` draw rejects all eligible pairs, the next cycle draws again. Otherwise the rewirer stopped in a test at 3 or 4 instead of 2 molecules with pairs at 4.8 to 5.9 Å left.
- Every cycle is a new state through `CellDraft`, `meta.run` points to the run directory.
- After bonding the rewirer recomputes `image_flags` along the bonds, otherwise a chain joined across the periodic boundary falls apart on unwrapping.

## Analysis

- MLPs are reactive: after every MD stage `BondAnalyzer` checks the topology, deviations reject the cell with a reason.
- `ZipperAnalyzer` counts pairs with score above `threshold`, `zipper_length` is the mean number of consecutive pairs of two chains. Pairs of the same chain count only from `min_separation` units apart.
