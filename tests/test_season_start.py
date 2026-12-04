"""The ingest starts its schedule walk at the NHL's own first regular-season date."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "ingest"))

import ingest_season  # noqa: E402


class Response:
    def __init__(self, status_code=200, content=b""):
        self.status_code = status_code
        self.content = content


class Fetcher:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        return self.response


def standings(*rows):
    return Response(200, json.dumps({"seasons": list(rows)}).encode())


def test_uses_the_nhl_start_date():
    fetcher = Fetcher(
        standings(
            {"id": 20252026, "standingsStart": "2025-10-07"},
            {"id": 20262027, "standingsStart": "2026-09-29"},
        )
    )
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-29"
    assert fetcher.urls == [ingest_season.STANDINGS_SEASON_URL]


def test_picks_the_right_season():
    fetcher = Fetcher(
        standings(
            {"id": 20252026, "standingsStart": "2025-10-07"},
            {"id": 20262027, "standingsStart": "2026-09-29"},
        )
    )
    assert ingest_season.season_start(fetcher, 2025) == "2025-10-07"


def test_season_not_listed_falls_back():
    fetcher = Fetcher(standings({"id": 20252026, "standingsStart": "2025-10-07"}))
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-15"


def test_season_without_a_start_date_falls_back():
    fetcher = Fetcher(standings({"id": 20262027}))
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-15"


def test_http_error_falls_back():
    fetcher = Fetcher(Response(500, b""))
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-15"


def test_bad_json_falls_back():
    fetcher = Fetcher(Response(200, b"not json"))
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-15"


def test_network_error_falls_back():
    fetcher = Fetcher(error=OSError("connection reset"))
    assert ingest_season.season_start(fetcher, 2026) == "2026-09-15"


def test_default_start_is_before_any_opener():
    assert ingest_season.default_start(2026) == "2026-09-15"
