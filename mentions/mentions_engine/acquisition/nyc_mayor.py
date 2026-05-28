from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from mentions_engine.acquisition.base import AcquisitionResult
from mentions_engine.acquisition.youtube import (
    YouTubeClient,
    YouTubeVideo,
    extract_youtube_video_id,
)
from mentions_engine.config import AppPaths
from mentions_engine.http import HttpClient
from mentions_engine.models import Event, SourceArtifact
from mentions_engine.profiles import NYC_MAYORS_OFFICE_ANNOUNCEMENT
from mentions_engine.utils import stable_hash, utc_now_iso


NYC_MAYORS_OFFICE_STREAMS_URL = "https://www.youtube.com/@NYCMayorsOffice/streams"
NYC_MAYORS_OFFICE_CHANNEL_ID = "UClnI1zhyzv_BPb-VSHEtniw"


class NYCMayorsOfficeAcquisition:
    event_type = NYC_MAYORS_OFFICE_ANNOUNCEMENT.event_type

    def __init__(
        self,
        paths: AppPaths,
        client: Optional[HttpClient] = None,
        *,
        streams_url: str = NYC_MAYORS_OFFICE_STREAMS_URL,
        stream_scan_limit: int = 30,
    ):
        self.paths = paths
        self.client = client or HttpClient()
        self.youtube = YouTubeClient(self.client)
        self.streams_url = streams_url
        self.stream_scan_limit = stream_scan_limit
        self._stream_cache: Optional[list[YouTubeVideo]] = None

    def fetch_sources(
        self,
        event: Event,
        known_artifacts: List[SourceArtifact],
    ) -> AcquisitionResult:
        video = self._video_from_known_sources(event, known_artifacts)
        if video is None:
            video = self._find_first_stream_after_event_cutoff(event)
        if video is None:
            raise ValueError(f"Could not identify NYC Mayor's Office YouTube stream for {event.event_id}")
        return AcquisitionResult(artifacts=self._fetch_video_artifacts(event, video))

    def _video_from_known_sources(
        self,
        event: Event,
        known_artifacts: List[SourceArtifact],
    ) -> Optional[YouTubeVideo]:
        metadata_video_id = event.metadata.get("youtube_video_id")
        if isinstance(metadata_video_id, str) and metadata_video_id:
            return self.youtube.fetch_watch_metadata(metadata_video_id)

        for artifact in known_artifacts:
            if artifact.artifact_type != "video_replay" or not artifact.uri:
                continue
            video_id = extract_youtube_video_id(artifact.uri)
            if video_id:
                return self.youtube.fetch_watch_metadata(video_id)
        return None

    def _find_first_stream_after_event_cutoff(self, event: Event) -> Optional[YouTubeVideo]:
        cutoff = _event_cutoff_time(event)
        if cutoff is None:
            return None
        videos = self._fetch_channel_streams()
        latest_reasonable_publish_time = _event_latest_reasonable_publish_time(event)
        candidates = []
        for video in videos:
            if not _looks_like_qualifying_announcement(video.title):
                continue
            published_at = _parse_datetime(video.published_at)
            if published_at is None or published_at <= cutoff:
                continue
            if latest_reasonable_publish_time is not None and published_at > latest_reasonable_publish_time:
                continue
            candidates.append(video)
        if not candidates:
            return None
        return sorted(candidates, key=lambda video: _parse_datetime(video.published_at) or datetime.max.replace(tzinfo=timezone.utc))[0]

    def _fetch_channel_streams(self) -> list[YouTubeVideo]:
        if self._stream_cache is None:
            self._stream_cache = self.youtube.fetch_channel_streams(
                self.streams_url,
                limit=self.stream_scan_limit,
            )
        return self._stream_cache

    def _fetch_video_artifacts(self, event: Event, video: YouTubeVideo) -> List[SourceArtifact]:
        raw_dir = self.paths.raw_dir / "nyc_mayor"
        raw_dir.mkdir(parents=True, exist_ok=True)

        watch_html = self.youtube.fetch_watch_html(video.video_id)
        video_path = raw_dir / f"{event.event_id}.video.html"
        video_path.write_text(watch_html, encoding="utf-8")
        artifacts: List[SourceArtifact] = [
            SourceArtifact(
                artifact_id=f"artifact-{stable_hash(event.event_id + ':nyc-youtube-video')[:16]}",
                event_id=event.event_id,
                artifact_type="video_replay",
                role="settlement_source",
                provider="youtube",
                uri=video.watch_url,
                local_path=str(video_path),
                captured_at=utc_now_iso(),
                published_at=video.published_at,
                start_time=video.published_at,
                end_time=None,
                duration_seconds=_duration_seconds(video.duration_text),
                checksum=stable_hash(watch_html),
                mime_type="text/html",
                is_official=True,
                is_settlement_candidate=True,
                feed_label="nyc_mayors_office_youtube_stream",
                feed_priority="primary",
                broadcast_scope="official",
                language="en",
                metadata={
                    "youtube_id": video.video_id,
                    "youtube_channel_id": NYC_MAYORS_OFFICE_CHANNEL_ID,
                    "youtube_channel_handle": "@NYCMayorsOffice",
                    "title": video.title,
                },
            )
        ]

        captions = self.youtube.fetch_captions(video.video_id)
        if captions is None:
            return artifacts

        captions_path = raw_dir / f"{event.event_id}.captions.xml"
        captions_path.write_text(captions, encoding="utf-8")
        artifacts.append(
            SourceArtifact(
                artifact_id=f"artifact-{stable_hash(event.event_id + ':nyc-youtube-captions')[:16]}",
                event_id=event.event_id,
                artifact_type="closed_captions",
                role="research_source",
                provider="youtube",
                uri=video.watch_url,
                local_path=str(captions_path),
                captured_at=utc_now_iso(),
                published_at=video.published_at,
                start_time=video.published_at,
                end_time=None,
                duration_seconds=_duration_seconds(video.duration_text),
                checksum=stable_hash(captions),
                mime_type="text/xml",
                is_official=True,
                is_settlement_candidate=True,
                feed_label="youtube_caption_track",
                feed_priority="primary",
                broadcast_scope="official",
                language="en",
                metadata={
                    "youtube_id": video.video_id,
                    "youtube_channel_id": NYC_MAYORS_OFFICE_CHANNEL_ID,
                    "youtube_channel_handle": "@NYCMayorsOffice",
                    "title": video.title,
                },
            )
        )
        return artifacts


def _event_cutoff_time(event: Event) -> Optional[datetime]:
    for value in [
        event.metadata.get("source_livestream_after_time"),
        event.scheduled_start_time,
        event.actual_start_time,
    ]:
        parsed = _parse_datetime(value)
        if parsed is not None:
            return parsed
    return None


def _event_latest_reasonable_publish_time(event: Event) -> Optional[datetime]:
    for value in [
        event.scheduled_end_time,
        event.actual_end_time,
        event.metadata.get("market_close_time"),
    ]:
        parsed = _parse_datetime(value)
        if parsed is not None:
            return parsed + timedelta(hours=24)
    return None


def _parse_datetime(value: object) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _duration_seconds(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    if value.isdigit():
        return float(value)
    parts = value.split(":")
    try:
        total = 0
        for part in parts:
            total = total * 60 + int(part)
        return float(total)
    except ValueError:
        return None


def _looks_like_qualifying_announcement(title: str) -> bool:
    normalized = title.lower()
    if any(term in normalized for term in ("reception", "ceremony", "visit with")):
        return False
    return any(
        term in normalized
        for term in (
            "press conference",
            "announcement",
            "announces",
            "presents",
            "releases",
            "launches",
            "establishes",
            "makes an",
            "takes major step",
        )
    )
