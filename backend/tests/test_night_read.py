"""Tests for People's Daily Night Reading sync, fallback, and API endpoints."""
from datetime import date, datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import content as content_api
from app.core.config import settings
from app.db.base import Base
from app.models.night_read import NightRead
from app.services import night_read as nr_service
from services.ai import AIResult


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>人民日报</title>
    <item>
      <title>今日要闻速览</title>
      <link>https://mp.weixin.qq.com/s/news1</link>
      <pubDate>Tue, 08 Dec 2026 08:30:00 +0800</pubDate>
      <description><![CDATA[<p>不是夜读文章</p>]]></description>
    </item>
    <item>
      <title>【夜读】把日子过成自己喜欢的节奏</title>
      <link>https://mp.weixin.qq.com/s/yedu20261208</link>
      <pubDate>Tue, 08 Dec 2026 21:30:00 +0800</pubDate>
      <content:encoded><![CDATA[
        <p>主播：张明</p>
        <p>生活中总有一些时刻，我们会因为步子迈得太急而忘记停下来看看沿途的风景，其实慢一点反而走得更稳更远。</p>
        <p>真正让人感到踏实的，不是把每一分钟都塞得满满当当，而是清楚自己此刻在做什么，并且愿意为之投入专注与耐心。</p>
        <p>当我们不再一味拿别人的节奏来催促自己，把注意力放回眼前具体的小事上，内心自然会生出一种温和而笃定的力量。</p>
        <p>来源：人民日报夜读</p>
        <p>扫码关注人民日报微信公众号</p>
      ]]></content:encoded>
    </item>
  </channel>
