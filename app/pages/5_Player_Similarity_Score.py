"""Player Similarity Score page: the skaters whose season looks most like the chosen player's, by percentile
profile. Clicking a match offers a button that opens that pair in Player Comparison."""

import compare_view
import loaders
import similar_view
import streamlit as st
from shared import settings

ROW_HEIGHT = 35  # pixels of one table row in st.dataframe

st.set_page_config(page_title="Player Similarity Score - NHL Analytics", layout="wide")
st.title("Player Similarity Score")
st.caption(
    "Pick a skater and see the 15 players whose season looks most like his. Each stat is turned into a percentile "
    "among forwards (or among defensemen) in its season, and two players are alike when their percentiles are close "
    "across five categories that count equally."
)

similarity = loaders.load_similarity()
modes = similar_view.mode_options(similarity)

season_column, player_column, mode_column = st.columns([1, 3, 3])
# The mode is made first because it decides the season (a window ends at the latest season) and who can be picked.
mode = mode_column.radio("Look for matches in", list(modes), format_func=modes.get, horizontal=True, key="mode")
size = compare_view.window_size(mode)
every_season = mode == "all_seasons"


def small_below(each):
    """The minutes of 5v5 under which a skater of that season is not in the pool (it grows as the season is played):
    the table's own minimum, or one worked out from the games played for a table that does not carry it."""
    return compare_view.pool_line(
        loaders.load_percentiles(each), similar_view.small_sample_minutes(each, loaders.load_teams(each))
    )


season = season_column.selectbox(
    "Season",
    settings.SEASONS,
    format_func=settings.season_label,
    key="season",
    disabled=size is not None or every_season,
)
if size is not None:
    # The window table says which season it ends at (the last full season while the current one is in progress).
    window_percentiles = loaders.load_window_percentiles(size)
    season = int(window_percentiles["season"].iloc[0])
    in_window = similar_view.window_seasons(settings.SEASONS, season, size)
    window_text = f"{settings.season_label(in_window[0])} to {settings.season_label(in_window[-1])}"
# A window lists everyone in the window's table, whichever seasons he played. The all-seasons mode lists every player of
# every season (so a player who has left the league can be picked); a single season lists that season's players.
if every_season:
    by_season = {
        each: similar_view.player_options(loaders.load_percentiles(each), similarity, each, mode, small_below(each))
        for each in settings.SEASONS
    }
    options = similar_view.season_player_options(by_season, settings.season_label)
else:
    names = loaders.load_percentiles(season) if size is None else window_percentiles
    options = similar_view.player_options(names, similarity, season, mode, small_below(season) if size is None else 0)
chosen = player_column.selectbox(
    "Player", list(options), format_func=options.get, index=None, placeholder="Type a name", key="player"
)
if every_season and chosen is not None:
    season, player = chosen
else:
    player = chosen
if every_season:
    st.caption(
        f"Every skater of every season is listed, each season on its own, so you can start from any player and "
        f"year, including players no longer in the league. A finished season needs {similar_view.POOL_MINUTES} "
        "minutes of 5v5 ice time per skater; the season in progress needs a share of that, growing with each game."
    )
elif size is None:
    if small_below(season) < similar_view.POOL_MINUTES:
        st.caption(
            f"This season is still in progress, so the minimum is the same share of {similar_view.POOL_MINUTES} "
            f"minutes of 5v5 ice time as of the season played: {small_below(season):.0f} now, rising with every game. "
            "Skaters under it are not listed, because their percentiles rest on too little play to compare."
        )
    else:
        st.caption(
            f"Only skaters with at least {similar_view.POOL_MINUTES} minutes of 5v5 ice time in a season are listed: "
            "with less, their percentiles rest on too little play to compare."
        )
else:
    st.caption(
        f"Each skater's last {size} seasons ({window_text}) are added together and ranked as one. Only skaters with "
        f"at least {similar_view.POOL_MINUTES} minutes of 5v5 ice time over those seasons are listed. Giveaways and "
        "takeaways are left out because the NHL's counts of them changed sharply between seasons."
    )

if player is None:
    st.info("Choose a player to see his closest matches.")
    st.stop()

found = similar_view.matches(similarity, season, player, mode)
if found.empty:
    st.warning("No matches were found for this player.")
    st.stop()

pool_name = compare_view.POSITION_GROUP_NAMES[found["position_group"].iloc[0]]
if size is not None:
    st.subheader(f"The {pool_name} most like {found['name'].iloc[0]} over the last {size} seasons")
elif mode == "same_season":
    st.subheader(f"The {pool_name} most like {found['name'].iloc[0]} in {settings.season_label(season)}")
else:
    st.subheader(f"The {pool_name} most like {found['name'].iloc[0]} ({settings.season_label(season)}) in any season")
    st.caption(
        "Percentiles are ranks within each season, so a match from another season is someone who ranked the same way "
        "in his own year. A player's own other seasons are never matches."
    )

if size is None:
    played = {int(each): loaders.load_percentiles(int(each)) for each in found["other_season"].unique()}
else:
    played = {season: window_percentiles}
limits = {int(each): small_below(int(each)) for each in found["other_season"].unique()} if size is None else None
table = similar_view.display_table(
    found,
    settings.season_label if size is None else lambda _: window_text,
    similar_view.minutes_lookup(played),
    limits,
)
if size is None:
    event = st.dataframe(
        similar_view.styled(table),
        height=ROW_HEIGHT * (len(table) + 1) + 2,
        on_select="rerun",
        selection_mode="single-row",
        key="matches",
    )
else:
    st.dataframe(similar_view.styled(table), height=ROW_HEIGHT * (len(table) + 1) + 2)
if similar_view.NOTE_COLUMN in table.columns:
    about = min((limit for limit in limits.values() if limit < similar_view.POOL_MINUTES), default=0)
    st.caption(
        f"**Small sample**: too few minutes of 5v5 ice time so far for the season in progress (about {about:.0f} now, "
        f"a share of the {similar_view.POOL_MINUTES} a finished season needs, growing with each game), so that "
        "player's percentiles, and the match, are less reliable."
    )
st.caption(
    "**Similarity** is 100 minus the average gap between the two players' percentiles across five categories, so 100 "
    "is identical and 90 means about 10 percentile points apart. The five columns after it are the gap in each "
    "category: smaller means more alike. **TOT** is a player who changed teams that season."
)

if size is None:  # comparing over a window of seasons is not built yet
    match = similar_view.chosen_match(found, event.selection.rows)
    if match is None:
        st.caption("Click a row to compare that player with " + found["name"].iloc[0] + ".")
    elif st.button(f"Compare {found['name'].iloc[0]} with {match['name']}", type="primary", key="compare"):
        # The Player Comparison page reads these keys for its two pickers, so it opens with both players chosen.
        st.session_state.update(
            {"season_a": season, "player_a": player, "season_b": match["season"], "player_b": match["player_id"]}
        )
        st.switch_page("pages/4_Player_Comparison.py")
with st.expander("What the five categories are"):
    for label, note in similar_view.CATEGORY_NOTES.items():
        st.markdown(f"- **{label}**: {note}")
