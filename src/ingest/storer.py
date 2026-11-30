import json
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger
import os

load_dotenv()

BRONZE_DIR = Path(os.getenv("BRONZE_DIR"))
BRONZE_RAW = BRONZE_DIR / "raw"
BRONZE_PROCESSED = BRONZE_DIR / "processed"
BRONZE_FAILED = BRONZE_DIR / "failed"


def store_gameweek(matches: list, league: str, season: str):
    """Persist a list of scraped match dicts to bronze/raw/ as a single JSON file.

    Stamps each match_info with league, season, and scraped_at before writing.
    Output file: {league}_{season}_{timestamp}.json, keyed by match_id.
    """

    BRONZE_RAW.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    for match in matches:
        match["match_info"]["league"] = league
        match["match_info"]["season"] = season
        match["match_info"]["scraped_at"] = timestamp

    matches_by_id = {match["match_id"]: match for match in matches}

    path = BRONZE_RAW / f"{league}_{season}_{timestamp}.json"
    with open(path, "w") as f:
        json.dump(matches_by_id, f, indent=2)

    logger.info(f"Stored {len(matches_by_id)} matches → {path}")
