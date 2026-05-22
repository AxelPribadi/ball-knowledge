from src.ingest.scraper import scrape_understat
from src.ingest.storer import store_gameweek
import asyncio
import re


def ingest(url: str, timeframe: int = 0):
    """Scrape understat.com and write results to bronze/raw/.

    Args:
        url:       League URL, e.g. "https://understat.com/league/EPL/2025".
        timeframe: 0 = last week, 1 = this week, 2 = all time.
    """

    url_match = re.search(r"understat.com/league/(\w+)/(\d{4})", url)

    if not url_match:
        print("Invalid URL provided. Provide a URL from understat.com")
        return

    league = url_match.group(1)
    season = url_match.group(2)

    matches = asyncio.run(scrape_understat(url, timeframe))
    store_gameweek(matches, league, season)


if __name__ == "__main__":
    url = "https://understat.com/league/EPL/2025"
    ingest(url, timeframe=0)
