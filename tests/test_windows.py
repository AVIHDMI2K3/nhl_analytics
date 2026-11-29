"""Tests for the stats over a window of seasons. Made-up rows, no real data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "transform"))

import advanced_stats  # noqa: E402
import percentiles  # noqa: E402
import season_totals  # noqa: E402
import windows  # noqa: E402


def display_row(player=7, team="AAA", teams=None, kind="team", position="C", games=10, name=None, **numbers):
    row = dict.fromkeys(season_totals.SUM_COLUMNS, 0)
    row.update(numbers)
    row.update(
        player_id=player,
        name=name or f"P{player}",
        position=position,
        kind=kind,
        team=team,
        teams=teams or team,
        games_played=games,
    )
    return row


def advanced_row(player=7, team="AAA", teams=None, kind="team", position="C", games=10, situation="5v5", **numbers):
    row = dict.fromkeys(advanced_stats.COUNT_COLUMNS, 0)
    row.update(numbers)
    row.update(
        player_id=player,
        name=f"P{player}",
        position=position,
        kind=kind,
        team=team,
        teams=teams or team,
        situation=situation,
        games_played=games,
        games_included=games,
    )
    return row


def test_latest_window_is_the_last_seasons_oldest_first():
    assert windows.latest_window([2025, 2023, 2024], 2) == [2024, 2025]
    assert windows.latest_window([2023, 2024], 5) == [2023, 2024]


def test_rates_come_from_the_summed_counts_not_from_averaging_rates():
    rows = windows.combine_display(
        {
            2024: [display_row(goals=10, toi_seconds=3600)],  # 10 goals per 60
            2025: [display_row(goals=0, toi_seconds=36000)],  # 0 goals per 60
        }
    )
    assert rows[0]["goals"] == 10
    assert rows[0]["goals_per_60"] == 10 * 3600 / 39600  # not the average of 10 and 0
    assert rows[0]["toi_per_game_seconds"] == 39600 / 20


def test_shooting_pct_is_worked_out_from_total_goals_and_shots():
    rows = windows.combine_display(
        {2024: [display_row(goals=1, sog=10, toi_seconds=60)], 2025: [display_row(goals=5, sog=10, toi_seconds=60)]}
    )
    assert rows[0]["shooting_pct"] == 30


def test_a_traded_player_is_counted_once_through_his_combined_row():
    traded = [
        display_row(kind="total", team="TOT", teams="AAA, BBB", games=10, goals=5, toi_seconds=600),
        display_row(kind="team", team="AAA", teams="AAA, BBB", games=6, goals=3, toi_seconds=360),
        display_row(kind="team", team="BBB", teams="AAA, BBB", games=4, goals=2, toi_seconds=240),
    ]
    rows = windows.combine_display({2025: traded})
    assert (rows[0]["goals"], rows[0]["games_played"], rows[0]["toi_seconds"]) == (5, 10, 600)


def test_a_player_missing_a_season_is_summed_over_the_seasons_he_has():
    rows = windows.combine_display(
        {2024: [display_row(player=1, goals=4), display_row(player=2, goals=1)], 2025: [display_row(player=1, goals=6)]}
    )
    assert {r["player_id"]: r["goals"] for r in rows} == {1: 10, 2: 1}


def test_identity_is_the_latest_name_and_team_and_the_most_played_position():
    rows = windows.combine_display(
        {
            2024: [display_row(team="AAA", name="Old Name", position="C", games=30)],
            2025: [display_row(team="BBB", name="New Name", position="L", games=10)],
        }
    )
    assert (rows[0]["name"], rows[0]["team"], rows[0]["position"]) == ("New Name", "BBB", "C")
    assert rows[0]["teams"] == "AAA, BBB"


def test_teams_are_listed_once_in_the_order_played():
    rows = windows.combine_display(
        {
            2024: [display_row(team="TOT", teams="AAA, BBB")],
            2025: [display_row(team="AAA", teams="AAA")],
        }
    )
    assert rows[0]["teams"] == "AAA, BBB"


def test_relative_stats_use_the_summed_on_ice_and_off_ice_counts():
    rows = windows.combine_advanced(
        {
            2024: [advanced_row(cf=60, ca=40, off_cf=40, off_ca=60, seconds=3600)],
            2025: [advanced_row(cf=20, ca=80, off_cf=50, off_ca=50, seconds=3600)],
        }
    )
    row = rows[0]
    assert (row["cf"], row["ca"], row["off_cf"], row["off_ca"]) == (80, 120, 90, 110)
    assert row["cf_pct"] == 40
    assert row["cf_pct_rel"] == 40 - 45
    assert row["cf_per_60"] == 80 * 3600 / 7200


def test_only_five_on_five_rows_are_combined():
    rows = windows.combine_advanced({2025: [advanced_row(cf=9, situation="pp"), advanced_row(cf=5, situation="5v5")]})
    assert [(r["situation"], r["cf"]) for r in rows] == [("5v5", 5)]


def test_giveaways_and_takeaways_are_left_out_of_a_window():
    keys = {stat[0] for stat in windows.WINDOW_STATS}
    assert not keys & set(windows.EXCLUDED_STATS)
    assert len(keys) == len(percentiles.STATS) - 2


def two_seasons(minutes_by_player):
    """Display and advanced rows for each player, with (minutes in 2024, minutes in 2025) of 5v5 time."""
    display = {2024: [], 2025: []}
    advanced = {2024: [], 2025: []}
    for player, (first, second) in minutes_by_player.items():
        for season, minutes in ((2024, first), (2025, second)):
            if minutes is None:
                continue
            display[season].append(display_row(player=player, goals=player, toi_seconds=minutes * 60))
            advanced[season].append(advanced_row(player=player, cf=minutes, ca=minutes, seconds=minutes * 60))
    return display, advanced


def test_the_pool_is_decided_by_5v5_time_over_the_whole_window():
    display, advanced = two_seasons({1: (400, 400), 2: (None, 700), 3: (300, 200), 4: (700, 700)})
    rows = windows.build_window_percentile_rows(2025, display, advanced, min_minutes=600)
    in_pool = {r["player_id"]: r["in_pool"] for r in rows}
    assert in_pool == {1: True, 2: True, 3: False, 4: True}


def test_window_rows_carry_the_label_and_the_number_of_seasons_played():
    display, advanced = two_seasons({1: (700, 700), 2: (None, 700)})
    rows = windows.build_window_percentile_rows(2025, display, advanced)
    assert {r["season"] for r in rows} == {2025}
    assert {r["player_id"]: r["seasons_played"] for r in rows} == {1: 2, 2: 1}
    assert {r["stat"] for r in rows} == {stat[0] for stat in windows.WINDOW_STATS}


def test_percentiles_rank_the_windows_summed_rates():
    display, advanced = two_seasons({1: (700, 700), 2: (700, 700), 3: (700, 700)})
    rows = windows.build_window_percentile_rows(2025, display, advanced)
    goals = {r["player_id"]: r["percentile"] for r in rows if r["stat"] == "goals_per_60"}
    assert goals[3] > goals[2] > goals[1]
