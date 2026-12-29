"""Small source-access and consistency audit, not a possession reconstruction engine.

Run with college_basketball/.venv/bin/python from any directory. Downloads are
cached under this project's ignored data directory; only aggregate audit output
belongs in Git. No credentials or modules from other projects are used.
"""

import hashlib
import json
import re
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pdfplumber
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "pbp_research"
SOURCES = {
    "pbp_2025.parquet": "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/ncaa_mbb_pbp/ncaa_mbb_pbp_2025.parquet",
    "possessions_2025.parquet": "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/ncaa_mbb_possessions/ncaa_mbb_possessions_2025.parquet",
    "coverage.parquet": "https://raw.githubusercontent.com/sportsdataverse/ncaa-mbb-hoops-data/main/mbb/ncaa_mbb_schedule_coverage.parquet",
    "duke_sidearm.json": "https://goduke.com/api/livestats?game_id=23927&detail=full",
    "maryland_ot.html": "https://static.umterps.com/custompages/stats/mbb/2024-25/011625nu.htm",
    "espn_sample.json": "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401708421",
    "duke_ncstate_gamebook.pdf": "https://goduke.com/documents/download/2025/1/28/Duke_MBB_vs._NC_State_Final_Game_Book.PDF",
}


def cache_file(name, url):
    path = CACHE / name
    if not path.exists():
        temporary = path.with_suffix(path.suffix + ".part")
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "CollegeBasketballResearch/0.1"}
            )
            with urllib.request.urlopen(request, timeout=45) as response:
                with temporary.open("wb") as target:
                    size = 0
                    while chunk := response.read(1024 * 1024):
                        size += len(chunk)
                        if size > 120 * 1024 * 1024:
                            raise ValueError(f"Unexpectedly large response: {name}")
                        target.write(chunk)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return {
        "url": url,
        "bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "local_file_modified_at_utc": datetime.fromtimestamp(
            path.stat().st_mtime, timezone.utc
        ).isoformat(),
    }


