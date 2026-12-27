#!/usr/bin/env python3
"""见闻每日朗读 · 服务器端生成（edge-tts + ffmpeg），不再依赖 Mac。

替代原来必须在 Mac（Apple Silicon / mlx-audio）上跑的 Qwen3-TTS 流水线：
  GET /api/v1/content/today → 逐篇 detail → textnorm 数字规范化
  → 按段落调用 edge-tts（微软神经网络中文声音）→ ffmpeg 段间 0.6s 拼接
  → loudnorm 统一响度 → 24kHz 单声道 64kbps mp3
  → 写 <out>/<date>/manifest.json（格式见 docs/today-audio-contract.md）

声音 id 保持不变（jianwen / dylan），前端不用改；音色换成 edge-tts 的
zh-CN-XiaoxiaoNeural / zh-CN-YunxiNeural。

用法:
  generate_server.py                          # 今天（Asia/Shanghai 06:00 换日）
  generate_server.py --date 2026-11-10
  generate_server.py --date 2026-11-10 --limit-articles 1 --voices jianwen
  generate_server.py --out /opt/jianwen/tts/staging --no-prune   # 试生成，不动线上
  generate_server.py --force                  # 已有 manifest 也重做
"""
import argparse
import asyncio
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import textnorm  # noqa: E402  数字规范化（纯标准库）

API = "http://127.0.0.1:8000"
DEFAULT_OUT = Path("/opt/jianwen/backend/uploads/tts")
TZ = ZoneInfo("Asia/Shanghai")
VERSION = "edge1"  # 流程版本，变了会体现在日志里

# id, 前端显示名, edge-tts 声音, 语速
VOICES = [
    ("jianwen", "见闻", "zh-CN-XiaoxiaoNeural", "+6%"),
    ("dylan", "男声", "zh-CN-YunxiNeural", "+6%"),
]
# 夜读语速更舒缓沉静，适合睡前或清晨静听。
NIGHT_READ_VOICES = [
    ("jianwen", "见闻", "zh-CN-XiaoxiaoNeural", "-4%"),
    ("dylan", "男声", "zh-CN-YunxiNeural", "-4%"),
]
MAX_CHARS = 80
SECTION_GAP = 0.6
NIGHT_READ_GAP = 0.7
SR = 24000
SYNTH_TIMEOUT = 60
FFMPEG_TIMEOUT = 180
PROBE_TIMEOUT = 30
_last_load_failures = 0


def log(msg):
    print(f"[{datetime.now(TZ):%H:%M:%S}] {msg}", flush=True)


# ---------- 文本（与 Mac 版一致） ----------

def strip_markdown(text):
    """去掉 markdown 符号和 URL，只留可朗读的文字。"""
    s = text.replace("\r\n", "\n")
    s = re.sub(r"```.*?```", "", s, flags=re.S)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"(?:https?://|www\.)\S+", "", s)
    s = re.sub(r"^\s{0,3}(?:#{1,6}|>|[-*+]|\d+[.)])\s*", "", s, flags=re.M)
    s = re.sub(r"[*_`~|]+", "", s)
    s = re.sub(r"[ \t　]+", " ", s)
    return s.strip()


def split_sentences(block):
    """按 。！？；… 切句；单句超 80 字按 ，、： 再切，仍超就硬切。"""
    out = []
    for raw in re.findall(r"[^。！？；…\n]+[。！？；…]*", block):
        s = raw.strip(" \t，,、。")
        if not s:
            continue
        for piece in _fit(s):
            out.append(piece)
    return out


def _fit(s):
    if len(s) <= MAX_CHARS:
        return [s]
    parts, buf = [], ""
    for seg in re.findall(r"[^，、：,]+[，、：,]?", s):
        while len(seg) > MAX_CHARS:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(seg[:MAX_CHARS])
            seg = seg[MAX_CHARS:]
        if len(buf) + len(seg) <= MAX_CHARS:
            buf += seg
        else:
            if buf:
                parts.append(buf)
            buf = seg
    if buf:
        parts.append(buf)
    return [p.strip(" \t，,、：") for p in parts if p.strip(" \t，,、：")]


def article_sections(article):
    """按约定顺序拼段落：title、summary 各条、（每个 section 的 heading 和 body）。"""
    sections = []
    title = strip_markdown(article.get("title") or "")
    if title:
        sections.append([title])
    summary = [strip_markdown(x) for x in (article.get("summary") or [])]
    summary = [x for x in summary if x]
    if summary:
        sections.append(summary)
    for sec in article.get("sections") or []:
        blocks = [strip_markdown(sec.get("heading") or ""), strip_markdown(sec.get("body") or "")]
        blocks = [b for b in blocks if b]
        if blocks:
            sections.append(blocks)
    return sections


