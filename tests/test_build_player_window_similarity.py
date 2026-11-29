"""Tests for the window similarity build. Made-up percentile rows, no real data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "transform"))

import build_player_window_similarity as build  # noqa: E402


def percentile_rows(player, group="F", percentile=50.0, in_pool=True, stats=("goals_per_60", "hits_per_60")):
    return [
        {
            "season": 2025,
            "player_id": player,
            "name": f"P{player}",
            "team": "AAA",
            "position": "C" if group == "F" else "D",
            "position_group": group,
            "in_pool": in_pool,
            "stat": stat,
            "percentile": percentile,
        }
        for stat in stats
    ]


def rows_of(levels):
    """Percentile rows for players 1, 2, 3, ... with one percentile level each; a (level, group) pair sets a group."""
    out = []
    for player, level in enumerate(levels, start=1):
        level, group = level if isinstance(level, tuple) else (level, "F")
        out.extend(percentile_rows(player, group, level))
    return out


def test_the_rows_carry_the_windows_mode_and_only_that_mode():
    _, rows = build.build_window_similarity(rows_of([10, 20, 90]), 3)
    assert {r["mode"] for r in rows} == {"window_3"}


def test_each_player_gets_the_other_players_closest_first_and_never_himself():
    _, rows = build.build_window_similarity(rows_of([10, 20, 90]), 3)
    first = [r for r in rows if r["player_id"] == 1]
    assert [r["other_player_id"] for r in first] == [2, 3]
    assert [r["rank"] for r in first] == [1, 2]
    assert all(r["other_player_id"] != r["player_id"] for r in rows)
    assert first[0]["similarity"] == 90  # percentiles 10 apart
    assert {r["other_season"] for r in rows} == {2025}


def test_forwards_are_matched_with_forwards_and_defensemen_with_defensemen():
    _, rows = build.build_window_similarity(rows_of([10, (12, "D"), 14, (90, "D")]), 3)
    assert {r["other_player_id"] for r in rows if r["player_id"] == 1} == {3}
    assert {r["other_player_id"] for r in rows if r["player_id"] == 2} == {4}


def test_a_player_outside_the_pool_has_no_entry_and_is_nobodys_match():
    rows = rows_of([10, 20, 30]) + percentile_rows(4, percentile=15.0, in_pool=False)
    entries, similarity = build.build_window_similarity(rows, 3)
    assert {e["player_id"] for e in entries} == {1, 2, 3}
    assert 4 not in {r["other_player_id"] for r in similarity}


def test_top_n_limits_the_matches_per_player():
    _, rows = build.build_window_similarity(rows_of([10, 20, 30, 40, 50]), 3, top_n=2)
    assert {len([r for r in rows if r["player_id"] == p]) for p in range(1, 6)} == {2}
