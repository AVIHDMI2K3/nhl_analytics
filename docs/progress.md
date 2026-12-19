# Progress and hand-off

Hand-written, short. Update it at the end of each piece of work, then commit it with the work.
The project map (`docs/project_map.md`) says what code exists; this file says where we are, what was decided and what is next.
The detail of every check lives in `docs/data_notes.md` (sections "The 2022-23 season" and "The 2021-22 season"); this file only keeps the state.
How we work (also kept in memory): one step at a time, wait for the reply; send full updated files with a folder/new/changed/skip ledger;
give `ruff check --fix .`, `ruff format .`, `ruff check .`, `python -m pytest -q` with every set of files; one paste-ready PowerShell block per command set;
commit text as a Summary block and a Description block, one big commit, ending with the two attribution lines.

Last updated: 2026-12-16

## State of the app

- Live at https://nhl-analytics.streamlit.app/. Before the push of 2026-12-16 it showed seasons 2023-24 to 2025-26 plus 2026-27 in progress (data through 2026-12-03) and the window of the last 3 seasons.
- 2026-27 is updated weekly with `scripts/weekly_update.ps1`, then `app_data/` is committed.
- Automated (prepare only): the Windows scheduled task "NHL weekly update" runs `scripts/scheduled_update.ps1` every Monday at 12:00 Dubai time. It runs the weekly update, logs to `data/logs/weekly_update_<date>_<time>.log`, opens the log in Notepad and commits nothing; Avi looks at the app and commits `app_data/`. It runs only while Avi is signed in; if the PC is off at 12:00 it starts when next available, and it may wake the PC from sleep (settings, not tested). The task lives in Windows, not in the repo.
- Window mode works on Player Comparison and Player Similarity, including the compare button from a window match. Committed, CI green. The pages list whatever `window=N` folders exist, so a window of 5 needed no app code.
- Season length (82 / 84) and the season's first game date come from the NHL, not from rules.
- PUSHED 2026-12-16 (commit 937578f, CI green): `app_data/` exported for 2021-22 to 2026-27 and windows of 3 and 5 (35 files, 9.68 MB), from tables rebuilt with all the fixes below. For the seasons already live, git showed changes only in `player_season_app` (2023 to 2026), `team_season_app` (2026) and `player_similarity`; their percentile and window-3 tables are byte-identical to the old ones. Avi checked the live app after the redeploy: everything shows and works.

## Decisions

- No files are deleted or renamed for now (shelved by Avi on 2026-12-05). Backup and test folders under `data/` may be deleted by Avi himself.
- No existing written table is replaced until the fix is tested in separate folders and Avi agrees (backups first).
- Partial-schedule guard on the ingest: decided against.
- Player Comparison small-sample handling: keep the warning only, no tag in the picker.
- Pizza chart: not doing.
- Shift-end shots (2022-23 and 2021-22): accept and document, the boundary rule is unchanged (2026-12-06).
- 2021-22 shift-time holes (game 2021020390 and similar, strength time about 0.5% high on pp and pk): accept and document (proposed 2026-12-14, not objected to).
- Earlier seasons: 2022-23 and 2021-22 added so a 5-season window works. The README now says the scope starts at 2021-22 (2020-21 was a 56-game season); Avi has not said whether to go further back.
- Percentiles, similarity and windows are rebuilt for every season whenever a fix changes the display or advanced tables (the 2-4 December ones were stale after the December fixes).

## Earlier seasons: 2022-23 (code 2022) and 2021-22 (code 2021)

Both seasons are ingested, staged, repaired, built (all 16 `build_*` scripts) and checked. All numbers are in `docs/data_notes.md`.

