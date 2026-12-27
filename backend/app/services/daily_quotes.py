"""每日名言调度服务：记录每条名言的使用日期，未用池耗尽时自动调用 AI 扩展新名言。"""
from __future__ import annotations

from datetime import date
import json
import logging
import random
import re
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutil import today_cn
from app.models.content import DailyQuote
from services.ai import AIClientError, ask as ask_ai


logger = logging.getLogger(__name__)
VALID_SOURCE_TYPES = ("classical", "ancient", "red", "manifesto")
DEFAULT_EXPAND_BATCH = 12
_PUNCT_RE = re.compile(r"[\s，。！？；：、“”‘’\"'《》〈〉（）()【】\[\]—\-·.,!?;:]+")


def _normalize_text(value: str) -> str:
    return _PUNCT_RE.sub("", (value or "").strip()).lower()


def _extract_json_array(raw: str) -> list[dict]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("AI response does not contain a JSON array")
    parsed = json.loads(text[start : end + 1])
    if not isinstance(parsed, list):
        raise ValueError("Parsed payload is not a JSON list")
    return [item for item in parsed if isinstance(item, dict)]


def expand_daily_quotes_with_ai(db: Session, batch_size: int = DEFAULT_EXPAND_BATCH) -> list[DailyQuote]:
    """未用名言池耗尽时，调用 AI 扩充一批真实可考、与库内不重复的新名言并入库。"""
    existing_rows = db.query(DailyQuote.text, DailyQuote.sort_order).all()
    existing_norm = {_normalize_text(row[0]) for row in existing_rows if row and row[0]}
    max_sort = max((int(row[1] or 0) for row in existing_rows), default=0)

    # 仅传最近样本与明确主题约束，防止 prompt 过长同时降低重复概率；入库前仍做全库精确去重。
    sample_texts = [row[0] for row in existing_rows[-40:] if row and row[0]]
    avoid_block = "；".join(sample_texts)
    prompt = (
        f"请为公共议题阅读产品「见闻」精选 {batch_size} 条全新的每日名言。\n"
        "严格要求：\n"
        "1. 必须是真实可考的经典名言，来源均衡覆盖四类："
        "classical（先秦两汉典籍）、ancient（历代诗文史鉴）、red（中国党史与领袖文献）、manifesto（马克思主义经典著作）。\n"
        "2. 严禁杜撰假名言、严禁张冠李戴出处，且不得与已有库重复。\n"
        f"3. 已有部分名言示例（不可重复）：{avoid_block}\n"
        "4. plain_explanation（白话解释）与 today_connection（今日关联）各 15-45 字，凝练平实，避免空泛套话。\n"
        "5. 只输出一个合法 JSON 数组，不要附加任何解释，每项格式：\n"
        '[{"text":"名言原文","source_title":"《出处》","source_author":"作者","source_type":"classical|ancient|red|manifesto","theme":"修身|求真|为民|奋斗|治理|青年","plain_explanation":"白话解释","today_connection":"今日关联"}]'
    )

    try:
        try:
            result = ask_ai(prompt, context={"task": "expand_daily_quotes", "batch": batch_size}, max_tokens=3200)
        except TypeError:
            result = ask_ai(prompt, context={"task": "expand_daily_quotes", "batch": batch_size})
        items = _extract_json_array(result.text)
    except (AIClientError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("AI daily quote expansion failed: %s", exc)
        return []
    except Exception:
        logger.exception("Unexpected error during AI daily quote expansion")
        return []

    added: list[DailyQuote] = []
    for item in items:
        text = str(item.get("text") or "").strip()
        source_title = str(item.get("source_title") or "").strip()
        source_author = str(item.get("source_author") or "").strip() or None
        source_type = str(item.get("source_type") or "").strip()
        theme = str(item.get("theme") or "求真").strip()
        plain = str(item.get("plain_explanation") or "").strip()
        conn = str(item.get("today_connection") or "").strip()

        if not text or not source_title or not plain or not conn:
            continue
        if source_type not in VALID_SOURCE_TYPES:
            continue
        if (
            len(text) > 120
            or len(source_title) > 128
            or (source_author and len(source_author) > 128)
            or len(theme) > 32
            or len(plain) > 160
            or len(conn) > 160
        ):
            continue

        norm = _normalize_text(text)
        if not norm or norm in existing_norm:
            continue
        existing_norm.add(norm)
        max_sort += 1
        quote = DailyQuote(
            quote_id=f"dq-ai-{uuid4().hex[:10]}",
            text=text,
            source_title=source_title,
            source_author=source_author,
            source_type=source_type,
            theme=theme,
            plain_explanation=plain,
            today_connection=conn,
            sort_order=max_sort,
            is_active=True,
            used_on=None,
        )
        db.add(quote)
        added.append(quote)

    if not added:
        return []
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("IntegrityError while saving expanded daily quotes")
        return []

    for quote in added:
        db.refresh(quote)
    logger.info("Expanded %d new daily quotes via AI", len(added))
    return added


def ensure_daily_quote_pool_ready(db: Session, min_unused: int = 5, batch_size: int = DEFAULT_EXPAND_BATCH) -> int:
    """后台预检：剩余未用名言不足 min_unused 条时提前扩展，避免请求时等待 AI。"""
    unused_count = (
        db.query(func.count(DailyQuote.id))
        .filter(DailyQuote.is_active.is_(True), DailyQuote.used_on.is_(None))
        .scalar()
        or 0
    )
    if unused_count >= min_unused:
        return 0
    return len(expand_daily_quotes_with_ai(db, batch_size=batch_size))


def pick_or_assign_daily_quote(
    db: Session,
    selected_date: date,
    allow_ai_expand: bool = False,
) -> DailyQuote | None:
    """查询或分配指定日期的每日名言：仅当天允许落库 used_on 与扩池，历史未记录日期只读确定性返回。"""
    assigned = (
        db.query(DailyQuote)
        .filter(DailyQuote.used_on == selected_date)
        .first()
    )
    if assigned is not None:
        return assigned

    if selected_date == today_cn():
        unused = (
            db.query(DailyQuote)
            .filter(DailyQuote.is_active.is_(True), DailyQuote.used_on.is_(None))
            .order_by(DailyQuote.sort_order, DailyQuote.id)
            .all()
        )

        if not unused and allow_ai_expand:
            expand_daily_quotes_with_ai(db)
            unused = (
                db.query(DailyQuote)
                .filter(DailyQuote.is_active.is_(True), DailyQuote.used_on.is_(None))
                .order_by(DailyQuote.sort_order, DailyQuote.id)
                .all()
            )

        if unused:
            picked = random.SystemRandom().choice(unused)
            picked.used_on = selected_date
            try:
                db.commit()
                db.refresh(picked)
                return picked
            except IntegrityError:
                db.rollback()
                concurrent = db.query(DailyQuote).filter(DailyQuote.used_on == selected_date).first()
                if concurrent is not None:
                    return concurrent

    # 历史未记录日期，或池空且不允许同步扩池/AI 不可用时：只读确定性返回一条，不消耗未用池。
    all_quotes = (
        db.query(DailyQuote)
        .filter(DailyQuote.is_active.is_(True))
        .order_by(DailyQuote.sort_order, DailyQuote.id)
        .all()
    )
    if not all_quotes:
        return None
    return all_quotes[selected_date.toordinal() % len(all_quotes)]
