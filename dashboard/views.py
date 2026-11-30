"""Tab views for the dashboard. Each function returns a Reflex component."""

from __future__ import annotations

import reflex as rx

from dashboard.state import LLMState, State

# understat-ish palette
GREEN = "#00c087"
RED = "#ef4444"
BLUE = "#3b82f6"
AMBER = "#f59e0b"
GRID = "#e5e7eb"


def _num(value) -> rx.Component:
    return rx.table.cell(value, text_align="right")


def _chart_card(title: str, subtitle: str, chart: rx.Component) -> rx.Component:
    return rx.card(
        rx.vstack(
            rx.heading(title, size="4"),
            rx.text(subtitle, size="1", color_scheme="gray"),
            chart,
            spacing="2",
            width="100%",
        ),
        width="100%",
    )


# --------------------------------------------------------------------------- #
# Overview
# --------------------------------------------------------------------------- #
def _standings_row(t: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(t["team_name"]),
        _num(t["games"]),
        _num(t["wins"]),
        _num(t["draws"]),
        _num(t["losses"]),
        _num(t["goal_diff"]),
        rx.table.cell(t["points"], text_align="right", font_weight="bold"),
        _num(t["xg"]),
        _num(t["xga"]),
        _num(t["xgd"]),
        _num(t["finishing"]),
    )


def _standings_table() -> rx.Component:
    head = lambda label: rx.table.column_header_cell(label, text_align="right")
    return rx.table.root(
        rx.table.header(
            rx.table.row(
                rx.table.column_header_cell("Team"),
                head("GP"), head("W"), head("D"), head("L"), head("GD"),
                head("Pts"), head("xG"), head("xGA"), head("xGD"), head("G-xG"),
            )
        ),
        rx.table.body(rx.foreach(State.standings, _standings_row)),
        variant="surface",
        size="1",
        width="100%",
    )


def overview() -> rx.Component:
    quadrant = _chart_card(
        "Attack vs Defense",
        "xG (right = better attack) vs xGA (down = better defense)",
        rx.recharts.scatter_chart(
            rx.recharts.scatter(data=State.team_points, fill=BLUE),
            rx.recharts.x_axis(data_key="xg", type_="number", name="xG"),
            rx.recharts.y_axis(data_key="xga", type_="number", name="xGA", reversed=True),
            rx.recharts.cartesian_grid(stroke=GRID),
            rx.recharts.graphing_tooltip(),
            height=320,
            width="100%",
        ),
    )
    scorers = _chart_card(
        "Top scorers",
        "Goals (bar) with expected goals for context",
        rx.recharts.bar_chart(
            rx.recharts.bar(data_key="goals", fill=GREEN),
            rx.recharts.bar(data_key="xg", fill=AMBER),
            rx.recharts.x_axis(data_key="player_name", hide=True),
            rx.recharts.y_axis(),
            rx.recharts.graphing_tooltip(),
            data=State.top_scorers,
            height=320,
            width="100%",
        ),
    )
    return rx.vstack(
        rx.card(
            rx.vstack(
                rx.heading("xG-adjusted table", size="4"),
                rx.text(
                    "xGD = xG − xGA (underlying quality); G-xG = finishing over/under-performance",
                    size="1", color_scheme="gray",
                ),
                _standings_table(),
                spacing="2", width="100%",
            ),
            width="100%",
        ),
        rx.grid(quadrant, scorers, columns="2", spacing="4", width="100%"),
        spacing="4", width="100%",
    )


# --------------------------------------------------------------------------- #
# Team
# --------------------------------------------------------------------------- #
def _team_log_row(m: rx.Var) -> rx.Component:
    return rx.table.row(
        _num(m["gameweek"]),
        rx.table.cell(m["opponent"]),
        rx.table.cell(rx.cond(m["is_home"], "H", "A")),
        rx.table.cell(m["goals_scored"].to_string() + " - " + m["goals_conceded"].to_string()),
        _num(m["xg"]),
        _num(m["xga"]),
        _num(m["points"]),
    )


def team() -> rx.Component:
    picker = rx.hstack(
        rx.text("Team", size="2", color_scheme="gray"),
        rx.select(State.teams, value=State.team, on_change=State.set_team),
        align="center", spacing="2",
    )
    form = _chart_card(
        "Form: cumulative points & xG difference",
        "Are the underlying numbers (xGD) trending with the results?",
        rx.recharts.line_chart(
            rx.recharts.line(data_key="points", stroke=GREEN, name="Points"),
            rx.recharts.line(data_key="xgd", stroke=BLUE, name="Cum. xGD"),
            rx.recharts.x_axis(data_key="match"),
            rx.recharts.y_axis(),
            rx.recharts.cartesian_grid(stroke=GRID),
            rx.recharts.graphing_tooltip(),
            rx.recharts.legend(),
            data=State.team_form,
            height=320,
            width="100%",
        ),
    )
    log = rx.card(
        rx.vstack(
            rx.heading("Match log", size="4"),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("GW", text_align="right"),
                        rx.table.column_header_cell("Opponent"),
                        rx.table.column_header_cell("H/A"),
                        rx.table.column_header_cell("Score"),
                        rx.table.column_header_cell("xG", text_align="right"),
                        rx.table.column_header_cell("xGA", text_align="right"),
                        rx.table.column_header_cell("Pts", text_align="right"),
                    )
                ),
                rx.table.body(rx.foreach(State.team_log, _team_log_row)),
                variant="surface", size="1", width="100%",
            ),
            spacing="2", width="100%",
        ),
        width="100%",
    )
    return rx.vstack(picker, form, log, spacing="4", width="100%")