def section_texts(article):
    """每段合成一次：段内各块用「。」连起来，整段做数字规范化。"""
    texts = []
    for section in article_sections(article):
        joined = "。".join(x.rstrip("。！？；…") for x in section)
        if joined:
            texts.append(textnorm.normalize(joined + "。"))
    return texts


# ---------- 网络 ----------

def http_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "jianwen-tts-daily/edge"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def load_articles(date, limit):
    global _last_load_failures
    _last_load_failures = 0
    listing = http_json(f"{API}/api/v1/content/today")
    if isinstance(listing, dict):
        listing = listing.get("items") or listing.get("articles") or []
    ids = [str(x.get("article_id") or x.get("id")) for x in listing if (x.get("article_id") or x.get("id"))]
    expected_prefix = f"ai-daily-{date.replace('-', '')}-"
    matched_ids = [aid for aid in ids if aid.startswith(expected_prefix)]
    skipped = len(ids) - len(matched_ids)
    if skipped:
        log(f"跳过 {skipped} 篇非 {date} 当日文章（含旧日期或种子回退）")
    if limit:
        matched_ids = matched_ids[:limit]
    log(f"{date} 列表 {len(matched_ids)} 篇：" + "、".join(matched_ids))
    articles = []
    for aid in matched_ids:
        try:
            detail = http_json(f"{API}/api/v1/content/articles/{aid}")
            articles.append(detail)
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError, TimeoutError) as exc:
            _last_load_failures += 1
            log(f"取文章失败 {aid}: {exc}")
    if limit:
        articles = articles[:limit]
    return articles


# ---------- 合成 ----------

async def _synth(text, voice, rate, path):
    import edge_tts
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(path))


def synth(text, voice, rate, path, tries=3):
    last = None
    for i in range(tries):
        try:
            asyncio.run(asyncio.wait_for(_synth(text, voice, rate, path), timeout=SYNTH_TIMEOUT))
            if path.exists() and path.stat().st_size > 1000:
                return
            last = RuntimeError(f"输出过小 {path.stat().st_size if path.exists() else 0}B")
            path.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001  网络/服务端错误都重试
            last = exc
            path.unlink(missing_ok=True)
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"edge-tts 合成失败：{last}")


def ffmpeg(args, timeout=FFMPEG_TIMEOUT):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                   timeout=timeout)


def silence(path, seconds):
    ffmpeg(["-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=mono", "-t", str(seconds),
            "-ar", str(SR), "-ac", "1", "-b:a", "64k", str(path)])


def concat_mp3(parts, out, lead_gap=True, gap_seconds=SECTION_GAP):
    """按顺序拼接，段间插 gap_seconds 静音；统一响度并输出 24k/单声道/64k。"""
    out = Path(out)
    pid = os.getpid()
    gap = out.with_name(f".{out.stem}.gap.{pid}.mp3")
    listfile = out.with_name(f".{out.stem}.list.{pid}.txt")
    tmp_out = out.with_name(f".{out.stem}.tmp.{pid}.mp3")
    try:
        if lead_gap:
            silence(gap, gap_seconds)
            segments = []
            for i, p in enumerate(parts):
                if i:
                    segments.append(gap)
                segments.append(p)
        else:
            segments = list(parts)
        listfile.write_text(
            "".join(f"file '{Path(s).resolve()}'\n" for s in segments),
            encoding="utf-8",
        )
        ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listfile),
                "-af", "loudnorm=I=-18:TP=-1.5:LRA=11",
                "-ar", str(SR), "-ac", "1", "-b:a", "64k", str(tmp_out)])
        tmp_out.replace(out)
    finally:
        listfile.unlink(missing_ok=True)
        gap.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)


def probe_duration(path, timeout=PROBE_TIMEOUT):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", str(path)],
                                  timeout=timeout)
    return round(float(out.strip()), 1)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:10]


# ---------- 输出 ----------

def generate_voice(article, voice_id, voice_name, rate, workdir):
    texts = section_texts(article)
    if not texts:
        raise RuntimeError("没有可朗读的文本")
    parts = []
    try:
        for i, text in enumerate(texts):
            part = workdir / f"s{i:02d}.mp3"
            parts.append(part)
            synth(text, voice_name, rate, part)
        out = workdir / f"{voice_id}.mp3"
        concat_mp3(parts, out)
        return out
    finally:
        for p in parts:
            p.unlink(missing_ok=True)


