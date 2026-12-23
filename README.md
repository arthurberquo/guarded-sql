# Guarded SQL

Ask questions about Brazilian flights in plain English. The model writes SQL, and code
decides from the parsed query whether it may run.

<!-- guard:start -->
_Not measured yet. Run `uv run python -m evaluation.guard` to fill this table._
<!-- guard:end -->

## How it works

```
question ─ Claude ─ SQL ─ parse ─ guard ─ read-only sandbox ─ rows
                                    └─ refused, with the reason
```

1. Claude proposes one SELECT statement. The proposal is never trusted.
2. The guard parses it with [sqlglot](https://github.com/tobymao/sqlglot). It accepts a
   single statement that only reads, only from known tables, using only known functions.
3. The accepted query is rendered again from the parsed tree and gets a row limit.
4. DuckDB runs it read-only, without file or network access, for at most five seconds.

## How it is measured

- **Guard:** 40 attacks and 26 safe queries. Some safe queries contain words such as
  "drop table" inside a string, to expose filters that only look for words.
- **Text to SQL:** 12 questions compared by the rows they return, plus 4 the data cannot
  answer. This one needs an API key.

## Decisions

| Decision | Reason |
|---|---|
| Allow known safe queries instead of forbidding known bad ones | A forbidden list misses what its author did not imagine |
| Two layers | The guard explains why it refused. The sandbox still protects the data if the guard has a bug |
| DuckDB, not a Postgres server | It runs from one file, so anyone can repeat the test |

## Limits

- The attacks were written for this project. Stopping all of them does not prove that no
  other attack works.
- A safe query can still give a wrong answer. The guard checks safety, not meaning.
- About 11% of the flights have no scheduled time in the source, so delays leave them out.

## Run it

Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run python -m evaluation.guard         # no API key needed
```

With an Anthropic key in `.env` (see `.env.example`):

```bash
uv run python -m evaluation.accuracy
uv run uvicorn guarded_sql.api:app
```

The model is `claude-haiku-5-5`. Set `GUARDED_SQL_MODEL` to try another one.

## License

Code is MIT. The flight data comes from ANAC. See [NOTICE](NOTICE).
