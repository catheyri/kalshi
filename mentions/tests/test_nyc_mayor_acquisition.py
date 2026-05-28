import json
import tempfile
import unittest
from pathlib import Path

from mentions_engine.acquisition.nyc_mayor import (
    NYC_MAYORS_OFFICE_STREAMS_URL,
    NYCMayorsOfficeAcquisition,
)
from mentions_engine.config import AppPaths
from mentions_engine.models import Event


class NYCMayorAcquisitionTests(unittest.TestCase):
    def test_fetch_sources_selects_first_official_stream_after_kalshi_cutoff(self):
        streams_payload = {
            "contents": [
                {
                    "lockupViewModel": {
                        "contentId": "before12345",
                        "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                        "metadata": {
                            "lockupMetadataViewModel": {
                                "title": {"content": "Mayor Mamdani Holds Earlier Press Conference"}
                            }
                        },
                    }
                },
                {
                    "lockupViewModel": {
                        "contentId": "after123456",
                        "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                        "metadata": {
                            "lockupMetadataViewModel": {
                                "title": {"content": "Mayor Mamdani Holds Press Conference to Make an Announcement"}
                            }
                        },
                        "contentImage": {
                            "thumbnailViewModel": {
                                "overlays": [
                                    {
                                        "thumbnailBottomOverlayViewModel": {
                                            "badges": [
                                                {
                                                    "thumbnailBadgeViewModel": {
                                                        "text": "30:45",
                                                    }
                                                }
                                            ]
                                        }
                                    }
                                ]
                            }
                        },
                    }
                },
            ]
        }
        streams_html = f"<script>var ytInitialData = {json.dumps(streams_payload)};</script>"
        timedtext_xml = """
        <?xml version="1.0" encoding="utf-8" ?>
        <timedtext format="3"><body><p t="0" d="1000"><s>Hello New York.</s></p></body></timedtext>
        """

        class StubClient:
            def get_text(self, url, headers=None):
                if url == NYC_MAYORS_OFFICE_STREAMS_URL:
                    return streams_html
                if url == "https://www.youtube.com/watch?v=before12345":
                    return self._watch_html(
                        title="Mayor Mamdani Holds Earlier Press Conference",
                        published_at="2026-05-13T12:00:00-04:00",
                    )
                if url == "https://www.youtube.com/watch?v=after123456":
                    return self._watch_html(
                        title="Mayor Mamdani Holds Press Conference to Make an Announcement",
                        published_at="2026-05-13T17:00:00-04:00",
                    )
                if url == "https://www.youtube.com/api/timedtext?v=after123456&lang=en-US&fmt=srv3":
                    return timedtext_xml
                raise AssertionError(f"Unexpected get_text url: {url}")

            def post_json(self, url, payload, headers=None):
                return {
                    "captions": {
                        "playerCaptionsTracklistRenderer": {
                            "captionTracks": [
                                {
                                    "baseUrl": "https://www.youtube.com/api/timedtext?v=after123456&lang=en-US&fmt=srv3",
                                    "languageCode": "en-US",
                                }
                            ]
                        }
                    }
                }

            def _watch_html(self, *, title, published_at):
                return (
                    f'<meta property="og:title" content="{title}">'
                    f'<script>{{"publishDate":"{published_at}","lengthSeconds":"1845",'
                    f'"INNERTUBE_API_KEY":"test-api-key"}}</script>'
                )

        with tempfile.TemporaryDirectory() as tmpdir:
            paths = AppPaths.from_root(Path(tmpdir))
            paths.ensure()
            acquisition = NYCMayorsOfficeAcquisition(paths=paths, client=StubClient())
            event = Event(
                event_id="KXMAMDANIMENTION-26MAY13B",
                event_type="nyc_mayors_office_announcement",
                title="Zohran Mamdani NYC Mayor's Office announcement",
                category="government",
                subcategory="nyc_mayors_office_announcement",
                scheduled_start_time="2026-05-13T20:30:00+00:00",
                scheduled_end_time="2026-05-13T22:00:00+00:00",
                actual_start_time=None,
                actual_end_time=None,
                participants="Zohran Mamdani",
                broadcast_network="NYC Mayor's Office",
                league=None,
                season=None,
                venue="New York City",
                source_priority="official_youtube_video_then_official_transcript_then_asr",
                broadcast_priority="official_youtube_first",
                metadata={
                    "speaker_key": "zohran_mamdani",
                    "source_livestream_after_time": "2026-05-13T20:30:00+00:00",
                },
            )

            result = acquisition.fetch_sources(event, [])

            self.assertEqual(len(result.artifacts), 2)
            video_artifact = next(artifact for artifact in result.artifacts if artifact.artifact_type == "video_replay")
            captions_artifact = next(artifact for artifact in result.artifacts if artifact.artifact_type == "closed_captions")
            self.assertEqual(video_artifact.metadata["youtube_id"], "after123456")
            self.assertEqual(captions_artifact.metadata["youtube_id"], "after123456")
            self.assertTrue(Path(video_artifact.local_path).exists())
            self.assertTrue(Path(captions_artifact.local_path).exists())


if __name__ == "__main__":
    unittest.main()