def chown_tree(root):
    try:
        import pwd
        uid = pwd.getpwnam("jianwen").pw_uid
        gid = pwd.getpwnam("jianwen").pw_gid
    except KeyError:
        return
    for p in [root, *root.rglob("*")]:
        try:
            os.chown(p, uid, gid)
        except OSError:
            pass


def prune(out, keep=2):
    """只保留最近 keep 个日期目录（默认 2 天：今天 + 昨天换日缓冲），及时清理过期音频。"""
    dirs = sorted([d for d in out.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d.name)],
                  reverse=True)
    for d in dirs[keep:]:
        log(f"清理旧音频 {d}")
        shutil.rmtree(d, ignore_errors=True)


def build_continuous(day, date, records, voices):
    """把当天各篇按顺序拼成每声音一条连续音轨，供熄屏/后台不依赖 JS 连播。"""
    result = {}
    for voice_id, label, voice_name, rate in voices:
        parts, segments, cursor = [], [], 0.0
        for rec in records:
            info = (rec.get("audio") or {}).get(voice_id)
            if not info:
                continue
            mp3 = day / rec["article_id"] / f"{voice_id}.mp3"
            if not mp3.exists():
                continue
            try:
                dur = float(info.get("duration") or 0) or probe_duration(mp3)
            except Exception:
                continue
            if parts:
                cursor += SECTION_GAP
            segments.append({
                "article_id": rec["article_id"],
                "start": round(cursor, 1),
                "end": round(cursor + dur, 1),
            })
            cursor += dur
            parts.append(mp3)
        if not parts:
            continue
        out = day / f"continuous-{voice_id}.mp3"
        tmp_out = day / f".continuous-{voice_id}.tmp.{os.getpid()}.mp3"
        try:
            if len(parts) == 1:
                try:
                    shutil.copyfile(parts[0], tmp_out)
                    tmp_out.replace(out)
                finally:
                    tmp_out.unlink(missing_ok=True)
            else:
                concat_mp3(parts, out)
            dur = probe_duration(out)
            ver = digest(out)
        except Exception as exc:  # noqa: BLE001  连续轨失败不影响单篇
            log(f"continuous {voice_id} 生成失败：{exc}")
            continue
        result[voice_id] = {
            "url": f"/uploads/tts/{date}/continuous-{voice_id}.mp3?v={ver}",
            "duration": dur,
            "segments": segments,
        }
        log(f"continuous {voice_id}: {result[voice_id]['duration']}s / {len(segments)} 篇")
    return result


def night_read_texts(night_read):
    """夜读朗读文本：标题 + 各自然段，均做 markdown 清理与数字规范化。"""
    texts = []
    title = strip_markdown(night_read.get("title") or "")
    if title:
        texts.append(textnorm.normalize(title.rstrip("。！？；…") + "。"))
    for raw in night_read.get("paragraphs") or []:
        para = strip_markdown(str(raw or ""))
        if para:
            texts.append(textnorm.normalize(para.rstrip("。！？；…") + "。"))
    return texts


def load_night_read():
    try:
        return http_json(f"{API}/api/v1/content/night-read")
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError) as exc:
        log(f"取昨日夜读失败：{exc}")
        return None


