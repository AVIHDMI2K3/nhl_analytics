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
2. `scripts/weekly_update.ps1`: its header comment only names the 3-season window; when a season finishes the window 5 needs the same `--through` step.
3. Before April: `tests/test_app_data_consistency.py` calls a season finished once its pool minimum is 600 minutes, which can happen before the season ends (when one skater has played all 84 games); the test would then want windows that end at 2026 (from reading the code, not tested).

## Changed, not committed yet

Everything listed here was committed and pushed in 937578f on 2026-12-16 (CI green); only this file's update about that is new.

- `src/nhl_pipeline/ingest/ingest_reference.py` and `tests/test_ingest_reference.py`: paging with a sort.
- `src/nhl_pipeline/transform/shift_reports.py`, `scripts/fill_missing_shifts.py` and their tests: `--repair`, `--replace-games`, `--staging-root`.
- `src/nhl_pipeline/transform/team_special_teams.py`, `build_team_special_teams.py`, `build_player_special_teams.py`, `tests/test_team_special_teams.py`: power-play penalty-shot goals count as power-play goals.
- `src/nhl_pipeline/transform/shot_attempts.py`, `build_shot_attempts.py`, `tests/test_shot_attempts.py`: blocker placed by boxscore team.
- `src/nhl_pipeline/transform/stints.py`, `tests/test_stints.py`: last-second fix.
- `src/nhl_pipeline/transform/onice.py`, `build_onice.py`, `tests/test_onice.py`: shootout-period shift rows removed.
- `CLAUDE.md` (new, repo root; for Claude Code).
- `config/settings.py`, `scripts/export_app_data.py`, `tests/test_export_app_data_windows.py`, `README.md`: six seasons, windows 3 and 5.
- `app_data/` (re-exported), `docs/project_map.md` (regenerated), `docs/progress.md`, `docs/data_notes.md`.
- Last full test run (2026-12-16, after the test fix): 557 passed.

## Known edge cases still open

- The "all seasons" mode of the similarity table lists the season in progress too: matches such as Quinn Hughes 2026 or Bouchard 2026 appear for Makar (2024), from a pool whose minimum is 214 minutes, not 600. Not decided whether that is intended.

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