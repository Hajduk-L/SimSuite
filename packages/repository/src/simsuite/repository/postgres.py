"""PostgresRepository: rows via SQL in a dedicated PostgreSQL database, reachable through the transport of its node."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..site import Node
from .blobs import BlobStore
from .repository import CellRepository


@dataclass
class PostgresRepository(CellRepository, name="postgres"):
    package: ClassVar[str] = "psycopg"

    dsn: str                                                         # without host and port, e.g. "dbname=cells user=suite"
    schema: str
    tables: dict[str, str]
    blobs: BlobStore
    port: int = 5432
    node: Node = field(default_factory=Node)

    def _connect(self, **kwargs: Any) -> psycopg.Connection:
        host, port = self.node.endpoint(self.port)
        return psycopg.connect(self.dsn, host=host, port=port, **kwargs)

    def _sql(self, table: str, text: str, **parts: sql.Composable) -> sql.Composed:
        return sql.SQL(text).format(table=sql.Identifier(self.schema, self.tables[table]), **parts)

    def _select(self, table: str, text: str, params: list) -> list[dict[str, Any]]:
        with self._connect(row_factory=dict_row) as conn:
            return conn.execute(self._sql(table, text), params).fetchall()

    def _insert(self, rows: dict[str, list[dict[str, Any]]]) -> None:
        """All rows in one transaction, existing keys skipped with ON CONFLICT DO NOTHING."""
        with self._connect() as conn:
            for table, items in rows.items():
                for row in items:
                    text = self._sql(table, "INSERT INTO {table} ({cols}) VALUES ({vals}) ON CONFLICT DO NOTHING",
                                     cols=sql.SQL(", ").join(map(sql.Identifier, row)), vals=sql.SQL(", ").join(sql.Placeholder() * len(row)))
                    conn.execute(text, [Jsonb(v) if isinstance(v, dict) else v for v in row.values()])
