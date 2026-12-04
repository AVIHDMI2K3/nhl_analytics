"""The season's length from the NHL replaces the 84/82 rule in the pool's minimum, and the rule is the fallback."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "nhl_pipeline" / "transform"))

import build_player_percentiles as build  # noqa: E402
import percentiles  # noqa: E402


def test_a_known_length_overrides_the_rule():
    assert percentiles.season_games(2026, 82) == 82
    assert percentiles.season_games(2025, 84) == 84


def test_without_a_length_the_rule_holds():
    assert percentiles.season_games(2026) == 84
    assert percentiles.season_games(2025) == 82
    assert percentiles.season_games(2026, None) == 84


def test_pool_line_follows_the_length():
    assert percentiles.pool_line(2026, 30) == 214.3  # 600 x 30 / 84
    assert percentiles.pool_line(2026, 30, length=82) == 219.5  # 600 x 30 / 82
    assert percentiles.pool_line(2026, 90, length=84) == 600.0  # never above the full pool


def test_auto_minimum_uses_the_length():
    rows = [{"games_played": 30}, {"games_played": None}, {"games_played": 12}]
    assert build.resolve_min_minutes("auto", 2026, rows) == 214.3
    assert build.resolve_min_minutes("auto", 2026, rows, 82) == 219.5


def test_a_number_ignores_the_length():
    rows = [{"games_played": 30}]
    assert build.resolve_min_minutes("450", 2026, rows, 82) == 450.0


def test_the_note_says_where_the_length_came_from():
    from_nhl = build.length_note(2026, 84)
    assert "84 games per team" in from_nhl
    assert "from the NHL" in from_nhl
    fallback = build.length_note(2025, None)
    assert "82 games per team" in fallback
    assert "84/82 rule" in fallback
