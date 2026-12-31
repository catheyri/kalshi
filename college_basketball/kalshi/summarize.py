"""Materialize small EDA summaries and an executed, standard-library-only notebook."""
import contextlib
import io
import json
import sqlite3
from pathlib import Path

from .client import read_json, write_json

HERE = Path(__file__).resolve().parent


def summarize(run):
    try:
        run_display = str(run.relative_to(HERE.parents[1]))
    except ValueError:
        run_display = str(run)
    db = sqlite3.connect(f"file:{run / 'cbb.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    manifest = read_json(run / "manifest.json")
    queries = {
        "families": """SELECT market_family,COUNT(*) markets,COUNT(DISTINCT event_ticker) events,
            SUM(status='finalized') settled_markets,SUM(volume_contracts) volume_contracts
            FROM market_overview GROUP BY market_family ORDER BY volume_contracts DESC""",
        "settlement_months": """SELECT substr(settlement_ts,1,7) settlement_month,COUNT(*) markets,
            SUM(volume_contracts) volume_contracts FROM market_overview WHERE status='finalized'
            GROUP BY settlement_month ORDER BY settlement_month""",
        "status": "SELECT status,result,COUNT(*) markets FROM markets GROUP BY status,result ORDER BY status,result",
        "zero_volume": """SELECT market_family,COUNT(*) settled_markets,SUM(volume_contracts=0) zero_volume_markets,
            SUM(volume_contracts IS NULL) unknown_volume_markets FROM market_overview
            WHERE status='finalized' GROUP BY market_family ORDER BY market_family""",
        "top_games": """SELECT event_ticker,event_title,COUNT(*) contracts,SUM(volume_contracts) volume_contracts
            FROM market_overview WHERE market_family='game_winner' AND status='finalized'
            GROUP BY event_ticker,event_title ORDER BY volume_contracts DESC LIMIT 15""",
    }
    summary = {key: [dict(r) for r in db.execute(query)] for key, query in queries.items()}
    summary["counts"] = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                         for table in ["series", "events", "markets", "trades"]}
    if manifest.get("trade_storage", "").startswith("parquet"):
        summary["counts"]["trades"] = db.execute("SELECT COALESCE(SUM(trade_count),0) FROM trade_downloads").fetchone()[0]
    database_name = "cbb.duckdb" if (run / "cbb.duckdb").exists() else "cbb.sqlite"
    summary["dates"] = dict(db.execute("""SELECT MIN(open_time) first_market_open,
        MIN(CASE WHEN status='finalized' THEN settlement_ts END) first_settlement,
        MAX(CASE WHEN status='finalized' THEN settlement_ts END) last_settlement FROM markets""").fetchone())
    write_json(run / "eda_summary.json", summary)
    counts = summary["counts"]
    lines = ["# Kalshi men's college basketball collection", "",
             f"Snapshot started: {manifest['created_at']}. Catalog: **{manifest['catalog_status']}**. "
             f"Individual trades: **{manifest['trades_status']}**.", "",
             f"Database: `{run_display}/{database_name}`.", "",
             f"{counts['markets']:,} contracts across {counts['events']:,} Kalshi events and "
             f"{counts['series']:,} selected series; {counts['trades']:,} individual trades currently loaded.", "",
             f"Earliest market opening: {summary['dates']['first_market_open']}. "
             f"Settlements observed: {summary['dates']['first_settlement']} through {summary['dates']['last_settlement']}.", "",
             "| Market family | Contracts | Kalshi events | Settled | Contract volume |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for r in summary["families"]:
        lines.append(f"| {r['market_family']} | {r['markets']:,} | {r['events']:,} | {r['settled_markets']:,} | {r['volume_contracts']:,.2f} |")
    lines += ["", "Volume counts contracts, not dollars wagered. Different contract families may refer to the same game. "
              "The collection includes active/future contracts; filter `status='finalized'` for settled history.", "",
              "Coverage is the history exposed by Kalshi for the versioned series selection, not an assertion of complete NCAA seasons. "
              "Missing prices/outcomes remain missing. Snapshot quotes and terminal prices must not be treated as pregame odds. "
              "No validated ESPN/NCAA game crosswalk or actual tipoff timestamps have been added.", "",
              "See `validation.json`, `coverage.json`, raw compressed responses and the run manifest beside the database. "
              "Use [eda.sql](eda.sql) or [eda.ipynb](eda.ipynb) to begin exploration."]
    (HERE / "collection_status.md").write_text("\n".join(lines) + "\n")
    cells = [{"cell_type": "markdown", "metadata": {}, "source": [
        "# Kalshi men's CBB: initial exploration\n",
        "Run with the basketball Python environment from anywhere inside the repository.\n",
        "Contract volume is not dollar turnover. Snapshot prices are not pregame odds.\n",
        "Markets from different families can refer to the same basketball game.\n",
    ]}]
    bootstrap = '''import json
from pathlib import Path
root = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "college_basketball/kalshi/series.json").exists())
database = root / RUN_PATH / DATABASE_NAME
CONNECT_DATABASE
def query(sql):
    cursor = db.execute(sql)
    columns = [c[0] for c in cursor.description]
    rows = [dict(zip(columns,r)) for r in cursor.fetchall()]
    print(json.dumps(rows, indent=2,default=str))
    return rows
print(database)
'''
    bootstrap = bootstrap.replace("RUN_PATH", repr(run_display))
    bootstrap = bootstrap.replace("DATABASE_NAME", repr(database_name))
    bootstrap = bootstrap.replace("CONNECT_DATABASE",
        'import duckdb\ndb = duckdb.connect(str(database),read_only=True)' if database_name.endswith("duckdb")
        else 'import sqlite3\ndb = sqlite3.connect("file:" + str(database) + "?mode=ro",uri=True)')
    codes = [bootstrap] + [f"# {name.replace('_', ' ').title()}\n{name} = query({sql!r})\n" for name, sql in queries.items()] + ["db.close()\n"]
    namespace = {}
    for i, code in enumerate(codes, 1):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exec(code, namespace)
        cells.append({"cell_type": "code", "metadata": {}, "execution_count": i,
                      "source": code.splitlines(keepends=True),
                      "outputs": [{"output_type": "stream", "name": "stdout", "text": output.getvalue().splitlines(keepends=True)}] if output.getvalue() else []})
    notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
                "nbformat": 4, "nbformat_minor": 4}
    (HERE / "eda.ipynb").write_text(json.dumps(notebook, indent=1) + "\n")
    db.close()
    print(json.dumps({"counts": counts, "dates": summary["dates"]}, indent=2))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    summarize(args.run_dir.resolve())