# --------------------------------------------------------------------------- #
# Player
# --------------------------------------------------------------------------- #
def _card_row(r: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(r["metric"]),
        _num(r["total"]),
        _num(r["per90"]),
    )


def _leader_row(r: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.table.cell(r["player_name"]),
        _num(r["ga"]),
        _num(r["xga_involvement"]),
    )


def player() -> rx.Component:
    picker = rx.hstack(
        rx.text("Player", size="2", color_scheme="gray"),
        rx.select(State.players, value=State.player, on_change=State.set_player),
        align="center", spacing="2",
    )
    finishing = _chart_card(
        "Finishing: goals vs xG (≥90 min)",
        "Above the cloud = clinical; below = wasteful or unlucky",
        rx.recharts.scatter_chart(
            rx.recharts.scatter(data=State.player_scatter, fill=RED),
            rx.recharts.x_axis(data_key="xg", type_="number", name="xG"),
            rx.recharts.y_axis(data_key="goals", type_="number", name="Goals"),
            rx.recharts.cartesian_grid(stroke=GRID),
            rx.recharts.graphing_tooltip(),
            height=320,
            width="100%",
        ),
    )
    card = rx.card(
        rx.vstack(
            rx.heading("Player profile", size="4"),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Metric"),
                        rx.table.column_header_cell("Total", text_align="right"),
                        rx.table.column_header_cell("Per 90", text_align="right"),
                    )
                ),
                rx.table.body(rx.foreach(State.player_card, _card_row)),
                variant="surface", size="1", width="100%",
            ),
            spacing="2", width="100%",
        ),
        width="100%",
    )
    leaders = rx.card(
        rx.vstack(
            rx.heading("Involvement leaders", size="4"),
            rx.text("Goal contributions (G+A) vs expected (xG+xA)", size="1", color_scheme="gray"),
            rx.table.root(
                rx.table.header(
                    rx.table.row(
                        rx.table.column_header_cell("Player"),
                        rx.table.column_header_cell("G+A", text_align="right"),
                        rx.table.column_header_cell("xG+xA", text_align="right"),
                    )
                ),
                rx.table.body(rx.foreach(State.player_leaders, _leader_row)),
                variant="surface", size="1", width="100%",
            ),
            spacing="2", width="100%",
        ),
        width="100%",
    )
    return rx.vstack(
        picker,
        finishing,
        rx.grid(card, leaders, columns="2", spacing="4", width="100%"),
        spacing="4", width="100%",
    )


# --------------------------------------------------------------------------- #
# LLM
# --------------------------------------------------------------------------- #
def _llm_row(row: rx.Var) -> rx.Component:
    return rx.table.row(
        rx.foreach(LLMState.columns, lambda col: rx.table.cell(row[col].to_string()))
    )


def llm_tab() -> rx.Component:
    return rx.vstack(
        rx.card(
            rx.vstack(
                rx.heading("Ask Ball Knowledge", size="4"),
                rx.text(
                    "Ask in plain English — Claude writes the SQL and runs it against the gold layer.",
                    size="1", color_scheme="gray",
                ),
                rx.cond(
                    LLMState.enabled,
                    rx.text(""),
                    rx.callout(
                        "Set ANTHROPIC_API_KEY to enable the assistant.",
                        icon="triangle_alert", color_scheme="amber", size="1",
                    ),
                ),
                rx.hstack(
                    rx.input(
                        placeholder="e.g. top 5 xG overperformers",
                        value=LLMState.question,
                        on_change=LLMState.set_question,
                        width="100%",
                    ),
                    rx.button(
                        "Ask",
                        on_click=LLMState.ask,
                        loading=LLMState.loading,
                        disabled=~LLMState.enabled,
                    ),
                    width="100%", spacing="2",
                ),
                spacing="3", width="100%",
            ),
            width="100%",
        ),
        rx.cond(
            LLMState.sql != "",
            rx.card(
                rx.vstack(
                    rx.heading("Generated SQL", size="3"),
                    rx.code_block(LLMState.sql, language="sql", width="100%"),
                    spacing="2", width="100%",
                ),
                width="100%",
            ),
            rx.fragment(),
        ),
        rx.cond(
            LLMState.error != "",
            rx.callout(LLMState.error, icon="triangle_alert", color_scheme="red", size="1"),
            rx.fragment(),
        ),
        rx.cond(
            LLMState.result.length() > 0,
            rx.card(
                rx.table.root(
                    rx.table.header(
                        rx.table.row(
                            rx.foreach(LLMState.columns, lambda c: rx.table.column_header_cell(c))
                        )
                    ),
                    rx.table.body(rx.foreach(LLMState.result, _llm_row)),
                    variant="surface", size="1", width="100%",
                ),
                width="100%",
            ),
            rx.fragment(),
        ),
        spacing="4", width="100%",
    )
