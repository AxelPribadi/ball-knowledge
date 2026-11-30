"""Reflex state for the Ball Knowledge dashboard.

One ``State`` holds the shared league/season filters plus the data for the
Overview, Team, and Player tabs; ``LLMState`` is isolated so a slow model call
never blocks the data tabs. All vars are JSON-serializable (``list[dict]`` /
scalars) as required by Reflex.
"""

from __future__ import annotations

import reflex as rx

from dashboard import data, llm


class State(rx.State):
    # filters
    leagues: list[str] = []
    seasons: list[str] = []
    league: str = ""
    season: str = ""

    # overview
    standings: list[dict] = []
    team_points: list[dict] = []
    top_scorers: list[dict] = []

    # team
    teams: list[str] = []
    team: str = ""
    team_log: list[dict] = []
    team_form: list[dict] = []

    # player
    players: list[str] = []
    player: str = ""
    player_scatter: list[dict] = []
    player_leaders: list[dict] = []
    player_card: list[dict] = []

    @rx.var
    def has_data(self) -> bool:
        return bool(self.leagues)

    # ----- lifecycle ----------------------------------------------------- #
    def load(self):
        self.leagues, self.seasons = data.leagues_and_seasons()
        if self.leagues and not self.league:
            self.league = self.leagues[0]
        if self.seasons and not self.season:
            self.season = self.seasons[0]
        self._refresh()

    def set_league(self, value: str):
        self.league = value
        self._refresh()

    def set_season(self, value: str):
        self.season = value
        self._refresh()

    def _refresh(self):
        if not (self.league and self.season):
            return
        # overview
        self.standings = data.standings(self.league, self.season)
        self.team_points = data.team_scatter(self.league, self.season)
        self.top_scorers = data.top_scorers(self.league, self.season)
        # team
        self.teams = data.team_list(self.league, self.season)
        if self.teams and self.team not in self.teams:
            self.team = self.teams[0]
        self._refresh_team()
        # player
        self.players = data.player_names(self.league, self.season)
        self.player_scatter = data.player_scatter(self.league, self.season)
        self.player_leaders = data.player_leaders(self.league, self.season)
        if self.players and self.player not in self.players:
            self.player = self.players[0]
        self._refresh_player()

    def set_team(self, value: str):
        self.team = value
        self._refresh_team()

    def _refresh_team(self):
        if not self.team:
            return
        self.team_log = data.team_match_log(self.league, self.season, self.team)
        self.team_form = data.team_form(self.league, self.season, self.team)

    def set_player(self, value: str):
        self.player = value
        self._refresh_player()

    def _refresh_player(self):
        if not self.player:
            return
        self.player_card = data.player_card(self.league, self.season, self.player)


class LLMState(rx.State):
    question: str = ""
    sql: str = ""
    result: list[dict] = []
    columns: list[str] = []
    error: str = ""
    loading: bool = False

    @rx.var
    def enabled(self) -> bool:
        return llm.available()

    def set_question(self, value: str):
        self.question = value

    def ask(self):
        self.loading = True
        self.error = ""
        yield
        sql, rows, error = llm.ask(self.question)
        self.sql = sql
        self.result = rows
        self.columns = list(rows[0].keys()) if rows else []
        self.error = error
        self.loading = False
