# CLAUDE.md

NHL analytics: an ETL pipeline from the NHL's public data plus a public Streamlit app for fans who want basic and advanced stats and their own analysis (player comparison, player similarity, line and defense-pair analysis, team performance). It is a portfolio project owned by Avi Sharma, who wants to **learn from it**: guide and teach, do not just do everything.

Live app: https://nhl-analytics.streamlit.app/ (Streamlit Community Cloud, GitHub Actions CI on Linux). Repo: github.com/AVIHDMI2K3/nhl_analytics (public, view-only: all rights reserved, no open-source license).

## Start of every session

1. Read `docs/progress.md` (where we are, decisions, what is next) and `docs/project_map.md` (what code exists). Read `docs/data_notes.md` before touching anything about numbers, shifts or seasons.
2. If the user pastes a hand-off prompt, it is newer than the docs where they differ.
3. Say in a few lines what you understood and what the first step is, then wait.
4. At the end of each piece of work, update `docs/progress.md` (and `docs/data_notes.md` for any data issue). Regenerate the map with `python scripts\make_project_map.py` when files are added.

## How to work with Avi (standing rules)

- **One step at a time. Wait for his reply before moving on.** Say what a step does and why before giving it.
- **Never guess and never state an unchecked claim as fact.** Check what exists first (search the repo, read the file). Keep what the data shows separate from what you think the cause is. Say "I don't know" and run a read-only check.
- **Send full updated files, not patches.** Give a ledger with each set: folder, then new / changed / skip. If you do not have the current version of a file, read it from disk (or ask him to attach it); never rewrite a file from memory. With direct file access you may edit in place, but still list what changed.
- **Never delete or rename files** (decision 2026-12-05). Before renaming or removing any name, search the whole repo for it. Tell him what should go; he deletes it himself.
- **Do not replace any written table or data folder until the fix is tested in separate folders and he agrees.** The build scripts take `--staging-root`, `--intermediate-root`, `--out-root` and `--log-dir` for this. Make a backup copy before anything that overwrites data.
- With every set of code files give, in this order: `ruff check --fix .`, `ruff format .`, `ruff check .`, `python -m pytest -q`.
- Use one paste-ready PowerShell block per command set. He is on Windows, PowerShell, conda environment `nhl`, VS Code and GitHub Desktop. New file: `New-Item -ItemType File -Force <path>` then `code <path>`. Existing file: `code <path>`. Multi-line Python goes in a here-string (`@' ... '@ | python -`); nested quotes in `python -c` break. Set `$env:PYTHONIOENCODING = "utf-8"` and `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` when output has box characters.
- If you can run commands yourself, read-only checks are fine; anything that changes files or data waits for his go-ahead.
- **He commits himself, as one big commit**, with the message given as two separate blocks, Summary and Description, ending with the attribution lines your session instructions require. Do not commit or push.
- Code style: all imports at the top of the file; no unnecessary code; every decision tested before building on it.
- Do not add comments or docs that restate the code; do keep `docs/data_notes.md` current for any number that differs from the NHL's and why.

## Principles for the data

- Simple totals come from the NHL boxscore; advanced and on-ice stats come from our own calculation. **Never mix the two in one number.**
- Be transparent (app and `docs/data_notes.md`) about why our numbers differ from the NHL's.
- Season code is the start year (`2021` means 2021-22). Regular season only. 2023-24 onward is in the app; earlier seasons are being added so 3- and 5-season windows work.
- `data/` is gitignored. Natural Stat Trick (NST) files in `data/reference/nst/` are never committed.
- The `scripts/check_*.py` exit with code 0 even when numbers mismatch: read the numbers.
- NHL rule worth remembering: a penalty-shot goal by a team on the power play is a power-play goal, by a shorthanded team a shorthanded goal; even-strength ones are neither.

## Layout and commands (run from the repo root)

- `src/nhl_pipeline/ingest/`: download (`ingest_season.py`, `ingest_reference.py` for the NHL's own reports used only for checks) and `stage_season.py` (writes `data/staging/season=S/*.parquet`).
- `src/nhl_pipeline/transform/`: `build_onice.py`, then in order `build_shot_attempts`, `build_stints`, `build_base_tables`, `build_season_totals`, `build_season_display`, `build_player_advanced`, `build_team_advanced`, `build_team_basic`, `build_player_special_teams`, `build_player_faceoffs`, `build_team_special_teams`, `build_line_tables`, `build_unit_zone_starts`, `build_line_display`, `build_player_app`, `build_team_app` (each `--season S`), then `build_player_percentiles.py --season S` and `build_player_similarity.py`. Core logic modules (plain Python, no I/O, easy to test): `onice.py`, `stints.py`, `shot_attempts.py`, `base_tables.py`, `team_special_teams.py`, `shift_reports.py`.
- `scripts/`: `fill_missing_shifts.py` (repairs shifts from the NHL's HTML reports; modes: default, `--repair`, `--replace-games`), the 12 `check_*.py` (base_tables, goalie_totals, line_tables, player_advanced, player_faceoffs, player_special_teams, reference_toi, season_totals, stints, team_advanced, team_basic, team_special_teams) plus `check_against_nst.py`, many `diagnose_*.py`, `export_app_data.py` (writes `app_data/`), `weekly_update.ps1` (updates the season in progress end to end), `make_project_map.py`.
- `tests/` (pytest), `docs/`, `config/settings.py` (`SEASONS`), `app_data/` (what the app reads; committed).
- Weekly update of the season in progress: `.\scripts\weekly_update.ps1`, then look at the app and commit `app_data/`.

## Gotchas

- **Re-running `stage_season.py` for a season replaces its shifts and so undoes shift repairs.** Redo the repairs (see `docs/data_notes.md` and `docs/progress.md` for the exact order per season), then `build_onice.py` and everything after it.
- Shift repair backups are kept as `shifts.parquet.bak` next to the staging file (first version only, not overwritten).
- The shift chart sometimes holds duplicate shift rows, overlapping rows and junk rows in a shootout period; `onice.py` cleans these. Do not "fix" them again elsewhere.
- Reference reports exist per season under `data/raw/season=S/reference/`; a season in progress has none, so checks that need them fail with FileNotFoundError (expected).
- Check scripts and builds print numbers that are compared against the NHL; changing a boundary rule or a cleaning step moves many tables, so rebuild and re-check the affected seasons, in test folders first.