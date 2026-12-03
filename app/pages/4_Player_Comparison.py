"""Player Comparison page: two skaters side by side, each stat a percentile among his position group that season."""

import compare_chart
import compare_view
import loaders
import streamlit as st
from shared import settings

ROW_HEIGHT = 35  # pixels of one table row in st.dataframe

st.set_page_config(page_title="Player Comparison - NHL Analytics", layout="wide")
st.title("Player Comparison")
st.caption(
    "Pick two skaters of the same position group. Each stat is a percentile: how the player ranks among forwards (or "
    "among defensemen) in his season, where 100 is the best and 50 the middle. Each player has his own season (or "
    "the last few seasons added together), so you can compare two players in one season, or one player in two "
    "different seasons."
)


def periods():
    """What a player can be shown over: each season, then each window of seasons that has been built."""
    return [*settings.SEASONS, *(f"window_{size}" for size in loaders.window_sizes())]


def percentiles_of(period):
    size = compare_view.window_size(period)
    return loaders.load_percentiles(period) if size is None else loaders.load_window_percentiles(size)


def period_name(period):
    return compare_view.period_label(period, settings.season_label)


def pick(title, key, position_group=None):
    """One player's pickers: a season or window, then a player of it (type to search). Returns the period, its
    percentile table and the player's id, which is None until one is chosen."""
    st.subheader(title)
    season = st.selectbox("Season", periods(), format_func=period_name, key=f"season_{key}")
    table = percentiles_of(season)
    options = compare_view.player_options(table, position_group)
    player = st.selectbox(
        "Player", list(options), format_func=options.get, index=None, placeholder="Type a name", key=f"player_{key}"
    )
    return season, table, player


def name_of(table, player_id):
    return compare_view.one_per_player(table).set_index("player_id").loc[player_id, "name"]


left, right = st.columns(2)
with left:
    season_a, table_a, player_a = pick("First player", "a")
group = compare_view.position_group_of(table_a, player_a) if player_a is not None else None
with right:
    season_b, table_b, player_b = pick("Second player", "b", group)
if group is not None:
    st.caption(f"The second player's list only has {compare_view.POSITION_GROUP_NAMES[group]}, like the first.")

if player_a is None or player_b is None:
    st.info("Choose a player on each side to see the comparison.")
    st.stop()
if (player_a, season_a) == (player_b, season_b):
    st.warning("Choose two different players, or the same player in two different seasons.")
    st.stop()

label_a = f"{name_of(table_a, player_a)} ({period_name(season_a)})"
label_b = f"{name_of(table_b, player_b)} ({period_name(season_b)})"
label_a, label_b = compare_view.distinct_labels(label_a, label_b)
frame = compare_view.comparison(table_a, player_a, label_a, table_b, player_b, label_b)

outside = compare_view.players_outside_pool(frame)
if outside:
    # Each side's own minimum: a season in progress asks for a share of a full season's minutes, which grows weekly.
    minimums = {label_a: compare_view.pool_line(table_a), label_b: compare_view.pool_line(table_b)}
    named = [f"{player} (under {minimums[player]:.0f} minutes of 5v5)" for player in outside]
    st.warning(
        f"{' and '.join(named)}: little ice time in the period shown. His percentiles are pulled toward the average "
        "for his position, then ranked against players who played more, so they swing less than his raw numbers, but "
        "they still rest on little play."
    )
if compare_view.window_size(season_a) is not None or compare_view.window_size(season_b) is not None:
    st.caption(
        "Over several seasons a player's counts are added together and the rates worked out from the sums, then ranked "
        "against the other players' sums. Giveaways and takeaways are not shown for them: the NHL's counts of those "
        "changed sharply between seasons, so adding seasons together would not be fair."
    )

st.altair_chart(compare_chart.paired_dots(frame, label_a, label_b, compare_view.POSITION_GROUP_NAMES[group]))
st.caption(
    "Right is better. Where fewer is better (shot attempts against, goals against, giveaways) the percentile is "
    "flipped, so a dot far to the right still means better. A missing dot means no value for that stat, for example "
    "a player with no shots. Hover over a dot for the exact value."
)

st.subheader("The numbers")
numbers = compare_view.side_by_side(frame, label_a, label_b)
# Fixed decimals (percentiles to one, values to two), so a column does not mix 11 with 10.1; a missing value is a dash.
formats = {column: "{:.1f}" if column[1] == "Percentile" else "{:.2f}" for column in numbers.columns}
# Sized to its content: two header rows plus one row per stat, so no empty strip is left under the table.
st.dataframe(numbers.style.format(formats, na_rep="-"), height=ROW_HEIGHT * (len(numbers) + 2) + 2)
