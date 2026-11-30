"""Ball Knowledge — Reflex dashboard.

Four tabs (Overview / Team / Player / Assistant) over the understat gold layer,
sharing a league + season filter. Run with: ``reflex run`` (or ``uv run reflex run``).
"""

from __future__ import annotations

import reflex as rx

from dashboard import views
from dashboard.state import State


def _filters() -> rx.Component:
    return rx.hstack(
        rx.select(State.leagues, value=State.league, on_change=State.set_league, placeholder="League"),
        rx.select(State.seasons, value=State.season, on_change=State.set_season, placeholder="Season"),
        spacing="3",
    )


def _header() -> rx.Component:
    return rx.hstack(
        rx.heading("⚽ Ball Knowledge", size="6"),
        rx.spacer(),
        _filters(),
        width="100%",
        align="center",
        margin_bottom="1.5rem",
    )


def index() -> rx.Component:
    return rx.container(
        _header(),
        rx.cond(
            State.has_data,
            rx.tabs.root(
                rx.tabs.list(
                    rx.tabs.trigger("Overview", value="overview"),
                    rx.tabs.trigger("Team", value="team"),
                    rx.tabs.trigger("Player", value="player"),
                    rx.tabs.trigger("Assistant", value="llm"),
                ),
                rx.tabs.content(views.overview(), value="overview", padding_top="1rem"),
                rx.tabs.content(views.team(), value="team", padding_top="1rem"),
                rx.tabs.content(views.player(), value="player", padding_top="1rem"),
                rx.tabs.content(views.llm_tab(), value="llm", padding_top="1rem"),
                default_value="overview",
                width="100%",
            ),
            rx.callout(
                "No data yet — run the pipeline (uv run orchestrate) to populate the gold layer.",
                icon="info", size="2",
            ),
        ),
        max_width="1200px",
        padding="2rem",
    )


app = rx.App()
app.add_page(index, title="Ball Knowledge", on_load=State.load)
