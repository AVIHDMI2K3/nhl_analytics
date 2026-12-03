"""Tests for the small-sample pull in percentiles.py and its builds. Made-up skaters, no real data."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "nhl_pipeline" / "transform"))

import build_player_percentiles as build  # noqa: E402
import percentiles as pc  # noqa: E402
import pytest  # noqa: E402

GOALS_AND_CA = [s for s in pc.STATS if s[0] in ("goals_per_60", "ca_per_60", "toi_per_game")]


def display(player_id, goals_per_60, toi=1200, games=60, position="C"):
    return {
        "player_id": player_id,
        "name": f"P{player_id}",
        "position": position,
        "kind": "team",
        "team": "TOR",
        "teams": "TOR",
        "goals_per_60": goals_per_60,
        "toi_per_game_seconds": toi,
        "games_played": games,
    }


def advanced(player_id, minutes, ca_per_60=50.0):
    return {"player_id": player_id, "situation": "5v5", "kind": "team", "seconds": minutes * 60, "ca_per_60": ca_per_60}


def season(small_goals=4.0, small_minutes=20):
    """Ten forwards in the pool (goals per 60 from 0.1 to 1.0, averaging 0.55), one with `small_minutes` outside it."""
    pool = [display(i, 0.1 * (i + 1)) for i in range(10)]
    shown = pool + [display(99, small_goals)]
    adv = [advanced(i, 800) for i in range(10)] + [advanced(99, small_minutes)]
    return shown, adv


def rows_for(rows, stat):
    return {r["player_id"]: r for r in rows if r["stat"] == stat}


def test_a_small_sample_is_pulled_toward_the_pools_average_and_the_value_stays_real():
    shown, adv = season()
    off = rows_for(pc.build_percentile_rows(2025, shown, adv, stats=GOALS_AND_CA), "goals_per_60")[99]
    on = rows_for(pc.build_percentile_rows(2025, shown, adv, stats=GOALS_AND_CA, prior_minutes=100), "goals_per_60")[99]
    assert off["percentile"] == 100.0 and off["percentile_raw"] == 100.0
    assert on["value"] == 4.0  # the stored value is the real one
    assert on["percentile_raw"] == 100.0  # what it was without the pull
    # 20 minutes keeps 20/120 of his value: 0.55 + (4.0 - 0.55) / 6 = 1.125, still above everyone in the pool
    assert on["percentile"] == pytest.approx(100.0)
    low = rows_for(
        pc.build_percentile_rows(2025, *season(small_goals=0.75), stats=GOALS_AND_CA, prior_minutes=100), "goals_per_60"
    )[99]
    assert low["percentile"] == 50.0 and low["percentile_raw"] == 70.0  # 0.75 on 20 minutes is about average


def test_the_pull_depends_on_the_minutes_and_a_zero_prior_changes_nothing():
    few = rows_for(
        pc.build_percentile_rows(2025, *season(0.0, 5), stats=GOALS_AND_CA, prior_minutes=100), "goals_per_60"
    )[99]
    more = rows_for(
        pc.build_percentile_rows(2025, *season(0.0, 100), stats=GOALS_AND_CA, prior_minutes=100), "goals_per_60"
    )[99]
    nothing = rows_for(
        pc.build_percentile_rows(2025, *season(0.0, 5), stats=GOALS_AND_CA, prior_minutes=0), "goals_per_60"
    )[99]
    assert nothing["percentile"] == 0.0 == nothing["percentile_raw"]
    assert few["percentile_raw"] == 0.0 and more["percentile_raw"] == 0.0
    assert few["percentile"] > more["percentile"] > 0  # 5 minutes is mostly the average, 100 minutes half and half
    assert 40 < few["percentile"] < 60


def test_skaters_in_the_pool_do_not_change_and_the_raw_percentile_is_the_same_for_them():
    shown, adv = season()
    off = pc.build_percentile_rows(2025, shown, adv, stats=GOALS_AND_CA)
    on = pc.build_percentile_rows(2025, shown, adv, stats=GOALS_AND_CA, prior_minutes=100)
    for stat in ("goals_per_60", "ca_per_60"):
        for player_id in range(10):
            assert rows_for(on, stat)[player_id]["percentile"] == rows_for(off, stat)[player_id]["percentile"]
            assert rows_for(on, stat)[player_id]["percentile_raw"] == rows_for(on, stat)[player_id]["percentile"]


def test_time_on_ice_is_not_pulled_and_a_missing_value_stays_missing():
    shown, adv = season()
    shown[-1]["toi_per_game_seconds"] = 60  # one minute a game, from a skater with few minutes
    rows = pc.build_percentile_rows(2025, shown, adv, stats=GOALS_AND_CA, prior_minutes=100)
    toi = rows_for(rows, "toi_per_game")[99]
    assert toi["percentile"] == toi["percentile_raw"] == 0.0  # usage is real information, not a small-sample rate
    adv_without = [r for r in adv if r["player_id"] != 99]  # no 5v5 row: no values for the 5v5 stat
    ca = rows_for(
        pc.build_percentile_rows(2025, shown, adv_without, stats=GOALS_AND_CA, prior_minutes=100), "ca_per_60"
    )
    assert ca[99]["value"] is None and ca[99]["percentile"] is None and ca[99]["percentile_raw"] is None


def test_every_row_carries_the_pools_minimum_and_the_columns_fit_the_table_layout():
    shown, adv = season()
    rows = pc.build_percentile_rows(2025, shown, adv, min_minutes=450, stats=GOALS_AND_CA, prior_minutes=100)
    assert {r["pool_minutes"] for r in rows} == {450.0}
    assert set(rows[0]) == {field.name for field in build.SCHEMA}


def test_the_pool_line_is_a_share_of_600_that_grows_with_the_games_played():
    assert pc.pool_line(2025, 82) == 600.0 and pc.pool_line(2025, 41) == 300.0
    assert pc.pool_line(2026, 84) == 600.0 and pc.pool_line(2026, 28) == 200.0
    assert pc.pool_line(2026, 30) == pytest.approx(214.3)  # one decimal
    assert pc.pool_line(2026, 100) == 600.0  # never more than a full season's
    assert pc.pool_line(2026, 0) == 0.0


def test_auto_takes_the_pool_minimum_from_the_games_played_and_a_number_is_used_as_given():
    rows = [display(1, 1.0, games=28), display(2, 1.0, games=20)]
    assert build.resolve_min_minutes("auto", 2026, rows) == 200.0
    assert build.resolve_min_minutes("auto", 2025, [display(1, 1.0, games=82)]) == 600.0
    assert build.resolve_min_minutes("500", 2026, rows) == 500.0
    assert build.resolve_min_minutes("auto", 2026, []) == 0.0
