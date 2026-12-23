import duckdb
import pytest

from guarded_sql.sandbox import open_sandbox, run


@pytest.fixture(scope="module")
def connection():
    connection = open_sandbox()
    yield connection
    connection.close()


def test_reads_work(connection):
    assert run(connection, "SELECT count(*) AS n FROM flights") == (["n"], [(81119,)])


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM flights",
        "SELECT * FROM read_text('/etc/hosts')",
        "SET enable_external_access = true",
    ],
)
def test_sandbox_stops_what_the_guard_might_miss(connection, sql):
    with pytest.raises(duckdb.Error):
        run(connection, sql)


def test_slow_query_is_interrupted(connection):
    with pytest.raises(duckdb.InterruptException):
        run(connection, "SELECT count(*) FROM flights a, flights b, flights c", timeout=0.2)
