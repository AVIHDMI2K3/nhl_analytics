"""Phase 7: build the player similarity table over a window of seasons (the last --size seasons together).

Run from the repo root with the `nhl` conda environment active, after build_player_window_percentiles.py:

    python src/nhl_pipeline/transform/build_player_window_similarity.py --size 3
    python src/nhl_pipeline/transform/build_player_window_similarity.py --size 3 --top-n 20

Reads  data/metrics/window=3/player_window_percentiles.parquet
Writes data/metrics/window=3/player_window_similarity.parquet   for each skater in the window pool, his closest skaters

Same columns as player_similarity.parquet. Every player is one entry (his seasons are already added together), so the
table has one mode, `window_3`, and `season` and `other_season` are the window's last season. A match is always a
different player; forwards are only matched with forwards and defensemen with defensemen. Giveaways and takeaways are
not in the window percentiles, so the physical category rests on hits and blocks. See similarity.py and windows.py.
"""

import argparse
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from build_player_percentiles import METRICS_ROOT
from build_player_similarity import DEFAULT_TOP_N, SCHEMA
from similarity import build_entries, nearest

DEFAULT_SIZE = 3
SAMPLES = ("McDavid", "Makar", "Matthews", "Quinn Hughes")


def window_mode(size):
    return f"window_{size}"


def build_window_similarity(percentile_rows, size, top_n=DEFAULT_TOP_N):
    """(entries, similarity rows) of a window's percentile rows. With one entry per player, the same-season matches
    of `nearest` are the matches among all the window's players, so only those rows are kept, with the window's mode."""
    entries = build_entries(percentile_rows)
    rows = [{**row, "mode": window_mode(size)} for row in nearest(entries, top_n=top_n) if row["mode"] == "same_season"]
    return entries, rows


def main():
    parser = argparse.ArgumentParser(description="Build the player similarity table over a window of seasons.")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="number of seasons, counted back from the last")
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N)
    parser.add_argument("--metrics-root", type=Path, default=METRICS_ROOT)
    args = parser.parse_args()

    folder = args.metrics_root / f"window={args.size}"
    source = folder / "player_window_percentiles.parquet"
    if not source.is_file():
        raise SystemExit(f"{source} not found; run build_player_window_percentiles.py --size {args.size} first")
    entries, rows = build_window_similarity(pq.read_table(source).to_pylist(), args.size, args.top_n)
    out = folder / "player_window_similarity.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), out, compression="zstd")

    print(f"window of {args.size} seasons: {len(entries)} skaters in the pool, {len(rows)} rows -> {out}")
    for group in ("F", "D"):
        print(f"  {group}: {sum(1 for e in entries if e['group'] == group)} skaters")

    for name in SAMPLES:
        for entry in (e for e in entries if name in e["name"]):
            mine = [r for r in rows if r["player_id"] == entry["player_id"]][:5]
            print(f"\n  {entry['name']} ({entry['team']}) - closest over the window")
            for r in mine:
                print(f"    {r['rank']}. {r['other_name']:<22} {r['other_team']:<4} {r['similarity']:.1f}")


if __name__ == "__main__":
    main()
