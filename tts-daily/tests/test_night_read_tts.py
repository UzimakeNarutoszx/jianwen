#!/usr/bin/env python3
"""Tests for server-side Night Reading TTS synthesis helpers."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

import generate_server as gs  # noqa: E402


class NightReadServerTtsTest(unittest.TestCase):
    def test_night_read_texts_normalizes_numbers(self) -> None:
        data = {
            "title": "坚持早起30天，生活悄悄变了",
            "paragraphs": [
                "每天早上6点半醒来，给自己留出15分钟安静吃早餐。",
                "坚持100%专注做手头的小事。",
            ],
        }
        texts = gs.night_read_texts(data)
        self.assertEqual(len(texts), 3)
        joined = "".join(texts)
        self.assertNotRegex(joined, r"\d")
        self.assertIn("三十天", texts[0])
        self.assertIn("百分之一百", texts[2])

    def test_generate_night_read_writes_manifest(self) -> None:
        sample = {
            "read_date": "2026-12-08",
            "content_date": "2026-12-09",
            "title": "把日子过稳一点",
            "paragraphs": ["第一段正文内容。", "第二段正文内容。"],
        }

        def fake_synth(text, voice, rate, path):
            Path(path).write_bytes(b"ID3" + b"\x00" * 2048)

        def fake_concat(parts, out, lead_gap=True, gap_seconds=0.6):
            Path(out).write_bytes(b"ID3" + b"\x01" * 4096)

        with tempfile.TemporaryDirectory() as tmpdir:
            day = Path(tmpdir) / "2026-12-09"
            day.mkdir(parents=True, exist_ok=True)
            with patch.object(gs, "load_night_read", return_value=sample), \
                 patch.object(gs, "synth", side_effect=fake_synth), \
                 patch.object(gs, "concat_mp3", side_effect=fake_concat), \
                 patch.object(gs, "probe_duration", return_value=186.4), \
                 patch.object(gs, "chown_tree"):
                ok = gs.generate_night_read(day, "2026-12-09", {"jianwen"})

            self.assertTrue(ok)
            manifest_path = Path(tmpdir) / "night-read" / "2026-12-08" / "manifest.json"
            self.assertTrue(manifest_path.exists())
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["read_date"], "2026-12-08")
            self.assertEqual(manifest["date"], "2026-12-09")
            self.assertIn("jianwen", manifest["audio"])
            self.assertEqual(manifest["audio"]["jianwen"]["duration"], 186.4)
            self.assertTrue(manifest["audio"]["jianwen"]["url"].startswith("/uploads/tts/night-read/2026-12-08/jianwen.mp3?v="))

            # prune() 只清理 YYYY-MM-DD 目录，永久保留 night-read/ 音频
            for old_day in ("2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"):
                (Path(tmpdir) / old_day).mkdir(parents=True, exist_ok=True)
            gs.prune(Path(tmpdir), keep=2)
            self.assertTrue(manifest_path.exists())
            self.assertFalse((Path(tmpdir) / "2026-12-06").exists())

    def test_generate_night_read_skips_seed_mode(self) -> None:
        sample = {
            "read_date": "2026-12-08",
            "content_date": "2026-12-09",
            "source_mode": "seed",
            "title": "种子夜读",
            "paragraphs": ["第一段内容。"],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            day = Path(tmpdir) / "2026-12-09"
            with patch.object(gs, "load_night_read", return_value=sample), \
                 patch.object(gs, "synth") as mock_synth:
                ok = gs.generate_night_read(day, "2026-12-09", {"jianwen", "dylan"}, force=True)
            self.assertFalse(ok)
            mock_synth.assert_not_called()
            self.assertFalse((Path(tmpdir) / "night-read" / "2026-12-08" / "manifest.json").exists())

    def test_generate_night_read_lists_only_succeeded_voices_and_completes_missing(self) -> None:
        sample = {
            "read_date": "2026-12-08",
            "content_date": "2026-12-09",
            "source_mode": "rss",
            "title": "夜读测试",
            "paragraphs": ["第一段正文内容。"],
        }

        def fake_synth_first_run(text, voice, rate, path):
            if "Yunxi" in voice:
                raise RuntimeError("dylan failed")
            Path(path).write_bytes(b"ID3" + b"\x00" * 2048)

        def fake_concat(parts, out, lead_gap=True, gap_seconds=0.6):
            Path(out).write_bytes(b"ID3" + b"\x01" * 4096)

        with tempfile.TemporaryDirectory() as tmpdir:
            day = Path(tmpdir) / "2026-12-09"
            with patch.object(gs, "load_night_read", return_value=sample), \
                 patch.object(gs, "synth", side_effect=fake_synth_first_run), \
                 patch.object(gs, "concat_mp3", side_effect=fake_concat), \
                 patch.object(gs, "probe_duration", return_value=120.0), \
                 patch.object(gs, "chown_tree"):
                ok1 = gs.generate_night_read(day, "2026-12-09", {"jianwen", "dylan"})

            self.assertFalse(ok1)
            manifest_path = Path(tmpdir) / "night-read" / "2026-12-08" / "manifest.json"
            m1 = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual([v["id"] for v in m1["voices"]], ["jianwen"])
            self.assertEqual(list(m1["audio"].keys()), ["jianwen"])

            # 第二次补全缺失的 dylan 声音，不重做已有的 jianwen
            called_voices = []

            def fake_synth_second_run(text, voice, rate, path):
                called_voices.append(voice)
                Path(path).write_bytes(b"ID3" + b"\x00" * 2048)

            with patch.object(gs, "load_night_read", return_value=sample), \
                 patch.object(gs, "synth", side_effect=fake_synth_second_run), \
                 patch.object(gs, "concat_mp3", side_effect=fake_concat), \
                 patch.object(gs, "probe_duration", return_value=125.0), \
                 patch.object(gs, "chown_tree"):
                ok2 = gs.generate_night_read(day, "2026-12-09", {"jianwen", "dylan"})

            self.assertTrue(ok2)
            self.assertTrue(all("Yunxi" in v for v in called_voices))
            m2 = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual([v["id"] for v in m2["voices"]], ["jianwen", "dylan"])
            self.assertEqual(set(m2["audio"].keys()), {"jianwen", "dylan"})


if __name__ == "__main__":
    unittest.main()
