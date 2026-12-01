"""The logic behind the Player Similarity Score page, in plain pandas (no Streamlit): which players can be picked, which
matches to show, and how the table is laid out and colored. Kept apart from the page so it can be tested."""

import compare_view
import pandas as pd

# The five categories of the similarity score, in the table's order: the key in the `gap_*` columns, then the name
# shown. What each holds is in CATEGORY_NOTES (the stats themselves are listed in transform/similarity.py).
CATEGORIES = (
    ("scoring", "Scoring"),
    ("shot_share", "Shot share"),
    ("shot_volume", "Shot volume"),
    ("physical", "Physical"),
    ("usage", "Usage"),
)
CATEGORY_NOTES = {
    "Scoring": (
        "goals, assists, points, shots and shooting % per 60, and the player's own attempts, shots and goals per 60"
    ),
    "Shot share": "Corsi %, Fenwick %, shots % and goals % at 5v5, plain and relative to his team",
    "Shot volume": "attempts, unblocked attempts, shots and goals for and against per 60 while he is on the ice at 5v5",
    "Physical": "hits, blocks, takeaways and giveaways per 60",
    "Usage": "time on ice per game",
}
MODE_LABELS = {"same_season": "Same season", "all_seasons": "All seasons"}
DEFAULT_MODE = "same_season"
# The similarity score (0 to 100) is written in a color: red up to 30, amber above 30 up to 60, green above 60. Inside a
# band the shade moves from the first color to the second as the score rises. Each shade keeps enough contrast on both a
# dark and a white page, so the score reads on either theme.
BANDS = (
    (0, 30, (190, 30, 45), (226, 74, 40)),
    (30, 60, (190, 100, 0), (208, 130, 0)),
    (60, 100, (92, 152, 30), (24, 140, 74)),
)
# Skaters of a finished season need at least this many minutes of 5v5 ice time to have similarity entries (the pool).
POOL_MINUTES = 600
# The season in progress has no such minimum, so a skater with less than the same share of the pool's minutes as the
# share of the season played is marked as a small sample: his percentiles rest on too little play to trust. A season of
# 28 games out of 84 is a third of it, so the line is a third of 600 minutes, 200, and it rises with every game.
SEASON_GAMES = 84  # regular-season games per team from 2026-27
EARLIER_SEASON_GAMES = 82
SMALL_SAMPLE_NOTE = "small sample"
MINUTES_COLUMN = "5v5 min"
NOTE_COLUMN = "Note"


def mode_label(mode):
    """The name of a similarity mode for the page; a mode the page does not know is shown as its own words."""
    size = compare_view.window_size(mode)
    if size is not None:
        return f"Last {size} seasons"
    return MODE_LABELS.get(mode, mode.replace("_", " ").capitalize())


def mode_options(similarity):
    """The modes the similarity table has, the default first. The page lists whatever the table holds, so a new mode
    (say the last three seasons) needs only a rebuilt table."""
    modes = sorted(similarity["mode"].unique(), key=lambda mode: (mode != DEFAULT_MODE, mode))
    return {mode: mode_label(mode) for mode in modes}


def season_games(season):
    """Regular-season games per team: 84 from 2026-27, 82 before."""
    return SEASON_GAMES if season >= 2026 else EARLIER_SEASON_GAMES


def small_sample_minutes(season, teams):
    """The minutes of 5v5 under which a skater of `season` is a small sample: the pool's minutes times the share of the
    season played, taken from the most games any team has played (`teams` is that season's team table). A finished
    season gives the pool's own minimum, which nobody in it is under."""
    length = season_games(season)
    played = min(int(teams["games_played"].max()), length)
    return POOL_MINUTES * played / length


def is_small_sample(minutes, below):
    """True when a skater's 5v5 minutes are known and under `below`."""
    return minutes is not None and not pd.isna(minutes) and minutes < below


def minutes_by_player(percentiles):
    """{player_id: minutes of 5v5} from a percentile table (it has one row per player and stat)."""
    players = compare_view.one_per_player(percentiles)
    return dict(zip(players["player_id"].astype(int), players["minutes_5v5"], strict=True))


def minutes_lookup(percentiles_by_season):
    """{(season, player_id): minutes of 5v5} from {season: percentile table}, for the minutes column of the matches."""
    return {
        (int(season), player_id): minutes
        for season, percentiles in percentiles_by_season.items()
        for player_id, minutes in minutes_by_player(percentiles).items()
    }


def pool_minimum(percentiles):
    """The fewest minutes of 5v5 of any skater in the ranking pool, or None when the pool is empty. Below POOL_MINUTES
    it means the season is in progress and has no minimum."""
    pool = percentiles.loc[percentiles["in_pool"], "minutes_5v5"]
    return None if pool.empty else float(pool.min())


def window_seasons(seasons, last, size):
    """The seasons a window of `size` seasons ending at `last` adds together, oldest first."""
    return sorted(season for season in seasons if season <= last)[-size:]


