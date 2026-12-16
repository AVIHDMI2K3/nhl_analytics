<#
Weekly update of the season in progress: download the new games, rebuild every table of that season, export
app_data/ and run the tests. It stops at the first failed step, and when a check on the data looks wrong, so a bad
week never reaches the app. Nothing is committed: look at the result, then commit app_data/ yourself.

Run it with the nhl conda environment active:

    .\scripts\weekly_update.ps1
    .\scripts\weekly_update.ps1 -Season 2026 -SkipTests

What it does not do, because it is not weekly work:
  - The windows of the last 3 and 5 seasons end at the newest finished season, so they change only when a season
    finishes. Then run this script once more after the last game, and after it, with F the finished season's start
    year (the scripts are in src/nhl_pipeline/transform):
        build_player_window_percentiles.py --size 3 --through F
        build_player_window_percentiles.py --size 5 --through F
        build_player_window_similarity.py --size 3
        build_player_window_similarity.py --size 5
        python scripts/export_app_data.py
  - When a new season starts, add its start year to SEASONS in config/settings.py and to DEFAULT_SEASONS in
    scripts/export_app_data.py, and run this script with -Season set to it (or change the default below).
  - The tables of finished seasons are not rebuilt.
#>
param(
    [int]$Season = 2026,
    [switch]$SkipTests
)

Set-Location (Join-Path $PSScriptRoot "..")
$transform = "src/nhl_pipeline/transform"

& python -c "import pyarrow, pandas, duckdb" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Python cannot import pyarrow, pandas and duckdb. Activate the nhl conda environment first: conda activate nhl"
    exit 1
}

function Invoke-Step {
    param([string]$Title, [string[]]$Arguments)
    Write-Host ""
    Write-Host "=== $Title"
    & python @Arguments | Tee-Object -Variable captured | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $Title"
        exit 1
    }
    $script:output = $captured -join "`n"
}

# 1. New games. --recheck-empty asks again for games whose shift chart was empty last time.
Invoke-Step "Download new games" @("src/nhl_pipeline/ingest/ingest_season.py", "--season", $Season, "--recheck-empty", "--refresh-days", "7")
Invoke-Step "Stage the season" @("src/nhl_pipeline/ingest/stage_season.py", "--season", $Season)

# 2. Games the NHL still has no shift chart for: fill them from the HTML reports (README step 2b).
Invoke-Step "Fill missing shifts from the HTML reports" @("scripts/fill_missing_shifts.py", "--season", $Season, "--write")
if ($script:output -match "(\d+) of (\d+) games are clean") {
    if ($Matches[1] -ne $Matches[2]) {
        Write-Host "STOP: only $($Matches[1]) of $($Matches[2]) games without API shifts could be filled. Look at them before going on."
        exit 1
    }
}

# 3. On-ice tables, with a check against the boxscore plus/minus (99.9% exact in every season so far).
Invoke-Step "Build the on-ice tables" @("$transform/build_onice.py", "--season", $Season)
if ($script:output -match "exact match\s+\d+\s+\(([\d.]+)%\)") {
    $exact = [double]::Parse($Matches[1], [Globalization.CultureInfo]::InvariantCulture)
    if ($exact -lt 99.0) {
        Write-Host "STOP: plus/minus matches the boxscore for only $exact% of skater-games (expected about 99.9%)."
        exit 1
    }
} else {
    Write-Host "STOP: could not read the plus/minus check from the on-ice build output."
    exit 1
}

# 4. Metrics tables, in the order each one needs the one before it.
$builds = "build_shot_attempts", "build_stints", "build_base_tables", "build_season_totals", "build_season_display",
    "build_player_advanced", "build_team_advanced", "build_team_basic", "build_player_special_teams",
    "build_player_faceoffs", "build_team_special_teams", "build_line_tables", "build_unit_zone_starts",
    "build_line_display", "build_player_app", "build_team_app"
foreach ($build in $builds) {
    Invoke-Step $build @("$transform/$build.py", "--season", $Season)
}

# 5. Percentiles (the pool minimum and the small-sample pull are worked out from the games played), then similarity over every season.
Invoke-Step "Build the percentiles" @("$transform/build_player_percentiles.py", "--season", $Season)
Invoke-Step "Build the similarity table" @("$transform/build_player_similarity.py")

# 6. Copy what the app reads, then test.
Invoke-Step "Export app_data" @("scripts/export_app_data.py")
if (-not $SkipTests) {
    Invoke-Step "Run the tests" @("-m", "pytest", "-q")
}

Write-Host ""
Write-Host "Done. Changed files in app_data:"
git status --short app_data
Write-Host "Look at the app, then commit app_data (for example: Update 2026-27 through <date>)."


