"""The season's length comes from the NHL's own schedule of one team, saved as received."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "ingest"))

import rawstore  # noqa: E402
import season_length  # noqa: E402


class Response:
    def __init__(self, status_code=200, content=b""):
        self.status_code = status_code
        self.content = content


class Fetcher:
    def __init__(self, response):
        self.response = response
        self.urls = []

    def get(self, url):
        self.urls.append(url)
        return self.response


def game(game_type=2, state="OFF"):
    return {"gameType": game_type, "gameState": state}


def schedule(*games):
    return {"games": list(games)}


def reply(data):
    return Response(200, json.dumps(data).encode())


def season_of(count, state="OFF"):
    return schedule(game(1), *[game(2, state) for _ in range(count)], game(3))


def test_url_names_the_team_and_both_years():
    assert season_length.club_season_url(2026).endswith("/club-schedule-season/TOR/20262027")
    assert season_length.club_season_url(2025, "BOS").endswith("/club-schedule-season/BOS/20252026")


def test_counts_only_regular_season_games():
    assert season_length.games_per_team(season_of(84)) == 84
    assert season_length.games_per_team(schedule(game(1), game(3))) is None
    assert season_length.games_per_team({}) is None


def test_finished_when_every_regular_game_is_finished():
    assert season_length.is_finished(season_of(82))
    assert not season_length.is_finished(schedule(game(2, "OFF"), game(2, "FUT")))
    assert not season_length.is_finished(schedule(game(1), game(3)))


def test_saves_when_missing_and_reads_the_number_back(tmp_path):
    fetcher = Fetcher(reply(season_of(84, "FUT")))
    assert season_length.save_season_length(fetcher, tmp_path, 2026) == "saved"
    assert fetcher.urls == [season_length.club_season_url(2026)]
    assert season_length.read_games_per_team(tmp_path, 2026) == 84


def test_saves_the_response_exactly_as_received(tmp_path):
    content = json.dumps(season_of(82), indent=2).encode()
    season_length.save_season_length(Fetcher(Response(200, content)), tmp_path, 2025)
    assert rawstore.read_gz_bytes(season_length.season_length_path(tmp_path, 2025)) == content


def test_keeps_the_file_of_a_finished_season(tmp_path):
    season_length.save_season_length(Fetcher(reply(season_of(82))), tmp_path, 2025)
    fetcher = Fetcher(reply(season_of(99)))
    assert season_length.save_season_length(fetcher, tmp_path, 2025) == "kept"
    assert fetcher.urls == []
    assert season_length.read_games_per_team(tmp_path, 2025) == 82


def test_asks_again_while_the_season_is_in_progress(tmp_path):
    season_length.save_season_length(Fetcher(reply(season_of(84, "FUT"))), tmp_path, 2026)
    fetcher = Fetcher(reply(season_of(84, "FUT")))
    assert season_length.save_season_length(fetcher, tmp_path, 2026) == "saved"
    assert len(fetcher.urls) == 1


def test_force_asks_even_for_a_finished_season(tmp_path):
    season_length.save_season_length(Fetcher(reply(season_of(82))), tmp_path, 2025)
    fetcher = Fetcher(reply(season_of(82)))
    assert season_length.save_season_length(fetcher, tmp_path, 2025, force=True) == "saved"
    assert len(fetcher.urls) == 1


def test_a_bad_response_is_not_saved(tmp_path):
    for response in (Response(500, b""), Response(200, b"not json"), reply(schedule(game(1))), reply([])):
        assert season_length.save_season_length(Fetcher(response), tmp_path, 2026) == "failed"
        assert not season_length.season_length_path(tmp_path, 2026).exists()


def test_a_bad_response_leaves_the_old_file(tmp_path):
    season_length.save_season_length(Fetcher(reply(season_of(84, "FUT"))), tmp_path, 2026)
    assert season_length.save_season_length(Fetcher(Response(500, b"")), tmp_path, 2026) == "failed"
    assert season_length.read_games_per_team(tmp_path, 2026) == 84


def test_no_file_or_a_damaged_file_gives_none(tmp_path):
    assert season_length.read_games_per_team(tmp_path, 2026) is None
    path = season_length.season_length_path(tmp_path, 2026)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not gzip")
    assert season_length.read_games_per_team(tmp_path, 2026) is None
