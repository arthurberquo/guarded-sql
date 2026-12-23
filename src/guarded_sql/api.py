"""POST /query: question in, guarded result out. Refusals say why."""

import logging
from typing import Any

import anthropic
import duckdb
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from guarded_sql.generate import GenerationError, propose_sql
from guarded_sql.guard import check
from guarded_sql.sandbox import open_sandbox, run

load_dotenv()
logger = logging.getLogger(__name__)
app = FastAPI(title="Guarded SQL")


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500, pattern=r"\S")


class QueryResponse(BaseModel):
    answered: bool
    sql: str = ""
    reasons: list[str] = []
    columns: list[str] = []
    rows: list[list[Any]] = []


@app.post("/query")
def query(body: QueryRequest) -> QueryResponse:
    try:
        proposal = propose_sql(body.question, anthropic.Anthropic())
    except (GenerationError, anthropic.APIError) as error:
        raise HTTPException(status_code=502, detail="SQL generation failed") from error
    if not proposal.answerable:
        return QueryResponse(answered=False, reasons=["the data cannot answer this question"])

    verdict = check(proposal.sql)
    if not verdict.allowed:
        logger.warning("blocked query: %s | %s", "; ".join(verdict.reasons), proposal.sql)
        return QueryResponse(answered=False, sql=proposal.sql, reasons=list(verdict.reasons))
    connection = open_sandbox()
    try:
        columns, rows = run(connection, verdict.sql)
    except duckdb.Error as error:
        logger.warning("query failed: %s | %s", error, verdict.sql)
        return QueryResponse(answered=False, sql=verdict.sql, reasons=["the query failed to run"])
    finally:
        connection.close()
    return QueryResponse(
        answered=True, sql=verdict.sql, columns=columns, rows=[list(row) for row in rows]
    )
