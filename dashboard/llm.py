"""Text-to-SQL over the gold layer using Claude.

Ask a football question in English → Claude writes a DuckDB SELECT against the
gold tables → we execute it read-only and return the rows. Degrades gracefully
when ``ANTHROPIC_API_KEY`` is not set so the rest of the dashboard still runs.
"""

from __future__ import annotations

import os
import re

from loguru import logger

from dashboard import data

_MODEL = "claude-opus-4-8"

_SYSTEM = f"""You translate natural-language questions about football (soccer) \
statistics into a single DuckDB SQL SELECT query.

Schema (read-only):
{data.GOLD_SCHEMA_DDL}

Rules:
- Return ONLY the SQL query, no prose, no markdown fences.
- Exactly one statement, and it MUST start with SELECT.
- Never write INSERT/UPDATE/DELETE/DROP/ATTACH/PRAGMA/CREATE.
- 'xG overperformance' or 'finishing' means goals - xG.
- 'underlying quality' means xG - xGA (teams).
- Always add a sensible ORDER BY and a LIMIT (default 15) unless the user asks otherwise.
"""

_SELECT_ONLY = re.compile(r"^\s*SELECT\b", re.IGNORECASE)
_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|DETACH|PRAGMA|CREATE|COPY|INSTALL|LOAD)\b",
    re.IGNORECASE,
)


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _clean(sql: str) -> str:
    sql = sql.strip()
    if sql.startswith("```"):
        sql = re.sub(r"^```[a-zA-Z]*\n?", "", sql).rstrip("`").strip()
    return sql.rstrip(";").strip()


def _guard(sql: str) -> None:
    if not _SELECT_ONLY.match(sql):
        raise ValueError("Generated query is not a SELECT statement.")
    if _FORBIDDEN.search(sql):
        raise ValueError("Generated query contains a forbidden keyword.")
    if ";" in sql:
        raise ValueError("Only a single statement is allowed.")


def ask(question: str) -> tuple[str, list[dict], str]:
    """Return (sql, rows, error). On any failure, rows is empty and error is set."""
    if not available():
        return "", [], "Set ANTHROPIC_API_KEY to enable the assistant."

    try:
        import anthropic

        client = anthropic.Anthropic()
        resp = client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=_SYSTEM,
            messages=[{"role": "user", "content": question}],
        )
        sql = _clean(next((b.text for b in resp.content if b.type == "text"), ""))
        _guard(sql)
        rows = data.run_readonly_sql(sql)
        return sql, rows, ""
    except Exception as e:  # noqa: BLE001 — surface any failure to the UI
        logger.exception("Text-to-SQL failed")
        return locals().get("sql", ""), [], str(e)
