"""Smoke test of the Player Similarity Score page: it asks for a player, then shows his 15 closest matches in either
mode, and offers a Compare button only once a row is clicked. Skipped when Streamlit or app_data/ is not there."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

testing = pytest.importorskip("streamlit.testing.v1")

import pandas as pd  # noqa: E402

SIMILARITY = ROOT / "app_data" / "player_similarity.parquet"


def open_similar():
    """Open the app at Home, then move to the Player Similarity Score page, the way a visitor would."""
    if not SIMILARITY.is_file():
        pytest.skip("app_data/ not exported yet")
    app = testing.AppTest.from_file(str(ROOT / "app" / "Home.py"), default_timeout=60).run()
    return app.switch_page("pages/5_Player_Similarity_Score.py").run()


def entries_of_latest_season():
    """The players with same-season entries in the newest season of app_data/, the one the page opens on."""
    table = pd.read_parquet(SIMILARITY, partitioning=None)
    latest = table["season"].max()
    return latest, table[(table["season"] == latest) & (table["mode"] == "same_season")].drop_duplicates("player_id")


def test_page_asks_for_a_player_first():
    app = open_similar()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.info) == 1
    assert len(app.dataframe) == 0


def test_picker_lists_exactly_the_players_with_entries():
    _, entries = entries_of_latest_season()
    app = open_similar()
    assert len(app.selectbox(key="player").options) == len(entries)


def test_a_player_shows_fifteen_matches_in_each_mode():
    latest, entries = entries_of_latest_season()
    player_id = int(entries["player_id"].iloc[0])
    app = open_similar()
    app.selectbox(key="player").select(player_id).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.info) == 0
    assert len(app.dataframe) == 1
    assert len(app.dataframe[0].value) == 15
    assert len(app.button) == 0
    app.radio(key="mode").set_value("all_seasons").run()
    assert not app.exception, [e.value for e in app.exception]
    # In this mode the picker lists every player of every season, and each choice is a (season, player id) pair.
    app.selectbox(key="player").select((latest, player_id)).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.dataframe[0].value) == 15


def test_all_seasons_lists_every_player_of_every_season():
    table = pd.read_parquet(SIMILARITY, partitioning=None)
    entries = table[table["mode"] == "all_seasons"].drop_duplicates(["season", "player_id"])
    app = open_similar()
    app.radio(key="mode").set_value("all_seasons").run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.selectbox(key="player").options) == len(entries)


def test_a_window_mode_lists_its_own_players_and_shows_fifteen_matches():
    app = open_similar()
    if "Last 3 seasons" not in app.radio(key="mode").options:
        pytest.skip("no window similarity table in app_data/ yet")
    app.radio(key="mode").set_value("window_3").run()
    assert not app.exception, [e.value for e in app.exception]
    table = pd.read_parquet(SIMILARITY.parent / "window=3" / "player_window_similarity.parquet", partitioning=None)
    window_players = table.drop_duplicates("player_id")
    assert len(app.selectbox(key="player").options) == len(window_players)  # everyone in the window, any seasons
    app.selectbox(key="player").select(int(window_players["player_id"].iloc[0])).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.dataframe) == 1
    assert len(app.dataframe[0].value) == 15
    assert len(app.button) == 0
