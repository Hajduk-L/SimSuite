# Tests

```bash
pip install -e "packages/core[test]" -e packages/build -e packages/engine -e packages/repository
pytest                                                     # all installed sub-packages
pytest packages/core/tests packages/repository/tests       # one role
```

- Tests live in `packages/<name>/tests/`. The root `pyproject.toml` collects them (`testpaths`) and loads the shared helpers `packages/core/tests/cellhelpers.py` as a plugin (`butane`, `MemorySource`, `new_cell`).
- Tests needing an optional library skip through `pytest.importorskip` (LAMMPS, OpenFF, fairchem, psycopg).
- Tests against real services or models run only when their environment variable is set:

| Variable | Enables |
|---|---|
| `SIMSUITE_TEST_DEVICE` | Device for UMA tests, default `cpu` |
| `SIMSUITE_TEST_UMA_MODEL` | UMA model for UMA tests, default the default of `UMAPotential` |
| `SIMSUITE_TEST_DPA4_MODEL`, `SIMSUITE_TEST_DPA4_PLUGIN` | DPA4 engine test with a frozen `.pt2` and optional plugin path |
| `SIMSUITE_TEST_REWIRE` | Rewire with a real MLP, `uma` or `dpa4` |
| `SIMSUITE_TEST_DSN` | PostgreSQL backend test in a fresh temporary schema |
| `SIMSUITE_TEST_REPOSITORY` | Live round trip against a configured repository (JSON config), only against test tables |

- Never skip or weaken a test to get green.
