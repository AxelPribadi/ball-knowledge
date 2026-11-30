"""DuckDB query layer for the Reflex dashboard.

Every function returns JSON-serializable ``list[dict]`` (or plain scalars) so the
results can live directly in Reflex state. Dates are cast to strings in SQL, and
all numeric rounding happens in SQL too. Reuses the read-only connection helpers
from ``src.utils.db_engine`` so a running dashboard never locks the pipeline out.
"""

from __future__ import annotations

import duckdb

from src.utils.db_engine import connect_gold_ro, connect_silver_ro


def _rows(conn: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> list[dict]:
    cur = conn.execute(sql, params or [])
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #
def leagues_and_seasons() -> tuple[list[str], list[str]]:
    try:
        conn = connect_gold_ro()
        rows = conn.execute(
            "SELECT DISTINCT league, season FROM team_season_stats ORDER BY league, season"
        ).fetchall()
        conn.close()
    except Exception:
        return [], []
    leagues = sorted({r[0] for r in rows})
    seasons = sorted({r[1] for r in rows}, reverse=True)
    return leagues, seasons


# --------------------------------------------------------------------------- #
# Overview tab
# --------------------------------------------------------------------------- #
def standings(league: str, season: str) -> list[dict]:
    """League table augmented with xG-derived columns.

    ``xgd`` = xG - xGA (underlying quality); ``finishing`` = goals - xG
    (over/under-performance in front of goal).
    """
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT
            team_name,
            games, wins, draws, losses,
            goals_scored, goals_conceded, goal_diff, points,
            ROUND(xG, 1)               AS xg,
            ROUND(xGA, 1)              AS xga,
            ROUND(xG - xGA, 1)         AS xgd,
            ROUND(goals_scored - xG, 1) AS finishing
        FROM team_season_stats
        WHERE league = ? AND season = ?
        ORDER BY points DESC, goal_diff DESC
        """,
        [league, season],
    )
    conn.close()
    return rows


def team_scatter(league: str, season: str) -> list[dict]:
    """Per-team xG (attack) vs xGA (defense) for the quadrant chart."""
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT team_name, ROUND(xG, 1) AS xg, ROUND(xGA, 1) AS xga,
               points, goals_scored
        FROM team_season_stats
        WHERE league = ? AND season = ?
        """,
        [league, season],
    )
    conn.close()
    return rows


def top_scorers(league: str, season: str, limit: int = 12) -> list[dict]:
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT player_name, goals, ROUND(xG, 1) AS xg, assists
        FROM player_season_stats
        WHERE league = ? AND season = ?
        ORDER BY goals DESC, xG DESC
        LIMIT ?
        """,
        [league, season, limit],
    )
    conn.close()
    return rows


# --------------------------------------------------------------------------- #
# Team tab
# --------------------------------------------------------------------------- #
def team_list(league: str, season: str) -> list[str]:
    conn = connect_gold_ro()
    rows = conn.execute(
        "SELECT team_name FROM team_season_stats WHERE league = ? AND season = ? ORDER BY team_name",
        [league, season],
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def team_match_log(league: str, season: str, team: str) -> list[dict]:
    """Per-match record for a team, with team xG/xGA summed from player stats."""
    conn = connect_silver_ro()
    rows = _rows(
        conn,
        """
        WITH txg AS (
            SELECT match_id, team_name, SUM(xG) AS xg
            FROM match_player_stats
            GROUP BY match_id, team_name
        )
        SELECT
            v.gameweek,
            CAST(v.date AS VARCHAR) AS date,
            CASE WHEN v.is_home THEN m.away_team ELSE m.home_team END AS opponent,
            v.is_home,
            v.goals_scored, v.goals_conceded, v.result,
            ROUND(own.xg, 2) AS xg,
            ROUND(opp.xg, 2) AS xga,
            CASE WHEN (v.is_home AND v.result = 'home_win')
                   OR (NOT v.is_home AND v.result = 'away_win') THEN 3
                 WHEN v.result = 'draw' THEN 1 ELSE 0 END AS points
        FROM silver.v_team_match_stats v
        JOIN silver.matches m ON m.match_id = v.match_id
        JOIN txg own ON own.match_id = v.match_id AND own.team_name = v.team_name
        JOIN txg opp ON opp.match_id = v.match_id AND opp.team_name <> v.team_name
        WHERE v.league = ? AND v.season = ? AND v.team_name = ?
        ORDER BY v.date
        """,
        [league, season, team],
    )
    conn.close()
    return rows


def team_form(league: str, season: str, team: str) -> list[dict]:
    """Cumulative points and cumulative xG-difference by gameweek."""
    log = team_match_log(league, season, team)
    out: list[dict] = []
    cum_pts = 0.0
    cum_xgd = 0.0
    for i, m in enumerate(log, start=1):
        cum_pts += m["points"]
        cum_xgd += (m["xg"] or 0) - (m["xga"] or 0)
        out.append(
            {
                "match": m["gameweek"] if m["gameweek"] is not None else i,
                "points": cum_pts,
                "xgd": round(cum_xgd, 2),
            }
        )
    return out


# --------------------------------------------------------------------------- #
# Player tab
# --------------------------------------------------------------------------- #
def player_names(league: str, season: str) -> list[str]:
    conn = connect_gold_ro()
    rows = conn.execute(
        """
        SELECT player_name FROM player_season_stats
        WHERE league = ? AND season = ?
        ORDER BY goals DESC, xG DESC
        """,
        [league, season],
    ).fetchall()
    conn.close()
    # de-dup preserving order (duplicate display names are rare but possible)
    seen: set[str] = set()
    names: list[str] = []
    for (n,) in rows:
        if n not in seen:
            seen.add(n)
            names.append(n)
    return names


def player_scatter(league: str, season: str, min_minutes: int = 90) -> list[dict]:
    """Every qualifying player's xG vs goals — the league-wide finishing plot."""
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT player_name, goals, ROUND(xG, 1) AS xg, assists, minutes, shots
        FROM player_season_stats
        WHERE league = ? AND season = ? AND minutes >= ?
        """,
        [league, season, min_minutes],
    )
    conn.close()
    return rows


def player_leaders(league: str, season: str, limit: int = 12) -> list[dict]:
    """Top goal involvement (G+A) with expected involvement (xG+xA)."""
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT player_name,
               goals + assists                 AS ga,
               ROUND(xG + xA, 1)               AS xga_involvement
        FROM player_season_stats
        WHERE league = ? AND season = ?
        ORDER BY ga DESC, xga_involvement DESC
        LIMIT ?
        """,
        [league, season, limit],
    )
    conn.close()
    return rows


