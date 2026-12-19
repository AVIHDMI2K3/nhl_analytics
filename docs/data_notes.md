# Data notes: known issues, and how each is handled

A record of where our numbers can differ from the NHL's, and why. Numbers are from the
2023-24, 2024-25 and 2025-26 seasons as built so far (named 2023, 2024, 2025 in the code) and
should be refreshed when the data is rebuilt. Anything marked "cause not found" has been looked
at and not explained. 2022-23 and 2021-22 (named 2022 and 2021 in the code) were added later; the numbers in the other
sections do not include them, and where they differ they have their own sections, "The 2022-23 season" and
"The 2021-22 season". Blocks, the last second of a game and shift rows in a shootout period were changed in
December 2026 and apply to all seasons; the sections below say where.

## Where the data comes from

All of it is the NHL's own web services, which are not officially documented and could change:
the schedule, play-by-play, boxscore, season start date and season length come from `api-web.nhle.com`; the shift charts and the
season time-on-ice totals used for checking come from `api.nhle.com/stats`. Our checks compare
our numbers with the boxscore and the season totals. Agreement shows we reproduce the NHL's own
figures. It does not by itself show that those figures are right, and we do not know how the
NHL computes its boxscore fields from its other data.

**The boxscore was compared with the NHL's official event summary pages** (nhl.com
`htmlreports`, `ES` pages) for 60 random games, 20 per season, with
`scripts/compare_boxscore_to_nhl.py`: 2,160 player-games and 21,600 values (goals, assists,
plus/minus, penalty minutes, shots, hits, giveaways, takeaways, blocked shots, time on ice).
All matched except two penalty-minute values, where the boxscore had 10 more than the official
page (game 2024020913 player 8475231: 20 against 10; game 2023020130 player 8479325: 15 against
5). Both sources probably come from the same NHL database. Simple totals are therefore taken from
the boxscore; stats that depend on who was on the ice are calculated by us.

## Games without API shifts

**57 games in 2024-25 have no shift data from the NHL's API** (game ids 2024021235 to 2024021291,
`shift_status` = `none_from_nhl`). Without shifts there is no time on ice and no record of who was
on the ice, and the 2024-25 on-ice numbers were about 4.4% below Natural Stat Trick's (6,963 of
159,107 team minutes, which is 57 games of about 122 team-minutes).

**They are filled from the NHL's HTML time-on-ice reports** (`nhl.com/scores/htmlreports`, the `TH`
and `TV` pages, the source Natural Stat Trick uses). `scripts/compare_html_shifts.py` compared the reports
with the API shifts on four games that have both: every shift had the same start and end second
(715, 738, 752 and 724 shifts). `scripts/fill_missing_shifts.py` reads the 57 games, matches players to
ids by jersey number through the boxscore, and checks that each player's total shift time is within
2 seconds of the boxscore's time on ice (all 57 games passed, 43,224 shifts). It adds the shifts to
`shifts.parquet`, sets the games' `shift_status` to `ok` and `shift_source` to `html_report`, and
keeps the first version of the files as `.bak`. The HTML reports have no shift id, so `shift_id` is empty
for these rows. After the fill, on-ice counts for the 57 games agree with `situationCode` like the rest
(99.39% of events in the season), plus/minus matches the boxscore for 99.96% of skater-games, and
all-situations league Corsi for matches Natural Stat Trick's 777,260 with 777,259. The staging step replaces
`games.parquet` and `shifts.parquet`, so run the fill again after re-staging a season. A game with no shifts
from either source would be left out of every table built from stints; the advanced tables carry both
`games_played` and `games_included` so the app can show them side by side.

**158 games of 2026-27 (through 15 December) also have no API shifts**, in three blocks of consecutive game ids
(2026020154 to 2026020203, 2026020299 to 2026020358 and 2026020448 to 2026020495), which looks like the NHL's shift
service missing whole dates. Asking again (`ingest_season.py --recheck-empty`) returned nothing new. The HTML fill
handled all 158 (117,762 shifts, every game within 2 seconds of the boxscore). The weekly update runs the fill every
time and stops if any game cannot be filled. On the same day `fill_missing_shifts.py --season 2026 --repair` found no
player with short API shifts.

**One game's shift chart held another game's shifts.** The chart for 2025020565 (NJD-BUF) also
had the shifts of SJS-VGK, 667 rows. Shifts by a team that is not in the game are removed.

## Time on ice

- **Shift rows are noisy** (exact copies, corrupted rows, rows that overlap). Cleaning keeps
  rows in shift-number order and drops any that overlap one already kept; the one exception is a
  goalie row that lasts a whole period, whose stretches no kept goalie row of the team covers are
  kept (see Shots and blocks). Total time on ice from our cleaned shifts against the NHL's
  season total (`scripts/check_reference_toi.py`): 2025: 818 of 940 skaters exact, 848 within 2 s, 41
  off by 3-10 s, 48 by 11-60 s, 3 by more than 60 s. 2023: 744 of 924 exact, 802 within 2 s, 52, 64 and
  6. Games played are equal for every skater. We never have fewer shifts than the NHL; 101 skaters (2025)
  and 177 (2023) have more, and for most of them (82 and 132) none of the extra shifts is flagged as
  conflicting. Merging overlapping shifts into one stretch gives the same exact counts, and where we
  differ we are almost always higher (2025: 86 higher, 6 lower). Cause not found. By strength
  (`scripts/check_base_tables.py`), skaters more than 60 s off: 2025: 28 even strength, 14 power play,
  10 shorthanded; 2023: 75, 45 and 28. 2024 has not been rechecked here since its 57 games were filled.
- **The season totals table (from the boxscore) matches the NHL's report exactly** for all skaters:
  924 (2023), 920 (2024) and 940 (2025) skaters, with the same games played and the same total time on
  ice, in total and per player (`scripts/check_season_totals.py`). That is a different number from the
  shift-based time above, which is what the advanced stats use.
