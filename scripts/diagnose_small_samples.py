"""Phase 7: do skaters with little ice time get extreme percentiles, and which fix helps? (An experiment: it changes
nothing in the tables or the app.)

The season in progress has no minimum of minutes, so a skater with 26 minutes of 5v5 is ranked like one with 400, and a
rate over so little play is mostly luck. This compares, for one season, three ways of ranking:

  raw     everyone is in the pool (what the tables do now).
  pool    only skaters with at least the small-sample line (the pool's 600 minutes times the share of the season
          played) are in the pool; the others are still given a percentile against it, as in a finished season.
  shrunk  each value is pulled toward its position group's average, by minutes / (minutes + prior minutes), then
          everyone is ranked. The prior minutes (--prior-minutes) say how much play counts as "as much as the average
          skater's", so the bigger it is, the harder small samples are pulled in.

It prints how often small samples sit in the top and bottom tenth of a stat (their share of all skaters is what luck
alone would give), how much the percentiles of skaters with enough minutes move, and a few named skaters. All stats
use the skater's 5v5 minutes as the sample size, which is an approximation for the stats counted over all situations.

Run from the repo root with the `nhl` environment active:

    python scripts/diagnose_small_samples.py --season 2026
    python scripts/diagnose_small_samples.py --season 2025 --players "Name" --sample 6 --detail
    python scripts/diagnose_small_samples.py --season 2026 --prior-minutes 100 300 600 --players "Taylor Makar"
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
POOL_MINUTES = 600  # a finished season ranks only skaters with this many minutes of 5v5 (the app's pool)
EXCLUDED_STATS = ("toi_per_game",)  # not a rate over the sample, so shrinking it makes no sense
CHART_STATS = ("goals_per_60", "assists_per_60", "cf_pct", "ff_pct", "cf_per_60", "ca_per_60", "cf_pct_rel")
DEFAULT_PLAYERS = ("Taylor Makar", "Auston Matthews", "Connor McDavid", "Quinn Hughes")
TOP, BOTTOM = 90, 10  # the percentiles that count as the top and the bottom tenth


def season_games(season):
    """Regular-season games per team: 84 from 2026-27, 82 before."""
    return 84 if season >= 2026 else 82


def small_sample_line(season, max_games_played):
    """The 5v5 minutes under which a skater is a small sample (the line the Player Similarity Score page uses)."""
    length = season_games(season)
    return POOL_MINUTES * min(max_games_played, length) / length


def rank(values, pool_values, higher_is_better=True):
    """Percentiles (0-100, ties share their place, like percentiles.percentile_rank) of each of `values` in the pool.

    `values` is a Series; NaN stays NaN. Done with sorting, so a whole stat is ranked at once."""
    pool = np.sort(pool_values.dropna().to_numpy(dtype=float))
    if len(pool) == 0:
        return pd.Series(np.nan, index=values.index)
    v = values.to_numpy(dtype=float)
    left = np.searchsorted(pool, v, side="left")  # skaters of the pool with a smaller value
    right = np.searchsorted(pool, v, side="right")
    worse = left if higher_is_better else len(pool) - right
    return pd.Series(100 * (worse + (right - left) / 2) / len(pool), index=values.index).where(~np.isnan(v))


def shrink(values, minutes, anchor, prior_minutes):
    """`values` pulled toward `anchor` by minutes / (minutes + prior_minutes): none lost with a large sample."""
    weight = minutes / (minutes + prior_minutes)
    return weight * values + (1 - weight) * anchor


def percentile_table(values, groups, higher, pool_mask):
    """Percentiles of every skater (rows) in every stat (columns), ranked within the position group's pool."""
    out = pd.DataFrame(np.nan, index=values.index, columns=values.columns)
    for group in groups.unique():
        in_group = groups == group
        for stat in values.columns:
            out.loc[in_group, stat] = rank(
                values.loc[in_group, stat], values.loc[in_group & pool_mask, stat], higher[stat]
            )
    return out


def anchor_table(values, groups, enough):
    """Each skater's position-group average of a stat over the skaters with enough minutes (what shrinking pulls to)."""
    anchors = values[enough].groupby(groups[enough]).mean()
    return pd.DataFrame({stat: groups.map(anchors[stat]) for stat in values.columns}, index=values.index)


