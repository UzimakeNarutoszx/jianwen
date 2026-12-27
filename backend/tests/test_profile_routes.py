import unittest
from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException
from pydantic import ValidationError

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.pool import StaticPool

from app.api.v1 import profile
from app.db.base import Base
from app.models.content import ClassicBook, ClassicBookChapter, ContentArticle
from app.models.profile import (
    UserAiUsageRecord,
    UserBrowsingHistory,
    UserFavoriteArticle,
    UserFollowTopic,
    UserReadingPosition,
)
from app.models.reading import ArticleReadingDay
from app.models.user import User
from app.schemas.profile import (
    ArticleRecordRequest,
    FollowTopicsRequest,
    ProfileUpdateRequest,
    ReadingPositionRequest,
    ReadingPositionResponse,
)


class _MissFirstQuery:
    """指定模型上的第一次查询故意返回“没有记录”，模拟并发插入窗口。

    只有 upsert 里“先查”的那一次要落空，参数校验和之后的重查都必须看到真实数据。
    """

    def __init__(self, session, model) -> None:
        self.original = session.query
        self.model = model
        self.pending = True

    def __call__(self, *entities, **kwargs):
        query = self.original(*entities, **kwargs)
        if self.pending and entities and entities[0] is self.model:
            self.pending = False
            return _EmptyQuery(query)
        return query


class _EmptyQuery:
    def __init__(self, query) -> None:
        self.query = query

    def filter(self, *args, **kwargs):
        return self

    def with_for_update(self):
        return self

    def first(self):
        return None


_VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
    b"\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)
_VALID_JPEG = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n"
    b"\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a"
    b"\x1c\x1c $.' \",#\x1c\x1c(7),01444\x1f'9=82<.342\xff\xdb\x00C\x01\t"
    b"\t\t\x0c\x0b\x0c\x18\r\r\x182!\x1c!22222222222222222222222222222222"
    b"222222222222222222\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\"\x00"
    b"\x02\x11\x01\x03\x11\x01\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01"
    b"\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06"
    b"\x07\x08\t\n\x0b\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03"
    b"\x05\x05\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06"
    b"\x13Qa\x07\"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82\t\n"
    b"\x16\x17\x18\x19\x1a%&'()*456789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x83"
    b"\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2"
    b"\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba"
    b"\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9"
    b"\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6"
    b"\xf7\xf8\xf9\xfa\xff\xc4\x00\x1f\x01\x00\x03\x01\x01\x01\x01\x01\x01"
    b"\x01\x01\x01\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08"
    b"\t\n\x0b\xff\xc4\x00\xb5\x11\x00\x02\x01\x02\x04\x04\x03\x04\x07\x05"
    b"\x04\x04\x00\x01\x02w\x00\x01\x02\x03\x11\x04\x05!1\x06\x12AQ\x07aq"
    b"\x13\"2\x81\x08\x14B\x91\xa1\xb1\xc1\t#3R\xf0\x15br\xd1\n\x16$4\xe1"
    b"%\xf1\x17\x18\x19\x1a&'()*56789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x82"
    b"\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a"
    b"\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9"
    b"\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8"
    b"\xd9\xda\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf2\xf3\xf4\xf5\xf6\xf7"
    b"\xf8\xf9\xfa\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00?\x00\xe2"
    b"\xe8\xa2\x8a\xf9\x93\xf7\x13\xff\xd9"
)
_VALID_WEBP = (
    b"RIFF<\x00\x00\x00WEBPVP8 0\x00\x00\x00\xd0\x01\x00\x9d\x01*\x01\x00"
    b"\x01\x00\x01@&%\xa0\x02t\xba\x01\xf8\x00\x03\xb0\x00\xfe\xf2\xeb\x7f"
    b"\xfc\xd8\x15\xcds\xef\xf7\xff\xd2\xe0\xfd.\x0f\xd2\xe0\xff\xd2\x90\x00\x00"
)