- **By strength**, even-strength time is 0.02-0.04% below the NHL's, and power-play and
  shorthanded time is 0.17-0.26% above it (2025 and 2023; 2024 is not comparable because the
  NHL's totals included the 57 games with no API shifts, which are now filled). Cause not found. Strength comes from the skaters on
  the ice, with one fewer for a team whose goalie is off the ice, and short blips of 2 seconds or
  less are smoothed.
- **Strength at events.** Power-play goals match the boxscore for 99.96-99.98% of player-games.
- **Shift rows in a shootout period are not real.** A shootout has no shifts, but the shift chart sometimes holds a few
  rows in period 5 of a game that ended in one: 3 rows in game 2021020972 (each 4199 to 5100 seconds, which made a stint
  of 901 seconds with one skater against none), 2 rows in 2 games of 2024 and 1 row in 2025; none in 2022, 2023 or 2026.
  The on-ice step drops them (`without_shootout_shifts` in `onice.py`), only for a game whose last period was a shootout,
  so a playoff game's later overtimes would be kept. Found 2026-12-09; 2021, 2024 and 2025 were rebuilt. The HTML
  report parser already ignores shootout periods.

## Plus/minus

Our plus/minus, derived from goals by strength, matches the boxscore for 99.89% (2023), 99.96%
(2024) and 99.93% (2025) of player-games; the rest are off by exactly one (2023: 32 below and 22
above, 2024: 12 and 6, 2025: 16 and 15). Power-play-goal status differed from the boxscore for 17, 11
and 10 player-games in the three seasons (counted before the goalie fill, not repeated). Cause not found. Displayed plus/minus comes from the boxscore (the season totals table).

## Shots and blocks

- **Teammate blocks.** In 7.5% to 8.9% of blocked shots (3,363 in 2023, 3,716 in 2024, 3,617 in
  2025) the NHL lists a blocker on the shooter's own team. We count the attempt for the shooter's
  team and give nobody a block, and the boxscore does not credit these either. Whether the attempt belongs to the shooter's team is to
  be checked against Natural Stat Trick in Phase 5. Checked: our Corsi totals match NST's within 0.04%, so NST counts these attempts for the shooter's team as we do.
- **Blocked shots** match the boxscore for 100.00% of player-games in 2021 to 2025 since the blocker fix of December
  2026. Before it they were 11-34 below the boxscore per season (99.93-99.98%; 2022 was 98.05%, 948 short), always
  because the blocker was in neither team's on-ice list (his shift ends at the second of the block), and a blocker in
  neither list was not credited. Now `blocker_is_teammate` is decided first by the on-ice lists and, for a blocker in
  neither, by his boxscore team: on the opposing team the block is credited, on the shooter's team it is not.
  Blockers whose team is not known (no boxscore row for the game) stay uncredited: 0 in 2021 to 2023, 12 in 2024, 13 in
  2025, 3 so far in 2026; not looked at. 2026 has no NHL report to check against.
- **The last second of a game.** The last stint of each game ends at 3600 (regulation) or at the last second of
  overtime, and an attempt stamped on that second used to fall in no stint (13 attempts in 2022, 14 in 2021, none in
  2023 to 2026). `StintIndex.at` now accepts the end second of the last stint of a period or game, so they are
  counted (0 attempts and 0 events outside every stint in every season). The on-ice lists stored inside `shot_attempts`
  stay empty for those few attempts (13 in 2022, 14 in 2021), so stint against on-ice skaters at each attempt is 99.99%
  in those two seasons; the base tables are not affected.
- **A goalie as shooter** (12 in 2023, 18 in 2024, 35 in 2025). The attempt counts for the team
  and the skaters on the ice, and the goalie gets no row in the skater table. Probably a goalie
  shooting at an empty net, not yet verified. The cases are in the report's `cases`.
- **Shooter not on the ice by our shifts** (304, 142 and 128 attempts). In 2025, 125 of the 128
  are at the exact second a shift of his starts or ends. The shot is credited to him. The cases are in the
  report's `cases`.
- **Left out of attempts:** shootouts, penalty shots (in 2025 our goals are 6 below the
  boxscore, the number of penalty-shot goals we leave out) and two `failed-shot-attempt` events
  in 2025, whose meaning is not known. The two outside shootouts in 2022 (and the two seen in 2023, of 13 events; the
  rest were not listed) have the penalty-shot code (see "The 2022-23 season"), which suggests a penalty shot where no
  shot was taken.

## Other counting stats

- Assists, hits, giveaways and takeaways match the boxscore for every player-game, and faceoff
  percentage matches within 0.1 point.
- **Faceoffs** (`player_season_faceoffs`) are counted from the faceoff events with the strength from the
  situation code and the loser's zone flipped from the event's. Faceoff counts match the NHL's skater
  faceoff report for every skater in all three seasons (924, 920 and 940 skaters; 148,376, 148,592 and
  146,992 faceoffs) in total, by strength (even strength, power play, shorthanded) and by zone, and so do
  the win percentages to 0.1 point. Power-play and shorthanded faceoffs are the same total in each season
  (every faceoff has one skater on each side), as are offensive and defensive zone.
- **Giveaways and takeaways are not comparable across seasons.** Skaters' giveaways in the
  boxscore were 19,192 in 2023, 36,824 in 2024 and 39,180 in 2025, and takeaways were 18,298,
  12,065 and 12,099. That is too large a change to be play, so it is probably a change in how
  the NHL records them (not verified). 2022-23 had 21,479 giveaways and 19,262 takeaways, close to 2023-24, so the
  change falls between 2023-24 and 2024-25.
- **Penalty minutes** differ from the boxscore for 16, 10 and 4 player-games, always by exactly
  10 minutes too few. Cause not found. The boxscore-against-official comparison found two cases where
  the boxscore has 10 more than the official page, so the boxscore may overcount some penalty
  minutes; our events were not yet checked against those two cases. A bench penalty has no
  penalized player and counts for nobody.

## Team basic stats

The team table (`team_season_basic`) takes the record and goals from the final scores in the games
table and the rest from the boxscore. Checked in all three seasons: wins equal losses plus overtime
losses, goals for equal goals against, points equal 2 x wins + overtime losses, and shots for equal
shots against. The standings agree with the NHL's final standings for the two seasons we could
check from memory (2023-24 and 2024-25).

- **Goals.** Final scores count a shootout-winning goal as one goal for the winner. After taking
  those off, the final scores are 8,086, 7,901 and 8,086 goals in the three seasons against 8,085,
  7,898 and 8,086 goals by skaters in the boxscore. Cause of the gaps of 1 and 3 not found.
- **Shots against** are the opponent skaters' shots on goal, so they include shots on an empty net.
  The goalies' own shots against in the boxscore are lower, by 9 to 25 per team in 2025-26. The
  NHL's play-by-play names the goalie in net on every shot and goal, and names none when the net was
  empty. Checked in 2025-26 (`scripts/diagnose_shots_against_gap.py`, 2,624 team-games):
  skaters' shots minus goalies' shots against equals the play-by-play's empty-net shots in 99.4% of
  team-games (492 against 508 in total). The boxscore itself is about 0.05% below the play-by-play:
  skaters' shots 73,022 against 73,062 events, goalies' shots against 72,530 against 72,554 events
  that name a goalie (24 goalie-games, each exactly one shot lower in the boxscore).
  **Cause (found, `scripts/diagnose_boxscore_vs_pbp.py`, 2025-26): a goal with no shot type.** All 30
  skater-games and all 24 goalie-games that differ have a goal event with no `shotType` in the
  play-by-play; none of the games that agree do. In each the boxscore is exactly one shot lower.
  The other features (a second shot within 2 s, overtime, the last seconds of a period) are in only a
  minority of the differing games (at most 13% of skater-games, 42% of goalie-games), so they cannot be
  the cause; no shot has missing coordinates and no goalie shot is involved. The 6 skater-games without a goalie-game are
  empty-net goals (checked: 24 of the 30 no-type goals name a goalie, 6 are on an empty net). Confirmed by `scripts/check_goal_shot_type_and_goalie_rows.py`: all 30 skater-games
  with such a goal are exactly one shot below the play-by-play and the other 47,201 match; for 9 of the 30 scorers
  the boxscore shows more goals than shots on goal. So the boxscore leaves out a goal that has no shot type from
  shots on goal. Our own shot counts use every goal as a shot on goal, so they are 30 above the boxscore in 2025-26.
  **Shift timing is not the cause of the boxscore gap.** Our shifts show 521 empty-net shots against
  508 in the play-by-play; the 13 extra are shots where the play-by-play names a goalie but our shifts
  show him off the ice. Verified: 72,541 of 72,554 shots (100.0%) have the named goalie on the ice in
  our stints. The 13 are in 4 games (2025020544, 2025021031, 2025021204, 2025021215) and every one falls
  inside a raw goalie row that runs for a whole period (2400-3600 or 3600-3900) and that cleaning
  dropped (why is not yet known). **Fix (in use):** `clean_shifts` keeps the stretches of a dropped period-long goalie row
  that no kept goalie row of the team covers (`fill_goalie_gaps` in `onice.py`, marked as conflicting).
  Original code against the fix, 2025: the named goalie is on the ice for 72,554 of 72,554 shots (72,541
  before); disagreements with the situationCode 2,449 (2,545); skaters more than 60 s off the NHL's time
  on ice, 28 (45) at even strength, 14 (22) on the power play, 10 (19) shorthanded; even strength -0.02%
  (-0.03%), power play and shorthanded +0.17% (+0.20%). Plus/minus, goals and shots per player-game did not
  change. 2023: skaters more than 60 s off 75 (99), 45 (68), 28 (46); power play +0.26% (+0.28%),
  shorthanded +0.26% (+0.30%). Unexplained: 503 of the 508 empty-net shots sit exactly on the first or
  last second of a kept goalie row. The 13 shots are in games 2025020544, 2025021031, 2025021204 and
  2025021215; the fill does not tell a missing goalie row from a real pull, so it could cover a pull in
  a period where a whole-period row was dropped (no sign of it in the numbers). The team-level gaps seen with
  a per-team comparison (exact for 17 of 32 teams, 1 to 4 off for the rest) are these small
  differences adding up.
- **Power-play goals.** Skaters' power-play goals exceed the goalies' power-play goals against by
  7, 9 and 8 over the three seasons. The cause is goals scored into an empty net, which are charged
  to no goalie (see "Power play and shorthanded").

## Power play and shorthanded

`player_season_special_teams` takes the strength of each goal and shot from the NHL's `situationCode` on
the event (every game) and time on ice and on-ice goals from our shifts (every game has shifts since the 57
games of 2024 were filled from the HTML reports, see "Games without API shifts"). Checked with `scripts/check_player_special_teams.py` against the NHL's skater
power-play and penalty-kill reports, and with `scripts/diagnose_special_teams_goals.py` against the
goalies' boxscore numbers game by game.

- **Why the code for goals and shots.** Strength from the shifts is wrong for a few goals a season: in
  seven goals we inspected (`scripts/inspect_goal_strength.py`) the shifts showed an extra or missing
  skater at the goal's second (overtime line changes, a 7th skater in one game), or put the goal on the
  wrong side of a penalty expiring at that second (the NHL counts the power play from the penalty clock,
  not from who is on the ice yet), or showed six real skaters for a team that had pulled its goalie. The
  code was right in all seven. Over all goals with a goalie in net the code agrees with the goalies'
  boxscore numbers in every team-game for power-play goals (2,624, 2,510 and 2,624 team-games) and in all
  but 0, 1 and 2 for shorthanded goals (the remaining ones are penalty-shot goals, see below); the shifts
  were off in 16, 12 and 10 power-play team-games and 4, 2 and 3 shorthanded ones.
- **Against the NHL's player reports** (strength from the code): power-play goals, assists, primary and
  secondary assists and points match for every skater in all three seasons (924, 920 and 940), including
  2024 because the code does not need shifts; shorthanded assists match for every skater, and so do
  shorthanded goals and points once the penalty-shot goals are added (see below). Shots on goal match for 99% of skaters on the power play
  (916 of 924, 915 of 920, 935 of 940) and 98-99% shorthanded. Totals are equal or within a few.
  Strength from the shifts was exact for only 91-97% (and, before the 57 games were filled, not for skaters in them).
- **Boxscore power-play goals** match the NHL's skater report for every skater in all three seasons.
- **Goalies' numbers leave out empty-net goals.** A goal into an empty net is charged to no goalie, but
  the NHL's skater reports and the boxscore's skater goals count it. This is the cause of the skaters'
  power-play goals exceeding the goalies' power-play goals against by 7, 9 and 8 (see "Team basic stats"),
  and of 26, 28 and 27 shorthanded goals a season that no goalie has.
- **Time on ice by strength per skater** comes from the shifts and matches the NHL exactly for only part of
  the skaters (power play 322 of 924, shorthanded 363 of 924 in 2023; 519 and 588 of 940 in 2025), with
  gaps up to about 160 s. In total ours is 0.2-0.3% high (see "Time on ice"). Cause not found.
- **On-ice goals for and against** (`gf`, `ga`): the skaters credited come from the shifts, but the state
  (power play, shorthanded, even strength) each goal and shot is counted under now comes from the situation
  code (`base_tables.py`; the shift state is still used for seconds). This changed 0.1-0.2% of attempts
  (266, 180 and 173 in 2023-2025). Compared as whole goals with the NHL's (per 60 x its seconds / 3600) by
  `scripts/diagnose_on_ice_membership.py`, for skaters with time on ice (in 2024 only the 260 with shift
  data in every game): power-play goals for match for 849 of 849 (2023), 194 of 194 (2024) and 833 of 835
  (2025); penalty-kill goals against for 781 of 788, 172 of 172 and 806 of 811. All 14 differences are one
  goal, ours the higher. For 12 of them a goal scored at a line change could account for the gap (not proven,
  since most matching skaters also have line-change goals); for one skater (2025 power play) no such goal
  exists. Earlier figures of 64-86% came from a check that counted skaters with no time on ice as
  mismatches, and were wrong.
- **Individual shot attempts** are not in the special-teams table. On the power play the NHL's count sits
  between our Fenwick (without blocks) and our Corsi, about 2% above Fenwick; shorthanded it matches our
  Corsi for 94% of skaters. The rule is not understood. They stay in the advanced table with our definition.
- **Per-60 rates** of goals, assists, points and shots use only the games with shift data (the
  `included_*` columns), so a count and a time cover the same games; shooting percentage uses all games.
- **Penalty-shot goals** are not in `shot_attempts` (the situation code shows one skater against none, and
  they are not counted as shot attempts). The NHL counts one scored by a team that is shorthanded as a
  shorthanded goal, and one scored by a team on the power play as a power-play goal (shown in 2022-23, below);
  one scored at even strength is neither. Both special-teams tables add the shorthanded and power-play ones, found from the events (situation code 1010 or
  0101, not in a shootout) with the scorer's strength taken from the stint covering that second
  (`team_special_teams.penalty_shot_goals`). There are 16, 7 and 6 penalty-shot goals outside shootouts in
  2023-2025; 0, 1 and 2 were scored shorthanded and the rest at even strength. None was scored on a
  power play in those seasons (2022-23 has one, which the NHL counts as a power-play goal, see "The 2022-23
  season"). With this, shorthanded goals match the NHL for every skater and every team-game in all
  three seasons. Found with `scripts/diagnose_shorthanded_goals.py`.
- **Remaining disagreement:** shots on goal differ by one for a few skaters (power play 5 in each of 2024 and 2025,
  shorthanded 5 and 6; see above), and individual shot attempts and time on ice by strength as
  described above.

## Team power play and penalty kill

`team_game_special_teams` and `team_season_special_teams` take goals from the situation code (strength as in
"Power play and shorthanded") and count opportunities from the penalty events. Checked with
`scripts/check_team_special_teams.py` against the NHL's per-team, per-game and per-season reports.

- **Goals:** power-play and shorthanded goals, for and against, match the NHL for every team-game in all three
  seasons (2,624 of 2,624 each; 2023-2025 power-play goals 1,660, 1,537 and 1,595; shorthanded 234, 208
  and 205). The shorthanded ones need the penalty-shot goals added (see "Power play and shorthanded").
- **Opportunities** are our own count because the NHL does not publish its rule. The rule, found by comparing
  with the NHL's per-game counts: a 2- or 5-minute penalty is one opportunity for the other team, a 4-minute
  double minor is two; penalties of the same length given to both teams at the same second cancel one for
  one (coincident minors, and the pair of majors in a fight); penalties at exactly 3600 s of a game without
  overtime do not count; misconducts (10 minutes) and penalty shots (0) do not count.
  Result: exact in 2,555, 2,582 and 2,583 of 2,624 team-games in 2023-2025, no team-game off by more than 2,
  and totals of 7,943, 7,123 and 7,581 opportunities against the NHL's 7,917, 7,101 and 7,555 (+0.3%). Rules tried and rejected because they matched
  less often: a full penalty-clock model, leaving majors uncancelled (about 600 too many), treating minors
  and majors differently, and ignoring late penalties.
- **Open:** the remaining 1.6-2.6% of team-games are off by one or two with no pattern found.
  Season percentages are not affected much: power-play % and penalty-kill % are within 0.5 points of the NHL's
  for all 32 teams in every season (mean difference 0.09-0.13 points).

## Goalie season stats

Goalie totals come from the boxscore only (`season_totals.build_goalie_season_totals`), one row per
goalie and team. Checked against the NHL's goalie summary (`scripts/check_goalie_totals.py`): for all
98, 103 and 98 goalies who played in 2023, 2024 and 2025, games played, games started, wins, losses,
overtime losses, shots against, saves, goals against and time on ice match exactly, and so do save
percentage (3 decimals) and goals-against average (2 decimals). The shots and goals by strength add up
to the totals in every row.

- **Games played** is the number of games with time on ice. Goalies who dressed and never played have a
  row with 0 games (19, 18 and 25 of them); the fan view hides them by default.
- **Decision.** `W` win, `L` regulation loss, `O` overtime or shootout loss.
- **Goalie time on ice** in a shootout game is more than 3600 s (the shootout time is added).
- **Shutout.** The NHL counts a shutout when the goalie played all of his team's goalie time, allowed no
  goal and did not lose in regulation, so a shootout loss in a 0-0 game counts too (the shootout goals
  are not goals against). Of five definitions tried, only this one matches every goalie in all three
  seasons (142, 151 and 111 shutouts). Without the shootout loss each season was one short (Sorokin 2023,
  Tarasov 2024, Daccord 2025).
- **Not included yet:** high-danger shots and goals saved above expected (need the xG model).

## Situation codes

The NHL's `situationCode` is not used for strength. It disagrees with the skaters on the ice at
about 3% of stoppages, and seven 2023 events have none. Strength from the skaters on the ice
agrees with the code at 99.86-99.91% of shot attempts.

## Lines and defense pairs

- **Coverage.** A line is found for 98.5-98.9% of 5v5 time (2021 to 2026) and a pair about as often. The rest has a different number of
  forwards or defensemen on the ice (a defenseman playing forward, a forward on defense, or a player who is listed as one
  position and plays the other). It is concentrated: Anaheim in 2025 and San Jose in 2023 lose 6-8% of their 5v5 time. The
  app should show each team's coverage. `scripts/diagnose_unit_gaps.py` lists the players involved.
- **Positions.** A game's forwards and defensemen come from the boxscore. The labels in the display table use the position
  listed for the player for that team over the season, not the slot he played. A line with one listed center is shown with
  him in the middle; a line with none or two or more is shown in the order L, C, R and then by name, so its order is a
  best guess (the players are right, the order may not be). A better order needs each player's most common slot in that
  unit, from the per-game boxscore positions; not done in version 1.
- **Minimum time.** Units under 60 minutes together at 5v5 are not shown. Over a season there are 18,000 to 20,000
  line and pair combinations, of which about 870-900 reach 60 minutes.
- **Zone starts.** Faceoffs are counted at the second they happen using the stint that starts there (the players who
  stepped on for the faceoff). A faceoff counts at 5v5 when the NHL `situationCode` says so. A line or pair is found for
  99.4-99.6% of 5v5 faceoff sides, and league-wide offensive-zone and defensive-zone starts differ by about 0.2% (each
  offensive-zone faceoff of one team is a defensive-zone faceoff of the other, so the gap is the faceoffs with no unit).
  On-the-fly changes are not counted: only faceoffs are zone starts. A shift that ends on the faceoff's second and a new
  one that starts on it are one second apart in the data, so a faceoff right at a change can still be credited to the
  wrong unit.
- **Same limits as the skater tables.** Penalty-shot goals are in no unit's counts, and the boundary rules for attempts at
  a line change are the ones in "Shots and blocks".

## Percentiles and similarity

- **Rebuilt on 2026-12-15.** The percentile tables of 2023 to 2026 had been built on 2 and 4 December, before the fixes of
  8 and 10 December (blocks, power-play penalty-shot goals, last second of a game, shootout shift rows), so every season's
  percentiles, the similarity table and the windows were built again, and 2021 and 2022 were added. The rebuilt
  percentile tables of 2023 to 2026 and the window of 3 are byte-identical to the old ones (compared by file hash), so
  those fixes changed no value the percentiles use; only the similarity table changed (it now holds 2021 and 2022).
  What the fixes did change in the app are the basic tables (`player_season_app`: blocks, power-play goals).

- **A percentile is a rank, not a size.** Percentiles are ranks within a season's pool, so a stat that moved league-wide
  between seasons does not matter and seasons are comparable as "how good in his own year". But a rank cannot show how
  far apart two players are: the gap between the 95th and 99th percentile can be large (McDavid's assists per 60 are far
  above everyone's). A percentile of 0 means the lowest of the pool, not zero (Quinn Hughes at 0 for blocks per 60 blocks
  1.63 per 60, the fewest of the defensemen). The app should show the value next to the percentile.
- **Pool minimum.** 600 minutes of 5v5 keeps 337-352 forwards and 195-200 defensemen per finished season, 2021 to 2025
  (352/197, 347/198, 337/200, 349/198 and 351/195 in the order 2021 to 2025; about 11 forwards and 6 defensemen per team,
  from `scripts/diagnose_skater_minutes.py` on the first three seasons). A skater below it is ranked against the pool but
  is not part of it and has no similarity list. A skater who was injured or traded can fall below it. In a season in
  progress the minimum is the same share of 600 minutes as of the games played (`pool_line` in `percentiles.py`: the most
  games any skater has played over the season's length), so it rises with every game; 214.3 minutes after 30 games
  (3 December 2026), which keeps 334 of 525 forwards and 188 of 275 defensemen. The length is read from the NHL's schedule
  of one team, saved by the ingest (`season_length.py`): 82 for 2023-2025 and 84 for 2026. The fixed rule (84 from 2026-27,
  82 before) is only the fallback when that file is missing. The minimum is stored on every row as `pool_minutes`, and the
  app reads it from there.
- **Small samples.** A rate over little ice time is mostly luck: with every skater ranked the way the season in progress
  used to be, the skaters with under the minimum made up 50% of the top tenth and 88% of the bottom tenth of a stat in
  2025, against 42% of all skaters, and a skater with 5 minutes and no goals was ranked last on everything. A skater below
  the pool minimum now has each value pulled toward the average of his position group's pool before it is ranked against
  the pool: he keeps minutes / (minutes + 100) of his own value, so 5 minutes is the average, 100 minutes is half and
  half, and a skater in the pool is not changed at all. The stored `value` stays the real one, and `percentile_raw` is the
  percentile without the pull. Time on ice per game is not pulled (usage is not a rate over the sample). The way of
  ranking and the 100 minutes were chosen with `scripts/backtest_small_samples.py`, which pretends 2023, 2024 and 2025 are
  played only to 10%, 25% and 50% of the games, ranks the skaters on that part and measures how far each percentile is
  from the skater's percentile at the end of the season. Mean error on the skaters under the minimum, in percentile
  points, over the three seasons: 24.1, 21.7 and 16.6 for this method, against 30.5, 23.9 and 17.6 with no pull, for
  the 10%, 25% and 50% marks; the skaters over the minimum are ranked exactly as before. Pulling everyone a little (not
  only the small samples) made the skaters over the minimum worse, a prior of 400 minutes was worse than none at the 50%
  mark, and a weight that reaches 1 at the minimum (no jump between 599 and 601 minutes) was 1 to 4 points worse than
  the one used, so the jump stays. Limits: 15 of the 29 stats were tested (the 5v5 ones that come from
  `player_game_strength`), the other stats use 5v5 minutes as the sample size although goals, assists, hits and the like
  are counted over all situations, and the error left on skaters with little play is still large (about 22 percentile
  points at 25% of the season). The percentiles of a skater under the minimum stay less reliable than the others and are
  marked in the app.
- **Hits, blocks, takeaways and giveaways are counted by each arena's scorers**, so they differ from rink to rink and
  the league totals of giveaways and takeaways moved sharply between seasons (see "Other counting stats"). Percentiles
  within a season soften this but do not remove it. These stats are in the physical category of the similarity (but not
  in a window of seasons, see below).
- **Windows of seasons** (the last 3 or the last 5 seasons together; `windows.py`). Built on 2026-12-15 with `--through 2025`:
  the window of 3 (2023 to 2025) has 499 forwards and 285 defensemen in the pool, the window of 5 (2021 to 2025) 606 and
  342; the pool of the 5-season window is larger because 600 minutes over five seasons is a low bar. The all-seasons
  similarity table holds 6 seasons and 3,246 skater-seasons in the pool (2,070 forwards, 1,176 defensemen) and lists the
  season in progress too. Each skater's counts are added over the window and
  every rate, percentage and relative stat is worked out again from the sums, never by averaging seasons, so a season
  with little ice time weighs less. A traded player's combined row of each season is used. Skaters are ranked against
  the other skaters' sums, and a skater is in the pool with at least 600 minutes of 5v5 over the whole window, however
  many of its seasons he played (`seasons_played` says how many; a player who missed a season is still in). The team
  shown is the one of his latest season ("TOT" if he was traded in it). **Giveaways and takeaways are left out of a
  window**, because adding seasons would mix two counting habits (see "Other counting stats"); no official reason for
  the jump between 2023-24 and 2024-25 was found, only fan speculation about a changed definition or scoring practice.
  The physical category of a window therefore rests on hits and blocks. Those two also fell, but gradually: average
  per-60 rates of the skaters in the pool went from 4.62 to 4.31 to 4.12 (hits) and 3.12 to 3.01 to 2.80 (blocks)
  across the three seasons, against 6.16, 5.77 and 5.68 for shots on goal and a flat 0.64, 0.63 and 0.65 for goals, so
  they were kept; whether that drift is play or scoring is not known.
- **Forwards and defensemen only.** Goalies are not in these tables. Forwards are one group (C, L and R together) because
  a listed center often plays wing.
- **All situations and 5v5 are mixed.** Goals, assists, points, shots, hits, blocks, takeaways and giveaways per 60 are
  over all situations (the boxscore); shot attempts, shots and goals for and against and the shot shares are 5v5. The
  stat labels say which.
- **Similarity** compares percentiles, so entries match when their ranks are alike, not when their production is: a young
  skater can be matched with a star whose ranks look the same. It is only as good as the 29 stats, and the physical
  category is the noisiest (gaps of 30 or more are common between otherwise alike players). Scores are modest for the best
  matches (80-88, an average gap of 12 to 20 percentile points). The gap per category is kept so the app can show why two
  players match.

## Validation against Natural Stat Trick

`scripts/check_against_nst.py` compares our player and team on-ice tables with Natural Stat Trick's
(NST) season CSV exports (skaters and teams, 5v5 and all situations, counts, regular season). NST ids are not
NHL ids, so skaters are matched by name and team (a traded player is one NST row), with a fallback on
last name and games played for spelling differences such as Nick and Nicholas. All 951, 924, 920 and 940
skaters match in 2022, 2023, 2024 and 2025. 2021 (no NST files downloaded) and 2026 are not compared. The NST
files are not committed.

| All situations | 2022 | 2023 | 2024 | 2025 |
| --- | --- | --- | --- | --- |
| Skaters with goals for exact | 919 of 951 | 880 of 924 | 906 of 920 | 915 of 940 |
| Skaters with goals against exact | 941 of 951 | 899 of 924 | 907 of 920 | 927 of 940 |
| Skaters with Corsi for exact (within 2) | 180 (534) | 273 (667) | 262 (718) | 279 (721) |
| Skaters with Corsi against exact (within 2) | 358 (815) | 387 (828) | 442 (852) | 430 (857) |
| League Corsi for, ours / NST | 758,123 / 758,217 | 793,200 / 793,189 | 777,259 / 777,260 | 760,410 / 760,411 |
| League Corsi against, ours / NST | 735,716 / 735,868 | 769,306 / 769,428 | 756,329 / 756,452 | 738,843 / 738,946 |
| Team goals, ours / NST | 8,233 / 8,248 | 8,070 / 8,086 | 7,894 / 7,901 | 8,080 / 8,086 |
| Teams with time on ice within 0.1 minute | 32 of 32 | 32 of 32 | 30 of 32 | 32 of 32 |

The largest gap in a league total is 0.033% (team Corsi in 2022, 152,652 against 152,702). 2022 is looser for each
skater's Corsi for (56% within 2 against 72-78% in the other seasons); cause not looked at. The causes below were
studied on 2023 to 2025, and the 2022 goal gap has not been checked against its penalty-shot goals.

**Differences and their causes**
- **Penalty-shot goals.** NST counts them; our shot-attempt tables do not contain them (the NHL's
  play-by-play lists them differently). The gap in team goals is exactly the number of penalty-shot goals
  outside shootouts (16 in 2023, 7 in 2024, 6 in 2025). Team power-play and penalty-kill goals add them
  separately (see the power-play section).
- **Who is on the ice at a line change.** An attempt at the second a shift ends can be credited to the
  outgoing or incoming skaters. Testing the four boundary rules against NST (`diagnose_boundary_rules.py`)
  gave one rule per attempt type that agrees best in both 2023 and 2025: the skaters of the defending team
  for any non-goal attempt, and the skaters of the shooting team for a shot on goal, come from the stint that
  ends at the attempt's second; goals are end-inclusive for both sides; missed and blocked shots are
  start-inclusive for the shooting side. This raised per-skater exact matches (for example 2025 shots on
  goal for 307 to 332 of 940, Corsi against 394 to 430). No rule makes per-skater Corsi exact: 72-78% of
  skaters are within 2 attempts of NST and about 95% within 5, a mean gap of 1.6-1.8 attempts per skater. The
  remaining difference is probably how NST processes the shift reports.
- **5v5 time on ice.** Our 5v5 team time is 0.04-0.06% above NST's (78 minutes of 127,693 in 2025) while all-
  situations time agrees to 0.1 minute. Splitting even-strength time by state (`diagnose_nst_time_by_strength.py`)
  showed about 49 minutes of power-play and shorthanded time that NST has and we do not, and 29 minutes that NST
  places in 4v4 and goalie-out states. Probably the exact second at which a penalty starts or ends or a goalie
  leaves the ice; about 1.8 seconds per team-game. Cause not found; no stat a fan reads changes.
- **Team shot totals** differ by 0.03-0.1% (2025 shots on goal are 0.06% above NST's). Cause not found.

## The 2022-23 season

2022-23 (code 2022): 1,312 regular-season games, 82 per team, all with shifts, 951 skaters and 107 goalies who played
(19 more goalies dressed and never played). Same checks as the other seasons (`scripts/check_*.py`), run on 2022 and
on 2023 in the same session for comparison. What differs:

- **The NHL's stats service returns at most 100 rows a request** whatever `limit` says (tested 2026-12-06 on 2022-23 and
  2025-26), so the reference reports (the NHL's own season reports, used only for checks) are now downloaded in pages of
  100 with a sort (`ingest_reference.py`). Without a sort the pages repeated rows (944 different of 951).
- **Shifts missing for some players in 4 games.** The API's shift chart had no or too few shifts for 15 players (the largest
  gaps were goalies missing a period or an overtime shift; Scott Mayfield in game 2022020567 was 191 seconds short, which
  was also his gap against the NHL's season report). Found by comparing each player's shift seconds with the boxscore's
  time on ice (more than 2 seconds short), which is what `fill_missing_shifts.py --repair` checks. The NHL's HTML time-on-ice reports
  match the boxscore for those players, so `scripts/fill_missing_shifts.py --season 2022 --repair --write` replaces those
  players' shifts with the report's (the original is kept as `shifts.parquet.bak`, the changes are logged in
  `data/logs/shift_repairs_2022.json`, `games.parquet` is not touched). Staging replaces `shifts.parquet`, so run it
  again after re-staging 2022, then the on-ice step and everything after it. After the repair: no player is short; 901 of
  951 skaters have exactly the NHL's total time on ice (889 before) and none has fewer shifts than the NHL (11 before);
  time on ice is within 2 seconds of the boxscore for 47,151 of 47,213 player-games (47,139 before). 2023 to 2026 have no
  such player-game when checked.
- **Agreement with `situationCode` is lower: 98.95% of events** against 99.29-99.41% in the other seasons. It is lower
  in a few event types only (2022 against 2023): penalty 86.4% against 97.9%, period-end 91.3% against 96.0%,
  delayed penalty 97.2% against 98.6%. Shots, hits, faceoffs, giveaways and takeaways are within 0.3 points of 2023. Only 21
  game-end events have a code in 2022 (1,223 in 2023); the other 1,196 have none, and they have no goals or shots.
  Cause not found. Plus/minus matches the boxscore for 99.92% of skater-games (47,174 of 47,213), like the other seasons.
  No single game stands out: the game with the most disagreements (2022021031) has 25 events off, and game
  2022020567, which had shifts missing before the repair, agrees like the rest afterwards.
- **Attempts at the second a shift ends.** The on-ice lists use the rule in `onice.py`: for goals, penalties, delayed
  penalties, period-ends and game-ends a shift's last second counts and its first does not; for every other event, shots
  included, the first second counts and the last does not. About 80% of scorers' shifts end exactly at the second of their
  goal (6,558 of 8,233 in 2022, 6,445 of 8,086 in 2023), which is why goals use the end-inclusive rule. For shots, the
  shooter is missing from the list of his own team when his shift ends at the second of his shot, and his replacement is
  counted. In 2022 that is much more common than in the other seasons:

  | Shooter not in the on-ice list | 2022 | 2023 |
  | --- | --- | --- |
  | All attempts | 4,900 | 316 |
  | at the end of one of his shifts | 4,885 | 302 |
  | shots on goal / blocked / missed (shift end) | 3,724 / 748 / 413 | 209 / 44 / 49 |
  | Blocker not in the opposing list | 948 (all at a shift end) | 40 at a shift end (and 3,363 teammate blocks) |

  The base tables credit the shooter anyway (4,874 attempts in 2022; 304, 142 and 128 in 2023-2025), so his shots, goals
  and attempts are right; what can differ is whether he is in the on-ice Corsi of the second. Before the blocker fix of
  December 2026 a blocker in neither list was not credited, so blocks by player and strength were 37,667 against the
  boxscore's 38,615 in 2022 (98.05% of player-games exact; 2023: 99.93%), the 948 missing being exactly the blockers at a
  shift end. Such a blocker is now placed by his boxscore team (see "Shots and blocks"), and blocks match the boxscore
  for 100.00% of player-games. The displayed totals of blocks come from the boxscore.
  2022 has no blocker listed on the shooter's own team (the other seasons have 7.5-8.9%). Why 2022 has about sixteen times
  more shots on goal at a shift end is not known. Testing the two rules against `situationCode`, shots fit the end-inclusive
  rule slightly better in 2022 (shots on goal 99.78% against 99.50%, blocked 99.70% to 99.80%, missed 99.68% to 99.76%)
  and the current rule better in 2023 (99.80% against 99.74%, 99.87% against 99.77%, 99.82% against 99.78%). That test counts
  skaters, not who they are, so it cannot say who was on the ice at a change. **The rule was kept** (decision, 2026-12-06):
  it was chosen on 2023-24 and holds on 2024-26, and a rule that differs by season is harder to keep right. The effect is
  seen in the comparison with Natural Stat Trick below.
- **Penalty shots** are left out of the attempts as in the other seasons: 15 penalty-shot goals outside shootouts (4
  scored shorthanded, 10 at even strength, 1 on a power play). The final scores (8,343 goals) are the 8,233 goal attempts,
  95 shootout goals and these 15; the boxscore's skater goals are 8,247. The one power-play
  penalty-shot goal (B. Marchand, BOS, game 2022020179, second 1,499) is counted by the NHL as a power-play goal (boxscore
  `power_play_goals` 1), so the special-teams tables now add it, as they add the shorthanded ones. Before that,
  power-play goals were one short of the NHL's (1,716 against 1,717; 950 of 951 skaters, 2,623 of 2,624 team-games exact).
  Now they match for 2,624 of 2,624 team-games and 951 of 951 skaters (goals, assists and points); shorthanded goals are exact
  too. Power-play shots on goal are 12,248 against the NHL's 12,247, one skater +1 (950 of 951 exact); the NHL probably does
  not count that penalty shot as a power-play shot, but which skater it is was not checked.
- **Team power play** is as in the other seasons: opportunities 8,084 against the NHL's 8,058 (2023: 7,943 against 7,917; 2,569
  of 2,624 team-games exact), power-play % and penalty-kill % within 0.5 points for all 32 teams.
- **Time on ice by strength** against the NHL: even strength -0.02%, power play and shorthanded +0.14% (2023: -0.04%, +0.26%);
  skaters more than 60 s off: 40 at even strength, 16 power play, 7 shorthanded (2023: 75, 45, 28).
- **Goalies** match the NHL on every stat for all 107 goalies and shutouts with the same rule as before (107 of 107);
  save percentage matches to 3 decimals for 106 of 107; the 107th, Jett Alexander (8483183), played without facing a shot, so
  neither we nor the NHL have a save percentage for him (the check counts only goalies with a value on both sides). The 126
  goalies in our table against 107 in the NHL's report are the 19 who dressed and did not play (games played 0).
- **Faceoffs** match the NHL's totals for all 951 skaters; by strength 4 faceoffs sit in a different strength than the NHL's
  (even strength +4, power play -2, shorthanded -2 in total), and zones are exact.
- **Games played** summed over the season totals is 47,208 while the boxscore has 47,213 skater-games. Games played equal the
  NHL's for each of the 951 skaters. The five missing skater-games are boxscore rows of players who were listed but did not
  play (time on ice 0:00, 0 shifts, no stats): games 2022020479, 2022020950, 2022020952, 2022021101 and 2022021165, one
  player each. We have no row for them, and the NHL does not count them as games played, so nothing is wrong.
- **Lines and pairs** cover 98.5% of the players' 5v5 time (2023: 98.7%). By side-seconds (`scripts/diagnose_unit_gaps.py`),
  98.54% is three forwards and two defensemen (2023: 98.69%), 0.87% two forwards and three defensemen, 0.58% four forwards and
  one defenseman (2023: 0.33%). Most of the rest sits in one team, as in the other seasons: team 21 has 9.5% of its 5v5
  time (377 minutes) outside a standard line and pair, and no other team more than 2.8%. No player is listed as both a
  forward and a defenseman.
- **Position changes.** Counting each skater's most common boxscore group (forwards or defense) in each season of 2022
  to 2025, one skater changes group: player 8477073, a defenseman in 2022 and 2023 and a forward in 2024 and 2025. Every
  other skater keeps his group. He is probably the main reason for team 21's gap above: in the line-table check he is
  in a line or pair for only 3,177 of his 21,075 seconds of 5v5 time in 2022 (not confirmed that it is the same
  seconds). One skater is listed in both groups within 2023 by this count. A window uses the position he played most.
- **`failed-shot-attempt` events:** 27 in 2022, of which 25 are in shootouts (left out with the shootout) and 2 are in
  regular play (games 2022020450 and 2022021070). Both have the penalty-shot `situationCode` (0101), so they look like
  penalty shots where no shot was taken (inferred from the code, not confirmed). Like penalty shots, they are not in the
  attempts.

**Natural Stat Trick**, 5v5 and all situations, 2022 and 2023 side by side (all 951 and 924 skaters match):

| | 2022 | 2023 |
| --- | --- | --- |
| Team 5v5 Corsi for exact (worst difference) | 28 of 32 (1) | 14 of 32 (2) |
| Team 5v5 goals for and against exact | 32 of 32 | 27 of 32 |
| Skaters, 5v5 goals for exact | 944 of 951 | 888 of 924 |
| Skaters, 5v5 Corsi for within 2 / within 5 | 530 / 798 of 951 | 679 / 884 of 924 |
| Skaters, 5v5 Corsi for, worst difference | 19 (Connor Murphy) | 11 |
| All situations, team goals, ours / NST | 8,233 / 8,248 | 8,070 / 8,086 |
| All situations, team shots on goal, ours / NST | 81,942 / 81,990 | 79,441 / 79,482 |

Team totals and goals are closer than in 2023, and the gaps in all-situations goals are the penalty-shot goals (15 and 16).
Skater Corsi is further from NST in 2022: some skaters are above NST and some below while the team totals agree, which
fits the shots at a shift end above. That link was not tested directly (no rebuild with the end-inclusive rule for shots).
The 2022 NST files are in `data/reference/nst` with the others and are not committed.

## The 2021-22 season

Added 2026-12-08 (named 2021 in the code). Built like 2022, with the checks of December 15, 2026 (`data/logs/checks_final_2021.txt`)
run after the last rebuild. 2021-22 had 1,312 games.

**Players.** 1,004 skaters and 119 goalies played; 24 goalies were dressed only. The boxscore has 47,211 skater-games and the
games-played sum is 47,208 (3 are players listed without playing).

**Shifts.** 100 games had a player whose shift seconds differed from the boxscore's time on ice by more than 2 seconds.
`fill_missing_shifts.py --repair --write` repaired 98 games (223 players, 4,958 shift rows, in
`data/logs/` repair report); 2 games could not be repaired (2021020326 and 2021021189, the report is not usable).

- **Game 2021020566 was mistimed in the API.** Compared with the HTML report only 65.3% of its shifts were identical
  (every other repaired game: 99.2% or more, 96 of 97 compared; log `compare_repaired_2021.txt`). The per-player repair mixed
  two clocks and left 63 extra stints, 339 impossible-skater seconds and 19 stints that disagreed with the on-ice
  players. The whole game was rewritten from the report with `fill_missing_shifts.py --replace-games 2021020566 --write`
  (850 shifts, every player within 2 seconds of the boxscore). The 2022 and later seasons have no such game.
- **API against the report.** On 6 unrepaired 2021 games the API shifts and the report's agree exactly (3 more in 2024).
  The API's extra rows seen were exact duplicates (the on-ice step dropped 6,432 of 1,010,189 rows).
- **Shootout rows.** Game 2021020972 had 3 shift rows in period 5; see "Time on ice".

**Plus/minus.** Our on-ice plus/minus equals the boxscore's for 99.70% of skater-games (47,069 of 47,211; 76 below, 66
above); the largest differences are in games 2021021236, 2021021240 and 2021021273. Strength of the on-ice players
agrees with the situation code at 98.80% of 402,330 events. `check_base_tables.py` gives a different figure, 99.47% (46,963
of 47,211 exact; ours -510 against the boxscore's -492), because it works out plus/minus from goals by strength in the
base tables, while 99.70% is the on-ice plus/minus of `build_onice.py` (`rebuild2_2021_build_onice.txt`). They are two
measures of the same thing, not a disagreement; the 99.47% line is the same in the checks before and after the final
rebuild. The base-table measure was not compared for the other seasons.

**Time on ice by strength**, our seconds against the NHL's (skater level): even strength -0.09%, power play +0.62%,
shorthanded +0.55%. Skaters more than 60 seconds off: 254 (ev), 137 (pp), 104 (sh); 2022 had 40, 16, 7 and 2023 75, 45,
28. The worst skater is +224 seconds on the power play and +166 shorthanded. Team level (`ppTimeOnIcePerGame` and
`pkTimeOnIcePerGame` against ours): +0.54% for 2021 (2,219 of 2,624 team-games within 2 seconds, 8 over 60), +0.12% for 2022
and +0.20% for 2023. The rebuild fixes (game 566, shootout rows, ...) explain 1,737 of 5,742 excess seconds.

- **The rest is the NHL's shift times, not our handling.** In game 2021020390 (2021-12-07, Montreal 2, Tampa Bay 3)
  Montreal shows 4 skaters against 5 with no penalty in five short stretches (period 1 at 9:22 to 9:34 and 19:23 to
  19:36 elapsed; period 2 at 1:30 to 1:48 and 14:24 to 14:37; period 3 at 11:50 to 12:10), 76 seconds in all, a power play
  that did not happen. Every player's shift total equals his boxscore time on ice (no time is missing, the timing is
  off), all rows were kept by the cleaning, the repair log has no entry for the game, and the situation codes say 5v5.
  Raw shift rows were looked at for two of the five stretches only. Decision: accept and document. Shots and goals split
  by strength use the situation code, so they are not affected; only the strength time (about 0.5% high on the power play
  and penalty kill) is.
- **Stints against the situation code** at attempts: 99.86% at even strength, 98.00% power play, 95.97% shorthanded,
  99.51% in all. The disagreement rate by season (before the final fixes for 2021): 2021 0.505% (0.492% after the
  game-566 fix and shootout rows), 2022 0.29%, 2023 0.13%, 2024 0.09%, 2025 0.08%, 2026 0.07%.
- **Impossible-skater seconds** (stint seconds with more than 6 or fewer than 3 skaters for a team): 769 in 2021, against
  237 to 439 in 2023 to 2025. It was 2,009 before the fixes.

**Shots.** The shooter is in the on-ice list of his own team for 95.76% of attempts and is credited anyway for 6,283 of
them; shots at a shift end look like 2022 (cause not found). Penalty-shot goals outside shootouts: 8, all at even
strength. Team power-play opportunities: 7,602 here against 7,578 for the NHL.

**Corsi identity.** On-ice attempts for (589,374) and against (589,358) differ by 16, and 5 times the team attempts
(589,405) is 31 more; this is unequal in every season and is not explained.

**Not compared:** Natural Stat Trick 2021 (files not downloaded); 2026 has no NHL reference reports.

## Edge cases

What the pipeline and the app do about the cases that could otherwise give a wrong or misleading number.

**Taken care of**

- **No shift chart for a game** (57 games in 2024-25, 110 so far in 2026-27): marked when downloaded, filled from the
  HTML reports, each game held back if a player's shift time differs from the boxscore by more than 2 seconds. The
  weekly update stops if any game cannot be filled.
- **A shift chart with some players' shifts missing** (4 games, 15 players in 2022-23; none in 2023 to 2026 when checked):
  found by comparing each player's shift seconds with the boxscore's time on ice, repaired from the HTML reports with
  `fill_missing_shifts.py --repair --write` (see "The 2022-23 season"). The weekly update does not run the repair.
- **A game whose API shift times are wrong for many players** (2021020566): repairing player by player mixes two clocks;
  rewrite the whole game with `fill_missing_shifts.py --season 2021 --replace-games 2021020566 --write`. Both modes take
  `--staging-root` to try it in a separate folder first.
- **Junk shift rows in a shootout period:** dropped in the on-ice step (see "Time on ice").
- **Re-staging a repaired season:** running `stage_season.py` again undoes the repairs. Redo them in this order:
  `fill_missing_shifts.py --season 2021 --repair --write`, then `--replace-games 2021020566 --write`, then
  `build_onice.py` and every build after it (2022 needs only `--repair --write`).
- **Duplicate, overlapping or other-game shifts:** cleaned before the on-ice join. In 2026-27, 314 of 314,868 shift
  rows were dropped, none for a wrong team, and plus/minus matches the boxscore for 99.91% of skater-games.
- **A player traded during a season:** one combined row (team "TOT") next to each team's row. Windows of seasons use
  the combined row, so nobody is counted twice.
- **A goalie who shoots, or is named in other events:** counted for the team and for the skaters on the ice, with no
  skater row of his own.
- **A goalie pulled, or a penalty shot:** a team with its goalie pulled counts one skater short when deciding whether
  a goal is a power-play goal, and a penalty-shot goal counts for no one's plus/minus.
- **Games that are not finished:** only games in the final state are downloaded; rerunning picks up the rest.
- **A download that is interrupted:** a game is complete only when all its files are on disk, so rerunning resumes.
- **A season in progress:** the pool asks for the same share of 600 minutes of 5v5 as of the games played (214.3 minutes
  after 30 games, early December 2026), so a skater with a few shifts is not ranked with the others. The minimum is worked out
  by the percentile build (`--min-minutes auto`), stored in the table, and rises with every weekly update; skaters under
  it are not listed in the similarity page, as in a finished season.
- **A small sample:** a skater under the pool minimum is pulled toward the average of his position group before he is
  ranked (prior of 100 minutes, `--prior-minutes`), in every season and window, so a few shifts neither rank him first
  nor last; the real value and the unadjusted percentile (`percentile_raw`) are kept. See "Small samples" under
  "Percentiles and similarity".
- **A window of seasons over a season in progress:** the window ends at the last full season (`--through`), so a part
  season never outweighs full ones.
- **A stat whose counting changed between seasons** (giveaways and takeaways): left out of windows.
- **Two players with one name:** matched by player id everywhere; the comparison chart labels the second one "(2)".
- **A player who left the league:** every pool player of every season can be picked, so older players can be
  compared with newer ones.
- **A season of 84 games** (2026-27, 1,344 games, 84 per team; `scripts/check_season_schedule.py`): the rates are per
  60 minutes, not per game, so they are not affected. The pool's minimum needs the season's length, which is read from
  the NHL's schedule of one team (`season_length.py`), not assumed.
- **The season list in the app and the exported data disagreeing:** `tests/test_app_data_consistency.py` fails if
  `config/settings.py` and `app_data/` list different seasons, or a window does not end at the newest finished season.
- **A game corrected after it was played** (a goal or assist given to another player): `ingest_season.py
  --refresh-days 7` downloads the play-by-play and the boxscore again for the last week's games, and replaces a saved
  file only when the new response is good. The weekly update uses it. A correction made later than a week after the
  game is not picked up.
- **A game moved or played late in the schedule:** the schedule walk follows the NHL's own next-week dates and stops at
  the first week with a playoff game, or on July 31, instead of April 30.
- **A season that opens before October 1:** 2026-27 opened on September 29, and the schedule walk used to start on October
  1, so its first 8 games (2026020001 to 2026020008, 29 and 30 September) were never downloaded: 1,336 of the season's
  1,344 games were listed, Toronto showed 82 games and 14 other teams 83, and every 2026-27 number was missing those
  games. Found with `scripts/compare_schedule_walks.py`, which walks the schedule from September 15 and from October 1 and
  prints the games only one walk finds. The walk now starts at the NHL's own first regular-season date (`standingsStart`
  in its season list; September 15 if the NHL gives none), the 8 games were downloaded, and every table was rebuilt.
  The weekly schedule files are named by the date each week starts and staging reads every file in the folder, so the
  old October-aligned set of 2026 was moved aside instead of being left beside the new one.
- **A bad week:** the weekly update stops at the first failed step, and when plus/minus agreement with the boxscore
  falls below 99%. `app_data/` is the last thing it writes, so the app never sees a half-built week.

**Not taken care of yet**

- **A small sample is still uncertain.** The pull reduces the error of a percentile on little play (about a fifth early in
  a season, a few percent late) but a skater with 100 minutes can still be well off, and 14 of the 29 stats were not
  tested. The skaters under the pool minimum are marked as such in the app.
- **A skater just under the pool minimum** is pulled by about 14% (prior 100 at 600 minutes) while one just over is not
  pulled at all, so two skaters with almost the same minutes can differ by a point or two. A smoother weight was tested
  and was less accurate.
- **A skater who changes position** is ranked in one group only; a window uses the position he played most.
- **Running the ingest again for a finished season** (2023 to 2025) now starts the walk at the NHL's start date, which is
  not the October 1 those seasons were first downloaded with, so it would write a second set of weekly schedule files
  beside the first. Move the season's old `schedule` folder aside first. The season's length can be saved on its own with
  `--season-length-only`, which does not walk the schedule.
- **Holes in the NHL's shift times (2021-22):** short stretches where a team shows one skater too few without a penalty
  (game 2021020390: 76 seconds of fake power play). It makes strength time about 0.5% high on the power play and penalty
  kill in 2021 and cannot be fixed from the data we have. See "The 2021-22 season".
- **A change in the NHL's API or HTML report layout:** the checks in the weekly update would stop the run, but nothing
  tests that they do.