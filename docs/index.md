# SimSuite

Molecular dynamics with LAMMPS and machine learning potentials (MLP), starting with the construction of amorphous polymer cells.
SimSuite is a set of installable Python packages with fixed interfaces: every building block is an abstract class, every tool a registered specialization, selected by name from YAML or the terminal.

::::{grid} 1 2 2 3
:gutter: 3

:::{grid-item-card} Getting started
:link: getting-started/index
:link-type: doc

Install the packages of a role with pip or Docker and run a first build.
:::

:::{grid-item-card} Tutorials
:link: tutorials/index
:link-type: doc

Guided end-to-end examples.
:::

:::{grid-item-card} How-to guides
:link: how-to/index
:link-type: doc

Set up a site, add a potential, a fragment builder or a motif, write a plugin, make a release.
:::

:::{grid-item-card} Concepts
:link: concepts/index
:link-type: doc

Architecture, the cell, registry, units, site, packaging and versioning.
:::

:::{grid-item-card} Reference
:link: reference/index
:link-type: doc

API from docstrings, HDF5 layout, `site.yaml` and configuration files.
:::

:::{grid-item-card} Development
:link: development/index
:link-type: doc

Code rules, tests, docs build and UML.
:::
::::

```{toctree}
:hidden:

getting-started/index
tutorials/index
how-to/index
concepts/index
reference/index
development/index
```
