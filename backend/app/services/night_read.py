"""人民日报夜读：每日 06:00 随每日文章一起更新「昨天」的夜读文稿。

通道顺序：
1. 优先：从配置的公众号 RSS 源（NIGHT_READ_RSS_URLS）抓取昨日发布的「夜读」原文；
2. 降级：未配置 RSS 或昨日未命中时，调用 AI 生成一篇温润克制的昨日夜读精读文稿；
3. 兜底：请求处理器始终只读，库里无当日记录时退回最近一期或内置精选种子。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
import http.client
import json
import logging
from pathlib import Path
import re
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.night_read import NightRead
from services.ai import AIClientError, ask as ask_ai


logger = logging.getLogger(__name__)

CONTENT_TIMEZONE = ZoneInfo("Asia/Shanghai")
CONTENT_ROLLOVER_HOUR = 6
MIN_PARAGRAPH_COUNT = 3
MIN_TOTAL_CHINESE_CHARS = 120
MAX_PARAGRAPHS = 40
MAX_RESPONSE_BYTES = 2_000_000

DEFAULT_AUDIO_VOICES = (
    {"id": "jianwen", "label": "见闻"},
    {"id": "dylan", "label": "男声"},
)

_TITLE_PREFIX_RE = re.compile(
    r"^\s*(?:【\s*(?:人民日报)?夜读\s*】|人民日报\s*夜读\s*[｜|丨:：\-—·]*|夜读\s*[｜|丨:：\-—·]+)\s*"
)
_AUTHOR_LINE_RE = re.compile(r"^(?:作者|文|主播|朗读)\s*[：:/|]\s*(.{1,60})$")
_NOISE_PATTERNS = (
    re.compile(r"^(?:来源|本期编辑|责任编辑|制图|统筹|策划|监制|校对|审核)\s*[：:]"),
    re.compile(r"(?:扫码关注|长按识别|点击上方|点击下方|往期推荐|往期回顾|推荐阅读|在看|点赞|转发给|分享给|设为星标)"),
    re.compile(r"^©\s*人民日报"),
    re.compile(r"^人民日报夜读\s*$"),
    re.compile(r"^晚安\s*[。！!~～]*$"),
)

SEED_NIGHT_READ = {
    "title": "把日子过慢一点，把心放稳一点",
    "summary": "生活不必事事赶在前面。稳住自己的节奏，认真做好手头的小事，时间自然会给出踏实的回响。",
    "author": "见闻夜读编辑部",
    "source_name": "见闻夜读 · 精选",
    "source_mode": "seed",
    "source_url": None,
    "paragraphs": [
        "忙碌了一整天，到了夜里，人的思绪常常还在白天的琐碎里打转。其实很多让人心累的事，并非事情本身有多难，而是我们总想在一夜之间看到全部答案。",
        "真正能让日子稳下来的，往往不是宏大的计划，而是具体而微小的日常：按时吃一顿热饭，认真回一条消息，把拖延已久的一件小事做完，在睡前留十分钟给自己安静呼吸。",
        "每个人都有自己的时区。有人走得快些，有人走得稳些，不必拿别人的进度条来丈量自己的脚步。与其在比较里消耗心力，不如把注意力收回到今天能掌控的事情上。",
        "遇到一时解不开的结，不妨先放一放。睡一个好觉，等天亮后再看，很多昨夜觉得沉重的烦恼，往往会轻上几分。",
        "愿你今晚卸下白日的疲惫，不念过往，不惧将来，在踏实的安宁里积蓄明天的力量。",
    ],
}


@dataclass(frozen=True)
class NightReadPayload:
    read_date: date
    content_date: date
    title: str
    summary: str
    paragraphs: list[str]
    author: str | None = None
    source_mode: str = "rss"
    source_name: str = "人民日报夜读"
    source_url: str | None = None


def get_content_date(now: datetime | None = None) -> date:
    current = now or datetime.now(CONTENT_TIMEZONE)
    if current.tzinfo is None:
        current = current.replace(tzinfo=CONTENT_TIMEZONE)
    else:
        current = current.astimezone(CONTENT_TIMEZONE)
    if current.time() < time(CONTENT_ROLLOVER_HOUR, 0):
        return (current - timedelta(days=1)).date()
    return current.date()


def target_read_date(content_date: date | None = None) -> date:
    """每日文章放出日对应的夜读日期：昨天。"""
    base = content_date or get_content_date()
    return base - timedelta(days=1)


def configured_rss_urls(override: list[str] | tuple[str, ...] | None = None) -> list[str]:
    if override is not None:
        return [u.strip() for u in override if u and u.strip()]
    raw = settings.NIGHT_READ_RSS_URLS or ""
    return [u.strip() for u in re.split(r"[,;\s]+", raw) if u.strip()]


def _chinese_char_count(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text or ""))


def _clean_title(raw: str) -> str:
    text = unescape(re.sub(r"<[^>]+>", "", str(raw or "")))
    text = re.sub(r"\s+", " ", text).strip()
    text = _TITLE_PREFIX_RE.sub("", text).strip()
    return text[:255]


def _is_night_read_title(raw_title: str) -> bool:
    cleaned = unescape(re.sub(r"<[^>]+>", "", str(raw_title or "")))
    return "夜读" in cleaned


def _parse_pub_date(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    text = raw.strip()
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        dt = None
    if dt is None:
        iso = text.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(iso)
        except ValueError:
            m = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
            if m:
                try:
                    return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                except ValueError:
                    return None
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CONTENT_TIMEZONE)
    else:
        dt = dt.astimezone(CONTENT_TIMEZONE)
    return dt.date()


def _extract_paragraphs_from_html(html: str) -> tuple[list[str], str | None]:
    if not html:
        return [], None
    cleaned = re.sub(r"<script\b[^>]*>.*?</script>", "\n", html, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<style\b[^>]*>.*?</style>", "\n", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</(?:p|div|section|blockquote|h[1-6]|li)>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = unescape(cleaned)

    paragraphs: list[str] = []
    author: str | None = None
    seen: set[str] = set()
    for raw_line in cleaned.splitlines():
        line = re.sub(r"[ \t\u00a0\u3000]+", " ", raw_line).strip()
        if not line:
            continue
        author_match = _AUTHOR_LINE_RE.match(line)
        if author_match:
            if not author:
                author = author_match.group(1).strip()[:128]
            continue
        if any(p.search(line) for p in _NOISE_PATTERNS):
            continue
        if _chinese_char_count(line) < 6 and len(line) < 12:
            continue
        if line in seen:
            continue
        seen.add(line)
        paragraphs.append(line)
        if len(paragraphs) >= MAX_PARAGRAPHS:
            break
    return paragraphs, author


def _build_summary(paragraphs: list[str], fallback: str = "") -> str:
    candidate = (fallback or "").strip()
    if _chinese_char_count(candidate) >= 16:
        return candidate[:160]
    for p in paragraphs:
        if _chinese_char_count(p) >= 16:
            return p[:140] + ("…" if len(p) > 140 else "")
    return (paragraphs[0] if paragraphs else candidate)[:140]


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_tag(child.tag) in wanted and child.text:
            return child.text.strip()
    return ""


def _child_link(elem: ET.Element) -> str:
    for child in elem:
        if _local_tag(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            if href:
                return href
            if child.text and child.text.strip():
                return child.text.strip()
    return ""


def parse_night_read_rss(
    xml_text: str,
    read_date: date,
    content_date: date,
) -> NightReadPayload | None:
    """从 RSS 2.0 / Atom XML 中提取指定日期（昨天）的「夜读」文章。"""
    if not xml_text or not xml_text.strip():
        return None
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError as exc:
        logger.warning("Failed to parse night read RSS XML: %s", exc)
        return None

    items = [el for el in root.iter() if _local_tag(el.tag) in {"item", "entry"}]
    for item in items:
        raw_title = _child_text(item, "title")
        if not _is_night_read_title(raw_title):
            continue
        pub_raw = _child_text(item, "pubDate", "published", "updated", "date")
        pub_date = _parse_pub_date(pub_raw)
        if pub_date != read_date:
            continue

        body_html = (
            _child_text(item, "encoded", "content")
            or _child_text(item, "description", "summary")
        )
        paragraphs, author = _extract_paragraphs_from_html(body_html)
        if len(paragraphs) < MIN_PARAGRAPH_COUNT or sum(_chinese_char_count(p) for p in paragraphs) < MIN_TOTAL_CHINESE_CHARS:
            continue

        title = _clean_title(raw_title)
        if len(title) < 4:
            continue
        if not author:
            author = _child_text(item, "author", "creator")[:128] or None
        link = _child_link(item)
        source_url = link[:500] if link.startswith(("http://", "https://")) else None
        summary = _build_summary(paragraphs)
        return NightReadPayload(
            read_date=read_date,
            content_date=content_date,
            title=title,
            summary=summary,
            paragraphs=paragraphs,
            author=author,
            source_mode="rss",
            source_name="人民日报夜读",
            source_url=source_url,
        )
    return None


def _fetch_text(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Jianwen/1.0 (+https://jianwen.app)",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    context = ssl.create_default_context(cafile=certifi.where()) if certifi else None
    opener = (
        urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))
        if context
        else urllib.request.build_opener()
    )
    with opener.open(request, timeout=settings.NIGHT_READ_TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_RESPONSE_BYTES)
    return raw.decode("utf-8", errors="ignore")


def fetch_night_read_from_rss(
    read_date: date,
    content_date: date,
    *,
    rss_urls: list[str] | tuple[str, ...] | None = None,
) -> NightReadPayload | None:
    urls = configured_rss_urls(rss_urls)
    for url in urls:
        try:
            xml_text = _fetch_text(url)
        except (OSError, urllib.error.URLError, http.client.HTTPException) as exc:
            logger.warning("Night read RSS unavailable (%s): %s", url, exc)
            continue
        payload = parse_night_read_rss(xml_text, read_date, content_date)
        if payload is not None:
            return payload
    return None


def _extract_json_object(raw_text: str) -> dict:
    text = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("JSON root must be an object")
    return parsed


def generate_night_read_ai_digest(
    read_date: date,
    content_date: date,
    recent_titles: list[str] | tuple[str, ...] | None = None,
) -> NightReadPayload | None:
    """降级通道：按「人民日报夜读」温暖克制的专栏风格，生成昨日主题精读文稿。"""
    avoid_clause = ""
    if recent_titles:
        joined = "、".join(f"《{t}》" for t in recent_titles[:7] if t)
        if joined:
            avoid_clause = f"5. 近期已写过 {joined}，请换一个全新切口与标题，严禁重复或套用相似句式。\n"
    prompt = (
        f"请为 {read_date.strftime('%Y年%m月%d日')} 撰写一篇「夜读」专栏精读文稿，供读者次日清晨听读。\n"
        "风格要求：\n"
        "1. 参考《人民日报》夜读栏目的温暖、笃定、有分寸的散文随笔风格，不煽情、不鸡汤、不堆砌口号，避开「赋能、抓手、闭环、总而言之」等套话。\n"
        "2. 主题围绕普通人的日常成长、心态调适、专注做事、人际相处或生活节奏，切口具体，有洞察有余味。\n"
        "3. 禁止虚构真实新闻事件或伪造名人未说过的话。\n"
        "4. 全文 5-7 个自然段，每段 120-200 字，总字数 800-1100 字，适合朗读。\n"
        f"{avoid_clause}"
        "严格只输出一个 JSON 对象，不要附加任何解释：\n"
        '{"title": "10-22字有温度的标题", "summary": "35-65字导语", "paragraphs": ["段落1", "段落2", "..."]}'
    )
    try:
        result = ask_ai(prompt, context={"date": read_date.isoformat(), "column": "夜读"}, max_tokens=2600)
    except TypeError:
        result = ask_ai(prompt, context={"date": read_date.isoformat(), "column": "夜读"})
    except AIClientError as exc:
        logger.warning("AI night read generation failed for %s: %s", read_date, exc)
        return None
    except Exception:
        logger.exception("Unexpected error during AI night read generation for %s", read_date)
        return None

    try:
        data = _extract_json_object(result.text)
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("AI night read payload invalid JSON: %s", exc)
        return None

    title = _clean_title(data.get("title") or "")
    raw_paragraphs = data.get("paragraphs")
    if not isinstance(raw_paragraphs, list):
        return None
    paragraphs = [
        re.sub(r"\s+", " ", str(p or "")).strip()
        for p in raw_paragraphs
        if _chinese_char_count(str(p or "")) >= 20
    ][:MAX_PARAGRAPHS]
    if len(title) < 4 or len(paragraphs) < MIN_PARAGRAPH_COUNT:
        return None
    if sum(_chinese_char_count(p) for p in paragraphs) < MIN_TOTAL_CHINESE_CHARS:
        return None

    summary = _build_summary(paragraphs, str(data.get("summary") or ""))
    return NightReadPayload(
        read_date=read_date,
        content_date=content_date,
        title=title,
        summary=summary,
        paragraphs=paragraphs,
        author="见闻夜读编辑部",
        source_mode="ai_digest",
        source_name="见闻夜读 · AI整理",
        source_url=None,
    )


def _upsert_night_read(db: Session, payload: NightReadPayload) -> NightRead:
    existing = db.query(NightRead).filter(NightRead.read_date == payload.read_date).first()
    if existing is None:
        record = NightRead(
            read_date=payload.read_date,
            content_date=payload.content_date,
            title=payload.title,
            summary=payload.summary,
            paragraphs=payload.paragraphs,
            author=payload.author,
            source_mode=payload.source_mode,
            source_name=payload.source_name,
            source_url=payload.source_url,
        )
        db.add(record)
    else:
        existing.content_date = payload.content_date
        existing.title = payload.title
        existing.summary = payload.summary
        existing.paragraphs = payload.paragraphs
        existing.author = payload.author
        existing.source_mode = payload.source_mode
        existing.source_name = payload.source_name
        existing.source_url = payload.source_url
        record = existing
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        record = db.query(NightRead).filter(NightRead.read_date == payload.read_date).first()
        if record is None:
            raise
        return record
    db.refresh(record)
    return record


def sync_night_read(
    db: Session,
    content_date: date | None = None,
    *,
    rss_urls: list[str] | tuple[str, ...] | None = None,
) -> NightRead | None:
    """同步夜读（非日更）：优先抓 RSS 新期原文；无新期时保留库里已有夜读及音频，仅空库冷启动时走 AI 兜底。"""
    selected_content_date = content_date or get_content_date()
    yesterday = target_read_date(selected_content_date)

    existing = db.query(NightRead).filter(NightRead.read_date == yesterday).first()
    latest = (
        existing
        or db.query(NightRead)
        .filter(NightRead.read_date <= yesterday)
        .order_by(NightRead.read_date.desc())
        .first()
    )
    has_rss = bool(configured_rss_urls(rss_urls))
    if existing is not None and (existing.source_mode == "rss" or not has_rss):
        return existing

    payload = fetch_night_read_from_rss(yesterday, selected_content_date, rss_urls=rss_urls)
    if payload is None:
        if latest is not None:
            return latest
        payload = generate_night_read_ai_digest(yesterday, selected_content_date)

    if payload is None:
        return latest
    return _upsert_night_read(db, payload)


def night_read_is_complete(content_date: date | None = None) -> bool:
    selected_content_date = content_date or get_content_date()
    yesterday = target_read_date(selected_content_date)
    try:
        with SessionLocal() as db:
            if not configured_rss_urls():
                return db.query(NightRead.id).first() is not None
            row = db.query(NightRead).filter(NightRead.read_date == yesterday).first()
            return row is not None and row.source_mode == "rss"
    except Exception:
        logger.exception("Failed to check night read status for %s", yesterday)
        return False


def scheduled_night_read_refresh(content_date: date | None = None) -> bool:
    """后台调度入口：捕获一切异常，绝不拖累每日文章刷新。"""
    try:
        with SessionLocal() as db:
            record = sync_night_read(db, content_date=content_date)
            return record is not None
    except Exception:
        logger.exception("Scheduled night read refresh failed")
        return False


def read_latest_night_read(db: Session, content_date: date | None = None) -> NightReadPayload:
    """请求侧只读入口：昨日 → 最近一期 → 内置精选种子，绝不联网或写库。"""
    selected_content_date = content_date or get_content_date()
    yesterday = target_read_date(selected_content_date)

    row = db.query(NightRead).filter(NightRead.read_date == yesterday).first()
    if row is None:
        row = (
            db.query(NightRead)
            .filter(NightRead.read_date <= yesterday)
            .order_by(NightRead.read_date.desc())
            .first()
        )
    if row is not None and isinstance(row.paragraphs, list) and row.paragraphs:
        return NightReadPayload(
            read_date=row.read_date,
            content_date=row.content_date,
            title=row.title,
            summary=row.summary,
            paragraphs=[str(p) for p in row.paragraphs if str(p).strip()],
            author=row.author,
            source_mode=row.source_mode,
            source_name=row.source_name,
            source_url=row.source_url,
        )

    return NightReadPayload(
        read_date=yesterday,
        content_date=selected_content_date,
        title=SEED_NIGHT_READ["title"],
        summary=SEED_NIGHT_READ["summary"],
        paragraphs=list(SEED_NIGHT_READ["paragraphs"]),
        author=SEED_NIGHT_READ["author"],
        source_mode=SEED_NIGHT_READ["source_mode"],
        source_name=SEED_NIGHT_READ["source_name"],
        source_url=SEED_NIGHT_READ["source_url"],
    )


def _parse_night_read_manifest(manifest_path: Path, expected_read_date: date | None = None) -> dict | None:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None

    manifest_read_date = str(manifest.get("read_date") or "")
    if expected_read_date and manifest_read_date and manifest_read_date != expected_read_date.isoformat():
        return None

    raw_audio = manifest.get("audio")
    if not isinstance(raw_audio, dict):
        return None
    tracks: dict[str, dict] = {}
    for voice_id, info in raw_audio.items():
        if not isinstance(info, dict) or not info.get("url"):
            continue
        duration = info.get("duration")
        tracks[str(voice_id)] = {
            "url": str(info["url"]),
            "duration": float(duration) if isinstance(duration, (int, float)) else None,
        }
    if not tracks:
        return None

    raw_voices = manifest.get("voices")
    voices: list[dict[str, str]] = []
    if isinstance(raw_voices, list):
        for item in raw_voices:
            if isinstance(item, dict) and item.get("id") and item.get("label"):
                voices.append({"id": str(item["id"]), "label": str(item["label"])})
    voices = voices or list(DEFAULT_AUDIO_VOICES)

    first_voice_id = voices[0]["id"]
    first_track = tracks.get(first_voice_id) or next(iter(tracks.values()))
    return {
        "ready": True,
        "voices": voices,
        "audio": tracks,
        "generated_at": str(manifest.get("generated_at")) if manifest.get("generated_at") else None,
        "duration": first_track.get("duration"),
    }


def read_night_read_audio(content_date: date, expected_read_date: date) -> dict:
    """优先读永久保留目录 <UPLOAD_DIR>/tts/night-read/<read_date>/manifest.json，兼容旧日期目录。"""
    tts_root = Path(settings.UPLOAD_DIR) / "tts"
    candidates = [
        tts_root / "night-read" / expected_read_date.isoformat() / "manifest.json",
        tts_root / content_date.isoformat() / "night-read" / "manifest.json",
    ]
    for path in candidates:
        parsed = _parse_night_read_manifest(path, expected_read_date=expected_read_date)
        if parsed is not None:
            return parsed

    archive_root = tts_root / "night-read"
    if archive_root.is_dir():
        for folder in sorted((d for d in archive_root.iterdir() if d.is_dir()), reverse=True):
            parsed = _parse_night_read_manifest(folder / "manifest.json", expected_read_date=None)
            if parsed is not None:
                return parsed

    return {
        "ready": False,
        "voices": list(DEFAULT_AUDIO_VOICES),
        "audio": {},
        "generated_at": None,
        "duration": None,
    }
