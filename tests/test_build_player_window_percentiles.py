"""Tests for the window percentile build. Made-up season tables written to a temporary folder, no real data."""

import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "transform"))

import advanced_stats  # noqa: E402
import build_player_window_percentiles as build  # noqa: E402
import season_totals  # noqa: E402


def display_row(player, minutes):
    row = dict.fromkeys(season_totals.SUM_COLUMNS, 0)
    row.update(goals=player, toi_seconds=minutes * 60)
    row.update(player_id=player, name=f"P{player}", position="C", kind="team", team="AAA", teams="AAA", games_played=10)
    return row


def advanced_row(player, minutes):
    row = dict.fromkeys(advanced_stats.COUNT_COLUMNS, 0)
    row.update(cf=minutes, ca=minutes, seconds=minutes * 60)
    row.update(
        player_id=player,
        name=f"P{player}",
        position="C",
        kind="team",
        team="AAA",
        teams="AAA",
        situation="5v5",
        games_played=10,
        games_included=10,
    )
    return row


def write_season(root, season, minutes_by_player, advanced=True):
    folder = root / f"season={season}"
    folder.mkdir(parents=True)
    pq.write_table(
        pa.Table.from_pylist([display_row(p, m) for p, m in minutes_by_player.items()]), folder / build.DISPLAY_FILE
    )
    if advanced:
        pq.write_table(
            pa.Table.from_pylist([advanced_row(p, m) for p, m in minutes_by_player.items()]),
            folder / build.ADVANCED_FILE,
        )


@pytest.fixture
def metrics(tmp_path):
    write_season(tmp_path, 2023, {1: 400, 2: 700})
    write_season(tmp_path, 2024, {1: 400, 2: 700})
    write_season(tmp_path, 2025, {1: 400, 2: 700, 3: 700})
    return tmp_path


def test_available_seasons_are_the_ones_with_both_tables_oldest_first(metrics):
    write_season(metrics, 2026, {1: 700}, advanced=False)
    assert build.available_seasons(metrics) == [2023, 2024, 2025]


def test_the_window_is_the_last_seasons(metrics):
    seasons, rows = build.build_window(metrics, 2)
    assert seasons == [2024, 2025]
    assert {r["season"] for r in rows} == {2025}
    assert {r["window"] for r in rows} == {2}


def test_the_pool_counts_5v5_time_over_the_whole_window(metrics):
    _, rows = build.build_window(metrics, 3)
    in_pool = {r["player_id"]: r["in_pool"] for r in rows}
    assert in_pool == {1: True, 2: True, 3: True}  # player 1 has 400 + 400 + 400 minutes
    _, rows = build.build_window(metrics, 2)
    assert {r["player_id"]: r["in_pool"] for r in rows}[1] is True  # 800
    assert {r["player_id"]: r["seasons_played"] for r in rows} == {1: 2, 2: 2, 3: 1}


def test_a_window_longer_than_the_data_stops_with_a_message(metrics):
    with pytest.raises(SystemExit, match="needs 5 seasons"):
        build.build_window(metrics, 5)


def test_the_rows_fit_the_window_table_layout(metrics):
    _, rows = build.build_window(metrics, 3)
    names = [field.name for field in build.WINDOW_SCHEMA]
    assert set(rows[0]) == set(names)
    pa.Table.from_pylist(rows, schema=build.WINDOW_SCHEMA)


def test_a_window_can_end_at_an_earlier_season(metrics):
    write_season(metrics, 2026, {1: 50, 4: 20})  # a season in progress
    seasons, rows = build.build_window(metrics, 2, through=2025)
    assert seasons == [2024, 2025]
    assert {r["season"] for r in rows} == {2025}
    assert 4 not in {r["player_id"] for r in rows}  # nobody who only played the later season
    seasons, _ = build.build_window(metrics, 2)
    assert seasons == [2025, 2026]  # without --through the window ends at the latest season


def test_a_window_cannot_reach_back_past_the_first_season(metrics):
    with pytest.raises(SystemExit, match="needs 3 seasons"):
        build.build_window(metrics, 3, through=2024)
