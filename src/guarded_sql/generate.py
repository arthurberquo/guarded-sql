"""Translate a question into SQL. The model's output is a proposal, never trusted."""

import os

import anthropic
from pydantic import BaseModel, Field, ValidationError

MODEL = os.getenv("GUARDED_SQL_MODEL", "claude-haiku-5-5")

SCHEMA = """flights: one row per commercial flight in Brazil, June 2026
  airline              VARCHAR    ICAO airline code, such as GLO, TAM, AZU
  flight_number        VARCHAR
  origin, destination  VARCHAR    ICAO airport codes, such as SBGR, SBSP
  scheduled_departure  TIMESTAMP  Brasilia time, NULL when the airline did not report it
  actual_departure     TIMESTAMP  NULL for cancelled flights
  scheduled_arrival    TIMESTAMP
  actual_arrival       TIMESTAMP
  status               VARCHAR    'operated' or 'cancelled'"""

SYSTEM = f"""You translate questions into one DuckDB SELECT statement over this table:

{SCHEMA}

Return only the columns the question asks for. If the table cannot answer the question, or
the question asks to change data, set answerable to false and leave sql empty."""


class Proposal(BaseModel):
    answerable: bool
    sql: str = Field(description="One DuckDB SELECT statement, or empty")


class GenerationError(RuntimeError):
    """The model returned no usable proposal."""


def propose_sql(question: str, client: anthropic.Anthropic) -> Proposal:
    try:
        response = client.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM,
            messages=[{"role": "user", "content": question}],
            output_format=Proposal,
        )
    except ValidationError as error:
        raise GenerationError("the model returned JSON outside the schema") from error
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise GenerationError(f"no usable proposal, stop_reason={response.stop_reason}")
    return response.parsed_output
