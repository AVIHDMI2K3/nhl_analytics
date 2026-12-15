"""Tests for the window tables of scripts/export_app_data.py. Made-up files in a temporary folder, no real data."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import export_app_data  # noqa: E402


def write(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"data")


def window_sources(metrics, size=3):
    for table in export_app_data.WINDOW_TABLES:
        write(metrics / f"window={size}" / f"{table}.parquet")


def test_without_windows_the_plan_is_the_seasons_and_the_all_season_tables(tmp_path):
    pairs = export_app_data.plan_copies([2024, 2025], tmp_path / "m", tmp_path / "a")
    assert len(pairs) == 2 * len(export_app_data.SEASON_TABLES) + len(export_app_data.ALL_SEASON_TABLES)


def test_each_window_adds_its_two_tables_in_its_own_folder(tmp_path):
    base = len(export_app_data.plan_copies([2025], tmp_path / "m", tmp_path / "a"))
    pairs = export_app_data.plan_copies([2025], tmp_path / "m", tmp_path / "a", windows=(3, 5))
    assert len(pairs) == base + 4
    assert (
        tmp_path / "m" / "window=5" / "player_window_similarity.parquet",
        tmp_path / "a" / "window=5" / "player_window_similarity.parquet",
    ) in pairs


def test_the_windows_are_exported_by_default():
    assert export_app_data.DEFAULT_WINDOWS == (3, 5)


def test_export_copies_the_window_tables(tmp_path):
    metrics, app_data = tmp_path / "m", tmp_path / "a"
    for src, _ in export_app_data.plan_copies([2025], metrics, app_data):
        write(src)
    window_sources(metrics)
    export_app_data.export([2025], metrics, app_data, windows=(3,))
    assert (app_data / "window=3" / "player_window_percentiles.parquet").read_bytes() == b"data"
    assert (app_data / "window=3" / "player_window_similarity.parquet").is_file()


def test_a_missing_window_table_stops_the_export_and_names_it(tmp_path):
    metrics, app_data = tmp_path / "m", tmp_path / "a"
    for src, _ in export_app_data.plan_copies([2025], metrics, app_data):
        write(src)
    with pytest.raises(FileNotFoundError, match="window=3"):
        export_app_data.export([2025], metrics, app_data, windows=(3,))
    assert not (app_data / "window=3").exists()
