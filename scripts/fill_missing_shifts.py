"""Fill games the shift-chart API has no shifts for from the NHL's HTML time-on-ice reports (Phase 5).

For 2024-25, 57 games (shift_status 'none_from_nhl', ids 2024021235 to 2024021291) have no shifts from the API. The
HTML reports exist for them and agree exactly with the API on games that have both (scripts/compare_html_shifts.py).
This reads the reports of every such game, matches players to ids by jersey number through the boxscore, and checks
each player's total shift time against the boxscore's time on ice. With --write it then:

  * appends the shifts to data/staging/season=<season>/shifts.parquet (shift_id is empty: the report has none),
  * sets those games' shift_status to 'ok' and records shift_source = 'html_report' (every other game: 'api'),
  * keeps the first version of both files next to them as shifts.parquet.bak and games.parquet.bak.

Without --write it only reports (and saves the pages in data/scratch), so look at that first. A game with a player the
boxscore cannot match, or whose times differ from the boxscore by more than 2 seconds for any player, is not loaded
unless it is listed after --force. Run from the repo root with the `nhl` environment active:

    python scripts/fill_missing_shifts.py --season 2024                 # report only, about 6 minutes the first time
    python scripts/fill_missing_shifts.py --season 2024 --write

After --write, rebuild everything downstream of the shifts (README step 3 onward). Re-running staging replaces
games.parquet and shifts.parquet, so run this again afterwards.

--repair is the second job. A game the API does have shifts for can still lack some of them (2022-23: 4 games, most
of them a goalie's last shift). It looks for players whose API shifts add up to more than 2 seconds under the boxscore's
time on ice, reads the report of those games, and for each such player whose report shifts add up to the boxscore's
time on ice within 2 seconds, replaces his shifts in that game with the report's. Other players, and games.parquet, are
left as they are. Players the report cannot fix are listed and left alone. With --write it keeps the first version as
shifts.parquet.bak and writes data/logs/shift_repairs_<season>.json:

    python scripts/fill_missing_shifts.py --season 2022 --repair            # report only
    python scripts/fill_missing_shifts.py --season 2022 --repair --write

--replace-games is the third job. --repair swaps in the report's shifts for the short players only, so in a game whose
API shifts are mistimed for many players (2021-22: game 2021020566, where 555 of 850 shifts match the report) the
game ends up with two clocks and too many or too few skaters on the ice. --replace-games GAME [GAME ...] takes the
same path as the first job (all of a game's shifts from the report, the same checks against the boxscore, --force,
games.parquet marked 'html_report') but for the games you name, whatever their shift_status:

    python scripts/fill_missing_shifts.py --season 2021 --replace-games 2021020566            # report only
    python scripts/fill_missing_shifts.py --season 2021 --replace-games 2021020566 --write

Try it on a copy first (copy data/staging/season=<season> into a new folder and pass --staging-root with that
folder): the .bak files hold the first version only and are not overwritten.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src" / "nhl_pipeline" / "transform"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from compare_html_shifts import fetch  # noqa: E402
from shift_reports import (  # noqa: E402
    games_with_short_players,
    parse_report,
    repairs,
    shift_rows,
    to_staging_row,
    toi_differences,
)

MISSING_STATUS = "none_from_nhl"
KEY_SCALE = 100_000_000  # game_id * KEY_SCALE + player_id is one number per player of a game


def build_game(game_id, players, team_ids, abbrevs, fetch_report):
    """(staging rows, problems) of one game. `players` are its boxscore_players rows; `fetch_report(side)` gives the
    HTML of the 'TH' or 'TV' report. problems lists players without an id and players whose total shift time differs
    from the boxscore by more than 2 seconds."""
    rows, unmatched = [], []
    for side, home_or_away in (("TH", "home"), ("TV", "away")):
        ids = {p["sweater_number"]: p["player_id"] for p in players if p["home_or_away"] == home_or_away}
        team_id = team_ids[home_or_away]
        found, missing = shift_rows(game_id, team_id, parse_report(fetch_report(side)), ids)
        rows += found
        unmatched += missing
    toi = {p["player_id"]: p["toi_seconds"] for p in players}
    return rows, {"unmatched": unmatched, "toi": toi_differences(rows, toi)}


def repair_game(game_id, players, team_ids, abbrevs, fetch_report, short_ids):
    """(fixed, not fixable, unmatched) for the short players of one game. `fixed` is {player_id: shift rows from the
    report} for each short player whose report shifts match the boxscore's time on ice; `not fixable` lists
    (player_id, seconds in the report, seconds in the boxscore) for the others; `unmatched` the report's players
    without an id."""
    rows, problems = build_game(game_id, players, team_ids, abbrevs, fetch_report)
    toi = {p["player_id"]: p["toi_seconds"] for p in players}
    fixed, unfixable = repairs(rows, short_ids, toi)
    return fixed, unfixable, problems["unmatched"]


def repair_season(args):
    """--repair: replace the shifts of players the API left short, from the report (see the top of this file)."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    staging = args.staging_root / f"season={args.season}"
    games = pq.read_table(staging / "games.parquet").to_pylist()
    by_id = {r["game_id"]: r for r in games}
    own_shifts = {r["game_id"] for r in games if r["shift_status"] == "ok" and r.get("shift_source") != "html_report"}
    shifts = pq.read_table(staging / "shifts.parquet")
    distinct = shifts.group_by(["game_id", "player_id", "period", "start_game_seconds", "end_game_seconds"]).aggregate(
        [("shift_number", "count")]
    )
    seconds = pc.subtract(distinct["end_game_seconds"], distinct["start_game_seconds"])
    per_player = (
        pa.table({"game_id": distinct["game_id"], "player_id": distinct["player_id"], "seconds": seconds})
        .group_by(["game_id", "player_id"])
        .aggregate([("seconds", "sum")])
    )
    api_totals = {(r["game_id"], r["player_id"]): r["seconds_sum"] for r in per_player.to_pylist()}
    box = pq.read_table(
        staging / "boxscore_players.parquet",
        columns=["game_id", "team_id", "home_or_away", "player_id", "sweater_number", "toi_seconds"],
    ).to_pylist()
    box = [row for row in box if row["game_id"] in own_shifts]
    short = games_with_short_players(api_totals, box)
    todo = sorted(short)[: args.limit] if args.limit else sorted(short)
    if not todo:
        print(f"Season {args.season}: no game has a player whose API shifts are short of the boxscore. Nothing to do.")
        return
    mode = "will write" if args.write else "report only"
    print(f"Season {args.season}: {len(todo)} games with short players ({mode})")

    pairs = shifts.group_by("team_id").aggregate([("team", "min")]).to_pylist()
    abbrevs = {row["team_id"]: row["team_min"] for row in pairs}
    new_rows, replaced, log = [], [], []
    for game_id in todo:
        players = [row for row in box if row["game_id"] == game_id]
        team_ids = {"home": by_id[game_id]["home_team_id"], "away": by_id[game_id]["away_team_id"]}
        fixed, unfixable, unmatched = repair_game(
            game_id, players, team_ids, abbrevs, lambda side, g=game_id: fetch(g, side, args.pause), short[game_id]
        )
        print(
            f"{game_id}: {len(short[game_id])} short players, {len(fixed)} fixed from the report"
            + (f", NOT FIXABLE {unfixable}" if unfixable else "")
            + (f", report players without an id {unmatched}" if unmatched else "")
        )
        names = {t: abbrevs.get(t) for t in team_ids.values()}
        for player_id, rows in fixed.items():
            replaced.append(game_id * KEY_SCALE + player_id)
            new_rows += [to_staging_row(r, names.get(r["team_id"]), args.season) for r in rows]
            log.append(
                {
                    "game_id": game_id,
                    "player_id": player_id,
                    "api_seconds": api_totals.get((game_id, player_id), 0),
                    "report_seconds": sum(r["end_game_seconds"] - r["start_game_seconds"] for r in rows),
                    "report_shifts": len(rows),
                }
            )
    print(f"\n{len(log)} players fixed in {len(todo)} games, {len(new_rows)} shift rows")
    if not args.write:
        print("Report only. Run again with --write to change the staging tables.")
        return

    backup = staging / "shifts.parquet.bak"
    if not backup.exists():
        shutil.copy2(staging / "shifts.parquet", backup)
    combined = pc.add(pc.multiply(shifts["game_id"], KEY_SCALE), shifts["player_id"])
    keep = pc.invert(pc.is_in(combined, value_set=pa.array(replaced, pa.int64())))
    merged = pa.concat_tables([shifts.filter(keep), pa.Table.from_pylist(new_rows, schema=shifts.schema)])
    pq.write_table(merged, staging / "shifts.parquet", compression="zstd")
    log_path = REPO_ROOT / "data" / "logs" / f"shift_repairs_{args.season}.json"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(log, indent=2))
    print(f"Replaced the shifts of {len(log)} players and wrote {log_path}")