class ProfileRouteTests(unittest.TestCase):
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

    def _create_user(self, db):
        user = User(phone="13800000000", nickname="Tester", password_hash="hash")
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    def test_save_follow_topics_trims_deduplicates_and_preserves_order(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            payload = FollowTopicsRequest(topics=[" 就业 ", "住房", "就业", "", "  科技  "])

            topics = profile.save_follow_topics(payload, current_user=user, db=db)
            stored_topics = [row.topic for row in db.query(UserFollowTopic).order_by(UserFollowTopic.sort_order).all()]

        self.assertEqual(topics, ["就业", "住房", "科技"])
        self.assertEqual(stored_topics, ["就业", "住房", "科技"])

    def test_long_topics_deduplicate_after_truncation(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            prefix = "长" * 64
            topics = profile.save_follow_topics(
                FollowTopicsRequest(topics=[prefix + "甲", prefix + "乙"]), current_user=user, db=db
            )
            self.assertEqual(topics, [prefix])
            self.assertEqual(db.query(UserFollowTopic).count(), 1)

    def test_article_id_only_records_receive_catalog_metadata(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            db.add(ContentArticle(article_id="catalog", title="Readable title", category="就业", desc="Summary"))
            db.commit()
            payload = ArticleRecordRequest(article_id="catalog")
            favorite = profile.save_favorite(payload, current_user=user, db=db)
            history = profile.save_history(payload, current_user=user, db=db)
            self.assertEqual(favorite.title, "Readable title")
            self.assertEqual(history.topic, "就业")
            self.assertEqual(history.desc, "Summary")

    def test_partial_record_does_not_erase_existing_metadata(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            for save in (profile.save_favorite, profile.save_history):
                save(ArticleRecordRequest(article_id="external", title="Saved title"), current_user=user, db=db)
                record = save(ArticleRecordRequest(article_id="external"), current_user=user, db=db)
                self.assertEqual(record.title, "Saved title")

    def test_avatar_rejects_empty_and_oversized_files_with_bounded_read(self) -> None:
        with TemporaryDirectory() as upload_dir, patch.object(profile, "settings", SimpleNamespace(UPLOAD_DIR=upload_dir)):
            for data in (b"", b"x" * (2 * 1024 * 1024 + 1)):
                # The route is a sync def (FastAPI runs it in the thread pool),
                # so the upload file is read synchronously.
                read = Mock(return_value=data)
                upload = SimpleNamespace(filename="avatar.png", content_type="image/png", file=SimpleNamespace(read=read))
                with self.assertRaises(HTTPException) as raised:
                    profile.upload_avatar(upload, current_user=SimpleNamespace(id=1), db=None)
                self.assertEqual(raised.exception.status_code, 400)
                read.assert_called_once_with(2 * 1024 * 1024 + 1)

    def test_profile_response_counts_user_records(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            db.add_all(
                [
                    UserFavoriteArticle(user_id=user.id, article_id="a1"),
                    UserBrowsingHistory(user_id=user.id, article_id="a1"),
                    UserAiUsageRecord(user_id=user.id, question="Q", answer="A"),
                    UserFollowTopic(user_id=user.id, topic="就业", sort_order=0),
                ]
            )
            db.commit()

            response = profile.get_profile(current_user=user, db=db)

        self.assertEqual(response.favorites_count, 1)
        self.assertEqual(response.history_count, 1)
        self.assertEqual(response.ai_records_count, 1)
        self.assertEqual(response.followed_topics, ["就业"])

    def test_update_profile_persists_nickname_and_bio(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            payload = ProfileUpdateRequest(nickname="New Name", bio="Short bio")

            response = profile.update_profile(payload, current_user=user, db=db)

        self.assertEqual(response.nickname, "New Name")
        self.assertEqual(response.bio, "Short bio")

    def test_save_favorite_updates_existing_record(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            first = ArticleRecordRequest(article_id="a1", topic="就业", title="Old")
            second = ArticleRecordRequest(article_id="a1", topic="住房", title="New")

            created = profile.save_favorite(first, current_user=user, db=db)
            updated = profile.save_favorite(second, current_user=user, db=db)
            total = db.query(UserFavoriteArticle).count()

        self.assertEqual(created.id, updated.id)
        self.assertEqual(total, 1)
        self.assertEqual(updated.topic, "住房")
        self.assertEqual(updated.title, "New")

    def test_save_history_updates_existing_record(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            first = ArticleRecordRequest(article_id="a1", topic="就业", title="Old")
            second = ArticleRecordRequest(article_id="a1", topic="就业", title="New")

            created = profile.save_history(first, current_user=user, db=db)
            updated = profile.save_history(second, current_user=user, db=db)
            total = db.query(UserBrowsingHistory).count()

        self.assertEqual(created.id, updated.id)
        self.assertEqual(total, 1)
        self.assertEqual(updated.title, "New")

    def test_history_day_uses_the_content_date_that_rolls_over_at_six(self) -> None:
        # 05:30 仍属于前一天的内容日期，阅读清单不能记到自然日上。
        with self.Session() as db:
            user = self._create_user(db)
            with patch.object(
                profile, "get_content_date", return_value=date(2026, 11, 7)
            ) as content_date:
                profile.save_history(ArticleRecordRequest(article_id="a1"), current_user=user, db=db)
            content_date.assert_called_once_with()
            stored = [row.content_date for row in db.query(ArticleReadingDay).all()]

        self.assertEqual(stored, [date(2026, 11, 7)])

    def test_concurrent_favorite_insert_is_resolved_by_reloading(self) -> None:
        """并发插入撞唯一约束时不能 500，应回滚后更新已有行。"""
        with self.Session() as db:
            user = self._create_user(db)
            # 另一个请求已经插入了同一 (user, article)，但本次请求的第一次查询没看到它。
            db.add(UserFavoriteArticle(user_id=user.id, article_id="a1", title="Other"))
            db.commit()

            with patch.object(db, "query", side_effect=_MissFirstQuery(db, UserFavoriteArticle)):
                record = profile.save_favorite(
                    ArticleRecordRequest(article_id="a1", title="Updated"), current_user=user, db=db
                )

            rows = db.query(UserFavoriteArticle).all()

        self.assertEqual(len(rows), 1)
        self.assertEqual(record.title, "Updated")

    def test_concurrent_reading_position_insert_is_resolved_by_reloading(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            db.add(ClassicBook(book_id="book", title="Book"))
            db.flush()
            chapter = ClassicBookChapter(book_id="book", title="One", chapter_order=1)
            db.add(chapter)
            db.commit()
            # 另一个请求已经写入了同一 (user, book) 的进度。
            db.add(
                UserReadingPosition(
                    user_id=user.id,
                    book_id="book",
                    chapter_id=chapter.id,
                    scroll_progress=10,
                    updated_at=datetime.now(),
                )
            )
            db.commit()

            with patch.object(db, "query", side_effect=_MissFirstQuery(db, UserReadingPosition)):
                record = profile.save_reading_position(
                    "book",
                    ReadingPositionRequest(chapter_id=chapter.id, scroll_progress=77),
                    current_user=user,
                    db=db,
                )

            rows = db.query(UserReadingPosition).all()

        self.assertEqual(len(rows), 1)
        self.assertEqual(record.scroll_progress, 77)

    def test_concurrent_follow_topics_insert_is_retried(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            db.add(UserFollowTopic(user_id=user.id, topic="就业", sort_order=0))
            db.commit()

            original_commit = db.commit
            state = {"failed": False}

            def commit_with_one_conflict():
                # 第一次提交模拟另一个请求抢先写入了同一 (user, topic)。
                if not state["failed"]:
                    state["failed"] = True
                    raise IntegrityError("insert", {}, Exception("duplicate"))
                return original_commit()

            with patch.object(db, "commit", side_effect=commit_with_one_conflict):
                topics = profile.save_follow_topics(
                    FollowTopicsRequest(topics=["就业", "住房"]), current_user=user, db=db
                )

            stored = [
                row.topic
                for row in db.query(UserFollowTopic).order_by(UserFollowTopic.sort_order, UserFollowTopic.id).all()
            ]

        self.assertEqual(topics, ["就业", "住房"])
        self.assertEqual(stored, ["就业", "住房"])

    def test_reading_position_output_is_timezone_aware(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            db.add(ClassicBook(book_id="book", title="Book"))
            db.flush()
            chapter = ClassicBookChapter(book_id="book", title="One", chapter_order=1)
            db.add(chapter)
            db.commit()

            record = profile.save_reading_position(
                "book", ReadingPositionRequest(chapter_id=chapter.id, scroll_progress=40), current_user=user, db=db
            )
            response = ReadingPositionResponse.model_validate(record)

        self.assertEqual(response.updated_at.utcoffset(), timedelta(hours=8))

    def test_delete_account_removes_user_and_associated_records(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            other = User(phone="13900000000", nickname="Other", password_hash="hash")
            db.add(other)
            db.commit()
            db.refresh(other)

            db.add(UserFavoriteArticle(user_id=user.id, article_id="art-1", title="T1"))
            db.add(UserBrowsingHistory(user_id=user.id, article_id="art-1", title="T1"))
            db.add(UserAiUsageRecord(user_id=user.id, question="Q1", answer="A1"))
            db.add(UserFollowTopic(user_id=user.id, topic="就业", sort_order=0))
            db.add(ArticleReadingDay(user_id=user.id, article_id="art-1", content_date=date(2026, 12, 20), title="T1"))
            db.add(UserFavoriteArticle(user_id=other.id, article_id="art-2", title="T2"))
            db.commit()

            result = profile.delete_account(current_user=user, db=db)

            self.assertIn("注销", result.message)
            self.assertIsNone(db.query(User).filter(User.id == user.id).first())
            self.assertEqual(db.query(UserFavoriteArticle).filter(UserFavoriteArticle.user_id == user.id).count(), 0)
            self.assertEqual(db.query(UserBrowsingHistory).filter(UserBrowsingHistory.user_id == user.id).count(), 0)
            self.assertEqual(db.query(UserAiUsageRecord).filter(UserAiUsageRecord.user_id == user.id).count(), 0)
            self.assertEqual(db.query(UserFollowTopic).filter(UserFollowTopic.user_id == user.id).count(), 0)
            self.assertEqual(db.query(ArticleReadingDay).filter(ArticleReadingDay.user_id == user.id).count(), 0)
            self.assertEqual(db.query(UserFavoriteArticle).filter(UserFavoriteArticle.user_id == other.id).count(), 1)

    def test_avatar_accepts_valid_png_jpeg_and_webp(self) -> None:
        from pathlib import Path

        cases = (
            ("13800000011", "avatar.png", "image/png", _VALID_PNG),
            ("13800000012", "avatar.jpg", "image/jpeg", _VALID_JPEG),
            ("13800000013", "avatar.webp", "image/webp", _VALID_WEBP),
        )
        for phone, filename, content_type, data in cases:
            with self.subTest(filename=filename), TemporaryDirectory() as upload_dir, self.Session() as db:
                user = User(phone=phone, nickname="Tester", password_hash="hash")
                db.add(user)
                db.commit()
                db.refresh(user)
                upload = SimpleNamespace(
                    filename=filename,
                    content_type=content_type,
                    file=SimpleNamespace(read=lambda n, d=data: d),
                )
                with patch.object(profile, "settings", SimpleNamespace(UPLOAD_DIR=upload_dir)):
                    resp = profile.upload_avatar(upload, current_user=user, db=db)
                self.assertTrue(resp.avatar_path.startswith("/uploads/avatars/"))
                saved = Path(upload_dir) / resp.avatar_path.removeprefix("/uploads/")
                self.assertTrue(saved.is_file())

    def test_avatar_rejects_svg_empty_content_type_and_spoofed_payloads(self) -> None:
        bad_cases = (
            ("avatar.png", "", _VALID_PNG),
            ("avatar.png", None, _VALID_PNG),
            ("avatar.png", "image/svg+xml", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
            ("avatar.svg", "image/svg+xml", b"<svg/>"),
            ("avatar.png", "text/html", b"<html><script>alert(1)</script></html>"),
            ("avatar.png", "image/png", b"<html>fake png</html>"),
            ("avatar.png", "image/png", b"\x89PNG\r\n\x1a\n<script>alert(1)</script>"),
            ("avatar.jpg", "image/jpeg", b"\xff\xd8\xff<html>not a jpeg</html>"),
            ("avatar.jpg", "image/jpeg", _VALID_PNG),
            ("avatar.webp", "image/webp", b"RIFF1234WEBPnotreally"),
        )
        with TemporaryDirectory() as upload_dir, self.Session() as db:
            user = self._create_user(db)
            with patch.object(profile, "settings", SimpleNamespace(UPLOAD_DIR=upload_dir)):
                for filename, content_type, data in bad_cases:
                    with self.subTest(filename=filename, content_type=content_type):
                        upload = SimpleNamespace(
                            filename=filename,
                            content_type=content_type,
                            file=SimpleNamespace(read=lambda n, d=data: d),
                        )
                        with self.assertRaises(HTTPException) as raised:
                            profile.upload_avatar(upload, current_user=user, db=db)
                        self.assertEqual(raised.exception.status_code, 400)

    def test_avatar_removes_new_file_when_commit_fails(self) -> None:
        from pathlib import Path

        with TemporaryDirectory() as upload_dir, self.Session() as db:
            user = self._create_user(db)
            upload = SimpleNamespace(
                filename="avatar.png",
                content_type="image/png",
                file=SimpleNamespace(read=lambda n: _VALID_PNG),
            )
            with patch.object(profile, "settings", SimpleNamespace(UPLOAD_DIR=upload_dir)), \
                 patch.object(db, "commit", side_effect=RuntimeError("db commit failed")):
                with self.assertRaises(RuntimeError):
                    profile.upload_avatar(upload, current_user=user, db=db)
            avatar_dir = Path(upload_dir) / "avatars"
            self.assertEqual(list(avatar_dir.iterdir()), [])

    def test_delete_account_rejects_missing_or_inactive_user_and_retries_integrity_error(self) -> None:
        with self.Session() as db:
            user = User(phone="13800000021", nickname="Inactive", password_hash="hash", is_active=False)
            db.add(user)
            db.commit()
            db.refresh(user)
            with self.assertRaises(HTTPException) as raised:
                profile.delete_account(current_user=user, db=db)
            self.assertEqual(raised.exception.status_code, 401)

        with self.Session() as db:
            user = User(phone="13800000022", nickname="Retry", password_hash="hash")
            db.add(user)
            db.commit()
            db.refresh(user)
            db.add(UserFavoriteArticle(user_id=user.id, article_id="art-retry", title="T"))
            db.commit()

            original_commit = db.commit
            calls = {"count": 0}

            def commit_with_integrity_on_delete():
                calls["count"] += 1
                # Call 1 is deactivating user; Call 2 is first delete attempt.
                if calls["count"] == 2:
                    raise IntegrityError("delete", {}, Exception("concurrent child row"))
                return original_commit()

            with patch.object(db, "commit", side_effect=commit_with_integrity_on_delete):
                result = profile.delete_account(current_user=user, db=db)
            self.assertIn("注销", result.message)
            self.assertIsNone(db.query(User).filter(User.id == user.id).first())

        with self.Session() as db:
            user = User(phone="13800000023", nickname="Stale", password_hash="hash")
            db.add(user)
            db.commit()
            db.refresh(user)
            with patch.object(db, "commit", side_effect=StaleDataError("gone")):
                with self.assertRaises(HTTPException) as raised:
                    profile.delete_account(current_user=user, db=db)
                self.assertEqual(raised.exception.status_code, 401)

    def test_history_routes_return_401_when_user_is_deleted_or_inactive(self) -> None:
        with self.Session() as db:
            user = self._create_user(db)
            user.is_active = False
            db.commit()

            with self.assertRaises(HTTPException) as raised_save:
                profile.save_history(ArticleRecordRequest(article_id="a1"), current_user=user, db=db)
            self.assertEqual(raised_save.exception.status_code, 401)

            with self.assertRaises(HTTPException) as raised_clear:
                profile.clear_history(current_user=user, db=db)
            self.assertEqual(raised_clear.exception.status_code, 401)

    def test_profile_update_rejects_whitespace_nickname_and_strips_valid_nickname(self) -> None:
        with self.assertRaises(ValidationError):
            ProfileUpdateRequest(nickname="   ")
        parsed = ProfileUpdateRequest(nickname="  新昵称  ")
        self.assertEqual(parsed.nickname, "新昵称")


if __name__ == "__main__":
    unittest.main()
