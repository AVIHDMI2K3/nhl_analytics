"""Tests for scripts/compare_schedule_walks.py with made-up schedule responses (no network)."""

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import compare_schedule_walks as cs  # noqa: E402


def game(game_id, away, home):
    return {"id": game_id, "awayTeam": {"abbrev": away}, "homeTeam": {"abbrev": home}}


WEEKS = {
    "2026-09-15": {
        "nextStartDate": "2026-09-22",
        "gameWeek": [{"date": "2026-09-16", "games": [game(2026010001, "AAA", "BBB")]}],  # preseason
    },
    "2026-09-22": {
        "nextStartDate": "2026-09-29",
        "gameWeek": [{"date": "2026-09-30", "games": [game(2026020001, "AAA", "BBB")]}],  # the early walk's extra
    },
    "2026-09-29": {
        "nextStartDate": "2026-10-06",
        "gameWeek": [{"date": "2026-10-01", "games": [game(2026020002, "BBB", "CCC")]}],
    },
    "2026-10-01": {
        "nextStartDate": "2026-10-08",
        "gameWeek": [{"date": "2026-10-01", "games": [game(2026020002, "BBB", "CCC")]}],
    },
    "2026-10-06": {
        "nextStartDate": "2026-10-13",
        "gameWeek": [{"date": "2026-10-07", "games": [game(2026020003, "CCC", "AAA"), game(2026030111, "XXX", "YYY")]}],
    },
    "2026-10-08": {"gameWeek": [{"date": "2026-10-09", "games": [game(2026020003, "CCC", "AAA")]}]},
    "2026-10-13": {"gameWeek": []},
}


def fetch(day):
    return WEEKS[day]


def test_only_regular_season_games_of_the_season_are_kept():
    assert cs.is_regular(2026020001, 2026)
    assert not cs.is_regular(2026010001, 2026)  # preseason
    assert not cs.is_regular(2026030111, 2026)  # playoffs
    assert not cs.is_regular(2025020001, 2026)  # another season


def test_a_walk_follows_the_next_start_date_and_stops_at_the_end():
    games, weeks = cs.walk(fetch, dt.date(2026, 9, 15), dt.date(2026, 10, 31), 2026)
    assert sorted(games) == [2026020001, 2026020002, 2026020003]
    assert weeks == 5  # 09-15, 09-22, 09-29, 10-06, 10-13 (no nextStartDate there)
    short, weeks = cs.walk(fetch, dt.date(2026, 9, 15), dt.date(2026, 9, 25), 2026)
    assert weeks == 2 and sorted(short) == [2026020001]  # the next start, 09-29, is past the end


def test_a_walk_that_does_not_move_forward_stops():
    loop = {"2026-10-01": {"nextStartDate": "2026-10-01", "gameWeek": []}}
    _, weeks = cs.walk(lambda day: loop[day], dt.date(2026, 10, 1), dt.date(2026, 12, 1), 2026)
    assert weeks == 1


def test_games_only_the_earlier_walk_finds_are_listed_with_their_dates():
    early, _ = cs.walk(fetch, dt.date(2026, 9, 15), dt.date(2026, 10, 31), 2026)
    late, _ = cs.walk(fetch, dt.date(2026, 10, 1), dt.date(2026, 10, 31), 2026)
    assert [g["id"] for g in cs.only_in(early, late)] == [2026020001]
    assert cs.only_in(early, late)[0]["date"] == "2026-09-30"
    assert cs.only_in(late, early) == []


def test_games_per_team_and_teams_that_are_short():
    games = {
        1: {"id": 1, "date": "d", "away": "AAA", "home": "BBB"},
        2: {"id": 2, "date": "d", "away": "AAA", "home": "CCC"},
    }
    counts = cs.games_per_team(games)
    assert counts == {"AAA": 2, "BBB": 1, "CCC": 1}
    assert cs.short_teams(counts) == {"BBB": 1, "CCC": 1}
    assert cs.short_teams({}) == {}
