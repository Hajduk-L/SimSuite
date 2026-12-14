# Units

**The standard is LAMMPS `metal`** (Å, eV, ps, g/mol, bar, e). It fits the MLPs in use: UMA requires `metal`, DPA4 runs natively in `metal`.

- The interface is fixed: the cell and all values (protocols, criteria, analysis, database) always travel in `metal`.
- Tools needing another system (e.g. classical force fields in `real`) convert in their translator function before the run and convert results back afterwards.
- There is no unit data type carrying values through the suite, that would only add conversions.
- Unit attributes on the HDF5 fields document `metal` and guard loading.

## LAMMPS unit systems

| Quantity | `real` | `metal` | `si` |
|---|---|---|---|
| Mass | g/mol | g/mol | kg |
| Length | Å | Å | m |
| Time | fs | ps | s |
| Energy | kcal/mol | eV | J |
| Velocity | Å/fs | Å/ps | m/s |
| Force | kcal/(mol·Å) | eV/Å | N |
| Temperature | K | K | K |
| Pressure | atm | bar | Pa |
| Charge | e | e | C |
| Density | g/cm³ | g/cm³ | kg/m³ |

## Units per tool

| Tool | Internal | In LAMMPS |
|---|---|---|
| UMA (fairchem) | eV, Å (ASE convention) | `fix external`, requires `units metal` |
| DPA4 (DeePMD-kit 3.2 or newer) | eV, Å, eV/Å | `pair_style deepmd` supports all units except `lj` and converts itself, usually `metal` |
| ASE | eV, Å, amu, pressure in eV/Å³, own time unit (about 10.18 fs) | through calculators, usually `metal` |
| GAFF2, AMBER, OPLS-AA, PCFF, CHARMM, OpenFF | kcal/mol, Å | `real` |
| GROMACS force fields | kJ/mol, nm, ps | only after conversion |
| RDKit | Å, force field energies (MMFF, UFF) in kcal/mol | none |
| Packmol | Å, no energies | none |
| DFT reference data (MLP training) | VASP: eV, Å. Gaussian, ORCA: Hartree, Bohr | none |

For the cell the difference is small: positions and box are Å in every system except `si`. Affected are velocities (Å/fs versus Å/ps), force field parameters (kcal/mol versus eV) and above all run and protocol data (time, energy, pressure in atm versus bar, e.g. P_max of the 21-step protocol).
