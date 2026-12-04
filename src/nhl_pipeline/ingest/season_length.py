"""Phase 1: the length of a season (regular-season games per team), asked of the NHL.

Every team plays the full length, so one team's schedule for the season is enough: the regular-season games in it are
the season's length (82 up to 2025-26, 84 from 2026-27). The response is saved as the NHL sent it, gzipped, as
season=2026/club_schedule.json.gz, and the transform step reads the number from the file.

A finished season never changes, so its file is fetched once. A season in progress asks again on each run until every
game in the file is finished.
"""

import json

import endpoints
from rawstore import read_gz_json, season_dir, write_gz_atomic

TEAM = "TOR"  # any team plays the whole season
REGULAR_SEASON = 2  # gameType of a regular-season game in this response
FINISHED_STATES = ("OFF", "FINAL")


def club_season_url(season, team=TEAM):
    """One team's whole schedule for a season: 2026 -> .../club-schedule-season/TOR/20262027."""
    return f"{endpoints.WEB_BASE}/club-schedule-season/{team}/{season}{season + 1}"


def season_length_path(raw_root, season):
    return season_dir(raw_root, season) / "club_schedule.json.gz"


def regular_games(data):
    return [game for game in data.get("games", []) if game.get("gameType") == REGULAR_SEASON]


def games_per_team(data):
    """The regular-season games in one team's schedule, or None when there are none."""
    return len(regular_games(data)) or None


def is_finished(data, states=FINISHED_STATES):
    """True when the schedule has regular-season games and every one of them is finished."""
    games = regular_games(data)
    return bool(games) and all(game.get("gameState") in states for game in games)


def read_games_per_team(raw_root, season):
    """The season's length from the saved file, or None when there is no usable file."""
    path = season_length_path(raw_root, season)
    if not path.exists():
        return None
    try:
        return games_per_team(read_gz_json(path))
    except (OSError, ValueError):
        return None


def save_season_length(fetcher, raw_root, season, force=False):
    """Ask the NHL for the season's schedule and save it. Returns "kept", "saved" or "failed".

    A saved file of a finished season is kept (`force` fetches anyway). A response that is not 200, not JSON or has no
    regular-season games is not saved, and a file already there is left as it was."""
    path = season_length_path(raw_root, season)
    if path.exists() and not force:
        try:
            if is_finished(read_gz_json(path)):
                return "kept"
        except (OSError, ValueError):
            pass  # a damaged file is fetched again
    response = fetcher.get(club_season_url(season))
    if response.status_code != 200:
        return "failed"
    try:
        data = json.loads(response.content)
    except ValueError:
        return "failed"
    if not isinstance(data, dict) or games_per_team(data) is None:
        return "failed"
    write_gz_atomic(path, response.content)
    return "saved"
