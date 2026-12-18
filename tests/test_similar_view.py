"""Tests for app/similar_view.py."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

import pandas as pd  # noqa: E402
import pytest  # noqa: E402
import similar_view as sv  # noqa: E402


def entry_row(season, player_id, mode, rank, other_id, similarity, other_season=None, other_team="TOR", **gaps):
    row = {
        "season": season,
        "player_id": player_id,
        "name": f"P{player_id}",
        "position_group": "F",
        "mode": mode,
        "rank": rank,
        "other_season": season if other_season is None else other_season,
        "other_player_id": other_id,
        "other_name": f"P{other_id}",
        "other_team": other_team,
        "other_position": "C",
        "similarity": similarity,
        "gap_scoring": 10.0,
        "gap_shot_share": 12.0,
        "gap_shot_volume": 14.0,
        "gap_physical": 16.0,
        "gap_usage": 2.0,
    }
    row.update(gaps)
    return row


@pytest.fixture
def similarity():
    return pd.DataFrame(
        [
            entry_row(2025, 1, "same_season", 2, 3, 80.0),
            entry_row(2025, 1, "same_season", 1, 2, 90.0),
            entry_row(2025, 1, "all_seasons", 1, 2, 90.0),
            entry_row(2025, 1, "all_seasons", 2, 3, 85.0, other_season=2023, other_team="TOT"),
            entry_row(2025, 2, "same_season", 1, 1, 90.0),
            entry_row(2023, 3, "same_season", 1, 4, 70.0),
        ]
    )


@pytest.fixture
def percentiles():
    rows = []
    players = ((1, "Ann", "TOR"), (2, "Bob", "VAN, MIN"), (3, "Cy", "CGY"), (9, "Low Minutes", "SEA"))
    for player_id, name, teams in players:
        rows.append(
            {
                "player_id": player_id,
                "name": name,
                "position": "C",
                "position_group": "F",
                "teams": teams,
                "minutes_5v5": 900.0,
                "in_pool": True,
            }
        )
    return pd.DataFrame(rows)


def test_mode_options_put_the_default_first_and_name_every_mode(similarity):
    assert list(sv.mode_options(similarity).items()) == [("same_season", "Same season"), ("all_seasons", "All seasons")]
    extra = pd.concat([similarity, similarity.assign(mode="last_3")])
    assert sv.mode_options(extra)["last_3"] == "Last 3"
    assert next(iter(sv.mode_options(extra))) == "same_season"


def test_a_window_mode_is_named_by_its_number_of_seasons(similarity):
    assert sv.mode_label("window_3") == "Last 3 seasons"
    extra = pd.concat([similarity, similarity.assign(mode="window_3")])
    assert sv.mode_options(extra)["window_3"] == "Last 3 seasons"


def test_player_options_can_be_limited_to_the_players_with_entries_in_one_mode(similarity, percentiles):
    extra = pd.concat([similarity, pd.DataFrame([entry_row(2025, 3, "window_3", 1, 1, 70.0)])])
    assert list(sv.player_options(percentiles, extra, 2025, "window_3")) == [3]
    assert list(sv.player_options(percentiles, extra, 2025, "same_season")) == [1, 2]
    assert list(sv.player_options(percentiles, extra, 2025)) == [1, 2, 3]


def test_player_options_list_only_players_with_entries_that_season(similarity, percentiles):
    options = sv.player_options(percentiles, similarity, 2025)
    assert list(options) == [1, 2]  # Cy has an entry only in 2023, Low Minutes none
    assert options[2] == "Bob (VAN, MIN, C)"


def test_season_player_options_list_every_player_of_every_season_by_name_then_season():
    options = sv.season_player_options(
        {2024: {1: "Ann (TOR, C)", 7: "Zed (SEA, D)"}, 2025: {1: "Ann (TOR, C)", 2: "Bob (VAN, C)"}},
        lambda season: f"S{season}",
    )
    assert options == {
        (2024, 1): "Ann (TOR, C) - S2024",
        (2025, 1): "Ann (TOR, C) - S2025",
        (2025, 2): "Bob (VAN, C) - S2025",
        (2024, 7): "Zed (SEA, D) - S2024",
    }
    assert list(options) == [(2024, 1), (2025, 1), (2025, 2), (2024, 7)]


def test_matches_are_one_players_rows_in_one_mode_by_rank(similarity):
    found = sv.matches(similarity, 2025, 1, "same_season")
    assert list(found["rank"]) == [1, 2]
    assert list(found["other_player_id"]) == [2, 3]
    assert list(sv.matches(similarity, 2025, 1, "all_seasons")["other_season"]) == [2025, 2023]
    assert sv.matches(similarity, 2025, 99, "same_season").empty


def test_display_table_has_the_match_the_score_and_a_gap_per_category(similarity):
    found = sv.matches(similarity, 2025, 1, "all_seasons")
    table = sv.display_table(found, lambda season: f"S{season}")
    assert table.index.name == "Rank"
    assert list(table.columns) == [
        "Player",
        "Season",
        "Team",
        "Pos",
        "Similarity",
        "Scoring",
        "Shot share",
        "Shot volume",
        "Physical",
        "Usage",
    ]
    assert list(table["Player"]) == ["P2", "P3"]
    assert list(table["Season"]) == ["S2025", "S2023"]
    assert list(table["Team"]) == ["TOR", "TOT"]
    assert table.loc[1, "Similarity"] == 90.0
    assert table.loc[1, "Usage"] == 2.0


def rgb_of(css):
    return tuple(int(part) for part in re.search(r"color: rgb\((\d+), (\d+), (\d+)\)", css).groups())


def test_similarity_style_is_empty_without_a_score_and_bold_with_one():
    assert sv.similarity_style(float("nan")) == ""
    assert sv.similarity_style(None) == ""
    assert "font-weight: 700" in sv.similarity_style(75.0)


def test_similarity_style_uses_each_bands_own_colors_at_its_ends():
    red, amber, green = sv.BANDS
    assert rgb_of(sv.similarity_style(0)) == red[2]
    assert rgb_of(sv.similarity_style(30)) == red[3]  # 30 is still red
    assert rgb_of(sv.similarity_style(60)) == amber[3]  # 60 is still amber
    assert rgb_of(sv.similarity_style(100)) == green[3]


def test_similarity_style_changes_band_just_above_30_and_60():
    red, amber, green = sv.BANDS
    assert abs(rgb_of(sv.similarity_style(31))[0] - amber[2][0]) <= 2  # near the start of amber
    assert abs(rgb_of(sv.similarity_style(61))[1] - green[2][1]) <= 2  # near the start of green


def test_similarity_style_shades_inside_a_band_and_clips_outside_the_scale():
    low, high = rgb_of(sv.similarity_style(65)), rgb_of(sv.similarity_style(95))
    assert low != high
    assert rgb_of(sv.similarity_style(-5)) == rgb_of(sv.similarity_style(0))
    assert rgb_of(sv.similarity_style(120)) == rgb_of(sv.similarity_style(100))


def test_styled_shows_one_decimal_a_dash_for_a_missing_gap_and_the_color(similarity):
    table = sv.display_table(sv.matches(similarity, 2025, 1, "all_seasons"), lambda season: f"S{season}")
    html = sv.styled(table).to_html()
    assert "color: rgb(" in html
    assert sv.styled(table.assign(Scoring=float("nan"))).to_html().count(">-<") == len(table)


def test_chosen_match_is_the_clicked_row_with_its_own_season(similarity):
    found = sv.matches(similarity, 2025, 1, "all_seasons")
    assert sv.chosen_match(found, [1]) == {"season": 2023, "player_id": 3, "name": "P3"}


def test_chosen_match_is_none_without_a_click_or_with_a_stale_one(similarity):
    found = sv.matches(similarity, 2025, 1, "all_seasons")
    assert sv.chosen_match(found, []) is None
    assert sv.chosen_match(found, [len(found)]) is None


def minutes_frame(minutes_by_player):
    """A percentile table (one row per player is enough) with the given 5v5 minutes."""
    return pd.DataFrame(
        [
            {
                "player_id": player_id,
                "name": f"P{player_id}",
                "position": "C",
                "position_group": "F",
                "teams": "TOR",
                "minutes_5v5": minutes,
                "in_pool": True,
            }
            for player_id, minutes in minutes_by_player.items()
        ]
    )


def test_a_skater_with_little_ice_time_is_marked_in_the_picker():
    table = minutes_frame({1: 900.0, 2: 26.0, 3: 200.0})
    entered = pd.DataFrame([entry_row(2026, player_id, "same_season", 1, 9, 80.0) for player_id in (1, 2, 3)])
    options = sv.player_options(table, entered, 2026, small_below=200)
    assert options[1] == "P1 (TOR, C)"
    assert options[2] == "P2 (TOR, C) [small sample]"
    assert options[3] == "P3 (TOR, C)"  # exactly the threshold is not small


def test_the_pool_minimum_tells_a_season_in_progress_from_a_finished_one():
    finished = minutes_frame({1: 900.0, 2: 650.0})
    assert sv.pool_minimum(finished) == 650.0
    in_progress = minutes_frame({1: 400.0, 2: 26.0})
    assert sv.pool_minimum(in_progress) == 26.0
    assert sv.pool_minimum(in_progress.assign(in_pool=False)) is None


def test_the_minutes_lookup_is_keyed_by_season_and_player():
    lookup = sv.minutes_lookup({2025: minutes_frame({1: 900.0}), 2026: minutes_frame({1: 150.0, 2: 30.0})})
    assert lookup == {(2025, 1): 900.0, (2026, 1): 150.0, (2026, 2): 30.0}


def test_the_matches_table_shows_minutes_and_notes_a_small_sample():
    found = pd.DataFrame(
        [
            entry_row(2026, 1, "same_season", 1, 2, 90.0),
            entry_row(2026, 1, "same_season", 2, 3, 80.0),
        ]
    )
    minutes = {(2026, 2): 26.0, (2026, 3): 400.0}
    table = sv.display_table(found, lambda season: str(season), minutes, {2026: 200})
    assert list(table.columns)[:5] == ["Player", "Season", "Team", "Pos", "5v5 min"]
    assert list(table["5v5 min"]) == [26.0, 400.0]
    assert list(table["Note"]) == ["small sample", ""]
    styled = sv.styled(table)
    assert "26" in styled.to_html() and "26.0<" not in styled.to_html()  # minutes are shown whole


def test_without_a_small_sample_the_matches_table_has_no_note_column():
    found = pd.DataFrame([entry_row(2026, 1, "same_season", 1, 2, 90.0)])
    table = sv.display_table(found, str, {(2026, 2): 500.0}, {2026: 200})
    assert "Note" not in table.columns
    assert "5v5 min" in table.columns


def test_a_match_with_unknown_minutes_is_not_called_a_small_sample():
    found = pd.DataFrame([entry_row(2026, 1, "same_season", 1, 2, 90.0)])
    table = sv.display_table(found, str, {}, {2026: 200})
    assert pd.isna(table["5v5 min"].iloc[0])
    assert "Note" not in table.columns


def test_the_table_without_minutes_is_unchanged():
    found = pd.DataFrame([entry_row(2026, 1, "same_season", 1, 2, 90.0)])
    table = sv.display_table(found, str)
    gaps = [label for _, label in sv.CATEGORIES]
    assert list(table.columns) == ["Player", "Season", "Team", "Pos", "Similarity", *gaps]


def test_a_window_is_the_seasons_up_to_its_last_one():
    assert sv.window_seasons((2026, 2025, 2024, 2023), 2025, 3) == [2023, 2024, 2025]
    assert sv.window_seasons((2026, 2025, 2024, 2023), 2026, 3) == [2024, 2025, 2026]
    assert sv.window_seasons((2025, 2024), 2025, 3) == [2024, 2025]  # fewer seasons than the window asks for


def test_a_season_with_no_limit_listed_has_no_small_samples():
    found = pd.DataFrame([entry_row(2026, 1, "same_season", 1, 2, 90.0)])
    table = sv.display_table(found, str, {(2026, 2): 5.0}, {2025: 200})
    assert "Note" not in table.columns
    assert "Note" not in sv.display_table(found, str, {(2026, 2): 5.0}).columns


def test_compare_period_is_the_season_or_the_window():
    assert sv.compare_period(None, 2025) == 2025
    assert sv.compare_period(3, 2025) == "window_3"


def test_a_clicked_window_match_has_its_player_and_the_window_is_named_by_the_size():
    window = pd.DataFrame([entry_row(2025, 1, "window_3", 1, 2, 90.0), entry_row(2025, 1, "window_3", 2, 3, 80.0)])
    found = sv.matches(window, 2025, 1, "window_3")
    assert sv.chosen_match(found, [1])["player_id"] == 3
    assert sv.compare_period(3, sv.chosen_match(found, [1])["season"]) == "window_3"


def test_a_season_that_is_not_over_is_labelled_in_progress():
    status = {"2025": {"over": True}, "2026": {"over": False}}
    label = sv.progress_label(lambda season: f"S{season}", status)
    assert label(2026) == "S2026 (in progress)"
    assert label(2025) == "S2025"


def test_a_season_without_a_status_is_labelled_as_it_is():
    assert sv.progress_label(str, {})(2024) == "2024"


def test_the_progress_label_reaches_the_picker_and_the_matches_table(similarity):
    label = sv.progress_label(lambda season: f"S{season}", {"2025": {"over": False}})
    options = sv.season_player_options({2025: {1: "A (TOR, C)"}}, label)
    assert options == {(2025, 1): "A (TOR, C) - S2025 (in progress)"}
    table = sv.display_table(sv.matches(similarity, 2025, 1, "all_seasons"), label)
    assert table["Season"].str.endswith("(in progress)").any()
