"""Loads the app's tables from app_data/. Each table is read once and kept in memory (cached) so a click on the
page does not read the file again. Pages call these functions and never build file paths themselves."""

import json

import pandas as pd
import streamlit as st
from shared import settings


@st.cache_data(show_spinner=False)
def _read(table, season=None, window=None):
    folder = settings.APP_DATA_ROOT
    if season is not None:
        folder = folder / f"season={season}"
    elif window is not None:
        folder = folder / f"window={window}"
    return pd.read_parquet(folder / f"{table}.parquet", partitioning=None)


def load_players(season):
    """Skaters of one season: basic, 5v5, power-play, penalty-kill and faceoff columns (player_season_app)."""
    return _read("player_season_app", season)


def load_teams(season):
    """Teams of one season: standings, goals, shots, 5v5, power play and penalty kill (team_season_app)."""
    return _read("team_season_app", season)


def load_units(season):
    """Forward lines and defense pairs of one season, 5v5 (unit_season_display)."""
    return _read("unit_season_display", season)


def load_goalies(season):
    """Goalies of one season: record, overall and by-situation save numbers (goalie_season_display)."""
    return _read("goalie_season_display", season)


def load_percentiles(season):
    """Skater percentiles of one season, one row per player and stat (player_season_percentiles)."""
    return _read("player_season_percentiles", season)


@st.cache_data(show_spinner=False)
def load_season_status():
    """{season (text): {"last_scheduled": date, "over": bool}} for every exported season (season_status.json)."""
    return json.loads((settings.APP_DATA_ROOT / "season_status.json").read_text(encoding="utf-8"))


def window_sizes():
    """The numbers of seasons that have a window table built (3 for the last three seasons), smallest first."""
    paths = settings.APP_DATA_ROOT.glob("window=*/player_window_percentiles.parquet")
    return sorted(int(path.parent.name.removeprefix("window=")) for path in paths)


def load_window_percentiles(size):
    """Skater percentiles over the last `size` seasons added together, one row per player and stat."""
    return _read("player_window_percentiles", window=size)


@st.cache_data(show_spinner=False)
def load_similarity():
    """Every ranked skater-season's closest matches in each mode (player_similarity), plus the matches over each
    window of seasons that has been built (window=N/player_window_similarity), which have their own mode."""
    tables = [_read("player_similarity")]
    for path in sorted(settings.APP_DATA_ROOT.glob("window=*/player_window_similarity.parquet")):
        tables.append(pd.read_parquet(path, partitioning=None))
    return pd.concat(tables, ignore_index=True)
