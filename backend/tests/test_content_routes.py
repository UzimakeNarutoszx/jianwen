from datetime import date, timedelta, datetime
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import content
from app.db.base import Base
from app.models.content import AiAnswerRule, ContentArticle, ContentCategory, DailyArticleSet, DailyQuote
from app.models.profile import UserAiDailyUsage, UserBrowsingHistory, UserFollowTopic
from app.models.user import User
from app.schemas.content import AiAnswerRequest, AjinChatRequest
from app.services import daily_quotes as dq_service
from services.ai import AIClientError, AIResult


class ContentRouteTests(unittest.TestCase):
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

    def test_list_categories_returns_priority_categories_first(self) -> None:
        with self.Session() as db:
            db.add_all(
                [
                    ContentCategory(name="普通", is_priority=False, sort_order=1),
                    ContentCategory(name="重点二", is_priority=True, sort_order=2),
                    ContentCategory(name="重点一", is_priority=True, sort_order=1),
                ]
            )
            db.commit()

            categories = content.list_categories(db)

        self.assertEqual([category.name for category in categories], ["重点一", "重点二", "普通"])

    def test_list_articles_filters_by_category_and_keyword(self) -> None:
        with self.Session() as db:
            db.add_all(
                [
                    ContentArticle(
                        article_id="housing",
                        category="住房",
                        topic="民生",
                        title="租房补贴怎么查",
                        desc="查本地细则",
                        sources="住建部门",
                        sort_order=2,
                    ),
                    ContentArticle(
                        article_id="job",
                        category="就业",
                        topic="青年就业",
                        title="见习岗位怎么找",
                        desc="看人社入口",
                        sources="人社部门",
                        sort_order=1,
                    ),
                ]
            )
            db.commit()

            articles = content.list_articles(category=None, q="补贴", db=db)
            housing_articles = content.list_articles(category="住房", q=None, db=db)

        self.assertEqual([article.article_id for article in articles], ["housing"])
        self.assertEqual([article.article_id for article in housing_articles], ["housing"])

    def test_article_detail_normalizes_missing_json_lists(self) -> None:
        with self.Session() as db:
            db.add(ContentArticle(article_id="empty-json", title="Empty JSON", summary=None, sections=None, references=None))
            db.commit()

            detail = content.get_article("empty-json", db)

        self.assertEqual(detail.summary, [])
        self.assertEqual(detail.sections, [])
        self.assertEqual(detail.references, [])

    def test_search_treats_sql_wildcards_as_literal_characters(self) -> None:
        with self.Session() as db:
            db.add_all([
                ContentArticle(article_id="percent", title="增长 5%"),
                ContentArticle(article_id="underscore", title="a_b"),
                ContentArticle(article_id="plain", title="普通文章"),
            ])
            db.commit()
            self.assertEqual([item.id for item in content.list_articles(category=None, q="%", db=db)], ["percent"])
            self.assertEqual([item.id for item in content.list_articles(category=None, q="_", db=db)], ["underscore"])

    def test_related_articles_rank_topic_first_and_exclude_current_and_unrelated(self) -> None:
        with self.Session() as db:
            db.add_all([
                ContentArticle(article_id="current", title="Current", topic="租房", category="住房"),
                ContentArticle(article_id="category", title="Category", topic="购房", category="住房", sort_order=0),
                ContentArticle(article_id="topic", title="Topic", topic="租房", category="民生", sort_order=10),
                ContentArticle(article_id="other", title="Other", topic="就业", category="就业"),
            ])
            db.commit()
            self.assertEqual([item.id for item in content.list_related_articles("current", db=db)], ["topic", "category"])
            self.assertEqual([item.id for item in content.list_related_articles("current", limit=1, db=db)], ["topic"])

    def test_related_articles_without_taxonomy_are_empty_and_missing_is_404(self) -> None:
        with self.Session() as db:
            db.add(ContentArticle(article_id="untagged", title="Untagged"))
            db.commit()
            self.assertEqual(content.list_related_articles("untagged", db=db), [])
            with self.assertRaises(HTTPException) as raised:
                content.list_related_articles("missing", db=db)
            self.assertEqual(raised.exception.status_code, 404)

    def test_get_article_returns_404_for_missing_article(self) -> None:
        with self.Session() as db:
            with self.assertRaises(HTTPException) as raised:
                content.get_article("missing", db)

        self.assertEqual(raised.exception.status_code, 404)

    def test_local_answer_prefers_keyword_rule_then_fallback(self) -> None:
        with self.Session() as db:
            db.add_all(
                [
                    AiAnswerRule(keyword=None, answer="fallback answer", sources="fallback source", sort_order=2),
                    AiAnswerRule(keyword="就业", answer="job answer", sources="job source", sort_order=1),
                ]
            )
            db.commit()

            keyword_answer = content._local_answer(db, "就业政策怎么查")
            fallback_answer = content._local_answer(db, "其他问题")

        self.assertEqual(keyword_answer.answer, "job answer")
        self.assertEqual(keyword_answer.sources, "job source")
        self.assertEqual(fallback_answer.answer, "fallback answer")

    def test_daily_quote_rejects_invalid_dates_protects_pool_and_expands_only_on_today(self) -> None:
        with self.Session() as db:
            db.add_all(
                [
                    DailyQuote(
                        quote_id="q1",
                        text="知行合一。",
                        source_title="《传习录》",
                        source_author="王阳明",
                        source_type="ancient",
                        theme="求真",
                        plain_explanation="懂得道理要落在行动上。",
                        today_connection="看懂政策后可对照自身计划。",
                        sort_order=1,
                    ),
                    DailyQuote(
                        quote_id="q2",
                        text="实事求是。",
                        source_title="《改造我们的学习》",
                        source_author="毛泽东",
                        source_type="red",
                        theme="求真",
                        plain_explanation="从事实出发做判断。",
                        today_connection="先核对公开依据再下结论。",
                        sort_order=2,
                    ),
                ]
            )
            db.commit()

            with patch.object(content, "today_cn", return_value=date(2026, 7, 1)), \
                 patch.object(dq_service, "today_cn", return_value=date(2026, 7, 1)):
                # 未来日期与早于 2026-01-01 的日期直接 400 拒绝
                with self.assertRaises(HTTPException) as future_exc:
                    content.get_daily_quote("2026-07-02", db)
                self.assertEqual(future_exc.exception.status_code, 400)
                self.assertIn("晚于今天", future_exc.exception.detail)

                with self.assertRaises(HTTPException) as old_exc:
                    content.get_daily_quote("2025-12-31", db)
                self.assertEqual(old_exc.exception.status_code, 400)

                # 历史未记录日期：只读返回，绝不消耗未用池也不触发 AI
                with patch.object(dq_service, "ask_ai", side_effect=AssertionError("must not call AI")):
                    hist = content.get_daily_quote("2026-06-30", db)
                self.assertIsNotNone(hist)
                self.assertEqual(
                    db.query(DailyQuote).filter(DailyQuote.used_on.is_(None)).count(),
                    2,
                )

                # 当天正常落库 used_on，同一天重复请求保持不变
                d1_first = content.get_daily_quote("2026-07-01", db)
                d1_second = content.get_daily_quote("2026-07-01", db)
                self.assertEqual(d1_first.quote_id, d1_second.quote_id)
                self.assertEqual(d1_first.used_on, date(2026, 7, 1))

            # 第 2 天抽取剩余那 1 条，绝不重复
            with patch.object(content, "today_cn", return_value=date(2026, 7, 2)), \
                 patch.object(dq_service, "today_cn", return_value=date(2026, 7, 2)):
                d2 = content.get_daily_quote("2026-07-02", db)
                self.assertNotEqual(d2.quote_id, d1_first.quote_id)
                self.assertEqual(d2.used_on, date(2026, 7, 2))

            # 第 3 天未用池已空：GET 请求侧绝不触发同步 AI，平稳兜底返回
            with patch.object(content, "today_cn", return_value=date(2026, 7, 3)), \
                 patch.object(dq_service, "today_cn", return_value=date(2026, 7, 3)), \
                 patch.object(dq_service, "ask_ai", side_effect=AssertionError("route must not call AI")):
                d3_readonly = content.get_daily_quote("2026-07-03", db)
                self.assertIsNotNone(d3_readonly)
                self.assertIsNone(
                    db.query(DailyQuote).filter(DailyQuote.used_on == date(2026, 7, 3)).first()
                )

            # 后台/显式允许扩池时（allow_ai_expand=True）调用 AI 扩池，过滤重复并分配给当天
            ai_payload = json.dumps(
                [
                    {
                        "text": "知行合一。",
                        "source_title": "《传习录》",
                        "source_author": "王阳明",
                        "source_type": "ancient",
                        "theme": "求真",
                        "plain_explanation": "重复项。",
                        "today_connection": "重复项。",
                    },
                    {
                        "text": "敏于事而慎于言。",
                        "source_title": "《论语·学而》",
                        "source_author": "孔子及其弟子",
                        "source_type": "classical",
                        "theme": "修身",
                        "plain_explanation": "做事敏捷勤勉，说话审慎有据。",
                        "today_connection": "公共讨论应先查证再发声。",
                    },
                ],
                ensure_ascii=False,
            )
            with patch.object(dq_service, "today_cn", return_value=date(2026, 7, 3)), \
                 patch.object(dq_service, "ask_ai", return_value=AIResult(text=ai_payload, raw={})) as mocked_ai:
                d3 = dq_service.pick_or_assign_daily_quote(db, date(2026, 7, 3), allow_ai_expand=True)
                self.assertEqual(mocked_ai.call_count, 1)

            self.assertEqual(d3.text, "敏于事而慎于言。")
            self.assertEqual(d3.used_on, date(2026, 7, 3))
            self.assertEqual(db.query(DailyQuote).count(), 3)

            # 第 4 天池再次为空且 AI 故障时，平稳兜底不报错
            with patch.object(dq_service, "today_cn", return_value=date(2026, 7, 4)), \
                 patch.object(dq_service, "ask_ai", side_effect=RuntimeError("network down")):
                d4 = dq_service.pick_or_assign_daily_quote(db, date(2026, 7, 4), allow_ai_expand=True)
                self.assertIsNotNone(d4)

    def test_list_articles_supports_pagination(self) -> None:
        with self.Session() as db:
            db.add_all(
                [
                    ContentArticle(article_id=f"a-{i}", category="住房", title=f"住房文章 {i}", sort_order=i)
                    for i in range(1, 6)
                ]
            )
            db.commit()

            paged = content.list_articles(category="住房", q=None, limit=2, offset=2, db=db)
            self.assertEqual([item.article_id for item in paged], ["a-3", "a-4"])

    def test_ask_and_ajin_refund_quota_on_fallback_and_whitespace_stream(self) -> None:
        with self.Session() as db:
            user = User(phone="13800008888", nickname="Quota", password_hash="hash")
            db.add(user)
            db.commit()
            user_id = user.id

            with patch.object(content, "settings", SimpleNamespace(AI_DAILY_QUESTION_LIMIT=5)), \
                 patch.object(content, "SessionLocal", self.Session):
                # 1) /ask/answer AI 异常走兜底 -> 必须退还当日额度
                with patch.object(content, "ask_ai", side_effect=AIClientError("down")):
                    ans = content.answer_question(AiAnswerRequest(question="你好"), db=db, current_user=user)
                self.assertIn("暂时不可用", ans.answer)
                self.assertEqual(db.query(UserAiDailyUsage).one().count, 0)

                # 2) /ajin/chat 未知异常走兜底 -> 必须退还当日额度
                with patch.object(content, "ask_ajin", side_effect=RuntimeError("boom")):
                    ajin_ans = content.chat_with_ajin(AjinChatRequest(question="你好"), db=db, current_user=user)
                self.assertTrue(ajin_ans.answer)
                self.assertEqual(db.query(UserAiDailyUsage).one().count, 0)

                # 3) /ask/stream 纯空白流 -> 502 且退还当日额度
                with patch.object(content, "stream_ask", return_value=iter(["  ", "\n\t"])):
                    with self.assertRaises(HTTPException) as stream_exc:
                        content.stream_answer_question(AiAnswerRequest(question="你好"), db=db, current_user=user)
                self.assertEqual(stream_exc.exception.status_code, 502)
                self.assertEqual(db.query(UserAiDailyUsage).one().count, 0)

                # 4) /ask/stream AI 异常走兜底 -> 退还当日额度
                with patch.object(content, "stream_ask", side_effect=AIClientError("stream down")):
                    resp = content.stream_answer_question(AiAnswerRequest(question="你好"), db=db, current_user=user)
                self.assertIsNotNone(resp)
                self.assertEqual(db.query(UserAiDailyUsage).one().count, 0)

    def test_ask_context_deduplicates_linked_article_and_enforces_char_budget(self) -> None:
        with self.Session() as db:
            db.add(
                ContentArticle(
                    article_id="linked",
                    title="主文章",
                    summary=["摘要内容" * 100],
                    sections=[{"heading": "一", "body": "正文内容" * 200}],
                )
            )
            for i in range(1, 20):
                db.add(
                    ContentArticle(
                        article_id=f"extra-{i}",
                        title=f"扩展文章 {i}",
                        summary=["填充文本" * 500],
                    )
                )
            db.commit()

            selected, linked = content._select_ask_articles(db, "linked", "主文章")
            ctx = content._ask_context_from_articles(selected, linked)
            entries = ctx["相关文章资料库"]
            total_chars = sum(len(item) for item in entries)
            self.assertLessEqual(total_chars, content._ASK_CONTEXT_CHAR_BUDGET)
            self.assertTrue(str(ctx["当前关联文章"]).startswith("[1] 主文章"))
            self.assertLess(len(str(ctx["当前关联文章"])), 100)

    def test_personalized_today_prioritizes_followed_topics_and_marks_viewed(self) -> None:
        with self.Session() as db:
            user = User(phone="13800000000", nickname="Tester", password_hash="hash")
            db.add(user)
            db.flush()
            articles = [
                ContentArticle(article_id="general", title="General", topic="普通", today_order=1, sort_order=1),
                ContentArticle(article_id="job", title="Job", topic="就业", today_order=2, sort_order=2),
                ContentArticle(article_id="housing", title="Housing", topic="住房", today_order=3, sort_order=3),
            ]
            db.add_all(articles)
            db.flush()
            db.add_all(
                [
                    DailyArticleSet(content_date=date(2026, 7, 3), article_id="general", position=1),
                    DailyArticleSet(content_date=date(2026, 7, 3), article_id="job", position=2),
                    DailyArticleSet(content_date=date(2026, 7, 3), article_id="housing", position=3),
                    UserFollowTopic(user_id=user.id, topic="住房", sort_order=0),
                    UserFollowTopic(user_id=user.id, topic="就业", sort_order=1),
                    UserBrowsingHistory(user_id=user.id, article_id="housing", title="Housing", visited_at=datetime.now()),
                ]
            )
            db.commit()

            original_get_content_date = content.get_content_date
            try:
                content.get_content_date = lambda: date(2026, 7, 3)
                response = content.get_personalized_today(current_user=user, db=db)
            finally:
                content.get_content_date = original_get_content_date

        self.assertEqual([article.article_id for article in response.articles], ["housing", "job", "general"])
        self.assertEqual(response.read_count, 1)
        self.assertFalse(response.is_complete)
        self.assertTrue(response.articles[0].viewed)


if __name__ == "__main__":
    unittest.main()
