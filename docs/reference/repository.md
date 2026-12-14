# Cell database

Signatures, rules and storage layout of `simsuite.repository`. Concept in {doc}`../concepts/repository`.

## Functions

```python
# CellRepository (abstract)
CellRepository.add(self, cell: ReadableCell) -> str                # accepted: blobs and row, rejected: row only, returns cell_id
CellRepository.get(self, cell_id: str) -> Cell                     # loads lazily, accepted cells only
CellRepository.query(self, where: list[str]) -> list[Meta]         # ["spec.name=PC", "properties.rho>1.18"], empty = all
CellRepository.history(self, cell_id: str) -> list[Meta]           # chain over parent_id, newest first
CellRepository.resolve(self, cell_id: str) -> str                  # full ID from a unique prefix of at least 8 characters

# PostgresRepository(CellRepository, name="postgres")
PostgresRepository.dsn: str                                        # without host, port and password, e.g. "dbname=simsuite user=simsuite"
PostgresRepository.schema: str                                     # schema of the tables
PostgresRepository.tables: dict[str, str]                          # {"cells": "cells", "blobs": "blobs"}
PostgresRepository.blobs: BlobStore
PostgresRepository.port: int = 5432                                # port of the database on its node
PostgresRepository.node: Node                                      # node of the database, local by default

# BlobStore (abstract) and specializations
BlobStore.upload(self, data: bytes, key: str) -> str               # returns file_id, a repeated upload adds no second file
BlobStore.download(self, file_id: str) -> bytes
DirectoryBlobStore(path: str, node: Node)                          # name="directory", file_id = "<key[:2]>/<key>.h5"

# BlobFieldSource(FieldSource)
BlobFieldSource.keys(self) -> set[str]                             # fields from meta.field_hashes
BlobFieldSource.load(self, field: str) -> ndarray                  # downloads the blob by its file_id and reads dataset "data"
```

Configuration as a service in `site.yaml`:

```yaml
services:
  repository:
    type: postgres
    node: data-1                                           # entered node, transport direct or ssh
    dsn: "dbname=simsuite user=simsuite"
    schema: simsuite
    tables: {cells: cells, blobs: blobs}
    blobs: {type: directory, node: data-1, path: /srv/simsuite/blobs}
```

## Storing

- `add` requires `meta.status` in {`accepted`, `rejected`}, otherwise `ValueError`.
- `rejected` requires `meta.reason`, `accepted` requires `meta.reason = None`.
- Order in `add`: first upload missing blobs, then the rows in `blobs`, last the row in `cells`. There is never a row in `cells` without its blobs.
- Blobs exist for arrays only. Strings of a group are stored in `texts`, their hashes in `meta.field_hashes`, `None` without strings.
- Missing blobs are the hashes without a row in `blobs`, existing ones are not uploaded again.
- Blob file: dataset `data` in the fixed dtype of the field, attribute `unit`, name `<hash>.h5`, subdirectory from the first two characters of the hash. A repeated upload adds no second file.
- If `add` stops after the upload, blobs without a row stay in the store, which is harmless.
- `PostgresRepository`: rows in `blobs` and `cells` in one transaction, each with `ON CONFLICT DO NOTHING`.
- An existing `cell_id` is never overwritten, `add` returns the existing ID.
- The database config does not enter `meta.recipe` or `input_hash`, moving the database changes no production.

## Loading and IDs

- `get` on a rejected cell is a `KeyError`, its data comes from `query`.
- A loaded field is checked against its hash by the cell, the database does not check again.
- Every function taking a `cell_id` (and the CLI) also takes a prefix and resolves it through `resolve`.
- `resolve`: fewer than 8 characters is a `ValueError`, no match a `KeyError`, several matches a `KeyError` listing them.
- `history` ends at `parent_id = None` or at the first ancestor not in the database.

## Query conditions

- Condition: `key op value` with `op` from `= != < <= > >=`, several conditions are combined with AND.
- A key is a field of `Meta` or a path into a `dict` field (`spec.name`, `recipe.stages.2.t_max`), numbers are list indices.
- An unknown field is a `KeyError` listing the fields, a missing path in a `dict` does not match.
- Values are read as `int`, then `float`, otherwise `str`. Conditions compare exactly, `cell_id` and `parent_id` are not abbreviated here.
- `where` becomes an SQL SELECT with `#>>` and casts, values are passed as SQL parameters. Keys are checked against the fields of `Meta`, no SQL from user text.
- Results are sorted by `created`.

## Tables

Credentials never go into YAML: the PostgreSQL password goes into `~/.pgpass`, `PGPASSWORD` or the `.env` of the site.
The suite does not create tables, the operator creates them once. There is no column `id`, primary keys are the hashes. Columns have no defaults, empty strings are never stored.

Table `cells`:

| Column | Type |
|---|---|
| `cell_id` | `text`, primary key, index for prefix search |
| `parent_id`, `input_hash` | `text`, one index each |
| `status`, `run` | `text` |
| `seed` | `bigint` |
| `created` | `timestamptz` |
| `format_version` | `int` |
| `reason` | `text[]` |
| `field_hashes`, `texts`, `spec`, `recipe`, `provenance`, `properties` | `jsonb` |

Table `blobs`:

| Column | Type |
|---|---|
| `hash` | `text`, primary key |
| `dtype`, `unit` | `text` |
| `shape` | `int[]` |
| `nbytes` | `bigint` |
| `file_id` | `text`, ID of the file in the blob store |
| `created` | `timestamptz` |

Directory of a `DirectoryBlobStore`:

```text
<path>/
└── ab/
    └── ab12…ef.h5      one field: dataset "data", attribute unit, name = field hash, subdirectory = first two characters
```

## Open

1. Migration of the tables for a new `format_version`.
