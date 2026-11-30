import reflex as rx

config = rx.Config(
    app_name="dashboard",
    # This app talks to DuckDB directly; no Reflex-managed database.
    db_url=None,
    plugins=[
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(accent_color="green", gray_color="slate", radius="large"),
        ),
    ],
)
