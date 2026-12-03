"""Phase 7: build the skater percentile table over a window of seasons (the last --size seasons together).

Run from the repo root with the `nhl` conda environment active, after build_season_display.py and
build_player_advanced.py for every season of the window:

    python src/nhl_pipeline/transform/build_player_window_percentiles.py --size 3
    python src/nhl_pipeline/transform/build_player_window_percentiles.py --size 3 --through 2025
    python src/nhl_pipeline/transform/build_player_window_percentiles.py --size 2 --min-minutes 500

--through is the window's last season; without it the window ends at the latest season built. Use it while a season is
in progress, so the window ends at the last full season and a part-season never outweighs full ones.

Reads  data/metrics/season=*/player_season_display.parquet, player_season_advanced.parquet   the last --size seasons
Writes data/metrics/window=3/player_window_percentiles.parquet   one row per skater and stat (`season` = last season)

Same columns as the one-season table, plus `seasons_played` (how many of the window's seasons the player played) and
`window` (the number of seasons). Counts are added up over the window and the rates worked out from the sums, and a
player is in the pool with at least --min-minutes of 5v5 time over the whole window; one outside it is pulled toward the
pool's average by --prior-minutes (default 100, 0 turns it off; see percentiles.py). Giveaways and takeaways are left
out. See windows.py.
"""

import argparse
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from build_player_percentiles import DEFAULT_MIN_MINUTES, METRICS_ROOT, SAMPLE_PLAYERS, SCHEMA
from percentiles import GROUPS, PRIOR_MINUTES
from windows import build_window_percentile_rows, latest_window

DEFAULT_SIZE = 3
WINDOW_SCHEMA = pa.schema(list(SCHEMA) + [pa.field("seasons_played", pa.int64()), pa.field("window", pa.int64())])
DISPLAY_FILE = "player_season_display.parquet"
ADVANCED_FILE = "player_season_advanced.parquet"


def available_seasons(metrics_root):
    """The seasons that have both tables the window needs, oldest first."""
    seasons = []
    for display in Path(metrics_root).glob(f"season=*/{DISPLAY_FILE}"):
        if (display.parent / ADVANCED_FILE).is_file():
            seasons.append(int(display.parent.name.removeprefix("season=")))
    return sorted(seasons)


def build_window(metrics_root, size, min_minutes=DEFAULT_MIN_MINUTES, through=None, prior_minutes=0):
    """(the seasons of the window, percentile rows) for the last `size` seasons under `metrics_root`, up to the season
    `through` when it is given (the latest season built otherwise)."""
    built = [season for season in available_seasons(metrics_root) if through is None or season <= through]
    seasons = latest_window(built, size)
    if len(seasons) < size:
        raise SystemExit(f"a window of {size} seasons needs {size} seasons with both tables, found {len(seasons)}")
    display = {}
    advanced = {}
    for season in seasons:
        folder = Path(metrics_root) / f"season={season}"
        display[season] = pq.read_table(folder / DISPLAY_FILE).to_pylist()
        advanced[season] = pq.read_table(folder / ADVANCED_FILE).to_pylist()
    rows = build_window_percentile_rows(
        seasons[-1], display, advanced, min_minutes=min_minutes, prior_minutes=prior_minutes
    )
    return seasons, [{**row, "window": size} for row in rows]


def main():
    parser = argparse.ArgumentParser(description="Build the skater percentile table over a window of seasons.")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="number of seasons, counted back from the last")
    parser.add_argument("--through", type=int, help="the window's last season (the latest season built by default)")
    parser.add_argument("--min-minutes", type=float, default=DEFAULT_MIN_MINUTES)
    parser.add_argument("--prior-minutes", type=float, default=PRIOR_MINUTES, help="0 turns the small-sample pull off")
    parser.add_argument("--metrics-root", type=Path, default=METRICS_ROOT)
    args = parser.parse_args()

    seasons, rows = build_window(args.metrics_root, args.size, args.min_minutes, args.through, args.prior_minutes)
    out = args.metrics_root / f"window={args.size}" / "player_window_percentiles.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=WINDOW_SCHEMA), out, compression="zstd")

    players = {r["player_id"]: r for r in rows}
    label = ", ".join(map(str, seasons))
    print(f"window of {args.size} seasons ({label}): {len(players)} skaters, {len(rows)} rows -> {out}")
    for group in GROUPS:
        members = [r for r in players.values() if r["position_group"] == group]
        pool = sum(1 for r in members if r["in_pool"])
        print(f"  {group}: {len(members)} skaters, {pool} in the pool (at least {args.min_minutes:g} min of 5v5)")

    for r in sorted(
        (r for r in players.values() if any(s in r["name"] for s in SAMPLE_PLAYERS) and r["in_pool"]),
        key=lambda r: r["name"],
    ):
        print(
            f"\n  {r['name']} ({r['team']}, {r['position']}, {r['minutes_5v5']:.0f} min, {r['seasons_played']} seasons)"
        )
        for x in (x for x in rows if x["player_id"] == r["player_id"] and x["in_default_chart"]):
            shown = "-" if x["value"] is None else f"{x['value']:.2f}"
            pct = "-" if x["percentile"] is None else f"{x['percentile']:.0f}"
            print(f"    {x['label']:<48} {shown:>8}   percentile {pct:>3}")


if __name__ == "__main__":
    main()
