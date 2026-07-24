"""Playwright scrapers for understat.com.

Scrapes match fixtures from league calendar pages and detailed per-match
player stats. All async functions drive a headless Chromium browser.

scrape_understat(url, scrape_timeframe)
├── fetch_fixtures(url, action)
│   └── parse_match_cards(match_card_elements)
│       └── parse_xg(xg_span)
│
└── fetch_matches(match_days)
    └── fetch_match(match_url)
        ├── parse_match_info(title)
        └── parse_roster(roster_html)
            └── parse_stat_cell(cell)

  ┌─────────┬────────────────────────────────────────────────────────────────────────────────────┐
  │ Prefix  │ Role                                                                               │
  ├─────────┼────────────────────────────────────────────────────────────────────────────────────┤
  │ scrape_ │ top-level entry point only (scrape_understat) 0=last week, 1=this week, 2=all time │
  ├─────────┼────────────────────────────────────────────────────────────────────────────────────┤
  │ fetch_  │ browser/network calls (fetch_fixtures, fetch_matches, fetch_match)                 │
  ├─────────┼────────────────────────────────────────────────────────────────────────────────────┤
  │ parse_  │ pure HTML/string parsing, no I/O                                                   │
  └─────────┴────────────────────────────────────────────────────────────────────────────────────┘
"""

import re
import asyncio
from bs4 import BeautifulSoup
from loguru import logger
from playwright.async_api import async_playwright


def parse_match_info(title: str) -> dict:
    """Parse a match page <title> string into structured match info.

    Expected format: "{home} {hs} - {as} {away} ({date}) | ... | Understat.com"
    Returns: {"date", "home_team", "away_team", "home_score", "away_score"}
    """

    m = re.match(r"^(.+?) (\d+) - (\d+) (.+?) \((.+?)\)", title)
    if not m:
        raise ValueError(f"Could not parse match title: {title!r}")
    return {
        "date":       m.group(5),
        "home_team":  m.group(1),
        "away_team":  m.group(4),
        "home_score": int(m.group(2)),
        "away_score": int(m.group(3)),
    }


def parse_stat_cell(cell):
    """Get the base xG/xA value, stripping the <sup> diff."""

    sup = cell.find("sup")
    if sup:
        sup.extract()
    return cell.get_text(strip=True)


def parse_roster(roster_html):
    """Parse the #match-rosters table HTML into a list of player stat dicts.

    Each dict contains: player_id, player, pos, min, sh, g, kp, a, xG, xA.
    Skips the table-total summary row.
    """

    soup = BeautifulSoup(roster_html, "lxml")
    table = soup.find("table")

    lineup = []
    for row in table.select("tbody:not(.table-total) tr"):
        cells = row.find_all("td")
        if len(cells) < 10:
            continue
        link = cells[1].find("a")
        lineup.append({
            "player_id": link["href"].split("/")[-1] if link else None,
            "player":    link.get_text(strip=True) if link else cells[1].get_text(strip=True),
            "pos":       cells[2].get_text(strip=True),
            "min":       int(cells[3].get_text(strip=True)),
            "sh":        int(cells[4].get_text(strip=True)),
            "g":         int(cells[5].get_text(strip=True)),
            "kp":        int(cells[6].get_text(strip=True)),
            "a":         int(cells[7].get_text(strip=True)),
            "xG":        float(parse_stat_cell(cells[8])),
            "xA":        float(parse_stat_cell(cells[9])),
        })
    return lineup


def parse_xg(xg_span):
    """Extract a float xG value from a span element, returning None if absent or unparseable."""
    if not xg_span:
        return None
    text = xg_span.get_text(strip=True)
    try:
        return float(text)
    except ValueError:
        return None


def parse_match_cards(match_card_elements):
    """Parse a list of .calendar-game elements into match card dicts.

    Each dict: {match_id, home: {team, score, xg}, away: {team, score, xg}, is_result}.
    score/xg are None for fixtures that haven't been played yet.
    """

    matches = []
    for game in match_card_elements:
        home_div = game.find("div", class_="block-home")
        away_div = game.find("div", class_="block-away")
        if not home_div or not away_div:
            continue

        home_team = home_div.find("a").get_text(strip=True)
        away_team = away_div.find("a").get_text(strip=True)

        match_link = game.find("a", class_=["match-info", "match-link"])
        if not match_link:
            continue

        is_result = match_link.get("data-isresult") == "true"
        match_id = match_link["href"].split("/")[-1]

        home_score = None
        away_score = None
        home_xg = None
        away_xg = None

        if is_result:
            home_score_span = match_link.find("span", class_="team-home")
            away_score_span = match_link.find("span", class_="team-away")
            if home_score_span and away_score_span:
                home_score = int(home_score_span.get_text(strip=True))
                away_score = int(away_score_span.get_text(strip=True))

            xg_container = match_link.find("div", class_="teams-xG")
            if xg_container:
                home_xg = parse_xg(xg_container.find("span", class_="team-home"))
                away_xg = parse_xg(xg_container.find("span", class_="team-away"))

        matches.append({
            "match_id": match_id,
            "home": {
                "team": home_team,
                "score": home_score,
                "xg": home_xg
            },
            "away": {
                "team": away_team,
                "score": away_score,
                "xg": away_xg
            },
            "is_result": is_result
        })
    return matches



