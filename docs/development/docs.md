# Docs build

```bash
pip install -r docs/requirements.txt && sphinx-build -W docs docs/_build
```

- Sphinx with MyST Markdown and the pydata theme, versions pinned in `docs/requirements.txt`. Warnings are errors.
- Run from the repository root: the requirements install the sub-packages from the checkout, autodoc imports them. LAMMPS, OpenFF, fairchem, deepmd and torch are mocked.
- Structure after Diátaxis: `getting-started/`, `tutorials/` (learning), `how-to/` (tasks), `concepts/` (explanation), `reference/` (signatures, rules, formats, API), `development/`.
- A concept page explains, the matching reference page holds signatures, rules and tables. Nothing is written twice, pages link instead.
- Diagrams: PlantUML class diagrams as SVG ({doc}`uml`), flow charts as Mermaid code blocks.
- Every page in English. No installation specific names ({doc}`code-rules`).