def generate_night_read(day, date, wanted_voices, force=False):
    """为当前夜读合成舒缓语速 mp3，永久保存到 <out>/night-read/<read_date>/manifest.json（不随日更目录清理）。"""
    data = load_night_read()
    if not data or not data.get("paragraphs"):
        log("夜读文稿为空，跳过夜读合成")
        return False

    if data.get("source_mode") == "seed":
        log("夜读为内置种子内容（source_mode=seed），跳过合成以免锁死")
        return False

    read_date = str(data.get("read_date") or date)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", read_date):
        log(f"夜读 read_date={read_date} 格式异常，跳过")
        return False

    voices = [v for v in NIGHT_READ_VOICES if v[0] in wanted_voices]
    if not voices:
        return False

    nr_dir = day.parent / "night-read" / read_date
    manifest_path = nr_dir / "manifest.json"
    existing_audio = {}
    if manifest_path.exists() and not force:
        try:
            existing = json.loads(manifest_path.read_text(encoding="utf-8"))
            if existing.get("read_date") == read_date and isinstance(existing.get("audio"), dict):
                for vid, info in existing["audio"].items():
                    mp3 = nr_dir / f"{vid}.mp3"
                    if isinstance(info, dict) and info.get("url") and mp3.exists() and mp3.stat().st_size > 1000:
                        existing_audio[vid] = info
                if all(v[0] in existing_audio for v in voices):
                    log(f"夜读永久音频已存在（{read_date}），保留并跳过")
                    return True
                missing = [v[0] for v in voices if v[0] not in existing_audio]
                log(f"夜读永久音频缺少声音 {missing}，增量补全")
        except (OSError, ValueError):
            pass

    texts = night_read_texts(data)
    if not texts:
        log("夜读无可朗读文本，跳过")
        return False

    nr_dir.mkdir(parents=True, exist_ok=True)
    log(f"开始合成夜读（{read_date}）：{data.get('title', '')}")
    audio = dict(existing_audio)
    for voice_id, label, voice_name, rate in voices:
        if voice_id in audio:
            continue
        t0 = time.time()
        parts = []
        try:
            for i, text in enumerate(texts):
                part = nr_dir / f"{voice_id}-p{i:02d}.mp3"
                parts.append(part)
                synth(text, voice_name, rate, part)
            out = nr_dir / f"{voice_id}.mp3"
            concat_mp3(parts, out, gap_seconds=NIGHT_READ_GAP)
            audio[voice_id] = {
                "url": f"/uploads/tts/night-read/{read_date}/{voice_id}.mp3?v={digest(out)}",
                "duration": probe_duration(out),
            }
            log(f"  夜读 {voice_id}: {audio[voice_id]['duration']}s（{time.time() - t0:.1f}s）")
        except Exception as exc:  # noqa: BLE001
            log(f"  夜读 {voice_id} 失败：{exc}")
        finally:
            for p in parts:
                p.unlink(missing_ok=True)

    if not audio:
        log("夜读所有声音都失败，不写 manifest")
        return False

    succeeded_voices = [{"id": v[0], "label": v[1]} for v in NIGHT_READ_VOICES if v[0] in audio]
    manifest = {
        "date": date,
        "read_date": read_date,
        "title": str(data.get("title") or ""),
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "voices": succeeded_voices,
        "audio": audio,
    }
    tmp = nr_dir / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(manifest_path)
    chown_tree(nr_dir)
    log(f"夜读 manifest 已写入 {manifest_path}")
    return all(v[0] in audio for v in voices)


def _manifest_covers_voices(existing, day, voices):
    if not isinstance(existing, dict) or existing.get("complete") is not True:
        return False
    records = existing.get("articles")
    if not isinstance(records, list) or not records:
        return False
    wanted_ids = [v[0] for v in voices]
    for rec in records:
        if not isinstance(rec, dict):
            return False
        aid = str(rec.get("article_id") or "")
        audio = rec.get("audio") or {}
        for vid in wanted_ids:
            info = audio.get(vid)
            mp3 = day / aid / f"{vid}.mp3"
            if not isinstance(info, dict) or not info.get("url") or not mp3.exists() or mp3.stat().st_size <= 1000:
                return False
    return True


