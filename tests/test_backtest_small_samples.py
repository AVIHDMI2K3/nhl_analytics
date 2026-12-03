"""Tests for the helpers of scripts/backtest_small_samples.py. Made-up player-games, no real data."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import backtest_small_samples as bt  # noqa: E402

KINDS = ("goal", "sog", "miss", "block")


def row(game_id, player_id, seconds=600, strength="ev", skaters=(5, 5), goalies=(1, 1), **counts):
    base = {"game_id": game_id, "player_id": player_id, "strength": strength, "seconds": seconds}
    base.update(skaters_for=skaters[0], skaters_against=skaters[1], goalies_for=goalies[0], goalies_against=goalies[1])
    base.update({f"{side}_{kind}": 0 for side in ("for", "against", "ind") for kind in KINDS})
    base.update(counts)
    return base


def test_only_five_on_five_rows_count_and_stats_are_worked_out_from_the_sums():
    rows = pd.DataFrame(
        [
            row(2025020001, 1, for_goal=1, for_sog=4, for_miss=2, for_block=3, against_sog=5, ind_goal=1, ind_sog=2),
            row(2025020002, 1, for_sog=1),  # a second game: the sums are added
            row(2025020001, 1, strength="pp", skaters=(5, 4), for_goal=9),  # power play: left out
            row(2025020001, 1, skaters=(6, 5), goalies=(0, 1), for_goal=9),  # empty net: left out
            row(2025020001, 2, seconds=0),
        ]
    )
    stats, minutes = bt.stat_table(rows)
    assert minutes.loc[1] == pytest.approx(20.0)
    assert stats.loc[1, "cf_per_60"] == pytest.approx((1 + 4 + 2 + 3 + 1) * 3600 / 1200)
    assert stats.loc[1, "ff_per_60"] == pytest.approx((1 + 4 + 2 + 1) * 3600 / 1200)
    assert stats.loc[1, "sf_pct"] == pytest.approx(100 * 6 / (6 + 5))
    assert stats.loc[1, "ig_per_60"] == pytest.approx(1 * 3600 / 1200)
    assert stats.loc[1, "isf_per_60"] == pytest.approx(3 * 3600 / 1200)
    assert stats.loc[1, "cf_pct"] == pytest.approx(100 * 11 / 16)
    assert np.isnan(stats.loc[2].drop([]).to_numpy(dtype=float)).all()  # no time, no rates


def test_the_stats_and_their_direction_line_up():
    assert len(bt.STATS) == 15
    assert [s for s in bt.STATS if not bt.HIGHER[s]] == ["ca_per_60", "fa_per_60", "sa_per_60", "ga_per_60"]


def test_score_prefers_the_ranking_closer_to_the_final_one():
    truth = pd.DataFrame({"x": [10.0, 50.0, 90.0, 95.0]}, index=[1, 2, 3, 4])
    good = pd.DataFrame({"x": [12.0, 50.0, 88.0, 94.0]}, index=[1, 2, 3, 4])
    bad = pd.DataFrame({"x": [60.0, 50.0, 40.0, 99.0]}, index=[1, 2, 3, 4])
    small = pd.Series([True, False, False, True], index=[1, 2, 3, 4])
    a, b = bt.score(good, truth, small), bt.score(bad, truth, small)
    assert a["error_all"] < b["error_all"]
    assert a["error_small"] == pytest.approx((2 + 1) / 2)
    assert a["error_others"] == pytest.approx((0 + 2) / 2)
    assert b["top_final"] == pytest.approx(95.0) and b["top_pairs"] == 1  # skater 4 is small and in the top tenth
    assert a["small"] == 2


def simulated_season(seed=7):
    """80 forwards (20 of them arrive in game 18 of 82) with a true talent and noisy counts per game."""
    rng = np.random.default_rng(seed)
    talent = rng.normal(0, 0.25, 80)
    rows = []
    for game in range(82):
        for player in range(80):
            if player >= 60 and game < 17:
                continue  # a late arrival: little ice time early in the season
            factor = np.exp(talent[player])
            counts = {}
            for kind, rate in zip(KINDS, (2.5, 25, 10, 12)):
                counts[f"for_{kind}"] = rng.poisson(rate * factor / 6)
                counts[f"against_{kind}"] = rng.poisson(rate / factor / 6)
                counts[f"ind_{kind}"] = rng.poisson(rate * factor / 60)
            rows.append(row(2025020001 + game, player, **counts))
    return pd.DataFrame(rows), pd.Series("F", index=range(80))


def test_a_backtest_on_a_simulated_season_shows_shrinking_helps_the_small_samples():
    rows, groups = simulated_season()
    results = bt.backtest(rows, groups, [0.25], [100])
    by_name = results.set_index("method")
    assert by_name.loc["raw", "small"] == 20
    assert by_name.loc["small-only, prior 100 min", "error_small"] < by_name.loc["raw", "error_small"]
    assert by_name.loc["linear", "error_small"] < by_name.loc["raw", "error_small"]
    # the established skaters are not pulled by the small-only variants
    assert by_name.loc["small-only, prior 100 min", "error_others"] <= by_name.loc["raw", "error_others"] + 3


def test_playoff_games_are_left_out():
    rows, groups = simulated_season()
    playoffs = rows.copy()
    playoffs["game_id"] = playoffs["game_id"] + 10000  # 2025030001...: playoffs
    both = pd.concat([rows, playoffs])
    first = bt.backtest(rows, groups, [0.5], [100])
    second = bt.backtest(both, groups, [0.5], [100])
    assert second["games"].iloc[0] == first["games"].iloc[0]


def test_the_printouts_run(capsys):
    rows, groups = simulated_season()
    results = bt.backtest(rows, groups, [0.25, 0.5], [100])
    bt.print_season(2025, results)
    bt.print_summary(results.assign(season=2025))
    out = capsys.readouterr().out
    assert "Season 2025, first 25% of the games" in out
    assert "best for first 50%" in out
