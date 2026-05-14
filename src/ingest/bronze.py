from src.ingest.scraper import scrape_gameweek
from src.ingest.loader import store_gameweek
import asyncio
import re

def ingest_gameweek(url, gameweek: int):
    url_match = re.search(r"understat.com/league/(\w+)/(\d{4})", url)

    if not url_match:
        print("Invalid URL provided. Provide a URL from understat.com")
        return

    league = url_match.group(1)
    season = url_match.group(2)

    matches = asyncio.run(scrape_gameweek(url))
    store_gameweek(matches, gameweek, league, season)


if __name__ == "__main__":
    url = "https://understat.com/league/EPL/2025"
    ingest_gameweek(url, 32)
