"""The NHL's season reports are downloaded page by page and joined into one file."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "ingest"))

import ingest_reference  # noqa: E402
import rawstore  # noqa: E402


class Response:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self.content = json.dumps(body if body is not None else {}).encode()


class Fetcher:
    """Answers like the NHL: at most 100 rows a request, whatever `limit` asks for."""

    def __init__(self, rows, status_code=200, total=None):
        self.rows = rows
        self.status_code = status_code
        self.total = len(rows) if total is None else total
        self.calls = []

    def get(self, url, params=None):
        self.calls.append((url, params))
        if self.status_code != 200:
            return Response(self.status_code)
        start = params["start"]
        return Response(200, {"data": self.rows[start : start + 100], "total": self.total})


def players(count):
    return [{"playerId": number, "timeOnIce": number * 3} for number in range(count)]


def test_pages_are_joined_into_one_file(tmp_path):
    rows = players(250)
    fetcher = Fetcher(rows)
    ingest_reference.download_report(fetcher, 2022, "skater_timeonice", "skater/timeonice", tmp_path)
    saved = rawstore.read_gz_json(rawstore.reference_path(tmp_path, 2022, "skater_timeonice"))
    assert saved == {"data": rows, "total": 250}
    assert [params["start"] for _, params in fetcher.calls] == [0, 100, 200]


def test_each_request_asks_for_a_sorted_page_of_the_regular_season(tmp_path):
    fetcher = Fetcher(players(5))
    ingest_reference.download_report(fetcher, 2022, "skater_timeonice", "skater/timeonice", tmp_path)
    url, params = fetcher.calls[0]
    assert url.endswith("/skater/timeonice")
    assert params["cayenneExp"] == "seasonId=20222023 and gameTypeId=2"
    assert params["limit"] == 100
    assert params["isGame"] == "false"
    assert json.loads(params["sort"]) == [{"property": "playerId", "direction": "ASC"}]


def test_sort_follows_the_kind_of_report():
    assert ingest_reference.sort_keys("skater/powerplay", False) == ("playerId",)
    assert ingest_reference.sort_keys("goalie/summary", False) == ("playerId",)
    assert ingest_reference.sort_keys("team/penaltykill", False) == ("teamId",)
    assert ingest_reference.sort_keys("team/powerplay", True) == ("gameId", "teamId")


def test_a_per_game_report_asks_for_rows_per_game(tmp_path):
    fetcher = Fetcher([{"gameId": 1, "teamId": 2}])
    ingest_reference.download_report(fetcher, 2022, "team_powerplay_games", "team/powerplay", tmp_path, per_game=True)
    params = fetcher.calls[0][1]
    assert params["isGame"] == "true"
    assert [item["property"] for item in json.loads(params["sort"])] == ["gameId", "teamId"]


def test_fewer_rows_than_the_total_saves_nothing(tmp_path):
    fetcher = Fetcher(players(150), total=200)
    with pytest.raises(SystemExit, match="Got 150 rows but the NHL reports 200"):
        ingest_reference.download_report(fetcher, 2022, "skater_timeonice", "skater/timeonice", tmp_path)
    assert not rawstore.reference_path(tmp_path, 2022, "skater_timeonice").exists()


def test_a_repeated_row_saves_nothing(tmp_path):
    rows = players(150)
    rows[120] = rows[3]
    with pytest.raises(SystemExit, match="repeat a row"):
        ingest_reference.download_report(Fetcher(rows), 2022, "skater_timeonice", "skater/timeonice", tmp_path)
    assert not rawstore.reference_path(tmp_path, 2022, "skater_timeonice").exists()


def test_an_error_from_the_nhl_saves_nothing(tmp_path):
    with pytest.raises(SystemExit, match="answered 400"):
        ingest_reference.download_report(
            Fetcher([], status_code=400), 2022, "skater_timeonice", "skater/timeonice", tmp_path
        )
    assert not rawstore.reference_path(tmp_path, 2022, "skater_timeonice").exists()