def main():
    parser = argparse.ArgumentParser(description="Fill games with no API shifts from the NHL's HTML reports.")
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--write", action="store_true", help="change the staging tables (default: report only)")
    parser.add_argument(
        "--repair", action="store_true", help="instead, repair players whose API shifts are short of the boxscore"
    )
    parser.add_argument(
        "--replace-games",
        type=int,
        nargs="+",
        default=[],
        help="instead, replace all shifts of these games with the report's (see the top of this file)",
    )
    parser.add_argument("--force", type=int, nargs="*", default=[], help="load these games even with problems")
    parser.add_argument("--limit", type=int, help="only the first N missing games (a trial)")
    parser.add_argument("--pause", type=float, default=3.0)
    parser.add_argument(
        "--staging-root",
        type=Path,
        default=REPO_ROOT / "data" / "staging",
        help="folder holding season=<season> (default data/staging); point it at a copy to try a change first",
    )
    args = parser.parse_args()
    if args.repair:
        repair_season(args)
        return
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    staging = args.staging_root / f"season={args.season}"
    games = pq.read_table(staging / "games.parquet")
    rows = games.to_pylist()
    if args.replace_games:
        known = {r["game_id"] for r in rows}
        unknown = [g for g in args.replace_games if g not in known]
        if unknown:
            print(f"Season {args.season}: games not in games.parquet: {unknown}. Nothing done.")
            return
        missing = sorted(set(args.replace_games))
        what = "games to replace from the report"
    else:
        missing = sorted(r["game_id"] for r in rows if r["shift_status"] == MISSING_STATUS)
        what = "games without API shifts"
    if args.limit:
        missing = missing[: args.limit]
    if not missing:
        print(f"Season {args.season}: no games with shift_status '{MISSING_STATUS}'. Nothing to do.")
        return
    print(f"Season {args.season}: {len(missing)} {what} ({'will write' if args.write else 'report only'})")

    shifts = pq.read_table(staging / "shifts.parquet")
    pairs = shifts.group_by("team_id").aggregate([("team", "min")]).to_pylist()
    abbrevs = {row["team_id"]: row["team_min"] for row in pairs}
    box = pq.read_table(
        staging / "boxscore_players.parquet",
        columns=["game_id", "team_id", "home_or_away", "player_id", "sweater_number", "toi_seconds"],
    )
    by_id = {r["game_id"]: r for r in rows}
    loaded, new_rows = [], []
    for game_id in missing:
        players = pc.filter(box, pc.equal(box["game_id"], game_id)).to_pylist()
        team_ids = {"home": by_id[game_id]["home_team_id"], "away": by_id[game_id]["away_team_id"]}
        game_rows, problems = build_game(
            game_id, players, team_ids, abbrevs, lambda side, g=game_id: fetch(g, side, args.pause)
        )
        bad = bool(problems["unmatched"] or problems["toi"])
        status = "PROBLEM" if bad else "ok"
        print(
            f"{game_id}: {len(game_rows):4d} shifts  {status}"
            + (f"  unmatched {problems['unmatched']}  toi differences {problems['toi'][:4]}" if bad else "")
        )
        if not bad or game_id in args.force:
            loaded.append(game_id)
            names = {t: abbrevs.get(t) for t in team_ids.values()}
            new_rows += [to_staging_row(r, names.get(r["team_id"]), args.season) for r in game_rows]
    print(f"\n{len(loaded)} of {len(missing)} games are clean, {len(new_rows)} shift rows")
    if not args.write:
        print("Report only. Run again with --write to change the staging tables.")
        return

    for name in ("shifts.parquet", "games.parquet"):
        backup = staging / (name + ".bak")
        if not backup.exists():
            shutil.copy2(staging / name, backup)
    keep = pc.invert(pc.is_in(shifts["game_id"], value_set=pa.array(loaded, pa.int64())))
    merged = pa.concat_tables([shifts.filter(keep), pa.Table.from_pylist(new_rows, schema=shifts.schema)])
    pq.write_table(merged, staging / "shifts.parquet", compression="zstd")

    loaded_set = set(loaded)
    for row in rows:
        previous = row.get("shift_source")
        if row["game_id"] in loaded_set:
            row["shift_status"], row["shift_source"] = "ok", "html_report"
        else:
            row["shift_source"] = previous or ("api" if row["shift_status"] == "ok" else None)
    schema = games.schema
    if "shift_source" not in schema.names:
        schema = schema.append(pa.field("shift_source", pa.string()))
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), staging / "games.parquet", compression="zstd")
    print(f"Wrote {len(new_rows)} shift rows and updated {len(loaded)} games in {staging}")


if __name__ == "__main__":
    main()