def approaches(values, minutes, groups, higher, line, priors):
    """{name: percentile table} for the raw ranking, the pool from `line` minutes and shrinking toward the group average
    of the skaters above the line, once for each of `priors`."""
    everyone = pd.Series(True, index=values.index)
    enough = minutes >= line
    out = {"raw": percentile_table(values, groups, higher, everyone)}
    out[f"pool from {line:.0f} min"] = percentile_table(values, groups, higher, enough)
    anchor = anchor_table(values, groups, enough)
    for prior in priors:
        shrunk = shrink(values, minutes.to_numpy()[:, None], anchor, prior)
        out[f"shrunk, prior {prior:g} min"] = percentile_table(shrunk, groups, higher, everyone)
    return out


def variants(values, minutes, groups, higher, line, priors):
    """{name: percentile table} of the small-only, linear and continuous variants (prior minutes in `priors`)."""
    enough = minutes >= line
    anchor = anchor_table(values, groups, enough)
    out = {}
    for prior in priors:
        mixed = values.copy()
        small = ~enough
        mixed.loc[small] = shrink(values[small], minutes[small].to_numpy()[:, None], anchor[small], prior)
        out[f"small-only, prior {prior:g} min"] = percentile_table(mixed, groups, higher, enough)
    weight = (minutes / line).clip(upper=1.0)
    mixed = values.copy()
    small = ~enough
    mixed.loc[small] = values[small].mul(weight[small], axis=0) + anchor[small].mul(1 - weight[small], axis=0)
    out["linear"] = percentile_table(mixed, groups, higher, enough)
    for prior in priors:
        # like small-only, with the weight rescaled so it is 1 at the line: no jump between 599 and 601 minutes
        at_line = line / (line + prior)
        weight = (minutes / (minutes + prior) / at_line).clip(upper=1.0)
        mixed = values.copy()
        mixed.loc[small] = values[small].mul(weight[small], axis=0) + anchor[small].mul(1 - weight[small], axis=0)
        out[f"continuous, prior {prior:g} min"] = percentile_table(mixed, groups, higher, enough)
    return out


def extreme_shares(table, small):
    """(share of small skaters among the top tenth, among the bottom tenth, among all) of the (skater, stat) pairs."""
    known = table.notna()
    small_pairs = known.mul(small, axis=0)
    top = (table >= TOP) & known
    bottom = (table <= BOTTOM) & known
    return (
        top.mul(small, axis=0).to_numpy().sum() / max(top.to_numpy().sum(), 1),
        bottom.mul(small, axis=0).to_numpy().sum() / max(bottom.to_numpy().sum(), 1),
        small_pairs.to_numpy().sum() / max(known.to_numpy().sum(), 1),
    )


def movement(table, raw, enough):
    """Mean absolute change in percentile, against the raw ranking, of the skaters with enough minutes."""
    return float((table[enough] - raw[enough]).abs().stack().mean())


def long_to_wide(percentiles):
    """One season's long percentile table -> (values, minutes, groups, names, higher_is_better), a row a skater."""
    kept = percentiles[~percentiles["stat"].isin(EXCLUDED_STATS)]
    values = kept.pivot(index="player_id", columns="stat", values="value")
    first = kept.drop_duplicates("player_id").set_index("player_id")
    higher = kept.drop_duplicates("stat").set_index("stat")["higher_is_better"].astype(bool).to_dict()
    return (
        values,
        first["minutes_5v5"].reindex(values.index),
        first["position_group"].reindex(values.index),
        first["name"].reindex(values.index),
        higher,
    )


def pick_sample(minutes, line, count):
    """Ids of `count` skaters under the line, spread evenly from the fewest minutes to the most (all if fewer)."""
    small = minutes[minutes < line].sort_values()
    if len(small) <= count:
        return list(small.index)
    return list(small.index[np.linspace(0, len(small) - 1, count).round().astype(int)])


def short_name(column):
    """'small-only, prior 100 min' -> 'small-only 100', 'pool from 600 min' -> 'pool'."""
    if column.startswith("pool"):
        return "pool"
    return column.replace(", prior ", " ").replace(" min", "")


def shown_columns(tables):
    """The rankings worth putting side by side: raw, the pool (what a finished season shows now), the first small-only
    prior and every continuous one."""
    small_only = [c for c in tables if c.startswith("small-only")][:1]
    return (
        ["raw"] + [c for c in tables if c.startswith("pool")] + small_only + [c for c in tables if c.startswith("cont")]
    )


