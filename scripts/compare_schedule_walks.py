"""Phase 1: why does the ingest see fewer regular-season games than the schedule check? (A diagnostic: writes nothing.)

`ingest_season.py` lists 1,336 games for 2026-27 (walking the NHL schedule from October 1) while
`check_season_schedule.py` counted 1,344 (84 games for each of the 32 teams, walking from September 15). This walks
the schedule twice, the way the ingest does and from an earlier start, and prints which regular-season games only the
earlier walk finds (with their dates and teams), and which teams end up short of a full season in each walk.

Run from the repo root (about 80 requests, one per second, so a couple of minutes):

    python scripts/compare_schedule_walks.py
    python scripts/compare_schedule_walks.py --season 2025 --late 2025-10-01
"""

import argparse
import datetime as dt
import time
from collections import Counter

import requests

URL = "https://api-web.nhle.com/v1/schedule/{day}"
HEADERS = {"User-Agent": "nhl_analytics (portfolio project; https://github.com/AVIHDMI2K3/nhl_analytics)"}
REGULAR = 2  # the game type digits of a regular-season game id


def is_regular(game_id, season):
    """Whether a game id (2026020001) is a regular-season game of that season."""
    return game_id // 1_000_000 == season and (game_id // 10_000) % 100 == REGULAR


def games_of(week, season):
    """The regular-season games of one schedule response: id, date and the two teams."""
    found = []
    for day in week.get("gameWeek", []):
        for game in day.get("games", []):
            if is_regular(game["id"], season):
                found.append(
                    {
                        "id": game["id"],
                        "date": day.get("date"),
                        "away": game["awayTeam"]["abbrev"],
                        "home": game["homeTeam"]["abbrev"],
                    }
                )
    return found


def walk(fetch, start, end, season):
    """(games by id, number of weeks) from walking the schedule from `start` along `nextStartDate` up to `end`."""
    games = {}
    weeks = 0
    day = start
    while day <= end:
        week = fetch(day.isoformat())
        weeks += 1
        for game in games_of(week, season):
            games[game["id"]] = game
        following = week.get("nextStartDate")
        if not following:
            break
        following = dt.date.fromisoformat(following)
        if following <= day:
            break
        day = following
    return games, weeks


def games_per_team(games):
    """Counter of games per team."""
    counts = Counter()
    for game in games.values():
        counts[game["away"]] += 1
        counts[game["home"]] += 1
    return counts


def short_teams(counts):
    """{team: games} for the teams with fewer games than the largest count."""
    most = max(counts.values(), default=0)
    return {team: n for team, n in sorted(counts.items()) if n < most}


def only_in(first, second):
    """The games of `first` that `second` does not have, oldest first."""
    return sorted((g for i, g in first.items() if i not in second), key=lambda g: (g["date"] or "", g["id"]))


def fetch_live(day):
    time.sleep(1.0)
    response = requests.get(URL.format(day=day), headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


def describe(name, games, weeks):
    counts = games_per_team(games)
    dates = sorted(g["date"] for g in games.values() if g["date"])
    print(
        f"{name}: {len(games)} regular-season games in {weeks} weeks, {dates[0]} to {dates[-1]}"
        if dates
        else f"{name}: no games"
    )
    print(f"  games per team: {sorted(set(counts.values()))}; teams short of the most: {short_teams(counts) or 'none'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--early", help="start of the early walk (default September 15)")
    parser.add_argument("--late", help="start of the walk the ingest does (default October 1)")
    parser.add_argument("--end", help="where both stop (default July 31 of the next year)")
    args = parser.parse_args()
    early = dt.date.fromisoformat(args.early or f"{args.season}-09-15")
    late = dt.date.fromisoformat(args.late or f"{args.season}-10-01")
    end = dt.date.fromisoformat(args.end or f"{args.season + 1}-07-31")

    early_games, early_weeks = walk(fetch_live, early, end, args.season)
    late_games, late_weeks = walk(fetch_live, late, end, args.season)
    describe(f"walk from {early}", early_games, early_weeks)
    describe(f"walk from {late}", late_games, late_weeks)
    for name, first, second in (("early only", early_games, late_games), ("late only", late_games, early_games)):
        extra = only_in(first, second)
        print(f"\nGames in the {name} walk and not in the other: {len(extra)}")
        for game in extra:
            print(f"  {game['id']}  {game['date']}  {game['away']} at {game['home']}")


if __name__ == "__main__":
    main()