def rows(connection, query):
    result = connection.execute(query)
    columns = [column[0] for column in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    report = {
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_attribution": "NCAA-derived tables: SportsDataverse ncaa-mbb-hoops-data (repository declares CC BY 4.0). School samples: Duke and Maryland athletics. ESPN sample: ESPN.",
        "limitations": [
            "Coverage percentages use the provider's own schedule denominator, not an independently audited full schedule.",
            "Team scoring mismatches flag unsafe aggregation of possession pts by poss_team; they do not prove possession counts are wrong.",
            "HTML timed rows and PDF timed lines are not normalized event or possession counts.",
            "Cached source files can differ from current upstream releases; hashes identify the exact inputs.",
        ],
        "files": {name: cache_file(name, url) for name, url in SOURCES.items()},
    }
    c = duckdb.connect()
    for view, name in [("pbp", "pbp_2025"), ("poss", "possessions_2025"), ("coverage", "coverage")]:
        c.read_parquet(str(CACHE / f"{name}.parquet")).create_view(view)
    report["provider_coverage"] = rows(c, "SELECT season,n_games,pct_in_pbp,pct_in_possessions FROM coverage ORDER BY season")
    report["pbp"] = rows(c, """
        SELECT count(*) events, count(DISTINCT contest_id) games,
          count(DISTINCT espn_game_id) matched_espn_games,
          count(*) FILTER(WHERE clock IS NULL) missing_clocks,
          count(*) FILTER(WHERE poss_team IS NULL) missing_possession_team,
          count(DISTINCT contest_id) FILTER(WHERE status<>'CLEAN') games_with_lineup_flags,
          count(DISTINCT contest_id) FILTER(WHERE order_repair IS NOT NULL) games_with_order_repairs,
          count(*) FILTER(WHERE event_result='made' AND event_team<>poss_team) made_events_on_other_team_possession
        FROM pbp
    """)[0]
    report["possessions"] = rows(c, """
        SELECT count(*) rows, count(DISTINCT (contest_id,poss_num)) unique_possessions,
          count(DISTINCT contest_id) games,
          count(*) FILTER(WHERE last_event_time<0) negative_duration,
          count(*) FILTER(WHERE last_event_time IS NULL) missing_duration,
          quantile_cont(last_event_time,[0.01,0.5,0.99]) duration_seconds_p01_p50_p99
        FROM poss
    """)[0]
    report["consistency"] = rows(c, """
        WITH final AS (
          SELECT contest_id,last(home_running_score ORDER BY game_play_number) home_final,
            last(away_running_score ORDER BY game_play_number) away_final,max(period) periods
          FROM pbp GROUP BY 1
        ), points AS (
          SELECT contest_id,sum(pts) FILTER(WHERE poss_team=home) home_pts,
            sum(pts) FILTER(WHERE poss_team=away) away_pts,
            count(*) FILTER(WHERE poss_team=home) hp,
            count(*) FILTER(WHERE poss_team=away) ap FROM poss GROUP BY 1
        )
        SELECT count(*) games,
          count(*) FILTER(WHERE home_final<>home_pts OR away_final<>away_pts) team_points_mismatch_games,
          count(*) FILTER(WHERE home_final+away_final<>home_pts+away_pts) total_points_mismatch_games,
          count(*) FILTER(WHERE abs(hp-ap)>2) possession_count_imbalance_over_two_games,
          quantile_cont((hp+ap)*0.5*40/(40+5*greatest(periods-2,0)),[.01,.5,.99])
            unvalidated_pace_per_40_p01_p50_p99
        FROM final JOIN points USING(contest_id)
    """)[0]
    report["auburn_kentucky_possessions"] = rows(c, """
        SELECT poss_team,count(*) possessions,sum(pts) naively_attributed_points
        FROM poss WHERE espn_game_id='401708421' GROUP BY poss_team ORDER BY poss_team
    """)
    report["auburn_kentucky_flagrant_example"] = rows(c, """
        SELECT game_play_number,clock,event_team,event_description,shot_value,
          poss_team,poss_num,ft_kind FROM pbp
        WHERE espn_game_id='401708421' AND event_result='made' AND event_team<>poss_team
        ORDER BY game_play_number
    """)
    c.close()

    espn = json.loads((CACHE / "espn_sample.json").read_text())
    estimates = []
    for box in espn["boxscore"]["teams"]:
        stats = {item["name"]: item["displayValue"] for item in box["statistics"]}
        fga = int(stats["fieldGoalsMade-fieldGoalsAttempted"].split("-")[1])
        fta = int(stats["freeThrowsMade-freeThrowsAttempted"].split("-")[1])
        orb, turnovers = int(stats["offensiveRebounds"]), int(stats["totalTurnovers"])
        estimates.append({"team": box["team"]["displayName"], "fga": fga,
                          "fta": fta, "orb": orb, "turnovers": turnovers,
                          "estimated_possessions": fga - orb + turnovers + .475 * fta})
    report["espn_sample"] = {
        "events": len(espn["plays"]), "box_estimates": estimates,
        "average_box_possessions": sum(x["estimated_possessions"] for x in estimates) / 2,
        "final_scores": [{"team": t["team"]["displayName"], "score": t["score"]}
                         for t in espn["header"]["competitions"][0]["competitors"]],
    }
    sidearm = json.loads((CACHE / "duke_sidearm.json").read_text())
    plays = sidearm["Plays"]
    report["sidearm_sample"] = {
        "events": len(plays), "actions": dict(Counter(p["Action"] for p in plays)),
        "missing_clocks": sum(p.get("ClockSeconds") is None for p in plays),
        "periods": sorted({p["Period"] for p in plays}),
        "teams": {key: {field: sidearm["Game"][key][field] for field in ["Name", "Score"]}
                  for key in ["HomeTeam", "VisitingTeam"]},
    }
    html = BeautifulSoup((CACHE / "maryland_ot.html").read_text(), "html.parser")
    tables = []
    for index, table in enumerate(html.find_all("table")):
        timed = [row for row in table.find_all("tr") if any(
            re.fullmatch(r"\d{2}:\d{2}", cell.get_text(" ", strip=True))
            for cell in row.find_all(["td", "th"]))]
        if timed:
            tables.append({"html_table_index": index, "timed_rows": len(timed)})
    report["maryland_html_sample"] = {"timed_tables": tables, "timed_rows": sum(t["timed_rows"] for t in tables)}
    with pdfplumber.open(CACHE / "duke_ncstate_gamebook.pdf") as pdf:
        pages = []
        for index, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if "Official Basketball Play by Play" in text:
                count = sum(bool(re.match(r"^\d{2}:\d{2}\b", line)) for line in text.splitlines())
                pages.append({"page": index + 1, "timed_lines": count})
        report["pdf_sample"] = {"pages": len(pdf.pages), "pbp_pages": pages,
                                "timed_lines": sum(p["timed_lines"] for p in pages)}
    output = ROOT / "research" / "play_by_play_audit.json"
    output.write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(json.dumps({"report": str(output), "pbp": report["pbp"],
                      "consistency": report["consistency"]}, indent=2))


if __name__ == "__main__":
    main()