def player_options(percentiles, similarity, season, mode=None, small_below=0):
    """{player_id: "Name (TEAMS, position)"} for the picker: the players of that season's percentile table who have
    entries in the similarity table (in `mode`, any mode when None). A player below the ranking pool's minimum has
    none, so he is not listed. A skater under `small_below` minutes (the season in progress) is marked as a small
    sample."""
    chosen = similarity["season"] == season
    if mode is not None:
        chosen &= similarity["mode"] == mode
    entered = set(similarity.loc[chosen, "player_id"])
    minutes = minutes_by_player(percentiles)
    return {
        player_id: label + (f" [{SMALL_SAMPLE_NOTE}]" if is_small_sample(minutes.get(player_id), small_below) else "")
        for player_id, label in compare_view.player_options(percentiles).items()
        if player_id in entered
    }


def season_player_options(options_by_season, season_label):
    """{(season, player_id): "Name (TEAMS, position) - 2023-24"} for the picker of the all-seasons mode: every player of
    every season that has entries, by name and then season, so a player who left the league can be picked too.
    `options_by_season` is {season: the player_options of that season}."""
    rows = sorted(
        (label, season, player_id)
        for season, options in options_by_season.items()
        for player_id, label in options.items()
    )
    return {(season, player_id): f"{label} - {season_label(season)}" for label, season, player_id in rows}


def matches(similarity, season, player_id, mode):
    """The closest players to one player-season in one mode, rank 1 (the closest) first."""
    chosen = similarity[
        (similarity["season"] == season) & (similarity["player_id"] == player_id) & (similarity["mode"] == mode)
    ]
    return chosen.sort_values("rank", kind="stable").reset_index(drop=True)


def display_table(found, season_label, minutes=None, small_below=None):
    """The table the page shows: rank (as the index), the match's name, season, team and position, the similarity
    score and the gap in each category (smaller is more alike; empty when a category could not be compared).
    `minutes` ({(season, player_id): minutes of 5v5}, see minutes_lookup) adds the match's 5v5 minutes after his
    position, and a Note column at the end when some match is a small sample: under the minutes `small_below` gives
    for the match's season ({season: minutes}; a season it does not list has no small samples)."""
    columns = {
        "Rank": found["rank"].to_numpy(),
        "Player": found["other_name"].to_numpy(),
        "Season": [season_label(season) for season in found["other_season"]],
        "Team": found["other_team"].to_numpy(),
        "Pos": found["other_position"].to_numpy(),
    }
    played = None
    if minutes is not None:
        played = [
            minutes.get((int(season), int(player_id)))
            for season, player_id in zip(found["other_season"], found["other_player_id"], strict=True)
        ]
        columns[MINUTES_COLUMN] = [float("nan") if value is None else value for value in played]
    columns["Similarity"] = found["similarity"].to_numpy()
    columns.update({label: found[f"gap_{key}"].to_numpy() for key, label in CATEGORIES})
    if played is not None:
        limits = small_below or {}
        small = [
            is_small_sample(value, limits.get(int(season), 0))
            for value, season in zip(played, found["other_season"], strict=True)
        ]
        if any(small):
            columns[NOTE_COLUMN] = [SMALL_SAMPLE_NOTE if flag else "" for flag in small]
    return pd.DataFrame(columns).set_index("Rank")


def similarity_style(value):
    """The CSS for one similarity score: bold text in the color of its band, shaded by where it falls in the band."""
    if value is None or pd.isna(value):
        return ""
    value = min(max(float(value), 0.0), 100.0)
    low, high, start, end = next(band for band in BANDS if value <= band[1])
    share = (value - low) / (high - low)
    red, green, blue = (round(a + (b - a) * share) for a, b in zip(start, end, strict=True))
    return f"color: rgb({red}, {green}, {blue}); font-weight: 700"


def styled(table):
    """The table with the similarity score colored and every number to one decimal (an empty gap shown as a dash).
    Colored by hand: pandas' own gradient needs matplotlib, which the deployed app does not install."""
    numbers = ["Similarity", *(label for _, label in CATEGORIES)]
    formats = dict.fromkeys(numbers, "{:.1f}")
    if MINUTES_COLUMN in table.columns:
        formats[MINUTES_COLUMN] = "{:.0f}"
    return table.style.map(similarity_style, subset=["Similarity"]).format(formats, na_rep="-")


def chosen_match(found, rows):
    """The match the visitor clicked in the table, or None. `rows` are the clicked row positions Streamlit reports;
    a stale position (the table changed since the click) counts as no choice."""
    if len(rows) != 1 or not 0 <= rows[0] < len(found):
        return None
    row = found.iloc[rows[0]]
    return {"season": int(row["other_season"]), "player_id": int(row["other_player_id"]), "name": row["other_name"]}
