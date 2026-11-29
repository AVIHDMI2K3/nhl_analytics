"""Smoke test of the Player Comparison page: it asks for two players, then shows the chart and the table. Skipped when
Streamlit or app_data/ is not there."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

testing = pytest.importorskip("streamlit.testing.v1")

import pandas as pd  # noqa: E402

SEASON_FOLDERS = sorted((ROOT / "app_data").glob("season=*"))
# The newest exported season is the one the page opens on.
LATEST = int(SEASON_FOLDERS[-1].name.removeprefix("season=")) if SEASON_FOLDERS else 0
PERCENTILES = ROOT / "app_data" / f"season={LATEST}" / "player_season_percentiles.parquet"


def open_compare():
    """Open the app at Home, then move to the Player Comparison page, the way a visitor would."""
    if not PERCENTILES.is_file():
        pytest.skip("app_data/ not exported yet")
    app = testing.AppTest.from_file(str(ROOT / "app" / "Home.py"), default_timeout=60).run()
    return app.switch_page("pages/4_Player_Comparison.py").run()


def two_forwards():
    table = pd.read_parquet(PERCENTILES, partitioning=None).drop_duplicates("player_id")
    forwards = table[table["position_group"] == "F"]
    return int(forwards["player_id"].iloc[0]), int(forwards["player_id"].iloc[1])


def test_page_asks_for_two_players_first():
    app = open_compare()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.info) == 1
    assert len(app.dataframe) == 0


def test_two_forwards_show_the_chart_and_a_table_with_every_stat():
    first, second = two_forwards()
    app = open_compare()
    app.selectbox(key="player_a").select(first).run()
    app.selectbox(key="player_b").select(second).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.info) == 0
    assert len(app.dataframe) == 1
    assert len(app.dataframe[0].value) == 29  # one row per stat


def test_second_picker_lists_only_the_first_players_position_group():
    first, _ = two_forwards()
    app = open_compare()
    app.selectbox(key="player_a").select(first).run()
    options = app.selectbox(key="player_b").options
    assert len(options) > 100
    assert not any(option.endswith(", D)") for option in options)


def test_the_same_player_twice_in_one_season_is_not_compared():
    first, _ = two_forwards()
    app = open_compare()
    app.selectbox(key="player_a").select(first).run()
    app.selectbox(key="player_b").select(first).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.warning) == 1
    assert len(app.dataframe) == 0


def test_a_window_can_be_compared_with_a_season_and_with_another_window():
    window = ROOT / "app_data" / "window=3" / "player_window_percentiles.parquet"
    if not window.is_file():
        pytest.skip("no window table in app_data/ yet")
    in_window = pd.read_parquet(window, partitioning=None).drop_duplicates("player_id")
    in_season = pd.read_parquet(PERCENTILES, partitioning=None).drop_duplicates("player_id")
    both = in_window[in_window["player_id"].isin(in_season["player_id"]) & (in_window["position_group"] == "F")]
    first, second = int(both["player_id"].iloc[0]), int(both["player_id"].iloc[1])
    app = open_compare()
    assert "Last 3 seasons" in app.selectbox(key="season_a").options
    app.selectbox(key="season_a").set_value("window_3").run()
    app.selectbox(key="season_b").set_value(LATEST).run()  # the second player is shown over the season of PERCENTILES
    app.selectbox(key="player_a").select(first).run()
    app.selectbox(key="player_b").select(second).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.dataframe) == 1
    assert len(app.dataframe[0].value) == 29  # a stat the window leaves out is a row with dashes
    app.selectbox(key="season_b").set_value("window_3").run()
    app.selectbox(key="player_b").select(second).run()
    assert not app.exception, [e.value for e in app.exception]
    assert len(app.dataframe[0].value) == 27
