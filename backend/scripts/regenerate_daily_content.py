"""重生成某个内容日期的「今日 5 篇」，并打印每一轮失败的具体原因。

日常请求只读：内容日期生成失败时接口会回退到上一天或种子池，所以线上看起来
「今天的文章都是之前的」。这个脚本是运维入口，用来清掉当天集合、重试 AI 生成。
生成完还要跑一次每日朗读：`/opt/jianwen/tts/run.sh <date>`。

用法：
  .venv/bin/python scripts/regenerate_daily_content.py
  .venv/bin/python scripts/regenerate_daily_content.py --date 2026-11-29
  .venv/bin/python scripts/regenerate_daily_content.py --date 2026-11-29 --force --attempts 4

失败时退出码为 2，不会把半成品留在集合里（generate_daily_articles 自己负责回滚）。
"""
from __future__ import annotations

import argparse
from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal  # noqa: E402  (先导入以加载 .env)
from app.models.content import DailyArticleSet  # noqa: E402
from app.services import daily_articles as service  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--date", help="内容日期 YYYY-MM-DD，默认按 06:00 切换规则取今天")
    parser.add_argument("--attempts", type=int, default=service.DAILY_REFRESH_MAX_ATTEMPTS, help="最多生成几轮")
    parser.add_argument("--force", action="store_true", help="先清掉当天已有集合再生成")
    return parser.parse_args()


def reference_date(article) -> str:
    references = article.references if isinstance(article.references, list) else []
    if references and isinstance(references[0], dict):
        return str(references[0].get("date") or "")
    return ""


def describe(db, content_date: date) -> list:
    articles = service._daily_articles_for_date(db, content_date)
    for index, article in enumerate(articles, start=1):
        valid = service._stored_article_is_valid(article, content_date)
        print(
            f"  {index}. {article.article_id} | 引用日期 {reference_date(article) or '无'} | "
            f"{article.title[:30]} | {'有效' if valid else '不合规'}"
        )
    return articles


def main() -> int:
    args = parse_args()
    target = date.fromisoformat(args.date) if args.date else service.get_content_date()
    attempts = max(1, args.attempts)
    print(f"内容日期：{target}，最多重试 {attempts} 轮")

    with SessionLocal() as db:
        articles = describe(db, target)
        if not args.force and len(articles) >= service.DAILY_ARTICLE_COUNT and all(
            service._stored_article_is_valid(article, target) for article in articles
        ):
            print("当天集合已经完整且日期正确，不需要重生成。加 --force 可强制重做。")
            return 0

        if args.force and articles:
            print("--force：将重新生成并校验通过后再原子替换当天集合…")

        for attempt in range(1, attempts + 1):
            print(f"—— 第 {attempt}/{attempts} 轮 ——")
            try:
                generated = service._generate_ai_articles(db, target)
            except Exception as exc:
                print(f"本轮生成异常：{exc}")
                generated = []
            complete = len(generated) >= service.DAILY_ARTICLE_COUNT and all(
                service._stored_article_is_valid(article, target) for article in generated
            )
            if complete:
                try:
                    service._replace_daily_set(db, target, generated[:service.DAILY_ARTICLE_COUNT])
                except Exception as exc:
                    db.rollback()
                    print(f"本轮写入失败：{exc}")
                    continue
                print(f"本轮写入 {service.DAILY_ARTICLE_COUNT} 篇：")
                describe(db, target)
                print(f"完成：{target} 的今日集合已更新。")
                print(f"下一步生成朗读：/opt/jianwen/tts/run.sh {target.isoformat()}")
                return 0
            db.rollback()
            print(f"本轮未生成有效完整集合（得到 {len(generated)} 篇），保留原有集合。")

        print(f"失败：{attempts} 轮都没有生成出日期正确、校验通过的 5 篇。")
        print("看 journalctl -u jianwen 里 “AI daily article payload failed content validation” 的原因。")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
