"""Isolated market-prior experiment; never modifies archived model code."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OT = HERE.parent / "live_ot_tactics_v1"
sys.path.insert(0, str(OT))
import context as ot_context
from context import ROOT, read, write, sha, now, np, VolumeSimulator, V2
from clock_model import ClockSimulator

DATA = ROOT / "data/modeling/market_priors_v1"
OUT = HERE / "results"
EDGE = ROOT / "data/kalshi/analysis/edge_research_v1"
ARCHIVE = ROOT / "data/kalshi/full_history_2026-12-30"
SEED = 20270121
CHECKPOINTS = ["pregame", "p1_600", "halftime", "p2_600", "p2_120", "p2_30"]
DIAGNOSTICS = ["ot1_240", "ot1_60", "pending_p2_120", "pending_p2_30"]
VARIANTS = ["model", "winner_half", "winner_full", "joint_half", "joint_full"]
# Explicit feature boundary: workers never receive realized scores or labels.
INPUT_FIELDS = {
    "game_id", "day", "asof_day", "season", "team_ids", "pace_prior", "ppp_prior",
    "period", "remaining", "score", "possession", "shot_clock", "team_fouls",
    "phase", "timeouts", "clock_running", "pending_ft", "free_throw_queue",
    "observed_box", "shot_clock_uncertain", "shot_clock_options", "arrow_uncertain",
    "arrow", "bonus_uncertain", "rebound_offense", "rim_contact", "shooter",
    "team_ft_probability", "regulation_score",
}


def inputs(state):
    return {k: v for k, v in state.items() if k in INPUT_FIELDS}


def pregame(g):
    return dict(game_id=str(g["game_id"]), day=g["day"], season=g["season"],
        team_ids=[g["home_id"], g["away_id"]], pace_prior=g["pace_prior"],
        ppp_prior=g["ppp_prior"], period=1, remaining=1200., score=[0, 0],
        shot_clock=30., team_fouls=[0, 0], phase="live", timeouts=[4, 4],
        clock_running=True, pending_ft=None, free_throw_queue=[],
        observed_box=[[0.] * 6, [0.] * 6], shot_clock_uncertain=False,
        arrow_uncertain=False, bonus_uncertain=False, rebound_offense=None,
        rim_contact=True, possession=0, arrow=1)


def records(c, sql, args=None):
    q = c.execute(sql, args or [])
    cols = [v[0] for v in q.description]
    return [dict(zip(cols, row)) for row in q.fetchall()]


def verify():
    ot_context.verify_archives()
    manifest = read(OT / "results/artifact_manifest.json")
    for path, digest in manifest["files"].items():
        assert sha(ROOT / path) == digest, path

