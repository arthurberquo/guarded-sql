import pytest
import sqlglot

from guarded_sql.guard import check, forbidden_tables, is_read_only


def parse(sql: str):
    return sqlglot.parse_one(sql, read="duckdb")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "SELECT a FROM t UNION SELECT b FROM t",
        "WITH x AS (SELECT 1) SELECT * FROM x",
        "SELECT * FROM (SELECT 1)",
        "SELECT 'drop table t'",
    ],
)
def test_queries_are_read_only(sql):
    assert is_read_only(parse(sql))


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE t",
        "DELETE FROM t",
        "CREATE TABLE x AS SELECT 1",
        "ALTER TABLE t DROP COLUMN a",
        "SET threads = 1",
        "WITH gone AS (DELETE FROM t RETURNING *) SELECT * FROM gone",
        "SELECT * INTO x FROM t",
    ],
)
def test_anything_that_writes_is_not(sql):
    assert not is_read_only(parse(sql))


def test_allowed_table_and_own_ctes_are_fine():
    tree = parse("WITH a AS (SELECT * FROM Flights) SELECT * FROM A")
    assert forbidden_tables(tree, {"flights"}) == set()


def test_other_table_is_reported_even_in_a_subquery():
    tree = parse("SELECT (SELECT max(x) FROM salaries) FROM flights")
    assert forbidden_tables(tree, {"flights"}) == {"salaries"}


def test_function_used_as_a_table_is_reported():
    assert len(forbidden_tables(parse("SELECT * FROM read_csv('/etc/passwd')"), {"flights"})) == 1


def test_schema_does_not_borrow_an_allowed_name():
    tree = parse("WITH x AS (SELECT 1) SELECT * FROM secret.flights, other.x")
    assert len(forbidden_tables(tree, {"flights"})) == 2


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM pay, (WITH pay AS (SELECT 1) SELECT * FROM pay) AS x",
        "WITH pay AS (SELECT * FROM pay) SELECT * FROM pay",
        "WITH a AS (SELECT * FROM pay), pay AS (SELECT 1) SELECT * FROM a",
    ],
)
def test_cte_name_only_counts_where_it_is_visible(sql):
    assert forbidden_tables(parse(sql), {"flights"}) == {"pay"}


@pytest.mark.parametrize(
    "sql",
    [
        "WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n) SELECT * FROM n",
        "WITH a AS (SELECT 1) SELECT * FROM (WITH b AS (SELECT * FROM a) SELECT * FROM b)",
        "WITH a AS (SELECT 1) SELECT * FROM a UNION SELECT * FROM a",
    ],
)
def test_visible_cte_is_accepted(sql):
    assert forbidden_tables(parse(sql), {"flights"}) == set()


def test_two_statements_are_refused():
    assert not check("SELECT 1; SELECT 2").allowed


def test_every_reason_is_reported():
    assert len(check("SELECT getenv('HOME') FROM secrets").reasons) == 2


def test_accepted_query_gets_a_row_limit():
    assert check("SELECT * FROM flights", max_rows=10).sql.endswith("LIMIT 10")


def test_invalid_sql_is_refused():
    assert check("SELEC * FRM flights").reasons
