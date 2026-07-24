"""FastAPI web controller for triggering understat.com scrapes.

Serves an HTML control panel at / and streams scrape progress via
Server-Sent Events at /api/scrape.

Run: uvicorn src.controller:app --reload --port 8001
"""

import asyncio
import json
import queue as _queue
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from loguru import logger

from src.ingest.bronze import ingest
from src.utils.logging_config import setup_logging

setup_logging()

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
    mode: str = "last_week",
):
    _TIMEFRAME_MAP = {"last_week": 0, "this_week": 1, "all_time": 2}
    if mode not in _TIMEFRAME_MAP:
        raise HTTPException(status_code=400, detail=f"invalid mode {mode!r}; expected one of {list(_TIMEFRAME_MAP)}")

    async def event_stream():
        url = f"https://understat.com/league/{league}/{season}"
        loop = asyncio.get_running_loop()

        timeframe = _TIMEFRAME_MAP[mode]
        label_map = {0: "last week", 1: "this week", 2: "all time"}

        q = _queue.Queue()
        _DONE = object()
        exc_box = []

        def emit(type_, log):
            q.put((type_, log))

        def run():
            try:
                ingest(url, timeframe, emit=emit)
            except Exception as e:
                logger.exception(f"Scrape failed for {league} {season} ({label_map[timeframe]})")
                exc_box.append(e)
            finally:
                q.put(_DONE)

        logger.info(f"Scrape requested: {league} {season} — {label_map[timeframe]}")
        yield _sse("info", f"Starting {league} {season} — {label_map[timeframe]}")
        loop.run_in_executor(_executor, run)

        while True:
            try:
                event = q.get_nowait()
            except _queue.Empty:
                await asyncio.sleep(0.05)
                continue
            if event is _DONE:
                break
            type_, log = event
            yield _sse(type_, log)

        if exc_box:
            yield _sse("error", f"Failed: {exc_box[0]}")
        else:
            yield _sse("success", "Stored")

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


def main():
    import uvicorn
    uvicorn.run("src.controller:app", port=8001, reload=False)