- 2022-23: 4 games / 15 players repaired with `fill_missing_shifts.py --season 2022 --repair --write`.
- 2021-22: 98 games / 223 players repaired with `--repair --write`; game 2021020566 (API times mistimed) rewritten whole with `--replace-games 2021020566 --write`; games 2021020326 and 2021021189 cannot be repaired. Shift rows in the shootout period are now dropped in `build_onice.py` (2021: 3 rows, 2024: 2, 2025: 1).
- Redo order after any `stage_season.py` of a repaired season: `--repair --write`, (2021 only) `--replace-games 2021020566 --write`, then `build_onice.py` and every build after it.
- Blocker fix (blocker in neither on-ice list placed by his boxscore team) and last-second stint fix are APPLIED: blocks equal the boxscore for 100.00% of player-games in 2021 to 2025 (2026 tested at 100%). Final rebuild of 2021, 2024 and 2025 done 2026-12-10; 2022, 2023 and 2026 were rebuilt earlier with the same code (2026-12-08).
- Final checks (`data/logs/checks_final_{2021,2024,2025}.txt` against `checks_after_*`): 2021 improved (top time-on-ice outliers gone, largest +113 s), 2024 and 2025 identical.
- 2021 numbers: plus/minus 99.70% exact, on-ice strength agrees with situationCode 98.80%, strength time on ice pp +0.62% / sh +0.55% (team level +0.54%), impossible-skater seconds 769, 416,269 stints.
- Open from these seasons: the NHL's shift-time holes in 2021 (documented, not fixable); why shift-end shots are frequent in 2021 and 2022 (cause not found); the Corsi identity (on-ice for vs against, 5 x team attempts) is slightly unequal in all seasons; blockers whose team is not known (12 in 2024, 13 in 2025, 3 in 2026) not examined.
- Not compared: Natural Stat Trick for 2021 (files not downloaded; `nst_{skaters|teams}_{5v5|all}_2021.csv`, then `check_against_nst.py --season 2021 --folder data\reference\nst`); NHL reference reports and checks for 2026.
- Idea: `scripts/file_nst_downloads.py` to name and move NST CSVs, and `scripts/add_season.py`. Not built.

## Putting 2021 to 2026 in the app (2026-12-15 and 16)

Done on disk:

1. Percentiles rebuilt for 2021 to 2026 (the old ones dated 2-4 December were built before the 8 and 10 December fixes; for 2023 to 2026 the rebuild gave identical files), then `build_player_similarity.py` (6 seasons, 3,246 skater-seasons in the pool), then windows 3 (2023-2025) and 5 (2021-2025), both with `--through 2025`. Pool sizes are in `docs/data_notes.md`. Backup of the old percentile, similarity and window-3 tables: `data\metrics_backup_2026-12-15_percentiles`.
2. `config/settings.py` (`SEASONS`), `scripts/export_app_data.py` (`DEFAULT_SEASONS`, `DEFAULT_WINDOWS` = 3 and 5), README (scope 2021-22 onward, windows, phase rows), `docs/data_notes.md`, project map regenerated.
3. `python scripts\export_app_data.py` written to `app_data/`. The one failing test (`tests/test_export_app_data_windows.py` pinned the old default windows `(3,)`) now expects `(3, 5)`; 557 passed. Avi looked at the app locally: 2021-22 in the season picker, the last 5 seasons on Player Comparison and Player Similarity, and the compare button.

Next:

1. Weekly update run on 2026-12-16: 546 games, data through 2026-12-15, 158 games filled from the HTML reports, plus/minus 99.93%, 557 tests passed, no player with short shifts. Six files in `app_data/` changed. Avi looked at the app locally; committed and pushed.
2. DONE 2026-12-16: the header comment of `scripts/weekly_update.ps1` now lists the steps for both windows (3 and 5) when a season finishes, and what to add when a new one starts.
3. FIXED 2026-12-16: `tests/test_app_data_consistency.py` called a season finished once its pool minimum was 600 minutes. Replayed on 2021-22 to 2025-26, one skater had played all 82 games 2 to 7 days before the season ended, so the test would have asked for windows through an unfinished season. `export_app_data.py` now writes `app_data/season_status.json` (each season's last date on the saved league schedule; over once that date has passed) and the test reads it. A cancelled game therefore does not keep a season open (tested with made-up schedules only; no season here has one). Export tables byte-identical, 561 passed.

## Season in progress labelled on Player Similarity (2026-12-18)

Decided with Avi: keep the season in progress among the matches ("All seasons" mode and the same-season mode) and label it. A season `app_data/season_status.json` says is not over is shown as "2026-27 (in progress)" in the Season column of the matches table, in the "All seasons" player picker and in the heading. The season dropdown and the windows (finished seasons only) are unchanged. The label goes by the status file, not by the pool minimum, so it stays until the season's last scheduled date has passed. Changed: `app/loaders.py` (`load_season_status`), `app/similar_view.py` (`progress_label`), `app/pages/5_Player_Similarity_Score.py`, `tests/test_similar_view.py`; 564 passed. Checked headless on the real page (McDavid 2026-27 matches labelled, finished seasons not); Avi checked it on the local server: the labels show for 2026-27 and not for the finished seasons.

## Stale wording fixed (2026-12-18)

Found by reading the code: the Home page said "Three regular seasons" and "across all three" (now "from 2021-22 on" and "across every season or over the last few"); `docs/metrics.md` gave the similarity pool as about 1,630 over three seasons (now about 3,250 over six); the `--end` help of `ingest_season.py` said Apr 30 (the code uses Jul 31); the `pool_line` docstring said "most games any team has played" (the build passes the most any skater has played); `season_totals.py` said "all three seasons" for a check made on 2023-24 to 2025-26; `config/settings.py` still said to fill in the URLs once the repo is public. The "three seasons" figures in `docs/data_notes.md`, `docs/metrics.md` and the README rows are what was measured on 2023-24 to 2025-26 and are left as they are. The numbers in the three boxes on the Home page (0.01%, 95-99%, 98.6-99.0%) were not rechecked for the six seasons.

## Home page numbers rechecked (2026-12-19)

The three boxes were rechecked. NST (`check_against_nst.py`, 2022 to 2025; 2021 has no NST files, 2026 is not compared): the largest league-total gap is 0.033% (team Corsi 2022), so "0.01%" became "0.04%" with the seasons named; on-ice goals exact for 95-99% of skaters still holds. Line and pair coverage (`check_line_tables.py`, 2021 to 2026) is 98.5-98.9% of 5v5 time, not 98.6-99.0%. Changed: `app/Home.py`, `README.md` (rows 5 and 6), `docs/data_notes.md` (2022 added to the NST table, Corsi against row). `docs/metrics.md` now says 0.04% too. The 99.4-99.6% of faceoffs in the README is still the 2023-24 to 2025-26 figure.

## The scheduled update (commit 6bc1569)

- `scripts/scheduled_update.ps1` (new), `docs/progress.md`.
- `app_data/` (5 files) from the first run of the scheduled task, started by hand on 2026-12-16 (task result 0, 557 passed). Same 546 games as 9d8815e, with small changes: 18 skaters' ice time, shifts or shot attempts moved. Ice time comes from the boxscore, so the NHL's data changed between the two downloads (read as late corrections).

## Known edge cases still open

- Corrections the NHL makes more than 7 days after a game are not picked up.
- A test for a change in the NHL's response layout.
- The small-sample backtest covers 15 of the 29 stats.
- `scripts/check_season_schedule.py` still hardcodes 82.
- Re-running the ingest for a finished season would create a second schedule set.
- Whether the weekly update should also run `fill_missing_shifts.py --repair`: not decided (2026 has 0 short player-games today). `weekly_update.ps1` also needs a note about windows.
- Modules and scripts without a test file: not yet listed (add `special_teams.py`; leave the stale `tests/test_special_teams.py` alone). Plan: list them, then decide which gaps matter.

## Later

- Version 2: xG model, high-danger shots, goalie stats.
- Weekly update in the cloud instead of by hand.
- Resume bullets after xG.