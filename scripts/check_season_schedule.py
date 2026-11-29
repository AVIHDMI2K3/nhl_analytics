"""Why does a season's schedule have more regular-season games than 32 teams x 82 / 2 = 1312?

Walks the NHL schedule week by week and counts games: per team, by id range, by state. Reads only the schedule.
Run from the repo root:  python scripts/check_season_schedule.py --season 2026
"""

import argparse
import time
from collections import Counter

import requests

URL = "https://api-web.nhle.com/v1/schedule/{day}"
REGULAR_SEASON = 2


def walk(start, stop):
    """Every game in the schedule responses from start to stop (YYYY-MM-DD), keyed by game id."""
    games = {}
    day = start
    while day and day <= stop:
        response = requests.get(URL.format(day=day), timeout=30)
        response.raise_for_status()
        body = response.json()
        for week_day in body.get("gameWeek", []):
            for game in week_day.get("games", []):
                games[game["id"]] = game
        following = body.get("nextStartDate")
        day = following if following and following > day else None
        time.sleep(1.0)
    return games


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, default=2026, help="starting year, 2026 is 2026-27")
    args = parser.parse_args()

    games = walk(f"{args.season}-09-15", f"{args.season + 1}-04-30")
    regular = {i: g for i, g in games.items() if g.get("gameType") == REGULAR_SEASON}
    print(f"Games found: {len(games)}, regular season: {len(regular)}")

    ids = sorted(regular)
    print(f"Regular-season game ids from {ids[0]} to {ids[-1]}")
    outside = [i for i in ids if i % 10000 > 1312]
    print(f"Ids above sequence number 1312: {len(outside)}")
    for game_id in outside[:30]:
        game = regular[game_id]
        print(
            f"  {game_id} {game.get('startTimeUTC')} {game['awayTeam'].get('abbrev')} at {game['homeTeam'].get('abbrev')}"
            f" state={game.get('gameState')} schedule={game.get('gameScheduleState')}"
        )

    per_team = Counter()
    for game in regular.values():
        per_team[game["homeTeam"].get("abbrev")] += 1
        per_team[game["awayTeam"].get("abbrev")] += 1
    print(f"Teams: {len(per_team)}")
    print(f"Games per team: {dict(sorted(Counter(per_team.values()).items()))}  (games: how many teams)")
    for team, count in sorted(per_team.items()):
        if count != 82:
            print(f"  {team}: {count}")

    print("gameState:", dict(Counter(g.get("gameState") for g in regular.values())))
    print("gameScheduleState:", dict(Counter(g.get("gameScheduleState") for g in regular.values())))


if __name__ == "__main__":
    main()
