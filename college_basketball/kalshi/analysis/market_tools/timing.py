"""Feed chronology and season-specific conference metadata, without model fits."""
from .storage import rows, timestamp


def play_evidence(c, game_ids):
    """Read attached bulk.espn_pbp; preserve the original research definitions."""
    return rows(c, """WITH p AS (
      SELECT game_id::VARCHAR game_id,game_play_number,try_cast(wallclock AS TIMESTAMPTZ) ts,
        period_number,clock_display_value,home_score,away_score,type_text,text,
        try_cast(split_part(clock_display_value,':',1) AS DOUBLE)*60+
        try_cast(split_part(clock_display_value,':',2) AS DOUBLE) clock_seconds_left,
        lag(home_score+away_score) OVER(PARTITION BY game_id ORDER BY game_play_number) previous_score_total
      FROM bulk.espn_pbp WHERE game_id::VARCHAR IN (SELECT unnest(?))), flags AS (
      SELECT *,period_number=1 AND clock_seconds_left>0 AND clock_seconds_left<1200
        AND type_text NOT IN ('Substitution','End Period','End Game') ordinary_play,
        period_number=1 AND home_score+away_score>0 AND
          (previous_score_total IS NULL OR home_score+away_score!=previous_score_total) score_change,
        period_number=1 AND lower(text)='start game' AND clock_display_value='20:00' explicit_start
      FROM p)
      SELECT game_id,min(ts) FILTER(WHERE period_number=1 AND home_score+away_score>0) first_nonzero_ts,
        min(ts) FILTER(WHERE score_change) first_score_change_ts,
        min(ts) FILTER(WHERE ordinary_play) first_ordinary_ts,
        min(game_play_number) FILTER(WHERE explicit_start) start_marker_play,
        min(game_play_number) FILTER(WHERE score_change) first_score_change_play,
        min(game_play_number) FILTER(WHERE ordinary_play) first_ordinary_play,
        arg_min(type_text,ts) FILTER(WHERE score_change) earliest_score_type,
        arg_min(text,ts) FILTER(WHERE score_change) earliest_score_text,
        count(*) FILTER(WHERE ordinary_play AND ts IS NULL) missing_ordinary_wallclocks,
        count(*) FILTER(WHERE score_change AND ts IS NULL) missing_score_wallclocks,
        count(*) FILTER(WHERE explicit_start) explicit_start_markers
      FROM flags GROUP BY 1 ORDER BY 1""", [game_ids])


def audit_timing(game, evidence):
    flags = []
    start = game.get("start_ts")
    if not start or not evidence or evidence.get("start_marker_play") is None:
        return dict(flags=["missing_start_or_play_evidence"], start_delay_seconds=None)
    start = timestamp(start)
    for name in ["first_nonzero_ts", "first_score_change_ts", "first_ordinary_ts"]:
        if evidence[name] is None:
            flags.append("missing_"+name)
        elif timestamp(evidence[name]) < start:
            flags.append(name+"_before_start_marker")
    if any(evidence[k] is not None and evidence[k] < evidence["start_marker_play"]
           for k in ["first_score_change_play", "first_ordinary_play"]):
        flags.append("play_sequence_before_start_marker")
    for name in ["missing_ordinary_wallclocks", "missing_score_wallclocks"]:
        if evidence[name]:
            flags.append(name)
    delay = (start-timestamp(game["scheduled_start"])).total_seconds() if game.get("scheduled_start") else None
    return dict(flags=flags, start_delay_seconds=delay)


def conference_metadata(c, game_ids):
    result = rows(c, """SELECT game_id::VARCHAR game_id,season,home_id,away_id,
        home_conference_id,away_conference_id,conference_competition conference_game,
        CASE WHEN home_conference_id IS NOT NULL AND away_conference_id IS NOT NULL
          THEN home_conference_id=away_conference_id END same_conference_ids,
        season_type,tournament_id FROM bulk.espn_schedule
        WHERE game_id::VARCHAR IN (SELECT unnest(?)) ORDER BY game_id""", [game_ids])
    if len(result) != len({r["game_id"] for r in result}):
        raise ValueError("Duplicate schedule identity")
    return result
