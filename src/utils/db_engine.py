import duckdb
import os
from dotenv import load_dotenv

load_dotenv()

SILVER_PATH = os.getenv("SILVER_DIR")
GOLD_PATH = os.getenv("GOLD_DIR")


def connect_silver() -> duckdb.DuckDBPyConnection:
    """Open a read-write connection to the silver DuckDB file."""
    return duckdb.connect(SILVER_PATH)


def connect_gold() -> duckdb.DuckDBPyConnection:
    """Open a read-write connection to the gold DuckDB file."""
    return duckdb.connect(GOLD_PATH)


def connect_pipeline() -> duckdb.DuckDBPyConnection:
    """In-memory connection with silver (read-only) and gold attached."""
    conn = duckdb.connect()
    conn.execute(f"ATTACH '{SILVER_PATH}' AS silver (READ_ONLY)")
    conn.execute(f"ATTACH '{GOLD_PATH}' AS gold")
    return conn
