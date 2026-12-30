"""Paired raw-feed defects; derived control clues are recomputed afterward."""
from copy import deepcopy
from event_alignment import _ncaa_identity, _espn_identity, _seconds
from reconstruct import clock_seconds


def _clock(seconds):
    return f"{int(seconds)//60:02d}:{int(seconds)%60:02d}"


def corrupt_raw(raw, references, kind, rng):
    rows, refs = deepcopy(raw), deepcopy(references)
    removed, forced = set(), []
    if kind in {"missing_rebound", "three_missing_rebounds", "delayed_rebound"}:
        candidates = [
            r
            for r in rows
            if r["event_type"] in {"Offensive Rebound", "Defensive Rebound"}
            and 30
            < (clock_seconds(r["clock"]) or 0)
            < (1170 if r["period"] <= 2 else 270)
            and _ncaa_identity(r) is not None
        ]
        n = 3 if kind == "three_missing_rebounds" else 1
        if len(candidates) < n:
            return None
        selected = rng.sample(candidates, n)
        keys = {(_ncaa_identity(r), _seconds(r["clock"])) for r in selected}
        ids = [r["game_play_number"] for r in selected]
        if kind == "delayed_rebound":
            for r in selected:
                r["clock"] = _clock(clock_seconds(r["clock"]) - 7)
            for r in refs:
                if (_espn_identity(r), _seconds(r.get("clock_display_value"))) in keys:
                    r["clock_display_value"] = _clock(
                        _seconds(r["clock_display_value"]) - 7
                    )
        else:
            removed = set(ids)
            refs = [
                r
                for r in refs
                if (_espn_identity(r), _seconds(r.get("clock_display_value")))
                not in keys
            ]
    elif kind == "unknown_ft_role":
        candidates = [r for r in rows if r["event_type"] == "Free Throw"]
        if not candidates:
            return None
        selected = rng.choice(candidates)
        period, clock = selected["period"], clock_seconds(selected["clock"])
        trip = [
            r
            for r in rows
            if r["event_type"] == "Free Throw"
            and r["period"] == period
            and r["clock"] == selected["clock"]
        ]
        ids = [r["game_play_number"] for r in trip]
        # Remove actual administration metadata from BOTH feeds. No previously
        # prepared foul/control constraints survive this deletion.
        removed = {
            r["game_play_number"]
            for r in rows
            if r["period"] == period
            and r["event_type"] in {"Commits Foul", "Draw Foul"}
            and abs(clock_seconds(r["clock"]) - clock) <= 2
        }
        refs = [
            r
            for r in refs
            if not (
                r.get("period_number") == period
                and "foul" in (r.get("type_text") or "").lower()
                and _seconds(r.get("clock_display_value")) is not None
                and abs(_seconds(r["clock_display_value"]) - clock) <= 2
            )
        ]
        forced = [
            {
                "code": "ambiguous_penalty_assignment",
                "event_ids": ids,
                "detail": "Synthetic loss of foul administration metadata; all actual FT attempts/results preserved.",
            }
        ]
    else:
        raise ValueError(kind)
    rows = [r for r in rows if r["game_play_number"] not in removed]
    return (
        rows,
        refs,
        forced,
        {
            "kind": kind,
            "event_ids": ids,
            "removed_event_ids": sorted(removed),
            "level": "raw_ncaa_and_matching_espn_then_reprepare",
        },
    )