def detail(player, name, tables, values, minutes, groups, chart):
    """Per stat of one skater: his value and his percentile in the rankings of `shown_columns`."""
    columns = shown_columns(tables)
    print(f"\n  {name} ({minutes[player]:.0f} min, {groups[player]}): value and percentile by ranking")
    print(f"    {'stat':<16}{'value':>9}" + "".join(f"{short_name(c):>16}" for c in columns))
    for stat in chart:
        cells = "".join(f"{tables[c].loc[player, stat]:>16.1f}" for c in columns)
        print(f"    {stat:<16}{values.loc[player, stat]:>9.2f}{cells}")


def report(values, minutes, groups, names, higher, line, priors, players, season, sample=0, show_detail=False):
    small = minutes < line
    tables = approaches(values, minutes, groups, higher, line, priors)
    tables.update(variants(values, minutes, groups, higher, line, priors))
    enough = ~small
    print(
        f"Season {season}: {len(values)} skaters, {int(small.sum())} under the small-sample line of {line:.0f} minutes"
    )
    print("\nShare of small samples among the top and bottom tenth of a stat (luck alone: their share of all skaters)")
    print(f"  {'ranking':<28}{'top tenth':>11}{'bottom tenth':>14}{'of all':>9}{'others move':>14}")
    for name, table in tables.items():
        top, bottom, overall = extreme_shares(table, small)
        print(f"  {name:<28}{top:>10.0%}{bottom:>14.0%}{overall:>9.0%}{movement(table, tables['raw'], enough):>13.1f}")
    print("  (others move: mean change in percentile of the skaters above the line, against the raw ranking)")

    chart = [stat for stat in CHART_STATS if stat in values.columns]
    columns = list(tables)
    print(f"\nPercentiles of named skaters, {len(chart)} chart stats (mean) and the extremes")
    chosen = []
    for name in players:
        found = names[names == name].index
        if len(found) == 0:
            print(f"  {name}: not in the {season} table")
        else:
            chosen.append(found[0])
    chosen += [player for player in pick_sample(minutes, line, sample) if player not in chosen]
    for player in chosen:
        print(f"  {names[player]} ({minutes[player]:.0f} min, {groups[player]})")
        for column in columns:
            row = tables[column].loc[player, chart]
            print(f"    {column:<28} mean {row.mean():5.1f}   highest {row.max():5.1f}   lowest {row.min():5.1f}")
    if show_detail:
        for player in chosen:
            detail(player, names[player], tables, values, minutes, groups, chart)

    raw_mean = tables["raw"].loc[small, chart].mean(axis=1).sort_values(ascending=False).head(5)
    print("\nThe small samples with the highest raw percentiles (mean of the chart stats), and what each ranking gives")
    shown = shown_columns(tables)
    print(f"  {'skater':<24}{'min':>6}" + "".join(f"{short_name(c):>16}" for c in shown))
    for player in raw_mean.index:
        means = "".join(f"{tables[c].loc[player, chart].mean():>16.1f}" for c in shown)
        print(f"  {names[player]:<24}{minutes[player]:>6.0f}{means}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--prior-minutes", type=float, nargs="+", default=[100, 200, 400])
    parser.add_argument("--players", nargs="+", default=list(DEFAULT_PLAYERS))
    parser.add_argument("--sample", type=int, default=0, help="also show this many small samples, spread by minutes")
    parser.add_argument("--detail", action="store_true", help="show every chart stat of each named skater")
    parser.add_argument("--line", type=float, help="the small-sample line in minutes (the season's own by default)")
    parser.add_argument("--metrics-root", type=Path, default=REPO_ROOT / "data" / "metrics")
    args = parser.parse_args()

    folder = args.metrics_root / f"season={args.season}"
    percentiles = pd.read_parquet(folder / "player_season_percentiles.parquet", partitioning=None)
    line = args.line
    if line is None:
        teams = pd.read_parquet(folder / "team_season_app.parquet", partitioning=None)
        line = small_sample_line(args.season, int(teams["games_played"].max()))
    values, minutes, groups, names, higher = long_to_wide(percentiles)
    report(
        values,
        minutes,
        groups,
        names,
        higher,
        line,
        args.prior_minutes,
        args.players,
        args.season,
        args.sample,
        args.detail,
    )


if __name__ == "__main__":
    main()
