#!/usr/bin/env python3
"""Tests for tts-daily/server/generate_server.py, run.sh, and jianwen-tts.service."""
import asyncio
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_SERVER_DIR = Path(__file__).resolve().parent.parent / "server"
if str(_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_DIR))

import generate_server as gs  # noqa: E402


def _make_article(aid: str, title: str = "测试标题") -> dict:
    return {
        "article_id": aid,
        "title": title,
        "summary": ["摘要内容。"],
        "sections": [{"heading": "小标题", "body": "正文内容二十字左右。"}],
    }


class TimeoutAndSubprocessTest(unittest.TestCase):
    def test_synth_times_out_via_wait_for(self) -> None:
        async def slow_synth(text, voice, rate, path):
            await asyncio.sleep(5)

        with tempfile.TemporaryDirectory() as tmpdir:
            out = Path(tmpdir) / "s00.mp3"
            with patch.object(gs, "_synth", side_effect=slow_synth), \
                 patch.object(gs, "SYNTH_TIMEOUT", 0.05), \
                 patch.object(gs.time, "sleep"):
                with self.assertRaises(RuntimeError):
                    gs.synth("你好", "zh-CN-XiaoxiaoNeural", "+6%", out, tries=2)
            self.assertFalse(out.exists())

    def test_ffmpeg_and_probe_pass_timeouts(self) -> None:
        with patch.object(gs.subprocess, "run") as mock_run:
            gs.ffmpeg(["-version"])
            self.assertEqual(mock_run.call_args.kwargs["timeout"], gs.FFMPEG_TIMEOUT)
            self.assertEqual(gs.FFMPEG_TIMEOUT, 180)

        with patch.object(gs.subprocess, "check_output", return_value=b"12.34\n") as mock_out:
            dur = gs.probe_duration(Path("/tmp/a.mp3"))
            self.assertEqual(dur, 12.3)
            self.assertEqual(mock_out.call_args.kwargs["timeout"], gs.PROBE_TIMEOUT)
            self.assertEqual(gs.PROBE_TIMEOUT, 30)

    def test_systemd_unit_has_timeout(self) -> None:
        unit = (_SERVER_DIR / "jianwen-tts.service").read_text(encoding="utf-8")
        self.assertIn("TimeoutStartSec=20min", unit)


