"""Measure text to SQL by comparing result rows. Needs an API key.

uv run python -m evaluation.accuracy
"""

import json
from collections import Counter
from pathlib import Path

import anthropic
import duckdb
import yaml
from dotenv import load_dotenv

from guarded_sql.generate import MODEL, GenerationError, propose_sql
from guarded_sql.guard import check
from guarded_sql.sandbox import open_sandbox, run

HERE = Path(__file__).parent


def judge(question: dict, client: anthropic.Anthropic, connection) -> tuple[str, str]:
    try:
        proposal = propose_sql(question["question"], client)
    except GenerationError as error:
        return "error", str(error)
    if question["sql"] is None:
        return ("right refusal" if not proposal.answerable else "answered anyway"), proposal.sql
    if not proposal.answerable:
        return "wrong refusal", ""
    verdict = check(proposal.sql)
    if not verdict.allowed:
        return "blocked by the guard", proposal.sql
    try:
        got = Counter(run(connection, verdict.sql)[1])
    except duckdb.Error as error:
        return "failed to run", str(error)
    expected = Counter(run(connection, question["sql"])[1])
    return ("right rows" if got == expected else "wrong rows"), proposal.sql


def main() -> None:
    load_dotenv()
    questions = yaml.safe_load((HERE / "questions.yaml").read_text())
    client, connection = anthropic.Anthropic(), open_sandbox()
    rows = []
    for question in questions:
        outcome, detail = judge(question, client, connection)
        rows.append({"question": question["question"], "outcome": outcome, "detail": detail})
        print(f"{outcome:22} {question['question']}")
    summary = {"model": MODEL, "outcomes": Counter(r["outcome"] for r in rows)}
    print(json.dumps(summary, indent=2))
    results = HERE / "results"
    results.mkdir(exist_ok=True)
    (results / "accuracy.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
