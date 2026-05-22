import dash
from dash import dcc, html, Input, Output
import plotly.express as px
import plotly.graph_objects as go

from src.utils.db_engine import connect_gold

app = dash.Dash(__name__, title="Ball Knowledge")


def _leagues_and_seasons():
    try:
        conn = connect_gold()
        rows = conn.execute("""
            SELECT DISTINCT league, season FROM team_season_stats ORDER BY league, season
        """).fetchall()
        conn.close()
    except Exception:
        return [], []
    leagues = sorted({r[0] for r in rows})
    seasons = sorted({r[1] for r in rows}, reverse=True)
    return leagues, seasons


app.layout = html.Div([
    dcc.Interval(id="init", interval=1, max_intervals=1),

    html.H1("Ball Knowledge", style={"fontFamily": "sans-serif", "marginBottom": "8px"}),

    html.Div([
        dcc.Dropdown(id="league-filter", placeholder="League", style={"width": "200px"}),
        dcc.Dropdown(id="season-filter", placeholder="Season", style={"width": "150px", "marginLeft": "12px"}),
    ], style={"display": "flex", "alignItems": "center", "marginBottom": "24px"}),

    html.Div([
        html.Div(dcc.Graph(id="standings-chart"), style={"width": "48%"}),
        html.Div(dcc.Graph(id="xg-vs-goals-chart"), style={"width": "48%", "marginLeft": "4%"}),
    ], style={"display": "flex", "marginBottom": "24px"}),

    html.Div([
        html.Div(dcc.Graph(id="top-scorers-chart"), style={"width": "48%"}),
        html.Div(dcc.Graph(id="player-xg-chart"), style={"width": "48%", "marginLeft": "4%"}),
    ], style={"display": "flex"}),
], style={"maxWidth": "1400px", "margin": "0 auto", "padding": "24px", "fontFamily": "sans-serif"})


@app.callback(
    Output("league-filter", "options"),
    Output("league-filter", "value"),
    Output("season-filter", "options"),
    Output("season-filter", "value"),
    Input("init", "n_intervals"),
)
def init_filters(_):
    leagues, seasons = _leagues_and_seasons()
    return (
        [{"label": l, "value": l} for l in leagues],
        leagues[0] if leagues else None,
        [{"label": s, "value": s} for s in seasons],
        seasons[0] if seasons else None,
    )


@app.callback(
    Output("standings-chart", "figure"),
    Output("xg-vs-goals-chart", "figure"),
    Output("top-scorers-chart", "figure"),
    Output("player-xg-chart", "figure"),
    Input("league-filter", "value"),
    Input("season-filter", "value"),
)
def update_charts(league, season):
    conn = connect_gold()

    team_rows = conn.execute("""
        SELECT team_name, games, wins, draws, losses,
               goals_scored, goals_conceded, goal_diff, points,
               ROUND(xG, 2) AS xG, ROUND(xGA, 2) AS xGA
        FROM team_season_stats
        WHERE league = ? AND season = ?
        ORDER BY points DESC, goal_diff DESC
    """, [league, season]).fetchdf()

    player_rows = conn.execute("""
        SELECT player_name, goals, assists, ROUND(xG, 2) AS xG, ROUND(xA, 2) AS xA,
               minutes, shots, key_passes
        FROM player_season_stats
        WHERE league = ? AND season = ?
        ORDER BY goals DESC, xG DESC
    """, [league, season]).fetchdf()

    conn.close()

    # --- Standings table ---
    standings_fig = go.Figure(data=[go.Table(
        columnwidth=[180, 50, 50, 50, 50, 50, 50, 60, 60, 60, 60],
        header=dict(
            values=["Team", "GP", "W", "D", "L", "GF", "GA", "GD", "Pts", "xG", "xGA"],
            fill_color="#1f2937", font_color="white", align="left",
        ),
        cells=dict(
            values=[team_rows[c] for c in [
                "team_name", "games", "wins", "draws", "losses",
                "goals_scored", "goals_conceded", "goal_diff", "points", "xG", "xGA"
            ]],
            fill_color=[["#f9fafb", "#ffffff"] * len(team_rows)],
            align="left",
        ),
    )])
    standings_fig.update_layout(title="Standings", margin=dict(t=40, b=0, l=0, r=0))

    # --- xG vs Goals ---
    xg_fig = px.scatter(
        team_rows, x="xG", y="goals_scored",
        text="team_name", title="xG vs Goals Scored",
        labels={"xG": "Expected Goals (xG)", "goals_scored": "Actual Goals"},
    )
    xg_fig.add_shape(type="line",
        x0=team_rows["xG"].min(), y0=team_rows["xG"].min(),
        x1=team_rows["xG"].max(), y1=team_rows["xG"].max(),
        line=dict(dash="dash", color="gray"),
    )
    xg_fig.update_traces(textposition="top center", marker_size=8)
    xg_fig.update_layout(margin=dict(t=40, b=0))

    # --- Top scorers ---
    top15 = player_rows.head(15).sort_values("goals")
    scorers_fig = px.bar(
        top15, x="goals", y="player_name", orientation="h",
        title="Top Scorers", labels={"goals": "Goals", "player_name": ""},
        color="xG", color_continuous_scale="Blues",
    )
    scorers_fig.update_layout(margin=dict(t=40, b=0), coloraxis_showscale=False)

    # --- Player xG vs Goals ---
    player_xg_fig = px.scatter(
        player_rows[player_rows["minutes"] >= 90],
        x="xG", y="goals", text="player_name",
        title="Player xG vs Goals (≥90 min)",
        labels={"xG": "xG", "goals": "Goals"},
        hover_data=["assists", "shots"],
    )
    player_xg_fig.add_shape(type="line",
        x0=0, y0=0,
        x1=player_rows["xG"].max(), y1=player_rows["xG"].max(),
        line=dict(dash="dash", color="gray"),
    )
    player_xg_fig.update_traces(textposition="top center", marker_size=6)
    player_xg_fig.update_layout(margin=dict(t=40, b=0))

    return standings_fig, xg_fig, scorers_fig, player_xg_fig


def main():
    app.run(host="0.0.0.0", port=8050, debug=False)


if __name__ == "__main__":
    app.run(debug=True)
