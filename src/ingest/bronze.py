from src.ingest.scraper import scrape_gameweek
from src.ingest.storer import store_gameweek
import asyncio
import re


def ingest_gameweek(url, prev_week: bool = True):
    """Scrape a week and write it to bronze/raw/.

    Args:
        url:       League URL, e.g. "https://understat.com/league/EPL/2025".
        prev_week: If True (default), navigate back one week on the calendar.
                   If False, scrape the current calendar view as-is.
    """

    url_match = re.search(r"understat.com/league/(\w+)/(\d{4})", url)

    if not url_match:
        print("Invalid URL provided. Provide a URL from understat.com")
        return

    league = url_match.group(1)
    season = url_match.group(2)

    matches = asyncio.run(scrape_gameweek(url, prev_week=prev_week))
    store_gameweek(matches, league, season)


if __name__ == "__main__":
    url = "https://understat.com/league/EPL/2025"
    ingest_gameweek(url, 36)
