"""Phase 7: which way of ranking skaters with little ice time comes closest to where they end up? (An experiment: it
changes nothing in the tables or the app.)

The method: take a finished season and pretend it is only partly played. Rank the skaters on the first part of the
season (the first 10%, 25% and 50% of the games) in several ways, and compare each skater's percentile with the one
he gets at the end of the season, when he has played enough to be ranked in the pool. The ranking that is closest to
the final percentiles, above all for the skaters who have played little so far, is the one to use in a season in
progress. The rankings:

  raw                     everyone is in the pool (what the tables do now).
  pool from N min         only skaters over the small-sample line are in the pool (the line is 600 minutes times the
                          share of the season played); the others are still ranked against it.
  shrunk-all, prior K     every value is pulled toward the position group's average by minutes / (minutes + K), then
                          everyone is ranked (the variant of diagnose_small_samples.py).
  small-only, prior K     only the skaters under the line are pulled the same way, and everyone is ranked against the
                          pool of skaters over the line, whose values stay as they are.
  linear                  like small-only, with the weight minutes / line, so a skater at the line is not pulled at all
                          and the pull grows smoothly toward the average as the minutes go down (no prior to choose).

Stats are the 5v5 ones that come from player_game_strength alone (the relative stats need the team's rows too):
Corsi, Fenwick, shots and goals percentages and per-60 rates, and individual attempts, shots and goals per 60.
The "truth" of a skater is his percentile over the whole regular season among skaters with at least 600 minutes.

Run from the repo root with the `nhl` environment active:

    python scripts/backtest_small_samples.py
    python scripts/backtest_small_samples.py --seasons 2025 --fractions 0.25 --prior-minutes 50 100 200 400
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from diagnose_small_samples import POOL_MINUTES, approaches, percentile_table, variants  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
ATTEMPTS = {"c": ("goal", "sog", "miss", "block"), "f": ("goal", "sog", "miss"), "s": ("goal", "sog"), "g": ("goal",)}
INDIVIDUAL = {"icf": "c", "isf": "s", "ig": "g"}
LOWER_IS_BETTER = ("ca_per_60", "fa_per_60", "sa_per_60", "ga_per_60")
GAME_COLUMNS = ["game_id", "player_id", "strength", "skaters_for", "skaters_against", "goalies_for", "goalies_against"]
COUNT_COLUMNS = ["seconds"] + [
    f"{side}_{kind}" for side in ("for", "against", "ind") for kind in ("goal", "sog", "miss", "block")
]
STATS = (
    [f"{name}_pct" for name in ("cf", "ff", "sf", "gf")]
    + [f"{name}_per_60" for name in ("cf", "ca", "ff", "fa", "sf", "sa", "gf", "ga")]
    + [f"{name}_per_60" for name in INDIVIDUAL]
)
HIGHER = {stat: stat not in LOWER_IS_BETTER for stat in STATS}


def five_on_five(rows):
    """The rows of the long player-game table that are 5v5: even strength, five skaters and a goalie each side."""
    return rows[
        (rows["strength"] == "ev")
        & (rows["skaters_for"] == 5)
        & (rows["skaters_against"] == 5)
        & (rows["goalies_for"] == 1)
        & (rows["goalies_against"] == 1)
    ]


def stat_table(rows):
    """(stats, minutes): one row a player, the 5v5 stats of STATS over `rows` and his 5v5 minutes."""
    sums = five_on_five(rows).groupby("player_id")[COUNT_COLUMNS].sum()
    seconds = sums["seconds"].replace(0, np.nan)
    stats = {}
    for letter, name in zip("cfsg", ("cf", "ff", "sf", "gf")):
        against_name = name[0] + "a"
        for_count = sum(sums[f"for_{kind}"] for kind in ATTEMPTS[letter])
        against = sum(sums[f"against_{kind}"] for kind in ATTEMPTS[letter])
        stats[f"{name}_pct"] = 100 * for_count / (for_count + against).replace(0, np.nan)
        stats[f"{name}_per_60"] = for_count * 3600 / seconds
        stats[f"{against_name}_per_60"] = against * 3600 / seconds
    for name, letter in INDIVIDUAL.items():
        stats[f"{name}_per_60"] = sum(sums[f"ind_{kind}"] for kind in ATTEMPTS[letter]) * 3600 / seconds
    return pd.DataFrame(stats)[STATS], sums["seconds"] / 60


def score(table, truth, small):
    """How far a ranking is from the final percentiles (`truth`), over the skaters that have both.

    Errors are absolute percentile differences averaged over (skater, stat) pairs: for everyone, for the skaters under
    the line (`small`) and for the others. top/bottom: the mean final percentile of the small skaters that were in the
    top / bottom tenth of a stat at this point (a good ranking puts them near 90+ / 10-)."""
    common = table.index.intersection(truth.index)
    ranked, final = table.loc[common], truth.loc[common]
    is_small = small.reindex(common).fillna(False).astype(bool)
    error = (ranked - final).abs()

    def mean_of(frame, rows):
        pairs = frame[rows].stack().dropna()
        return float(pairs.mean()) if len(pairs) else np.nan

    top = ranked.ge(90).mul(is_small, axis=0).astype(bool)
    bottom = (ranked.le(10) & ranked.notna()).mul(is_small, axis=0).astype(bool)
    top_final, bottom_final = final.where(top).stack().dropna(), final.where(bottom).stack().dropna()
    return {
        "skaters": len(common),
        "small": int(is_small.sum()),
        "error_all": mean_of(error, error.index == error.index),
        "error_small": mean_of(error, is_small),
        "error_others": mean_of(error, ~is_small),
        "top_final": float(top_final.mean()) if len(top_final) else np.nan,
        "top_pairs": len(top_final),
        "bottom_final": float(bottom_final.mean()) if len(bottom_final) else np.nan,
        "bottom_pairs": len(bottom_final),
    }


def backtest(rows, groups, fractions, priors, pool_minutes=POOL_MINUTES):
    """One row per (fraction, method) of `score`, for the regular season held in `rows` (the long player-game table).

    `groups` maps player id to 'F' or 'D' (skaters only: other players are left out)."""
    regular = rows[(rows["game_id"] // 10000) % 100 == 2]
    full_values, full_minutes = stat_table(regular)
    keep = full_values.index.intersection(groups.index)
    full_values, full_minutes = full_values.loc[keep], full_minutes.loc[keep]
    in_pool = full_minutes >= pool_minutes
    truth = percentile_table(full_values, groups.loc[keep], HIGHER, in_pool)[in_pool]
    games = sorted(regular["game_id"].unique())
    out = []
    for fraction in fractions:
        first = games[: max(1, round(len(games) * fraction))]
        values, minutes = stat_table(regular[regular["game_id"].isin(first)])
        index = values.index.intersection(groups.index)
        values, minutes, early_groups = values.loc[index], minutes.loc[index], groups.loc[index]
        line = pool_minutes * fraction
        tables = approaches(values, minutes, early_groups, HIGHER, line, priors)
        tables.update(variants(values, minutes, early_groups, HIGHER, line, priors))
        for name, table in tables.items():
            out.append(
                {
                    "fraction": fraction,
                    "games": len(first),
                    "line": line,
                    "method": name,
                    **score(table, truth, minutes < line),
                }
            )
    return pd.DataFrame(out)


def print_season(season, results):
    for fraction, part in results.groupby("fraction", sort=True):
        first = part.iloc[0]
        print(
            f"\nSeason {season}, first {fraction:.0%} of the games ({first['games']} games), small-sample line "
            f"{first['line']:.0f} min: {first['skaters']} skaters with a final percentile, {first['small']} small"
        )
        print(f"  {'ranking':<30}{'error all':>10}{'small':>8}{'others':>8}{'top10 ->':>10}{'bottom10 ->':>13}")
        for _, row in part.iterrows():
            print(
                f"  {row['method']:<30}{row['error_all']:>10.1f}{row['error_small']:>8.1f}{row['error_others']:>8.1f}"
                f"{row['top_final']:>10.0f}{row['bottom_final']:>13.0f}"
            )
    print("  (error: mean points of percentile away from the full-season percentile; top10 / bottom10: the full-season")
    print("   percentile that the small skaters in the top / bottom tenth end up with. Closer to 90+ / 10- is better.)")


def print_summary(results):
    print("\nSummary: error on the small samples, averaged over the seasons (lower is better)")
    summary = results.assign(method=results["method"].str.replace(r"pool from \d+ min", "pool from line", regex=True))
    table = summary.pivot_table(index="method", columns="fraction", values="error_small", aggfunc="mean")
    table.columns = [f"first {c:.0%}" for c in table.columns]
    print(table.round(1).to_string())
    for column in table.columns:
        print(f"  best for {column}: {table[column].idxmin()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seasons", type=int, nargs="+", default=[2025, 2024, 2023])
    parser.add_argument("--fractions", type=float, nargs="+", default=[0.1, 0.25, 0.5])
    parser.add_argument("--prior-minutes", type=float, nargs="+", default=[100, 200, 400])
    parser.add_argument("--metrics-root", type=Path, default=REPO_ROOT / "data" / "metrics")
    args = parser.parse_args()

    every = []
    for season in args.seasons:
        folder = args.metrics_root / f"season={season}"
        rows = pd.read_parquet(
            folder / "player_game_strength.parquet", columns=GAME_COLUMNS + COUNT_COLUMNS, partitioning=None
        )
        positions = pd.read_parquet(
            folder / "player_season_percentiles.parquet", columns=["player_id", "position_group"], partitioning=None
        )
        groups = positions.drop_duplicates("player_id").set_index("player_id")["position_group"].dropna()
        results = backtest(rows, groups, args.fractions, args.prior_minutes)
        print_season(season, results)
        every.append(results.assign(season=season))
    print_summary(pd.concat(every))


if __name__ == "__main__":
    main()
