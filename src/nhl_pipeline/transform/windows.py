"""Phase 7: skater stats over a window of seasons, for the percentile and similarity tables (pure logic).

A window is the last few seasons together ("last 3 seasons"). Each player's season rows are added up, count by count,
and every rate and percentage is then worked out again from the sums, never by averaging the seasons' rates: a season
with 200 minutes must weigh less than one with 1,200. A traded player's combined ('total') row of each season is used,
so nobody is counted twice. The rates come from the same functions as the one-season tables (season_display.py for
the boxscore rates, advanced_stats.py for the 5v5 on-ice rates, relative stats included, because the off-ice counts
are added up too), and the percentiles from percentiles.py.

Two stats are left out of a window: giveaways and takeaways per 60. The NHL's counts of them changed sharply between
2023-24 and 2024-25 (docs/data_notes.md), so adding seasons together would compare a player's counts under two
different counting habits. A player is in the pool when his 5v5 time over the whole window reaches `min_minutes`
(600 by default), however many of the window's seasons he played; `seasons_played` says how many.
"""

import advanced_stats
import percentiles
import season_display
from season_totals import SUM_COLUMNS

EXCLUDED_STATS = ("giveaways_per_60", "takeaways_per_60")
WINDOW_STATS = [stat for stat in percentiles.STATS if stat[0] not in EXCLUDED_STATS]
SITUATION = "5v5"


def latest_window(seasons, size):
    """The last `size` of the seasons, oldest first (every season when there are fewer)."""
    return sorted(seasons)[-size:]


def per_player(rows_by_season):
    """{player id: [(season, that season's one row for him)], oldest season first}.

    The one row is his combined ('total') row if he was traded that season, else his only row."""
    players = {}
    for season in sorted(rows_by_season):
        for player_id, row in percentiles.one_row_per_player(rows_by_season[season]).items():
            players.setdefault(player_id, []).append((season, row))
    return players


def identity(season_rows):
    """Who he is over the window: the latest season's name and team, the position he played most, all his teams."""
    latest = season_rows[-1][1]
    teams = []
    for _, row in season_rows:
        for team in (row["teams"] or row["team"]).split(", "):
            if team not in teams:
                teams.append(team)
    position = max((row for _, row in season_rows), key=lambda row: row["games_played"])["position"]
    return {
        "player_id": latest["player_id"],
        "name": latest["name"],
        "position": position,
        "kind": "window",
        "team": latest["team"],
        "teams": ", ".join(teams),
    }


def combine_display(display_by_season):
    """One boxscore row per player over the window: the totals added up, then the rates worked out from them."""
    out = []
    for player_id in sorted(players := per_player(display_by_season)):
        season_rows = players[player_id]
        row = identity(season_rows)
        row["games_played"] = sum(r["games_played"] or 0 for _, r in season_rows)
        for column in SUM_COLUMNS:
            row[column] = sum(r[column] or 0 for _, r in season_rows)
        out.append(season_display.add_rates(row))
    return out


def combine_advanced(advanced_by_season):
    """One 5v5 row per player over the window: the on-ice, own and off-ice counts added up, then the rates."""
    only_5v5 = {season: [r for r in rows if r["situation"] == SITUATION] for season, rows in advanced_by_season.items()}
    out = []
    for player_id in sorted(players := per_player(only_5v5)):
        season_rows = players[player_id]
        row = identity(season_rows)
        row["situation"] = SITUATION
        row["games_played"] = sum(r["games_played"] or 0 for _, r in season_rows)
        row["games_included"] = sum(r["games_included"] or 0 for _, r in season_rows)
        for column in advanced_stats.COUNT_COLUMNS:
            row[column] = sum(r[column] or 0 for _, r in season_rows)
        out.append(advanced_stats.add_rates(row))
    return out


def build_window_percentile_rows(season, display_by_season, advanced_by_season, min_minutes=600, prior_minutes=0):
    """Percentile rows of the window (the layout of percentiles.build_percentile_rows) plus `seasons_played`.

    `season` labels the rows (the window's last season). `display_by_season` is {season: player_season_display rows}
    and `advanced_by_season` {season: player_season_advanced rows}, for the seasons of the window."""
    rows = percentiles.build_percentile_rows(
        season,
        combine_display(display_by_season),
        combine_advanced(advanced_by_season),
        min_minutes=min_minutes,
        stats=WINDOW_STATS,
        prior_minutes=prior_minutes,
    )
    played = {player_id: len(seasons) for player_id, seasons in per_player(display_by_season).items()}
    return [{**row, "seasons_played": played[row["player_id"]]} for row in rows]
