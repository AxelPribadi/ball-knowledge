"""Playwright scrapers for understat.com.

Scrapes match fixtures from league calendar pages and detailed per-match
player stats. All async functions drive a headless Chromium browser.

Typical call chain:
    scrape_gameweek(url)
        └─ fetch_gameweek_fixtures(url)   # navigate calendar → fixture list
        └─ fetch_gameweek_matches(...)    # visit each match page → stat rows
               └─ fetch_match_page(url)  # one match → (match_info, lineups)

  ┌───────────────────┬───────────────────────────────────────────────────────────────────────────────────────────┐
  │      Prefix       │                                           Role                                            │
  ├───────────────────┼───────────────────────────────────────────────────────────────────────────────────────────┤
  │ scrape_           │ top-level orchestrator only (scrape_gameweek)                                             │
  ├───────────────────┼───────────────────────────────────────────────────────────────────────────────────────────┤
  │ fetch_            │ browser/network calls (fetch_gameweek_fixtures, fetch_gameweek_matches, fetch_match_page) │
  ├───────────────────┼───────────────────────────────────────────────────────────────────────────────────────────┤
  │ parse_ / extract_ │ pure HTML parsing, no I/O                                                                 │
  └───────────────────┴───────────────────────────────────────────────────────────────────────────────────────────┘
"""

import re
import asyncio
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright


def extract_match_info(title: str) -> dict:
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

async def fetch_match_page(match_url: str):
    """Scrape a single match page for match info and both team lineups.

    Clicks the away-team label to reveal the away roster (understat renders
    only one team at a time behind a toggle).

    Returns: (match_info dict, home_lineup list, away_lineup list)
    """

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(match_url)

        title = await page.title()
        match_info = extract_match_info(title)

        await page.wait_for_selector("#match-rosters table")

        home_roster_html = await page.locator("#match-rosters").inner_html()

        await page.locator("label").filter(has_text=match_info["away_team"]).click()
        await page.wait_for_timeout(300)

        away_roster_html = await page.locator("#match-rosters").inner_html()

        await browser.close()

    home_lineup = parse_roster(home_roster_html)
    away_lineup = parse_roster(away_roster_html)

    return match_info, home_lineup, away_lineup

def parse_xg(xg_span):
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

async def fetch_gameweek_fixtures(url, prev_week: bool = True):
    """Navigate to the league calendar page and return fixtures for a week.

    If prev_week is True (default), clicks 'prev week' once to get the most
    recently completed block. If False, reads the current calendar view as-is.

    Returns: list of {date, games: [match card dicts]}
    """

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url)

        if prev_week:
            await page.get_by_role("button", name="prev week").click()
        await page.wait_for_selector(".calendar-date-container")

        content = await page.content()
        await browser.close()

    soup = BeautifulSoup(content, "lxml")

    match_days = []
    for day_container in soup.find_all("div", class_="calendar-date-container"):
        date_element = day_container.find("div", class_="calendar-date")
        if not date_element:
            continue

        date_text = date_element.get_text(strip=True)
        match_card_elements = day_container.find_all("div", class_="calendar-game")

        parsed_matches = parse_match_cards(match_card_elements)
        if parsed_matches:
            match_days.append({
                "date": date_text,
                "games": parsed_matches
            })

    return match_days

async def fetch_gameweek_matches(match_days):
    """Visit each completed match page and collect full player stats.

    Skips fixtures where is_result is False (upcoming matches).
    Returns: list of {match_id, match_info, home_team_sheet, away_team_sheet}
    """

    matches = []
    for match_day in match_days:
        print(f"Matchday: {match_day['date']}")

        for game in match_day["games"]:
            if not game["is_result"]:
                continue

            match_id = game["match_id"]
            match_url = f"https://understat.com/match/{match_id}"

            match_info, home_lineup, away_lineup = await fetch_match_page(match_url)

            matches.append({"match_id": match_id, "match_info": match_info, "home_team_sheet": home_lineup, "away_team_sheet": away_lineup})

            print(f"{match_url} Home: {game['home']['team']} Away: {game['away']['team']}")

    return matches

async def scrape_gameweek(url, prev_week: bool = True):
    """Fetch fixtures for a week and scrape all completed matches."""

    match_days = await fetch_gameweek_fixtures(url, prev_week=prev_week)
    return await fetch_gameweek_matches(match_days)


if __name__ == "__main__":
    url = "https://understat.com/league/EPL/2025"
    matches = asyncio.run(scrape_gameweek(url))
    print(len(matches))
