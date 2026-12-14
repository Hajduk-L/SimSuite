import pytest
from cellhelpers import new_cell

from simsuite.repository.repository import CellRepository, number, where_sql


class Empty(CellRepository):
    """Specialization without data, tests the logic before the first access."""

    def _select(self, table: str, sql: str, params: list) -> list:
        return []

    def _insert(self, rows: dict) -> None: ...


def test_number() -> None:
    assert number("3") == 3 and number("1.18") == 1.18 and number("PC") == "PC"


def test_where_sql() -> None:
    sql, params = where_sql(["status=accepted", "spec.name=PC", "properties.rho>1.18", "recipe.stages.2.t_max!=650"])
    assert sql == ('"status" = %s AND ("spec" #>> %s) = %s AND ("properties" #>> %s)::numeric > %s'
                   ' AND ("recipe" #>> %s)::numeric <> %s')
    assert params == ["accepted", ["name"], "PC", ["rho"], 1.18, ["stages", "2", "t_max"], 650]
    assert where_sql([]) == ("TRUE", [])


def test_where_sql_errors() -> None:
    with pytest.raises(KeyError, match="cell_id"):
        where_sql(["colour=red"])
    with pytest.raises(ValueError):
        where_sql(["status"])


def test_add_and_resolve_checks(butane: dict) -> None:
    repo = Empty()
    with pytest.raises(ValueError, match="status"):
        repo.add(new_cell(butane))
    with pytest.raises(ValueError):
        repo.resolve("3f9a1c2")
    with pytest.raises(KeyError):
        repo.resolve("3f9a1c2b")
    with pytest.raises(KeyError):
        repo.resolve("3f9a1c2b%")
