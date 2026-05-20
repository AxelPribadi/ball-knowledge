"""FastAPI web controller for triggering understat.com scrapes.

Serves an HTML control panel at / and streams scrape progress via
Server-Sent Events at /api/scrape.

Run: uvicorn src.controller:app --reload --port 8001
"""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse

from src.ingest.bronze import ingest_gameweek

app = FastAPI()
_executor = ThreadPoolExecutor(max_workers=1)

_STATIC = Path(__file__).parent / "static"


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
async def index():
    return (_STATIC / "index.html").read_text()


@app.get("/api/scrape")
async def scrape_endpoint(
    league: str,
    season: int,
    gw_from: int = 1,
    gw_to: int = 38,
    mode: str = "last_week",
):
    async def event_stream():
        url = f"https://understat.com/league/{league}/{season}"

        if mode == "all_time":
            gameweeks = list(range(gw_from, gw_to + 1))
            prev_week = True
            label = f"GW{gw_from}–{gw_to}"
        else:
            gameweeks = [gw_to]
            prev_week = mode != "this_week"
            label = "this week" if mode == "this_week" else "last week"

        total = len(gameweeks)
        yield _sse("info", f"Starting {league} {season} — {label} ({total} gameweek(s))")

        loop = asyncio.get_event_loop()

        for i in range(1, total + 1):
            yield _sse("progress", f"[{i}/{total}] Scraping …")
            try:
                await loop.run_in_executor(
                    _executor, lambda: ingest_gameweek(url, prev_week=prev_week)
                )
                yield _sse("success", f"[{i}/{total}] Stored")
            except Exception as exc:
                yield _sse("error", f"[{i}/{total}] Failed: {exc}")

        yield _sse("done", "Done.", done=True)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _sse(type_: str, log: str, done: bool = False) -> str:
    payload = {"type": type_, "log": log}
    if done:
        payload["done"] = True
    return f"data: {json.dumps(payload)}\n\n"
