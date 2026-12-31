"""Read current progress without interfering with the backfill."""
import argparse
import json
import os
import shutil
import sqlite3
from pathlib import Path

from .client import read_json


def status(run):
    manifest = read_json(run / "manifest.json")
    db = sqlite3.connect(f"file:{run / 'cbb.sqlite'}?mode=ro",uri=True)
    total = db.execute("SELECT COUNT(*) FROM markets").fetchone()[0]
    completed,trades = db.execute("SELECT COUNT(*),COALESCE(SUM(trade_count),0) FROM trade_downloads").fetchone()
    db.close()
    job = read_json(run / "job.json") if (run / "job.json").exists() else {}
    alive = False
    if job.get("pid"):
        try:
            os.kill(job["pid"],0)
            alive = True
        except ProcessLookupError:
            pass
    return {"catalog_status":manifest["catalog_status"],"trades_status":manifest["trades_status"],
            "total_markets":total,"markets_downloaded":completed,"markets_remaining":total-completed,
            "trades_downloaded":trades,"process_running":alive,"pid":job.get("pid"),
            "requests_since_resume":manifest.get("requests"),"retries_since_resume":manifest.get("retries"),
            "errors":manifest.get("errors",[]),"free_disk_gb":round(shutil.disk_usage(run).free/1e9,2),
            "database":str(run/'cbb.duckdb'),"log":str(run/'trades.log')}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(status(args.run_dir.resolve()),indent=2))
