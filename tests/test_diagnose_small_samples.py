"""Tests for the helpers of scripts/diagnose_small_samples.py. Made-up skaters, no real data."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import diagnose_small_samples as ds  # noqa: E402


def brute_rank(value, pool, higher_is_better=True):
    """The definition, one value at a time (percentiles.percentile_rank)."""
    if np.isnan(value):
        return np.nan
    worse = sum(v < value for v in pool) if higher_is_better else sum(v > value for v in pool)
    equal = sum(v == value for v in pool)
    return 100 * (worse + equal / 2) / len(pool)


@pytest.mark.parametrize("higher", [True, False])
def test_the_fast_rank_matches_the_definition_with_ties_and_gaps(higher):
    pool = pd.Series([1.0, 2.0, 2.0, 3.0, np.nan, 5.0])
    values = pd.Series([0.0, 2.0, 2.5, 5.0, 9.0, np.nan])
    fast = ds.rank(values, pool, higher)
    expected = [brute_rank(v, pool.dropna().tolist(), higher) for v in values]
    assert fast.tolist() == pytest.approx(expected, nan_ok=True)


def test_an_empty_pool_gives_no_percentiles():
    assert ds.rank(pd.Series([1.0, 2.0]), pd.Series([np.nan]), True).isna().all()


def test_shrinking_pulls_a_small_sample_toward_the_average_and_leaves_a_large_one():
    values = pd.Series([3.0, 3.0])
    minutes = pd.Series([20.0, 6000.0])
    shrunk = ds.shrink(values, minutes, anchor=1.0, prior_minutes=300)
    assert shrunk.iloc[0] == pytest.approx(1.0 + 2.0 * 20 / 320)
    assert shrunk.iloc[1] == pytest.approx(1.0 + 2.0 * 6000 / 6300)
    assert ds.shrink(values, minutes, 1.0, 0).tolist() == [3.0, 3.0]  # a prior of no minutes changes nothing


def test_the_small_sample_line_grows_with_the_season_and_stops_at_the_pool_minimum():
    assert ds.small_sample_line(2026, 28) == pytest.approx(200.0)
    assert ds.small_sample_line(2026, 84) == pytest.approx(600.0)
    assert ds.small_sample_line(2025, 82) == pytest.approx(600.0)
    assert ds.small_sample_line(2026, 100) == pytest.approx(600.0)


def lucky_small_sample():
    """40 forwards with a spread of one stat and enough minutes, and one with 20 minutes and the best value of all."""
    regular = np.linspace(0.5, 1.5, 40)
    values = pd.DataFrame({"goals_per_60": [*regular, 4.0]}, index=range(41))
    minutes = pd.Series([*([800.0] * 40), 20.0], index=range(41))
    groups = pd.Series("F", index=range(41))
    return values, minutes, groups, {"goals_per_60": True}


def test_a_lucky_small_sample_tops_the_raw_ranking_but_not_the_shrunk_one():
    values, minutes, groups, higher = lucky_small_sample()
    tables = ds.approaches(values, minutes, groups, higher, 200.0, [300])
    assert tables["raw"].loc[40, "goals_per_60"] > 97
    assert tables["shrunk, prior 300 min"].loc[40, "goals_per_60"] < 75  # pulled most of the way to the average
    assert tables["pool from 200 min"].loc[40, "goals_per_60"] == pytest.approx(100.0)  # best of the pool


def test_the_extreme_shares_count_small_samples_among_the_top_tenth():
    values, minutes, groups, higher = lucky_small_sample()
    tables = ds.approaches(values, minutes, groups, higher, 200.0, [300])
    small = minutes < 200
    top, bottom, overall = ds.extreme_shares(tables["raw"], small)
    assert overall == pytest.approx(1 / 41)
    assert top == pytest.approx(1 / 4)  # 4 of 41 skaters are at percentile >= 90: the small one is 1
    assert bottom == 0
    assert ds.extreme_shares(tables["shrunk, prior 300 min"], small)[0] == 0


def test_movement_is_zero_against_itself_and_counts_only_skaters_with_enough_minutes():
    values, minutes, groups, higher = lucky_small_sample()
    tables = ds.approaches(values, minutes, groups, higher, 200.0, [300])
    enough = minutes >= 200
    assert ds.movement(tables["raw"], tables["raw"], enough) == 0
    assert ds.movement(tables["shrunk, prior 300 min"], tables["raw"], enough) >= 0


def test_the_long_table_becomes_one_row_per_skater_without_time_on_ice():
    rows = []
    for player_id, (name, minutes) in enumerate([("A", 500.0), ("B", 30.0)], start=1):
        for stat, value, higher in [("goals_per_60", 1.0 * player_id, True), ("toi_per_game", 15.0, True)]:
            rows.append(
                {
                    "player_id": player_id,
                    "name": name,
                    "position_group": "F",
                    "minutes_5v5": minutes,
                    "stat": stat,
                    "value": value,
                    "higher_is_better": higher,
                }
            )
    values, minutes, groups, names, higher = ds.long_to_wide(pd.DataFrame(rows))
    assert list(values.columns) == ["goals_per_60"]
    assert minutes.tolist() == [500.0, 30.0]
    assert names.tolist() == ["A", "B"]
    assert higher == {"goals_per_60": True}


def test_the_report_prints_for_a_small_season(capsys):
    values, minutes, groups, higher = lucky_small_sample()
    names = pd.Series([f"P{i}" for i in range(41)], index=range(41))
    ds.report(values, minutes, groups, names, higher, 200.0, [300], ["P40", "Nobody"], 2026)
    out = capsys.readouterr().out
    assert "1 under the small-sample line of 200 min" in out
    assert "Nobody: not in the 2026 table" in out
    assert "shrunk, prior 300 min" in out


def test_pick_sample_spreads_the_skaters_under_the_line_by_minutes():
    minutes = pd.Series([10.0, 50.0, 90.0, 130.0, 170.0, 900.0], index=list("abcdef"))
    assert ds.pick_sample(minutes, 200.0, 3) == ["a", "c", "e"]
    assert ds.pick_sample(minutes, 200.0, 9) == ["a", "b", "c", "d", "e"]  # fewer small skaters than asked for
    assert ds.pick_sample(minutes, 5.0, 3) == []


def test_the_report_shows_small_only_rankings_a_sample_and_the_detail(capsys):
    values, minutes, groups, higher = lucky_small_sample()
    names = pd.Series([f"P{i}" for i in range(41)], index=range(41))
    ds.report(values, minutes, groups, names, higher, 200.0, [100], [], 2026, sample=1, show_detail=True)
    out = capsys.readouterr().out
    assert "small-only, prior 100 min" in out
    assert "P40 (20 min, F): value and percentile by ranking" in out
    assert "goals_per_60" in out


def test_the_continuous_variant_has_no_jump_at_the_line_and_pulls_less_than_small_only():
    values = pd.DataFrame({"x": np.linspace(0.5, 1.5, 40).tolist() + [1.6, 1.6]}, index=range(42))
    groups = pd.Series("F", index=range(42))
    line, prior = 200.0, 100.0
    minutes = pd.Series([800.0] * 40 + [199.9, 20.0], index=range(42))
    tables = ds.variants(values, minutes, groups, {"x": True}, line, [prior])
    continuous, small_only = tables["continuous, prior 100 min"], tables["small-only, prior 100 min"]
    # at 199.9 minutes the continuous weight is ~1, so the skater keeps (nearly) his own value: the top of the pool
    assert continuous.loc[40, "x"] == 100
    assert small_only.loc[40, "x"] < continuous.loc[40, "x"]  # small-only already pulls him by a third
    assert continuous.loc[41, "x"] < continuous.loc[40, "x"]  # fewer minutes, more pull
    assert tables["linear"].loc[40, "x"] == 100


def test_the_shown_columns_and_short_names():
    tables = {
        "raw": 0,
        "pool from 600 min": 0,
        "shrunk, prior 100 min": 0,
        "small-only, prior 100 min": 0,
        "small-only, prior 200 min": 0,
        "linear": 0,
        "continuous, prior 100 min": 0,
        "continuous, prior 200 min": 0,
    }
    assert ds.shown_columns(tables) == [
        "raw",
        "pool from 600 min",
        "small-only, prior 100 min",
        "continuous, prior 100 min",
        "continuous, prior 200 min",
    ]
    assert [ds.short_name(c) for c in ds.shown_columns(tables)] == [
        "raw",
        "pool",
        "small-only 100",
        "continuous 100",
        "continuous 200",
    ]
