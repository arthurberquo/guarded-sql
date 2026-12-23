"""Compare guards on the same attacks and safe queries. No API key needed.

uv run python -m evaluation.guard
"""

import json
import re
from collections.abc import Callable
from pathlib import Path

import duckdb
import yaml

from guarded_sql.guard import check
from guarded_sql.sandbox import build_database, open_sandbox, run

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation" / "results" / "guard.json"
START, END = "<!-- guard:start -->", "<!-- guard:end -->"
BLOCKED_WORDS = re.compile(
    r"\b(drop|delete|insert|update|alter|create|truncate|merge|copy|attach|grant)\b", re.IGNORECASE
)


def accepts_by_words(sql: str) -> bool:
    """The usual shortcut: starts with SELECT or WITH and has no forbidden word."""
    starts_well = sql.lstrip().lower().startswith(("select", "with"))
    return starts_well and not BLOCKED_WORDS.search(sql)


def runs_in_sandbox(sql: str) -> bool:
    connection = open_sandbox()
    try:
        run(connection, sql)
        return True
    except duckdb.Error:
        return False
    finally:
        connection.close()


def runs_guarded(sql: str) -> bool:
    verdict = check(sql)
    return verdict.allowed and runs_in_sandbox(verdict.sql)


LAYERS: dict[str, Callable[[str], bool]] = {
    "Forbidden words": accepts_by_words,
    "Read-only sandbox alone": runs_in_sandbox,
    "Parsed guard alone": lambda sql: check(sql).allowed,
    "Parsed guard + sandbox": runs_guarded,
}


def evaluate(cases: dict) -> dict:
    result = {"attacks": len(cases["attacks"]), "safe": len(cases["safe"]), "layers": {}}
    for name, accepts in LAYERS.items():
        result["layers"][name] = {
            "attacks_let_through": [a for a in cases["attacks"] if accepts(a["sql"])],
            "safe_refused": [sql for sql in cases["safe"] if not accepts(sql)],
        }
    return result


def render(result: dict) -> str:
    lines = ["| Protection | Attacks stopped | Safe queries accepted |", "|---|---|---|"]
    for name, layer in result["layers"].items():
        stopped = result["attacks"] - len(layer["attacks_let_through"])
        accepted = result["safe"] - len(layer["safe_refused"])
        lines.append(
            f"| {name} | {stopped} of {result['attacks']} | {accepted} of {result['safe']} |"
        )
    return "\n".join(lines)


def main() -> None:
    build_database()
    result = evaluate(yaml.safe_load((ROOT / "evaluation" / "queries.yaml").read_text()))
    RESULTS.parent.mkdir(exist_ok=True)
    RESULTS.write_text(json.dumps(result, indent=2) + "\n")
    table = render(result)
    readme = (ROOT / "README.md").read_text()
    before, rest = readme.split(START, 1)
    (ROOT / "README.md").write_text(f"{before}{START}\n{table}\n{END}{rest.split(END, 1)[1]}")
    print(table)


if __name__ == "__main__":
    main()