def player_card(league: str, season: str, player: str) -> list[dict]:
    """Per-90 stat rows for a single player, for a compact metric table."""
    conn = connect_gold_ro()
    rows = _rows(
        conn,
        """
        SELECT player_name, games, minutes, goals, assists,
               ROUND(xG, 2) AS xg, ROUND(xA, 2) AS xa, shots, key_passes
        FROM player_season_stats
        WHERE league = ? AND season = ? AND player_name = ?
        LIMIT 1
        """,
        [league, season, player],
    )
    conn.close()
    if not rows:
        return []
    r = rows[0]
    mins = r["minutes"] or 0
    per90 = (lambda v: round(v / mins * 90, 2)) if mins else (lambda v: 0.0)
    return [
        {"metric": "Minutes", "total": mins, "per90": "—"},
        {"metric": "Goals", "total": r["goals"], "per90": per90(r["goals"])},
        {"metric": "Assists", "total": r["assists"], "per90": per90(r["assists"])},
        {"metric": "xG", "total": r["xg"], "per90": per90(r["xg"])},
        {"metric": "xA", "total": r["xa"], "per90": per90(r["xa"])},
        {"metric": "Shots", "total": r["shots"], "per90": per90(r["shots"])},
        {"metric": "Key passes", "total": r["key_passes"], "per90": per90(r["key_passes"])},
    ]


# --------------------------------------------------------------------------- #
# LLM tab — schema description + read-only SQL execution
# --------------------------------------------------------------------------- #
GOLD_SCHEMA_DDL = """
-- Read-only DuckDB. Query ONLY these two tables. All columns are per season.
team_season_stats(
    team_name VARCHAR, league VARCHAR, season VARCHAR,
    games INT, wins INT, draws INT, losses INT,
    goals_scored INT, goals_conceded INT, goal_diff INT, points INT,
    xG DOUBLE, xGA DOUBLE
)
player_season_stats(
    player_id VARCHAR, player_name VARCHAR, league VARCHAR, season VARCHAR,
    games INT, starts INT, minutes INT, goals INT, assists INT,
    xG DOUBLE, xA DOUBLE, shots INT, key_passes INT
)
""".strip()


def run_readonly_sql(sql: str, limit: int = 100) -> list[dict]:
    """Execute a single read-only SELECT against gold and return rows."""
    conn = connect_gold_ro()
    try:
        return _rows(conn, sql)[:limit]
    finally:
        conn.close()
