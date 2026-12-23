"""Decide from the parsed query, before it reaches the database, whether it may run.

The guard allows what it knows to be safe and refuses the rest. A list of forbidden words
does the opposite: it lets through everything its author did not think of.
"""

from collections.abc import Collection
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

DIALECT = "duckdb"
ALLOWED_TABLES = frozenset({"flights"})
MAX_ROWS = 1000

# DuckDB functions sqlglot does not model but that only compute on their arguments.
SAFE_FUNCTIONS = frozenset({"date_diff", "datediff", "epoch", "dayname", "monthname", "isodow"})

WRITES = (exp.DML, exp.DDL, exp.Drop, exp.Alter, exp.Command, exp.Into)


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    sql: str
    reasons: tuple[str, ...] = ()


def is_read_only(tree: exp.Expression) -> bool:
    """True when the whole statement only reads.

    Two things must hold:
    - the root is a query: `exp.Query` covers SELECT, UNION and WITH ... SELECT
    - no node inside it writes. `WITH gone AS (DELETE ...) SELECT ...` has a query at the
      root and a DELETE inside, and `SELECT ... INTO t` creates a table.
    """
    return isinstance(tree, exp.Query) and tree.find(*WRITES) is None


def forbidden_tables(tree: exp.Expression, allowed: Collection[str]) -> set[str]:
    """Return the sources the query reads that are neither allowed tables nor its own CTEs.

    - a function used as a source, such as `read_csv('x')`, has no name and is reported
    - a name with a schema or catalog is never allowed: `information_schema.flights` is not
      our `flights`, and a CTE has no schema
    - names are compared in lower case, because SQL ignores case here
    """
    allowed = {name.lower() for name in allowed}
    return {
        table.sql(DIALECT)
        for table in tree.find_all(exp.Table)
        if table.db or table.catalog or not (table.name.lower() in allowed or refers_to_cte(table))
    }


def refers_to_cte(table: exp.Table) -> bool:
    """True when the name is a CTE that this exact spot of the query can see.

    A name defined somewhere else in the query is not enough. In
    `SELECT * FROM salaries, (WITH salaries AS (SELECT 1) FROM salaries)` the first
    `salaries` is the real table.
    """
    name = table.name.lower()
    child, node = table, table.parent
    while node:
        if isinstance(node, exp.With):
            # Inside a CTE body: only the ones before it, or itself when recursive.
            position = node.expressions.index(child)
            visible = node.expressions[: position + bool(node.args.get("recursive"))]
            node = node.parent
        else:
            visible = node.ctes if isinstance(node, exp.Query | exp.Subquery) else []
        if name in {cte.alias.lower() for cte in visible}:
            return True
        child, node = node, node.parent
    return False


def unknown_functions(tree: exp.Expression) -> set[str]:
    """Functions sqlglot does not recognize, such as getenv or read_text."""
    return {
        node.name.lower()
        for node in tree.find_all(exp.Anonymous)
        if node.name.lower() not in SAFE_FUNCTIONS
    }


def check(sql: str, allowed: Collection[str] = ALLOWED_TABLES, max_rows: int = MAX_ROWS) -> Verdict:
    """Return the query ready to run, wrapped in a row limit, or the reasons to refuse it."""
    try:
        statements = [s for s in sqlglot.parse(sql, read=DIALECT) if s is not None]
    except SqlglotError as error:
        return Verdict(False, sql, (f"not valid SQL: {str(error).splitlines()[0]}",))
    if len(statements) != 1:
        return Verdict(False, sql, (f"expected one statement, got {len(statements)}",))

    tree = statements[0]
    reasons = []
    if not is_read_only(tree):
        reasons.append("the statement does more than read")
    if tables := forbidden_tables(tree, allowed):
        reasons.append(f"source not allowed: {', '.join(sorted(tables))}")
    if functions := unknown_functions(tree):
        reasons.append(f"function not allowed: {', '.join(sorted(functions))}")
    if reasons:
        return Verdict(False, sql, tuple(reasons))
    # Run the SQL that was checked, rendered from the tree, never the original text.
    return Verdict(True, f"SELECT * FROM ({tree.sql(DIALECT)}) AS answer LIMIT {max_rows}")
