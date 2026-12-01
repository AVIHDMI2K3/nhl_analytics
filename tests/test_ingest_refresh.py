"""Tests for the schedule walk's stop at the playoffs, and for --refresh-days (games corrected after they were
played). Fake responses, no network."""

import gzip
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "ingest"))

import ingest_season as ingest  # noqa: E402
import rawstore  # noqa: E402

GOOD = {
    "play-by-play": {"plays": [1]},
    "boxscore": {"playerByGameStats": {}},
    "shiftcharts": {"data": [1]},
}


class FakeResponse:
    def __init__(self, status_code, content):
        self.status_code = status_code
        self.content = content


class FakeFetcher:
    """Answers each URL from `routes` ({text in the URL: (status, body)}) and remembers what was asked."""

    def __init__(self, routes):
        self.routes = routes
        self.asked = []

    def get(self, url, params=None):
        self.asked.append(url)
        for text, (status, body) in self.routes.items():
            if text in url:
                return FakeResponse(status, json.dumps(body).encode())
        raise AssertionError(f"unexpected request: {url}")


def week(first_day, game_ids, next_start):
    return {
        "nextStartDate": next_start,
        "gameWeek": [
            {"date": first_day, "games": [{"id": i, "gameState": "OFF", "gameScheduleState": "OK"} for i in game_ids]}
        ],
    }


def schedule_fetcher(weeks):
    return FakeFetcher({f"schedule/{day}": (200, body) for day, body in weeks.items()})


def test_the_walk_stops_after_the_first_week_with_a_playoff_game():
    fetcher = schedule_fetcher(
        {
            "2027-04-06": week("2027-04-06", [2026021300], "2027-04-13"),
            "2027-04-13": week("2027-04-13", [2026021344, 2026030111], "2027-04-20"),
            "2027-04-20": week("2027-04-20", [2026030112], "2027-04-27"),
        }
    )
    games = ingest.list_season_games(fetcher, "2027-04-06", "2027-07-31")
    assert sorted(games) == [2026021300, 2026021344, 2026030111]  # the regular-season game of the playoff week is kept
    assert len(fetcher.asked) == 2  # the week after the first playoff game is not asked for


def test_the_walk_still_stops_at_the_end_date_and_without_a_next_week():
    weeks = {
        "2026-10-01": week("2026-10-01", [2026020001], "2026-10-08"),
        "2026-10-08": week("2026-10-08", [2026020002], "2026-10-15"),
    }
    assert sorted(ingest.list_season_games(schedule_fetcher(weeks), "2026-10-01", "2026-10-08")) == [
        2026020001,
        2026020002,
    ]
    weeks["2026-10-08"]["nextStartDate"] = None
    assert len(ingest.list_season_games(schedule_fetcher(weeks), "2026-10-01", "2027-07-31")) == 2


def test_recent_games_are_those_dated_within_the_last_days():
    games = {
        1: {"date": "2026-11-20"},
        2: {"date": "2026-11-23"},
        3: {"date": "2026-11-30"},
        4: {"date": None},
    }
    today = date(2026, 11, 30)
    assert ingest.recent_games([3, 2, 1, 4], games, 7, today) == [2, 3]  # 7 days back is Nov 23, included
    assert ingest.recent_games([1, 2, 3], games, 0, today) == [3]
    assert ingest.recent_games([], games, 7, today) == []


def save_game(root, season, game_id, marker_for_shifts=False):
    for name, body in GOOD.items():
        if name == "shiftcharts" and marker_for_shifts:
            rawstore.write_empty_marker(root, season, game_id, "2026-11-29T00:00:00+00:00")
            continue
        rawstore.write_gz_atomic(rawstore.raw_path(root, season, game_id, name), json.dumps({"old": name}).encode())


def read(root, season, game_id, name):
    return json.loads(gzip.decompress(rawstore.raw_path(root, season, game_id, name).read_bytes()))


def game_fetcher():
    return FakeFetcher({name: (200, body) for name, body in GOOD.items()})


def test_a_refresh_fetches_the_play_by_play_and_boxscore_again_but_not_the_shift_chart(tmp_path):
    save_game(tmp_path, 2026, 2026020001)
    fetcher = game_fetcher()
    assert ingest.ingest_game(fetcher, tmp_path, 2026, 2026020001, tmp_path / "log.jsonl", refresh=True)
    assert [("play-by-play" in url) or ("boxscore" in url) for url in fetcher.asked] == [True, True]
    assert read(tmp_path, 2026, 2026020001, "boxscore") == GOOD["boxscore"]  # replaced by the new response
    assert read(tmp_path, 2026, 2026020001, "shiftcharts") == {"old": "shiftcharts"}  # left as it was


def test_without_a_refresh_a_game_on_disk_is_not_fetched_again(tmp_path):
    save_game(tmp_path, 2026, 2026020001)
    fetcher = game_fetcher()
    assert ingest.ingest_game(fetcher, tmp_path, 2026, 2026020001, tmp_path / "log.jsonl")
    assert fetcher.asked == []


def test_a_failed_refresh_keeps_the_saved_file_and_reports_the_game_incomplete(tmp_path):
    save_game(tmp_path, 2026, 2026020001)
    fetcher = FakeFetcher({"play-by-play": (200, GOOD["play-by-play"]), "boxscore": (503, {})})
    assert not ingest.ingest_game(fetcher, tmp_path, 2026, 2026020001, tmp_path / "log.jsonl", refresh=True)
    assert read(tmp_path, 2026, 2026020001, "boxscore") == {"old": "boxscore"}
    assert read(tmp_path, 2026, 2026020001, "play-by-play") == GOOD["play-by-play"]


def test_a_refresh_does_not_ask_again_for_a_shift_chart_known_to_be_empty(tmp_path):
    save_game(tmp_path, 2026, 2026020001, marker_for_shifts=True)
    fetcher = game_fetcher()
    assert ingest.ingest_game(fetcher, tmp_path, 2026, 2026020001, tmp_path / "log.jsonl", refresh=True)
    assert not any("shiftcharts" in url for url in fetcher.asked)
    assert rawstore.has_empty_marker(tmp_path, 2026, 2026020001)
