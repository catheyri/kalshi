from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html import unescape
from typing import Dict, Iterable, Optional

from mentions_engine.http import HttpClient


YOUTUBE_BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)
YOUTUBE_ANDROID_USER_AGENT = "com.google.android.youtube/20.10.38"
YOUTUBE_ANDROID_CONTEXT = {"client": {"clientName": "ANDROID", "clientVersion": "20.10.38"}}


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    title: str
    published_at: Optional[str]
    duration_text: Optional[str] = None

    @property
    def watch_url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.video_id}"


class YouTubeClient:
    def __init__(self, client: Optional[HttpClient] = None):
        self.client = client or HttpClient()

    def fetch_watch_html(self, video_id: str) -> str:
        return self.client.get_text(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={"User-Agent": YOUTUBE_BROWSER_USER_AGENT},
        )

    def fetch_watch_metadata(self, video_id: str, *, fallback_title: str = "") -> YouTubeVideo:
        html = self.fetch_watch_html(video_id)
        return extract_watch_metadata(html, video_id=video_id, fallback_title=fallback_title)

    def fetch_channel_streams(self, streams_url: str, *, limit: int = 30) -> list[YouTubeVideo]:
        html = self.client.get_text(streams_url, headers={"User-Agent": YOUTUBE_BROWSER_USER_AGENT})
        lockups = extract_stream_lockups(html)
        videos: list[YouTubeVideo] = []
        for lockup in lockups[:limit]:
            try:
                videos.append(
                    self.fetch_watch_metadata(
                        lockup.video_id,
                        fallback_title=lockup.title,
                    )
                )
            except Exception:
                if lockup.published_at is not None:
                    videos.append(lockup)
        return videos

    def fetch_captions(self, youtube_id: str) -> Optional[str]:
        try:
            watch_html = self.fetch_watch_html(youtube_id)
            api_key = extract_innertube_api_key(watch_html)
            player = self.client.post_json(
                f"https://www.youtube.com/youtubei/v1/player?key={api_key}",
                payload={"context": YOUTUBE_ANDROID_CONTEXT, "videoId": youtube_id},
                headers={"User-Agent": YOUTUBE_ANDROID_USER_AGENT},
            )
            captions = player.get("captions", {}).get("playerCaptionsTracklistRenderer", {})
            track = select_caption_track(captions)
            if track is None or not track.get("baseUrl"):
                return None
            return (
                self.client.get_text(
                    track["baseUrl"],
                    headers={"User-Agent": YOUTUBE_ANDROID_USER_AGENT},
                ).strip()
                or None
            )
        except Exception:
            pass
        return None


def extract_youtube_video_id(value: str) -> Optional[str]:
    patterns = (
        r"https?://www\.youtube\.com/embed/([A-Za-z0-9_-]{11})",
        r"https?://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})",
        r"https?://youtu\.be/([A-Za-z0-9_-]{11})",
        r"^([A-Za-z0-9_-]{11})$",
    )
    for pattern in patterns:
        match = re.search(pattern, value)
        if match:
            return match.group(1)
    return None


def extract_stream_lockups(html: str) -> list[YouTubeVideo]:
    payload = extract_initial_data(html)
    if payload is None:
        return []

    lockups: list[YouTubeVideo] = []
    for value in _walk_dict_values(payload):
        if not isinstance(value, dict) or "lockupViewModel" not in value:
            continue
        lockup = value["lockupViewModel"]
        if lockup.get("contentType") != "LOCKUP_CONTENT_TYPE_VIDEO":
            continue
        video_id = lockup.get("contentId")
        if not isinstance(video_id, str) or not video_id:
            continue
        metadata = lockup.get("metadata", {}).get("lockupMetadataViewModel", {})
        title = _content_text(metadata.get("title")) or video_id
        duration_text = _extract_duration_text(lockup)
        lockups.append(
            YouTubeVideo(
                video_id=video_id,
                title=title,
                published_at=None,
                duration_text=duration_text,
            )
        )
    return _dedupe_videos(lockups)


def extract_initial_data(html: str) -> Optional[dict]:
    match = re.search(r"(?:var\s+)?ytInitialData\s*=\s*(\{.*?\});</script>", html)
    if not match:
        return None
    return json.loads(match.group(1))


def extract_watch_metadata(html: str, *, video_id: str, fallback_title: str = "") -> YouTubeVideo:
    title = _extract_watch_title(html) or fallback_title or video_id
    published_at = _extract_watch_published_at(html)
    duration_text = _extract_watch_duration_text(html)
    return YouTubeVideo(
        video_id=video_id,
        title=title,
        published_at=published_at,
        duration_text=duration_text,
    )


def extract_innertube_api_key(html: str) -> str:
    match = re.search(r'"INNERTUBE_API_KEY":\s*"([A-Za-z0-9_-]+)"', html)
    if not match:
        raise ValueError("Could not extract YouTube INNERTUBE_API_KEY")
    return match.group(1)


def select_caption_track(captions: Dict) -> Optional[Dict]:
    tracks = captions.get("captionTracks", []) or []
    if not tracks:
        return None

    preferred_languages = ("en-US", "en")
    for language_code in preferred_languages:
        for track in tracks:
            if track.get("languageCode") == language_code and track.get("kind") != "asr":
                return track
    for language_code in preferred_languages:
        for track in tracks:
            if track.get("languageCode") == language_code:
                return track
    return tracks[0]


def _extract_watch_title(html: str) -> Optional[str]:
    patterns = (
        r'<meta property="og:title" content="([^"]+)"',
        r'"title":"([^"]+)"',
    )
    for pattern in patterns:
        match = re.search(pattern, html)
        if match:
            return unescape(_json_string_value(match.group(1))).strip()
    return None


def _extract_watch_published_at(html: str) -> Optional[str]:
    for pattern in (r'"publishDate":"([^"]+)"', r'"uploadDate":"([^"]+)"'):
        match = re.search(pattern, html)
        if match:
            return _json_string_value(match.group(1))
    return None


def _extract_watch_duration_text(html: str) -> Optional[str]:
    match = re.search(r'"lengthSeconds":"(\d+)"', html)
    if not match:
        return None
    return match.group(1)


def _extract_duration_text(value: object) -> Optional[str]:
    if isinstance(value, dict):
        badge = value.get("thumbnailBadgeViewModel")
        if isinstance(badge, dict) and isinstance(badge.get("text"), str):
            return badge["text"]
        for child in value.values():
            found = _extract_duration_text(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _extract_duration_text(child)
            if found:
                return found
    return None


def _content_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return ""
    if isinstance(value.get("content"), str):
        return value["content"]
    if isinstance(value.get("simpleText"), str):
        return value["simpleText"]
    runs = value.get("runs")
    if isinstance(runs, list):
        return "".join(run.get("text", "") for run in runs if isinstance(run, dict))
    return ""


def _walk_dict_values(value: object) -> Iterable[object]:
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk_dict_values(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_dict_values(child)


def _dedupe_videos(videos: list[YouTubeVideo]) -> list[YouTubeVideo]:
    seen: set[str] = set()
    deduped: list[YouTubeVideo] = []
    for video in videos:
        if video.video_id in seen:
            continue
        seen.add(video.video_id)
        deduped.append(video)
    return deduped


def _json_string_value(value: str) -> str:
    try:
        return json.loads(f'"{value}"')
    except json.JSONDecodeError:
        return value
