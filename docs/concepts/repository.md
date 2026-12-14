# Cell database

The cell database stores decided cells with their full provenance and makes them searchable (F6, D5). Implemented in `simsuite-repository` (`simsuite.repository`).

- It does not judge: the pipeline decides and sets `meta.status` before handing the cell over.
- `CellRepository` is a registry root. `PostgresRepository` keeps the rows in your own PostgreSQL, reached through its node of the {doc}`site`. Further backends come as plugins.
- Data lives where it fits its use: what is searched lives in tables, what is large and read by hash only lives as a file in a blob store (`BlobStore`).
- Table `cells`: one row per cell, the columns are the fields of `Meta` plus `texts` (the strings of the groups as `{field path: value}`, like the group attributes in HDF5).
- Table `blobs`: one row per blob with dtype, shape, unit, size and its `file_id` in the blob store.
- Blob store: the arrays of the cells are blobs, one HDF5 file per field, named by the field hash. A blob shared by several cells (e.g. the topology of derived cells) is stored once. `DirectoryBlobStore` keeps them in a directory on a node.
- A cell is its row in `cells` plus the blobs that `meta.field_hashes` points to.
- Accepted cells: blobs and row. Rejected cells: the row only (`input_hash`, spec, recipe, properties, reason).
- Before building, the pipeline checks through `input_hash` whether exactly this setup was rejected before, so no bad cell is simulated twice. `input_hash` includes the seed: the same setup with another seed is built.
- Append only: cells and blobs are never changed or deleted.
- Queries return `Meta`, `get` loads the fields lazily through `BlobFieldSource`.
- Conditions `key op value`, paths into `dict` fields with dots as in `--set`. IDs may be abbreviated as in git.
- Run data stays on the node where it was produced, `meta.run` points to it.
- The way to database and blob store comes from the node (`direct` or `ssh`), the specializations see neither address nor tunnel.

| Element | Kind | Task |
|---|---|---|
| `CellRepository` | abstract, root | Store, load, query, history, resolve IDs |
| `PostgresRepository` | specialization `postgres` | Rows through SQL, connection through the node |
| `BlobStore` | abstract, root | Stores blobs by field hash |
| `DirectoryBlobStore` | specialization `directory` | Blobs as files in a directory on a node |
| `BlobFieldSource` | specialization of `FieldSource` | Loads a field through its `file_id` |
| `HDF5CellStore` | from {doc}`cell` | Intermediate states in `workdir` and export of a cell as one file |

```python
repo = Site.load().service("repository", CellRepository)
if repo.query([f"input_hash={h}", "status=rejected"]): ...         # setup with this seed rejected before, skip
repo.add(cell)                                                     # cell.meta.status = "accepted" or "rejected"
hits = repo.query(["status=accepted", "spec.name=PC", "properties.rho>1.18"])
cell = repo.get(hits[0].cell_id)
HDF5CellStore().save(cell, Path("cell.h5"))                        # export as one file
```

![Repository UML](../uml/repository.svg)

Classes from cell and registry show only the members used here. Signatures, rules and table layout: {doc}`../reference/repository`.