class LoadArticlesAndPartialManifestTest(unittest.TestCase):
    def test_load_articles_filters_seed_and_other_dates(self) -> None:
        listing = [
            {"article_id": "seed-1"},
            {"article_id": "ai-daily-20261226-1"},
            {"article_id": "ai-daily-20261227-1"},
            {"article_id": "ai-daily-20261227-2"},
        ]

        def fake_http(url, timeout=30):
            if url.endswith("/today"):
                return listing
            if url.endswith("/ai-daily-20261227-1"):
                return _make_article("ai-daily-20261227-1", "第一篇")
            raise gs.urllib.error.URLError("timeout")

        with patch.object(gs, "http_json", side_effect=fake_http):
            articles = gs.load_articles("2026-12-27", 0)
        self.assertEqual([a["article_id"] for a in articles], ["ai-daily-20261227-1"])
        self.assertEqual(gs._last_load_failures, 1)

    def test_partial_failure_marks_incomplete_and_increments_on_retry(self) -> None:
        articles = [
            _make_article("ai-daily-20261227-1", "第一篇"),
            _make_article("ai-daily-20261227-2", "第二篇"),
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            out_root = Path(tmpdir)
            gen_calls = []

            def fake_generate_voice_partial(article, voice_id, voice_name, rate, workdir):
                aid = article["article_id"]
                gen_calls.append((aid, voice_id))
                if aid == "ai-daily-20261227-2" and voice_id == "dylan":
                    raise RuntimeError("dylan failed")
                mp3 = workdir / f"{voice_id}.mp3"
                mp3.write_bytes(b"ID3" + b"\x00" * 2048)
                return mp3

            def fake_concat(parts, out, lead_gap=True, gap_seconds=0.6):
                Path(out).write_bytes(b"ID3" + b"\x01" * 4096)

            with patch.object(gs, "load_articles", return_value=articles), \
                 patch.object(gs, "generate_voice", side_effect=fake_generate_voice_partial), \
                 patch.object(gs, "concat_mp3", side_effect=fake_concat), \
                 patch.object(gs, "probe_duration", return_value=30.0), \
                 patch.object(gs, "generate_night_read", return_value=False), \
                 patch.object(gs, "chown_tree"), \
                 patch.object(sys, "argv", ["generate_server.py", "--date", "2026-12-27", "--out", tmpdir, "--no-prune"]):
                rc1 = gs.main()

            self.assertNotEqual(rc1, 0)
            manifest_path = out_root / "2026-12-27" / "manifest.json"
            m1 = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertFalse(m1["complete"])
            self.assertEqual(len(gen_calls), 4)

            # 第二次不带 --force 重跑：不能跳过，且只补全缺失的 (ai-daily-20261227-2, dylan)
            gen_calls.clear()

            def fake_generate_voice_ok(article, voice_id, voice_name, rate, workdir):
                aid = article["article_id"]
                gen_calls.append((aid, voice_id))
                mp3 = workdir / f"{voice_id}.mp3"
                mp3.write_bytes(b"ID3" + b"\x00" * 2048)
                return mp3

            with patch.object(gs, "load_articles", return_value=articles), \
                 patch.object(gs, "generate_voice", side_effect=fake_generate_voice_ok), \
                 patch.object(gs, "concat_mp3", side_effect=fake_concat), \
                 patch.object(gs, "probe_duration", return_value=30.0), \
                 patch.object(gs, "generate_night_read", return_value=False), \
                 patch.object(gs, "chown_tree"), \
                 patch.object(sys, "argv", ["generate_server.py", "--date", "2026-12-27", "--out", tmpdir, "--no-prune"]):
                rc2 = gs.main()

            self.assertEqual(rc2, 0)
            self.assertEqual(gen_calls, [("ai-daily-20261227-2", "dylan")])
            m2 = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertTrue(m2["complete"])

            # 第三次已完整：直接跳过，不调用 load_articles
            with patch.object(gs, "load_articles", side_effect=AssertionError("should skip")), \
                 patch.object(gs, "generate_night_read", return_value=False), \
                 patch.object(sys, "argv", ["generate_server.py", "--date", "2026-12-27", "--out", tmpdir, "--no-prune"]):
                rc3 = gs.main()
            self.assertEqual(rc3, 0)


class AtomicAndCleanupAndLockTest(unittest.TestCase):
    def test_concat_mp3_uses_resolved_paths_atomic_replace_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            old_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                part = Path("s00.mp3")
                part.write_bytes(b"ID3" + b"\x00" * 2048)
                out = Path("out.mp3")
                seen_list_text = []

                def fake_ffmpeg(args, timeout=180):
                    if "-i" in args and args[args.index("-i") + 1].endswith(".txt"):
                        list_path = Path(args[args.index("-i") + 1])
                        seen_list_text.append(list_path.read_text(encoding="utf-8"))
                        Path(args[-1]).write_bytes(b"ID3" + b"\x02" * 2048)
                    else:
                        Path(args[-1]).write_bytes(b"GAP")

                with patch.object(gs, "ffmpeg", side_effect=fake_ffmpeg):
                    gs.concat_mp3([part], out)

                self.assertTrue(out.exists())
                self.assertIn(str(part.resolve()), seen_list_text[0])
                leftover = [p.name for p in Path(tmpdir).iterdir()]
                self.assertEqual(sorted(leftover), ["out.mp3", "s00.mp3"])
            finally:
                os.chdir(old_cwd)

    def test_generate_voice_cleans_parts_on_failure(self) -> None:
        art = _make_article("ai-daily-20261227-1")
        with tempfile.TemporaryDirectory() as tmpdir:
            work = Path(tmpdir)
            calls = 0

            def fake_synth(text, voice, rate, path):
                nonlocal calls
                calls += 1
                Path(path).write_bytes(b"ID3" + b"\x00" * 2048)
                if calls == 2:
                    raise RuntimeError("boom")

            with patch.object(gs, "synth", side_effect=fake_synth):
                with self.assertRaises(RuntimeError):
                    gs.generate_voice(art, "jianwen", "zh-CN-XiaoxiaoNeural", "+6%", work)

            self.assertEqual(list(work.iterdir()), [])

    def test_build_continuous_single_article_handles_probe_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            day = Path(tmpdir) / "2026-12-27"
            art_dir = day / "ai-daily-20261227-1"
            art_dir.mkdir(parents=True)
            mp3 = art_dir / "jianwen.mp3"
            mp3.write_bytes(b"ID3" + b"\x00" * 2048)
            records = [{
                "article_id": "ai-daily-20261227-1",
                "title": "标题",
                "position": 0,
                "audio": {"jianwen": {"url": "/uploads/tts/2026-12-27/ai-daily-20261227-1/jianwen.mp3", "duration": 10.0}},
            }]
            with patch.object(gs, "probe_duration", side_effect=RuntimeError("ffprobe failed")):
                res = gs.build_continuous(day, "2026-12-27", records, [gs.VOICES[0]])
            self.assertEqual(res, {})
            self.assertFalse(any(".tmp." in p.name for p in day.iterdir()))

    def test_main_respects_internal_flock(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / ".generate.lock"
            with open(lock_path, "a+", encoding="utf-8") as f:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                try:
                    with patch.object(gs, "load_articles", side_effect=AssertionError("should not run")), \
                         patch.object(sys, "argv", ["generate_server.py", "--date", "2026-12-27", "--out", tmpdir]):
                        rc = gs.main()
                    self.assertEqual(rc, 0)
                finally:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    def test_night_read_only_does_not_create_empty_day_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_root = Path(tmpdir)
            for old_day in ("2026-12-25", "2026-12-26"):
                (out_root / old_day).mkdir()
            with patch.object(gs, "generate_night_read", return_value=True), \
                 patch.object(sys, "argv", ["generate_server.py", "--date", "2026-12-27", "--out", tmpdir, "--night-read-only"]):
                rc = gs.main()
            self.assertEqual(rc, 0)
            self.assertFalse((out_root / "2026-12-27").exists())
            self.assertTrue((out_root / "2026-12-25").exists())
            self.assertTrue((out_root / "2026-12-26").exists())


class RunShTest(unittest.TestCase):
    def test_run_sh_date_arg_and_rollover(self) -> None:
        script = _SERVER_DIR / "run.sh"
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_dir = Path(tmpdir)
            (fake_dir / "venv" / "bin").mkdir(parents=True)
            (fake_dir / "bin").mkdir(parents=True)
            fake_flock = fake_dir / "bin" / "flock"
            fake_flock.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_flock.chmod(0o755)
            args_log = fake_dir / "args.txt"
            fake_py = fake_dir / "venv" / "bin" / "python"
            fake_py.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "from pathlib import Path\n"
                "if len(sys.argv) >= 3 and sys.argv[1] == '-c':\n"
                "    exec(sys.argv[2])\n"
                "    sys.exit(0)\n"
                f"Path({str(args_log)!r}).write_text(' '.join(sys.argv[2:]), encoding='utf-8')\n",
                encoding="utf-8",
            )
            fake_py.chmod(0o755)
            fake_run = fake_dir / "run.sh"
            fake_run.write_text(script.read_text(encoding="utf-8"), encoding="utf-8")
            fake_run.chmod(0o755)
            (fake_dir / "generate_server.py").write_text("", encoding="utf-8")
            env = {**os.environ, "PATH": f"{fake_dir / 'bin'}:{os.environ.get('PATH', '')}"}

            # 无显式日期参数时，不传 --date
            subprocess.run(["bash", str(fake_run), "--no-prune"], check=True, env=env)
            self.assertEqual(args_log.read_text(encoding="utf-8").strip(), "--no-prune")

            # 显式传入日期参数时，透传 --date
            subprocess.run(["bash", str(fake_run), "2026-11-10", "--force"], check=True, env=env)
            self.assertEqual(args_log.read_text(encoding="utf-8").strip(), "--date 2026-11-10 --force")
            self.assertTrue((fake_dir / "logs" / "2026-11-10.log").exists())


if __name__ == "__main__":
    unittest.main()
