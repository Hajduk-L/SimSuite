# Pack and Rewire

Build method for polymers whose local structure matters, first PMMA. Implemented in `simsuite-build` (`simsuite.build`): `PolymerSpec`, fragments, `groups`, motifs a and b, packer and rewirer. Open: analyzers, criteria and the flow as a pipeline.

## Idea

- Hypothesis: ester and carbonyl groups of neighbouring segments interlock like zippers.
- Flow: build fragments, pack with a bias, connect ends (rewire), equilibrate, check.
- Fragments are oligomers of `length` repeat units, `length = 1` builds monomers. Both stay selectable.
- Fragment ends are capped with H. Head and tail C of every unit are marked in `topology.head_tail`, the unit in `monomer_ids`.

## Tacticity

- Bernoulli statistics with `p_r`, the probability of a racemo dyad: atactic, syndiotactic (`p_r` near 1), isotactic (`p_r` near 0).
- Atactic for now `p_r = 0.77` (radical PMMA), still to be checked against literature.
- The dyad at a rewired junction follows `p_r` as well, so all dyads of the final chain obey the same statistics.

## Motifs

- What a zipper is, is described by an exchangeable `Motif`, scored per ester pair with a value in `[0, 1]`.
- Three motifs: (a) `dipole` antiparallel C=O pairs, (b) `interdigit` side groups interlocking over several units, (c) `stereocomplex` double helix as in the it/st-PMMA stereocomplex.
- Motifs are combined with weights, the best one is found through control cells and criteria.
- Geometry parameters are constructor arguments with estimated defaults, calibrated through control cells.
- The same `Motif` scores during packing and measures in the `ZipperAnalyzer`, so what is measured is what was built.
- Pairs in the same chain count only from `min_separation` repeat units apart along the chain (default 30).

## Packing

- Weighted Monte Carlo (`BiasedPacker`). `bias` sets the strength, `bias = 0` is a random packing.
- Verification: for every zipper cell a control cell with the same seed and `bias = 0` (`--set generator.bias=0`).
- Random insertion of rigid fragments jams at about 0.3 to 0.5 g/cm³. An engine stage compresses to `spec.density` afterwards.
- Compressing before or after the rewire is only the order of `stages`. Both variants are built and compared. Two compression variants are compared as well: UMA with `deform` (NVT) and OpenFF with NPT.

## Rewire

- Like Polymatic, but with an MLP: pull the capped ends together gently in a short MD run, remove the capping H at head and tail, enter the bond, pull to 1.54 Å, hold, minimize. Radicals exist only for a short time, so the MLP has no chance to transfer H between them.
- The suite keeps the topology, the MLP does not need it. Classical force fields only where unavoidable.
- The calculator is always LAMMPS (`LammpsEngine`), the potential (MLP or classical) is a constructor argument of the engine ({doc}`engine`).
- Rewire runs with an MLP (UMA-S, DPA4). If the MLP cannot handle the radical ends, the YAML selects a classical potential, there is no automatic switch.
- The 21-step protocol needs a classical force field (OpenFF Sage with NAGL charges): MLPs are reactive and chains would break at 600 K and 50,000 bar.
- MLPs then take over relaxation and production in block 2.
- System size is limited only by run time and GPU memory.

![Pack and Rewire UML](../uml/packrewire.svg)

Grey classes are ports of other blocks. Signatures, rules and an example recipe: {doc}`../reference/build`.

## Open

1. OpenFF parametrizes from the topology on every run, the force field group of the cell stays empty for now.
2. Motif geometry: start with estimated values, `Stereocomplex` after literature.
3. Check `p_r = 0.77` against literature.
4. Test radical ends with UMA-S and DPA4, otherwise a classical potential for the rewire.
5. Rigid fragments do not reach close ester contacts below about 3.6 Å, close pairs must form during compression. Packing and measuring may need different distances: packing with a large `r_max`, the `ZipperAnalyzer` with the physical one.