</rss>
"""


class NightReadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def tearDown(self) -> None:
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_parse_rss_matches_yesterday_and_filters_noise(self) -> None:
        payload = nr_service.parse_night_read_rss(
            SAMPLE_RSS,
            read_date=date(2026, 12, 8),
            content_date=date(2026, 12, 9),
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload.title, "把日子过成自己喜欢的节奏")
        self.assertEqual(payload.author, "张明")
        self.assertEqual(payload.source_mode, "rss")
        self.assertEqual(payload.source_name, "人民日报夜读")
        self.assertEqual(payload.source_url, "https://mp.weixin.qq.com/s/yedu20261208")
        self.assertEqual(len(payload.paragraphs), 3)
        joined = "".join(payload.paragraphs)
        self.assertNotIn("扫码关注", joined)
        self.assertNotIn("来源：", joined)

        # Wrong date should not match
        miss = nr_service.parse_night_read_rss(
            SAMPLE_RSS,
            read_date=date(2026, 12, 7),
            content_date=date(2026, 12, 8),
        )
        self.assertIsNone(miss)

    def test_sync_prefers_rss_then_falls_back_to_ai(self) -> None:
        content_day = date(2026, 12, 9)
        with self.Session() as db:
            with patch.object(nr_service, "_fetch_text", return_value=SAMPLE_RSS):
                saved = nr_service.sync_night_read(
                    db,
                    content_date=content_day,
                    rss_urls=["https://rss.example.com/rmrb.xml"],
                )
            self.assertIsNotNone(saved)
            self.assertEqual(saved.source_mode, "rss")
            self.assertEqual(saved.read_date, date(2026, 12, 8))

        # No RSS configured -> fallback to AI digest
        ai_json = json.dumps(
            {
                "title": "给生活留一点安静的空白",
                "summary": "在忙碌的缝隙里保留片刻独处，往往能让人重新看清真正重要的方向。",
                "paragraphs": [
                    "白天的消息一条接着一条，人很容易在不断回应外界的过程中耗尽心力，甚至忘了听听自己内心的声音。" * 2,
                    "留一点空白并不是偷懒，而是为了给思绪腾出落脚的地方。放下手机走一小段路，或者静静泡一杯热茶，都是很好的恢复方式。" * 2,
                    "当你学会在喧嚣里为自己守住一小段安静的时间，明天的脚步自然会更加从容，也更有力量面对日常的起伏。" * 2,
                ],
            },
            ensure_ascii=False,
        )
        with self.Session() as db:
            db.query(NightRead).delete()
            db.commit()
            with patch.object(nr_service, "ask_ai", return_value=AIResult(text=ai_json, raw={})):
                saved_ai = nr_service.sync_night_read(db, content_date=content_day, rss_urls=[])
            self.assertIsNotNone(saved_ai)
            self.assertEqual(saved_ai.source_mode, "ai_digest")
            self.assertEqual(saved_ai.source_name, "见闻夜读 · AI整理")
            self.assertEqual(saved_ai.read_date, date(2026, 12, 8))

    def test_discover_and_night_read_endpoints_with_audio_manifest(self) -> None:
        content_day = date(2026, 12, 9)
        read_day = date(2026, 12, 8)
        with tempfile.TemporaryDirectory() as tmpdir:
            nr_dir = Path(tmpdir) / "tts" / content_day.isoformat() / "night-read"
            nr_dir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "date": content_day.isoformat(),
                "read_date": read_day.isoformat(),
                "title": "把日子过成自己喜欢的节奏",
                "generated_at": "2026-12-09T06:22:00+08:00",
                "voices": [{"id": "jianwen", "label": "见闻"}],
                "audio": {
                    "jianwen": {
                        "url": "/uploads/tts/2026-12-09/night-read/jianwen.mp3?v=abc123",
                        "duration": 245.5,
                    }
                },
            }
            (nr_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            with self.Session() as db:
                db.add(
                    NightRead(
                        read_date=read_day,
                        content_date=content_day,
                        title="把日子过成自己喜欢的节奏",
                        summary="慢一点反而走得更稳。",
                        paragraphs=["第一段" * 20, "第二段" * 20, "第三段" * 20],
                        author="张明",
                        source_mode="rss",
                        source_name="人民日报夜读",
                    )
                )
                db.commit()

                with patch.object(content_api, "get_content_date", return_value=content_day), patch.object(
                    nr_service, "settings", type("S", (), {"UPLOAD_DIR": tmpdir, "NIGHT_READ_RSS_URLS": ""})()
                ):
                    discover = content_api.get_discover_content(db)
                    detail = content_api.get_night_read(db)

                self.assertIsNotNone(discover.night_read)
                self.assertEqual(discover.night_read.title, "把日子过成自己喜欢的节奏")
                self.assertTrue(discover.night_read.audio_ready)
                self.assertEqual(discover.night_read.duration, 245.5)

                self.assertEqual(detail.read_date, read_day)
                self.assertEqual(len(detail.paragraphs), 3)
                self.assertTrue(detail.audio_info.ready)
                self.assertIn("jianwen", detail.audio_info.audio)
                self.assertEqual(
                    detail.audio_info.audio["jianwen"].url,
                    "/uploads/tts/2026-12-09/night-read/jianwen.mp3?v=abc123",
                )

    def test_audio_manifest_date_mismatch_returns_not_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            nr_dir = Path(tmpdir) / "tts" / "2026-12-09" / "night-read"
            nr_dir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "date": "2026-12-09",
                "read_date": "2026-12-07",
                "audio": {"jianwen": {"url": "/uploads/tts/2026-12-09/night-read/jianwen.mp3", "duration": 100}},
            }
            (nr_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(nr_service, "settings", type("S", (), {"UPLOAD_DIR": tmpdir})()):
                audio = nr_service.read_night_read_audio(date(2026, 12, 9), date(2026, 12, 8))
            self.assertFalse(audio["ready"])
            self.assertEqual(audio["audio"], {})

    def test_missing_audio_for_expected_date_does_not_reuse_older_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old_dir = Path(tmpdir) / "tts" / "night-read" / "2026-12-07"
            old_dir.mkdir(parents=True, exist_ok=True)
            manifest = {
                "read_date": "2026-12-07",
                "audio": {"jianwen": {"url": "/uploads/tts/night-read/2026-12-07/jianwen.mp3", "duration": 100}},
            }
            (old_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch.object(nr_service, "settings", type("S", (), {"UPLOAD_DIR": tmpdir})()):
                audio = nr_service.read_night_read_audio(date(2026, 12, 9), date(2026, 12, 8))
            self.assertFalse(audio["ready"])
            self.assertEqual(audio["audio"], {})


if __name__ == "__main__":
    unittest.main()
