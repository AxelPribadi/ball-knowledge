from loguru import logger

from src.utils.db_engine import connect_pipeline


def create_gold_schema(conn) -> None:
    """Create gold tables if they don't already exist."""

    conn.execute("""
        CREATE TABLE IF NOT EXISTS gold.team_season_stats (
            team_name       VARCHAR,
            league          VARCHAR,
            season          VARCHAR,
            games           INTEGER,
            wins            INTEGER,
            draws           INTEGER,
            losses          INTEGER,
            goals_scored    INTEGER,
            goals_conceded  INTEGER,
            goal_diff       INTEGER,
            points          INTEGER,
            xG              DOUBLE,
            xGA             DOUBLE,
            PRIMARY KEY (team_name, league, season)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS gold.player_season_stats (
            player_id       VARCHAR,
            player_name     VARCHAR,
            league          VARCHAR,
            season          VARCHAR,
            games           INTEGER,
            starts          INTEGER,
            minutes         INTEGER,
            goals           INTEGER,
            assists         INTEGER,
            xG              DOUBLE,
            xA              DOUBLE,
            shots           INTEGER,
            key_passes      INTEGER,
            PRIMARY KEY (player_id, league, season)
        )
    """)


def build_team_season_stats(conn) -> None:
    """Rebuild team_season_stats from scratch for all leagues and seasons in silver."""

    conn.execute("DELETE FROM gold.team_season_stats")
    conn.execute("""
        INSERT INTO gold.team_season_stats
        WITH team_match_xg AS (
            SELECT match_id, team_name, SUM(xG) AS xG
            FROM silver.match_player_stats
            GROUP BY match_id, team_name
        ),
        opponent_xg AS (
            SELECT m.match_id, m.home_team AS team_name, away.xG AS xG
            FROM silver.matches m
            JOIN team_match_xg away ON away.match_id = m.match_id AND away.team_name = m.away_team
            UNION ALL
            SELECT m.match_id, m.away_team, home.xG
            FROM silver.matches m
            JOIN team_match_xg home ON home.match_id = m.match_id AND home.team_name = m.home_team
        )
        SELECT
            v.team_name,
            v.league,
            v.season,
            COUNT(*)                                                                     AS games,
            SUM(CASE WHEN (v.is_home AND v.result = 'home_win')
                       OR (NOT v.is_home AND v.result = 'away_win') THEN 1 ELSE 0 END)  AS wins,
            SUM(CASE WHEN v.result = 'draw' THEN 1 ELSE 0 END)                          AS draws,
            SUM(CASE WHEN (v.is_home AND v.result = 'away_win')
                       OR (NOT v.is_home AND v.result = 'home_win') THEN 1 ELSE 0 END)  AS losses,
            SUM(v.goals_scored)                                                          AS goals_scored,
            SUM(v.goals_conceded)                                                        AS goals_conceded,
            SUM(v.goals_scored) - SUM(v.goals_conceded)                                 AS goal_diff,
            SUM(CASE WHEN (v.is_home AND v.result = 'home_win')
                       OR (NOT v.is_home AND v.result = 'away_win') THEN 3
                     WHEN v.result = 'draw' THEN 1 ELSE 0 END)                          AS points,
            SUM(own.xG)                                                                  AS xG,
            SUM(opp.xG)                                                                  AS xGA
        FROM silver.v_team_match_stats v
        JOIN team_match_xg own ON own.match_id = v.match_id AND own.team_name = v.team_name
        JOIN opponent_xg opp ON opp.match_id = v.match_id AND opp.team_name = v.team_name
        GROUP BY v.team_name, v.league, v.season
    """)


def build_player_season_stats(conn) -> None:
    """Rebuild player_season_stats from scratch for all leagues and seasons in silver."""

    conn.execute("DELETE FROM gold.player_season_stats")
    conn.execute("""
        INSERT INTO gold.player_season_stats
        SELECT
            mps.player_id,
            p.player_name,
            mps.league,
            mps.season,
            COUNT(DISTINCT mps.match_id)    AS games,
            SUM(mps.is_starter::INTEGER)    AS starts,
            SUM(mps.minutes_played)         AS minutes,
            SUM(mps.goals)                  AS goals,
            SUM(mps.assists)                AS assists,
            SUM(mps.xG)                     AS xG,
            SUM(mps.xA)                     AS xA,
            SUM(mps.shots)                  AS shots,
            SUM(mps.key_passes)             AS key_passes
        FROM silver.match_player_stats mps
        JOIN silver.players p ON p.player_id = mps.player_id
        GROUP BY mps.player_id, p.player_name, mps.league, mps.season
    """)


def run() -> None:
    """Build Gold layer (silver -> gold)"""

    conn = connect_pipeline()
    create_gold_schema(conn)
    build_team_season_stats(conn)
    build_player_season_stats(conn)
    conn.close()
    logger.info("Gold layer built")


if __name__ == "__main__":
    run()
