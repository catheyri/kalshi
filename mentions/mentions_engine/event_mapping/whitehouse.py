from __future__ import annotations

from datetime import datetime
from typing import Optional

from mentions_engine.models import Event, Market
from mentions_engine.profiles import get_event_source_profile
from mentions_engine.utils import slugify


class WhiteHouseEventMapper:
    name = "whitehouse"

    def supports(self, market: Market) -> bool:
        event_type = market.metadata.get("event_type")
        if isinstance(event_type, str) and event_type:
            return True
        if market.metadata.get("market_family") == "mention" and market.metadata.get("event_family"):
            return True
        source_family = market.metadata.get("source_family")
        return source_family == "whitehouse"

    def map(self, market: Market) -> Optional[Event]:
        if not self.supports(market):
            return None
        event_profile = self._event_profile_for_market(market)
        speaker_name = market.metadata.get("speaker_name", "White House briefing speaker")
        event_date = market.metadata.get("event_date") or self._infer_event_date(market)
        speaker_key = market.metadata.get("speaker_key") or slugify(speaker_name).replace("-", "_")
        event_id = market.event_id or market.metadata.get("event_id")
        if not event_id:
            if event_date:
                event_id = f"{event_profile.source_family}-{speaker_key}-{event_date}"
            else:
                title_seed = market.metadata.get("event_title") or market.title
                event_id = f"{event_profile.source_family}-{slugify(title_seed)}"
        title = market.metadata.get("event_title") or self._default_event_title(speaker_name, event_profile)
        participants = market.metadata.get("participants", speaker_name)
        return Event(
            event_id=event_id,
            event_type=event_profile.event_type,
            title=title,
            category=event_profile.category,
            subcategory=event_profile.subcategory,
            scheduled_start_time=(
                market.metadata.get("source_livestream_after_time")
                or market.metadata.get("scheduled_start_time")
                or market.close_time
            ),
            scheduled_end_time=market.metadata.get("scheduled_end_time") or market.close_time,
            actual_start_time=None,
            actual_end_time=None,
            participants=participants,
            broadcast_network=market.metadata.get("broadcast_network", event_profile.broadcast_network),
            league=None,
            season=None,
            venue=market.metadata.get("venue", event_profile.venue),
            source_priority=event_profile.source_priority,
            broadcast_priority=event_profile.broadcast_priority,
            metadata={
                "mapped_from_market_id": market.market_id,
                "mapping_strategy": "market_metadata",
                "speaker_name": speaker_name,
                "speaker_key": speaker_key,
                "event_profile_key": event_profile.key,
                "source_family": event_profile.source_family,
                "event_family": event_profile.event_family,
                "event_date": event_date,
                "target_phrase": market.metadata.get("target_phrase"),
                "market_close_time": market.close_time,
                "source_livestream_after_time": market.metadata.get("source_livestream_after_time"),
                "source_livestream_channel": market.metadata.get("source_livestream_channel"),
            },
        )

    def _event_profile_for_market(self, market: Market):
        profile_key = market.metadata.get("event_profile_key")
        if isinstance(profile_key, str) and profile_key:
            try:
                return get_event_source_profile(profile_key)
            except KeyError:
                pass
        event_type = market.metadata.get("event_type")
        if isinstance(event_type, str) and event_type:
            for candidate_key in (
                "white_house_press_briefing",
                "nyc_mayors_office_announcement",
            ):
                try:
                    candidate = get_event_source_profile(candidate_key)
                except KeyError:
                    continue
                if candidate.event_type == event_type:
                    return candidate
        return get_event_source_profile("white_house_press_briefing")

    def _default_event_title(self, speaker_name: str, event_profile) -> str:
        if event_profile.event_type == "white_house_press_briefing":
            return f"{speaker_name} White House press briefing"
        return f"{speaker_name} {event_profile.subcategory.replace('_', ' ')}"

    def _infer_event_date(self, market: Market) -> Optional[str]:
        for value in [market.metadata.get("scheduled_start_time"), market.close_time, market.settlement_time]:
            if not value:
                continue
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
            except ValueError:
                continue
        return None