def main():
    global _last_load_failures
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--limit-articles", type=int, default=0)
    ap.add_argument("--voices", default=",".join(v[0] for v in VOICES))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-prune", action="store_true")
    ap.add_argument("--continuous-only", action="store_true", help="只根据已有单篇音频重建连续音轨")
    ap.add_argument("--night-read-only", action="store_true", help="只合成昨日夜读音频")
    args = ap.parse_args()

    now = datetime.now(TZ)
    date = args.date or (now - timedelta(days=1) if now.hour < 6 else now).strftime("%Y-%m-%d")
    out = Path(args.out)
    day = out / date
    manifest_path = day / "manifest.json"
    wanted = {v.strip() for v in args.voices.split(",") if v.strip()}
    voices = [v for v in VOICES if v[0] in wanted]
    if not voices:
        raise SystemExit(f"未知声音 {args.voices}，可选：{[v[0] for v in VOICES]}")

    out.mkdir(parents=True, exist_ok=True)
    lock_file = open(out / ".generate.lock", "a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log(f"已有 generate_server 任务正在运行（{out / '.generate.lock'}），跳过")
            return 0

        if args.night_read_only:
            ok = generate_night_read(day, date, wanted, force=args.force)
            if not args.no_prune:
                prune(out)
            return 0 if ok else 1

        if args.continuous_only:
            if not manifest_path.exists():
                log(f"{manifest_path} 不存在，无法只重建连续音轨")
                return 1
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            records = manifest.get("articles") or []
            used = {vid for rec in records for vid in (rec.get("audio") or {})}
            continuous = build_continuous(day, date, records, [v for v in VOICES if v[0] in used])
            if not continuous:
                log("没有可拼接的音频")
                return 1
            manifest["continuous"] = continuous
            tmp = day / "manifest.json.tmp"
            tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            tmp.replace(manifest_path)
            chown_tree(day)
            log(f"连续音轨已写入 {manifest_path}")
            return 0

        existing_manifest = None
        if manifest_path.exists() and not args.force:
            try:
                existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing_manifest = None
            if _manifest_covers_voices(existing_manifest, day, voices):
                log(f"{manifest_path} 已存在且完整，跳过今日文章（--force 可重做）")
                generate_night_read(day, date, wanted, force=False)
                if not args.no_prune:
                    prune(out)
                return 0
            log(f"{manifest_path} 未完整或缺少目标声音，继续增量补全")

        log(f"开始 {date} · 版本 {VERSION} · 声音 {[v[0] for v in voices]}")
        _last_load_failures = 0
        articles = load_articles(date, args.limit_articles)
        fetch_failed = _last_load_failures
        if not articles:
            log(f"没有 {date} 的文章，退出（等下一班定时任务）")
            return 2

        existing_by_id = {}
        if isinstance(existing_manifest, dict) and not args.force:
            for rec in existing_manifest.get("articles") or []:
                if isinstance(rec, dict) and rec.get("article_id"):
                    existing_by_id[str(rec["article_id"])] = rec

        day.mkdir(parents=True, exist_ok=True)
        records, failed = [], 0
        for idx, article in enumerate(articles):
            aid = str(article.get("article_id") or article.get("id"))
            title = article.get("title") or ""
            log(f"[{idx + 1}/{len(articles)}] {aid} {title}")
            work = day / aid
            work.mkdir(parents=True, exist_ok=True)
            audio = {}
            prev_audio = (existing_by_id.get(aid) or {}).get("audio") or {}
            for vid, info in prev_audio.items():
                mp3 = work / f"{vid}.mp3"
                if isinstance(info, dict) and info.get("url") and mp3.exists() and mp3.stat().st_size > 1000:
                    audio[vid] = info
            for voice_id, label, voice_name, rate in voices:
                if voice_id in audio:
                    log(f"  {voice_id}: 已存在，跳过")
                    continue
                t0 = time.time()
                try:
                    generate_voice(article, voice_id, voice_name, rate, work)
                    mp3 = work / f"{voice_id}.mp3"
                    audio[voice_id] = {"url": f"/uploads/tts/{date}/{aid}/{voice_id}.mp3?v={digest(mp3)}",
                                       "duration": probe_duration(mp3)}
                    log(f"  {voice_id}: {audio[voice_id]['duration']}s（{time.time() - t0:.1f}s）")
                except Exception as exc:  # noqa: BLE001  单个声音失败不影响其他声音
                    failed += 1
                    log(f"  {voice_id} 失败：{exc}")
            if audio:
                records.append({"article_id": aid, "title": title, "position": idx, "audio": audio})
            else:
                shutil.rmtree(work, ignore_errors=True)

        if not records:
            log("所有文章都失败，不写 manifest")
            return 3

        used_voice_ids = {vid for rec in records for vid in (rec.get("audio") or {})}
        active_voices = [v for v in VOICES if v[0] in used_voice_ids]
        continuous = build_continuous(day, date, records, active_voices)
        complete = (
            fetch_failed == 0
            and failed == 0
            and len(records) == len(articles)
            and all(all(v[0] in (rec.get("audio") or {}) for v in voices) for rec in records)
        )
        manifest = {
            "date": date,
            "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
            "complete": complete,
            "voices": [{"id": v[0], "label": v[1]} for v in active_voices],
            "articles": records,
        }
        if continuous:
            manifest["continuous"] = continuous
        tmp = day / "manifest.json.tmp"
        tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        tmp.replace(manifest_path)
        chown_tree(day)
        log(f"manifest 已写入 {manifest_path}（{len(records)} 篇，失败 {failed} 个声音，complete={complete}）")
        generate_night_read(day, date, wanted, force=args.force)
        if not args.no_prune:
            prune(out)
        return 0 if complete else 4
    finally:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        lock_file.close()


if __name__ == "__main__":
    sys.exit(main())