async def fetch_match(match_url: str):
    """Scrape a single match page for match info and both team lineups.

    Clicks the away-team label to reveal the away roster (understat renders
    only one team at a time behind a toggle). Retries once on failure.

    Returns: (match_info dict, home_lineup list, away_lineup list)
    """

    last_exc = None
    for attempt in range(2):
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(match_url, wait_until="domcontentloaded", timeout=60000)

                title = await page.title()
                match_info = parse_match_info(title)

                await page.wait_for_selector("#match-rosters table")

                home_roster_html = await page.locator("#match-rosters").inner_html()

                await page.locator("label").filter(has_text=match_info["away_team"]).click()
                await page.wait_for_timeout(300)

                away_roster_html = await page.locator("#match-rosters").inner_html()

                await browser.close()

            home_lineup = parse_roster(home_roster_html)
            away_lineup = parse_roster(away_roster_html)

            return match_info, home_lineup, away_lineup

        except Exception as e:
            last_exc = e
            logger.warning(f"fetch_match attempt {attempt + 1} failed for {match_url}: {e}")

    raise last_exc


async def fetch_matches(match_days, emit=None):
    """Visit each completed match page and collect full player stats.

    Skips fixtures where is_result is False (upcoming matches).
    Returns: list of {match_id, match_info, home_team_sheet, away_team_sheet}
    """

    total = sum(1 for md in match_days for g in md["games"] if g["is_result"])
    matches = []
    i = 0
    for match_day in match_days:
        for game in match_day["games"]:
            if not game["is_result"]:
                continue

            i += 1
            match_id = game["match_id"]
            match_url = f"https://understat.com/match/{match_id}"

            match_info, home_lineup, away_lineup = await fetch_match(match_url)
            match_info["gameweek"] = match_day.get("gameweek")
            matches.append({"match_id": match_id, "match_info": match_info, "home_team_sheet": home_lineup, "away_team_sheet": away_lineup})

            if emit:
                emit("progress", f"Scraping ({i}/{total})")

    return matches


async def fetch_fixtures(url: str, timeframe: int = 0):
    """Navigate the league calendar and return all fixture match days.

    timeframe 0: step back one week (most recently completed gameweek)
    timeframe 1: read the current calendar view as-is
    timeframe 2: paginate back through all available gameweeks

    Returns: list of {date, games: [match card dicts]}
    """

    match_weeks = []

    async with async_playwright() as p:
        browser = None
        try:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url)
            await page.wait_for_selector(".calendar-date-container")
            await page.get_by_text("Off", exact=True).click()
            await page.wait_for_timeout(100)

            if timeframe == 0:
                await page.get_by_role("button", name="prev week").click()
                await page.wait_for_selector(".calendar-date-container")
                match_weeks.append(await page.content())

            elif timeframe == 1:
                match_weeks.append(await page.content())

            elif timeframe == 2:
                i = 0
                while True:
                    match_weeks.append(await page.content())
                    logger.info(f"Scraped page {i}")
                    i += 1

                    prev_button = page.get_by_role("button", name="prev week")
                    if await prev_button.get_attribute("disabled") is not None:
                        logger.info("Reached the first gameweek")
                        break

                    await prev_button.click()
                    await page.wait_for_selector(".calendar-date-container")

        finally:
            if browser:
                await browser.close()

    match_days = []
    for page_idx, content in enumerate(match_weeks):
        soup = BeautifulSoup(content, "lxml")
        for day_container in soup.find_all("div", class_="calendar-date-container"):
            date_element = day_container.find("div", class_="calendar-date")
            if not date_element:
                continue
            games = parse_match_cards(day_container.find_all("div", class_="calendar-game"))
            if games:
                match_days.append({
                    "date": date_element.get_text(strip=True),
                    "games": games,
                    "page_idx": page_idx,  # 0 = most recent page
                })

    return match_days


async def scrape_understat(url: str, timeframe: int = 0, emit=None):
    """Root entry point for all scraping actions.

    Args:
        url:       League URL, e.g. "https://understat.com/league/EPL/2025".
        timeframe: 0 = last week, 1 = this week, 2 = all time.
        emit:      Optional callback(type_, log) for progress reporting.

    Returns: list of {match_id, match_info, home_team_sheet, away_team_sheet}
    """

    if not re.search(r"^https?://understat\.com/league/[\w\s-]+/[\w-]+$", url):
        raise ValueError(f"invalid URL: {url!r}")
    if timeframe not in (0, 1, 2):
        raise ValueError(f"timeframe must be 0, 1, or 2; got {timeframe!r}")

    match_days = await fetch_fixtures(url, timeframe)

    if timeframe == 2 and match_days:
        total_weeks = max(md["page_idx"] for md in match_days) + 1
        for md in match_days:
            md["gameweek"] = total_weeks - md["page_idx"]  # oldest page → gameweek 1

    return await fetch_matches(match_days, emit=emit)



if __name__ == "__main__":
    url = "https://understat.com/league/EPL/2025"
    matches = asyncio.run(scrape_understat(url, timeframe=2))
    print(matches)
