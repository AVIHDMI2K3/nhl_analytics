"""Tests for scripts/export_app_data.py."""

import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import export_app_data as ex  # noqa: E402
import pytest  # noqa: E402
from rawstore import schedule_path, write_gz_atomic  # noqa: E402


def make_sources(metrics, seasons, skip=()):
    for src, _ in ex.plan_copies(seasons, metrics, Path("unused")):
        if src.name in skip:
            continue
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_bytes(src.name.encode())


def test_plan_has_every_table_for_every_season_plus_similarity(tmp_path):
    pairs = ex.plan_copies([2024, 2025], tmp_path / "m", tmp_path / "a")
    assert len(pairs) == 2 * len(ex.SEASON_TABLES) + len(ex.ALL_SEASON_TABLES)
    assert (
        tmp_path / "m" / "season=2025" / "team_season_app.parquet",
        tmp_path / "a" / "season=2025" / "team_season_app.parquet",
    ) in pairs
    assert (tmp_path / "m" / "player_similarity.parquet", tmp_path / "a" / "player_similarity.parquet") in pairs


def test_export_copies_files_unchanged(tmp_path):
    metrics, app = tmp_path / "m", tmp_path / "a"
    make_sources(metrics, [2025])
    copied = ex.export([2025], metrics, app)
    assert len(copied) == len(ex.SEASON_TABLES) + 1
    assert (app / "season=2025" / "player_season_app.parquet").read_bytes() == b"player_season_app.parquet"
    assert (app / "player_similarity.parquet").read_bytes() == b"player_similarity.parquet"
    assert all(size > 0 for _, size in copied)


def test_missing_source_stops_the_export_and_writes_nothing(tmp_path):
    metrics, app = tmp_path / "m", tmp_path / "a"
    make_sources(metrics, [2025], skip=("team_season_app.parquet",))
    with pytest.raises(FileNotFoundError, match="team_season_app"):
        ex.export([2025], metrics, app)
    assert not app.exists()


def save_week(raw, season, week, games_by_date, game_type=2):
    days = [
        {"date": date, "games": [{"id": i, "gameType": game_type, "season": season * 10000 + season + 1} for i in ids]}
        for date, ids in games_by_date.items()
    ]
    write_gz_atomic(schedule_path(raw, season, week), json.dumps({"gameWeek": days}).encode())


def over(raw, today):
    return ex.season_status([2026], raw, datetime.date.fromisoformat(today))["2026"]["over"]


def test_a_season_is_over_only_after_its_last_scheduled_date(tmp_path):
    save_week(tmp_path, 2026, "2027-04-05", {"2027-04-08": [1], "2027-04-10": [2]})
    assert not over(tmp_path, "2027-04-09")
    assert not over(tmp_path, "2027-04-10")
    assert over(tmp_path, "2027-04-11")


def test_a_game_moved_to_a_later_date_keeps_the_season_open(tmp_path):
    save_week(tmp_path, 2026, "2027-04-05", {"2027-04-10": [1]})
    save_week(tmp_path, 2026, "2027-04-12", {"2027-04-13": [2]})
    assert not over(tmp_path, "2027-04-11")
    assert over(tmp_path, "2027-04-14")


def test_playoff_games_do_not_count(tmp_path):
    save_week(tmp_path, 2026, "2027-04-05", {"2027-04-10": [1]})
    save_week(tmp_path, 2026, "2027-04-19", {"2027-04-20": [2]}, game_type=3)
    assert over(tmp_path, "2027-04-11")


def test_a_season_without_a_saved_schedule_stops_the_export(tmp_path):
    with pytest.raises(FileNotFoundError, match="2026"):
        ex.season_status([2026], tmp_path, datetime.date(2027, 5, 1))
