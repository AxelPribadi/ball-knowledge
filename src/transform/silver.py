import json
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger

from src.utils.db_engine import connect_silver

load_dotenv()

BRONZE_DIR = Path(os.getenv("BRONZE_DIR"))
BRONZE_RAW = BRONZE_DIR / "raw"
BRONZE_PROCESSED = BRONZE_DIR / "processed"
BRONZE_FAILED = BRONZE_DIR / "failed"


def create_schema(conn) -> None:
    """Create silver tables and views if they don't already exist."""
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS matches (
            match_id    VARCHAR PRIMARY KEY,
            date        DATE,
            home_team   VARCHAR,
            away_team   VARCHAR,
            home_score  INTEGER,
            away_score  INTEGER,
            result      VARCHAR,
            league      VARCHAR,
            season      VARCHAR,
            gameweek    INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS teams (
            team_name   VARCHAR PRIMARY KEY
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS players (
            player_id   VARCHAR PRIMARY KEY,
            player_name VARCHAR
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS match_player_stats (
            match_id        VARCHAR,
            player_id       VARCHAR,
            team_name       VARCHAR,
            is_home         BOOLEAN,
            is_starter      BOOLEAN,
            minutes_played  INTEGER,
            goals           INTEGER,
            assists         INTEGER,
            xG              DOUBLE,
            xA              DOUBLE,
            shots           INTEGER,
            key_passes      INTEGER,
            date            DATE,
            league          VARCHAR,
            season          VARCHAR,
            gameweek        INTEGER,
            PRIMARY KEY (match_id, player_id)
        )
    """)
    conn.execute("""
        CREATE VIEW IF NOT EXISTS v_team_match_stats AS
        SELECT
            match_id,
            home_team   AS team_name,
            TRUE        AS is_home,
            home_score  AS goals_scored,
            away_score  AS goals_conceded,
            result,
            league,
            season,
            gameweek,
            date
        FROM matches
        UNION ALL
        SELECT
            match_id,
            away_team,
            FALSE,
            away_score,
            home_score,
            result,
            league,
            season,
            gameweek,
            date
        FROM matches
    """)


def load_bronze_records() -> list[dict]:
    """Read all JSON files from bronze/raw/ and return them as a flat list of match records.

    Each file is moved to processed/ on success or failed/ on parse error.
    Returns a list where each element is one match dict (match_id, match_info, team sheets).
    """

    BRONZE_PROCESSED.mkdir(parents=True, exist_ok=True)
    BRONZE_FAILED.mkdir(parents=True, exist_ok=True)

    records = []
    for path in BRONZE_RAW.glob("*.json"):
        try:
            with open(path) as f:
                data = json.load(f)
            records.extend(data.values())
            path.rename(BRONZE_PROCESSED / path.name)
        except Exception as e:
            logger.warning(f"Failed to load {path.name}: {e}")
            path.rename(BRONZE_FAILED / path.name)
    return records


def upsert_match(conn, record: dict) -> None:
    """Write one match record into silver tables using INSERT OR REPLACE.

    Inserts the match row, both teams, all players, and all per-player stats.
    Raises ValueError if the match has no score (only completed matches belong in silver).
    """

    info = record["match_info"]
    date = datetime.strptime(info["date"], "%B %d %Y").date()

    home_score = info["home_score"]
    away_score = info["away_score"]
    if home_score is None or away_score is None:
        raise ValueError(f"Match {record['match_id']} has no score — only completed matches should reach silver")
    if home_score > away_score:
        result = "home_win"
    elif away_score > home_score:
        result = "away_win"
    else:
        result = "draw"

    conn.execute("""
        INSERT OR REPLACE INTO matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        record["match_id"], date,
        info["home_team"], info["away_team"],
        home_score, away_score,
        result,
        info["league"], info["season"], info.get("gameweek"),
    ])

    for team in [info["home_team"], info["away_team"]]:
        conn.execute("INSERT OR IGNORE INTO teams VALUES (?)", [team])

    for side, team_name, is_home in [
        ("home_team_sheet", info["home_team"], True),
        ("away_team_sheet", info["away_team"], False),
    ]:
        for p in record[side]:
            conn.execute(
                "INSERT OR IGNORE INTO players VALUES (?, ?)",
                [p["player_id"], p["player"]],
            )
            conn.execute("""
                INSERT OR REPLACE INTO match_player_stats
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, [
                record["match_id"], p["player_id"], team_name,
                is_home,
                p["pos"] != "Sub",
                p["min"], p["g"], p["a"],
                p["xG"], p["xA"], p["sh"], p["kp"],
                date,
                info["league"], info["season"], info.get("gameweek"),
            ])


def run() -> int:
    """Build Silver layer (bronze -> silver)"""

    conn = connect_silver()
    create_schema(conn)

    records = load_bronze_records()
    for record in records:
        upsert_match(conn, record)

    conn.close()
    logger.info(f"Loaded {len(records)} matches into silver")
    return len(records)


if __name__ == "__main__":
    run()
