"""Checks that config/settings.py and app_data/ agree, so a season added in one place is not forgotten in the other.
Skipped when app_data/ is not there."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from config import settings  # noqa: E402

APP_DATA = ROOT / "app_data"
POOL_MINUTES = 600  # a finished season only ranks skaters with at least this many minutes of 5v5


def exported_seasons():
    return sorted(int(folder.name.removeprefix("season=")) for folder in APP_DATA.glob("season=*"))


def is_finished(season):
    """A finished season ranks only skaters with 600 minutes; the season in progress ranks everyone."""
    path = APP_DATA / f"season={season}" / "player_season_percentiles.parquet"
    table = pd.read_parquet(path, columns=["in_pool", "minutes_5v5"], partitioning=None)
    return table.loc[table["in_pool"], "minutes_5v5"].min() >= POOL_MINUTES


@pytest.fixture(scope="module")
def seasons():
    found = exported_seasons()
    if not found:
        pytest.skip("app_data/ not exported yet")
    return found


def test_the_app_lists_exactly_the_seasons_that_were_exported(seasons):
    assert sorted(settings.SEASONS) == seasons, (
        "config/settings.py SEASONS and the season folders of app_data/ differ: add the season to SEASONS and to "
        "DEFAULT_SEASONS in scripts/export_app_data.py, or export it"
    )


def test_every_window_ends_at_the_newest_finished_season(seasons):
    finished = [season for season in seasons if is_finished(season)]
    for path in sorted(APP_DATA.glob("window=*/player_window_percentiles.parquet")):
        end = int(pd.read_parquet(path, columns=["season"], partitioning=None)["season"].iloc[0])
        assert end == max(finished), (
            f"{path.parent.name} ends at {end}, but the newest finished season is {max(finished)}: rebuild it with "
            f"build_player_window_percentiles.py --size N --through {max(finished)}, then the window similarity and "
            "the export"
        )
