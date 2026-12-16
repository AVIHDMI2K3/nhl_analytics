"""Phase 8: copy the tables the Streamlit app reads into a small committed folder, app_data/.

Run from the repo root with the `nhl` conda environment active, after the metrics tables are built:

    python scripts/export_app_data.py
    python scripts/export_app_data.py --seasons 2024 2025
    python scripts/export_app_data.py --windows 3 5   (windows of the last 3 and the last 5 seasons)
    python scripts/export_app_data.py --windows       (no windows)

Reads  data/metrics/season=YYYY/<table>.parquet   (gitignored)
Writes app_data/season=YYYY/<table>.parquet       (committed, so Streamlit Community Cloud can read it)
       app_data/player_similarity.parquet         (one file covering all seasons)
       app_data/window=N/<table>.parquet          (the percentiles and similarity over the last N seasons)
       app_data/season_status.json                (each season's last scheduled date and whether it has passed, from
                                                   the schedule saved under data/raw)

Nothing is changed in the tables on the way: they are copied as they are. A missing source table stops the export, so a
half-empty app_data/ is never produced. Prints every file with its size and the total.
"""

import argparse
import datetime
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src" / "nhl_pipeline" / "ingest"))

from rawstore import read_gz_json, season_dir  # noqa: E402

RAW_ROOT = REPO_ROOT / "data" / "raw"
REGULAR_SEASON = 2  # gameType of a regular-season game in the schedule
STATUS_FILE = "season_status.json"
METRICS_ROOT = REPO_ROOT / "data" / "metrics"
APP_DATA_ROOT = REPO_ROOT / "app_data"
DEFAULT_SEASONS = (2021, 2022, 2023, 2024, 2025, 2026)
SEASON_TABLES = (
    "player_season_app",
    "goalie_season_display",
    "unit_season_display",
    "player_season_percentiles",
    "team_season_app",
)
ALL_SEASON_TABLES = ("player_similarity",)
DEFAULT_WINDOWS = (3, 5)  # numbers of seasons; build them with build_player_window_percentiles.py and ..._similarity.py
WINDOW_TABLES = ("player_window_percentiles", "player_window_similarity")


def plan_copies(seasons, metrics_root=METRICS_ROOT, app_data_root=APP_DATA_ROOT, windows=()):
    """List of (source, destination) pairs for the given seasons and the windows (numbers of seasons)."""
    pairs = []
    for season in seasons:
        for table in SEASON_TABLES:
            pairs.append(
                (
                    metrics_root / f"season={season}" / f"{table}.parquet",
                    app_data_root / f"season={season}" / f"{table}.parquet",
                )
            )
    for table in ALL_SEASON_TABLES:
        pairs.append((metrics_root / f"{table}.parquet", app_data_root / f"{table}.parquet"))
    for size in windows:
        for table in WINDOW_TABLES:
            pairs.append(
                (
                    metrics_root / f"window={size}" / f"{table}.parquet",
                    app_data_root / f"window={size}" / f"{table}.parquet",
                )
            )
    return pairs


def export(seasons, metrics_root=METRICS_ROOT, app_data_root=APP_DATA_ROOT, windows=()):
    """Copy every table. Returns [(destination, size in bytes)]. Raises FileNotFoundError listing missing sources."""
    pairs = plan_copies(seasons, metrics_root, app_data_root, windows)
    missing = [str(src) for src, _ in pairs if not src.is_file()]
    if missing:
        raise FileNotFoundError("missing source tables:\n  " + "\n  ".join(missing))
    copied = []
    for src, dst in pairs:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied.append((dst, dst.stat().st_size))
    return copied


def last_scheduled_date(raw_root, season):
    """The date of the season's last regular-season game in the saved league schedule, as "YYYY-MM-DD"."""
    dates = [
        day["date"]
        for path in (season_dir(raw_root, season) / "schedule").glob("*.json.gz")
        for day in read_gz_json(path).get("gameWeek", [])
        for game in day.get("games", [])
        if game.get("gameType") == REGULAR_SEASON and game.get("season") == season * 10000 + season + 1
    ]
    if not dates:
        raise FileNotFoundError(f"no saved schedule with season {season} games under {raw_root}")
    return max(dates)


def season_status(seasons, raw_root, today):
    """{season: {"last_scheduled", "over"}}. Over once that date has passed, so a game that was cancelled does not
    keep a season open, and one moved to a later date does."""
    status = {}
    for season in sorted(seasons):
        last = last_scheduled_date(raw_root, season)
        status[str(season)] = {"last_scheduled": last, "over": today.isoformat() > last}
    return status


def main():
    parser = argparse.ArgumentParser(description="Copy the app's tables into app_data/.")
    parser.add_argument("--seasons", type=int, nargs="+", default=list(DEFAULT_SEASONS))
    parser.add_argument(
        "--windows", type=int, nargs="*", default=list(DEFAULT_WINDOWS), help="numbers of seasons of the windows"
    )
    parser.add_argument("--metrics-root", type=Path, default=METRICS_ROOT)
    parser.add_argument("--app-data-root", type=Path, default=APP_DATA_ROOT)
    parser.add_argument("--raw-root", type=Path, default=RAW_ROOT)
    args = parser.parse_args()

    try:
        status = season_status(args.seasons, args.raw_root, datetime.date.today())
        copied = export(args.seasons, args.metrics_root, args.app_data_root, args.windows)
    except FileNotFoundError as error:
        print(error)
        sys.exit(1)
    status_path = args.app_data_root / STATUS_FILE
    status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8", newline="\n")
    copied.append((status_path, status_path.stat().st_size))
    for dst, size in copied:
        print(f"  {dst.relative_to(args.app_data_root).as_posix():<60} {size / 1024:>9,.1f} KB")
    total = sum(size for _, size in copied)
    print(f"\n{len(copied)} files, {total / 1024 / 1024:.2f} MB in total -> {args.app_data_root}")


if __name__ == "__main__":
    main()
