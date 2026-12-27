from datetime import datetime
import io
import logging
from pathlib import Path
import struct
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import desc, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

try:
    from PIL import Image
except ImportError:
    Image = None

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.models.content import ClassicBook, ClassicBookChapter, ContentArticle
from app.models.profile import (
    UserAiDailyUsage,
    UserAiUsageRecord,
    UserBrowsingHistory,
    UserFavoriteArticle,
    UserFollowTopic,
    UserReadingPosition,
)
from app.models.sms import SmsCodeIssue
from app.models.user import User
from app.models.reading import ArticleReadingDay, ReadingBatch, ReadingInterval
from app.services.daily_articles import ensure_daily_articles, get_content_date
from app.schemas.profile import (
    AiUsageRecordRequest,
    AiUsageRecordResponse,
    ArticleRecordRequest,
    BrowsingHistoryResponse,
    FavoriteArticleResponse,
    FollowTopicsRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    ReadingPositionRequest,
    ReadingPositionResponse,
    TodayChecklistItemResponse,
    TodayChecklistResponse,
)
from app.schemas.user import MessageResponse


router = APIRouter()
logger = logging.getLogger(__name__)

ALLOWED_AVATAR_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_AVATAR_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
_EXTENSION_IMAGE_FORMAT = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
}
_MAX_IMAGE_DIMENSION = 16384


@router.get("/reading-positions", response_model=list[ReadingPositionResponse])
def list_reading_positions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserReadingPosition]:
    return (
        db.query(UserReadingPosition)
        .filter(UserReadingPosition.user_id == current_user.id)
        .order_by(desc(UserReadingPosition.updated_at), desc(UserReadingPosition.id))
        .all()
    )


@router.get("/reading-positions/{book_id}", response_model=ReadingPositionResponse | None)
def get_reading_position(
    book_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserReadingPosition | None:
    if db.query(ClassicBook.id).filter(ClassicBook.book_id == book_id).first() is None:
        raise HTTPException(status_code=404, detail="经典文献不存在")
    return db.query(UserReadingPosition).filter(
        UserReadingPosition.user_id == current_user.id, UserReadingPosition.book_id == book_id
    ).first()


@router.put("/reading-positions/{book_id}", response_model=ReadingPositionResponse)
def save_reading_position(
    book_id: str,
    payload: ReadingPositionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserReadingPosition:
    chapter = db.query(ClassicBookChapter.id).filter(
        ClassicBookChapter.book_id == book_id, ClassicBookChapter.id == payload.chapter_id
    ).first()
    if chapter is None:
        raise HTTPException(status_code=404, detail="当前文献中不存在该章节")
    record = db.query(UserReadingPosition).filter(
        UserReadingPosition.user_id == current_user.id, UserReadingPosition.book_id == book_id
    ).first()
    if record is None:
        record = UserReadingPosition(user_id=current_user.id, book_id=book_id)
    _apply_reading_position(record, payload)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        # 并发请求同时插入同一 (user, book)：回滚后改更新已有行，不返回 500。
        db.rollback()
        record = db.query(UserReadingPosition).filter(
            UserReadingPosition.user_id == current_user.id, UserReadingPosition.book_id == book_id
        ).first()
        if record is None:
            raise
        _apply_reading_position(record, payload)
        db.commit()
    db.refresh(record)
    return record


def _apply_reading_position(record: UserReadingPosition, payload: ReadingPositionRequest) -> None:
    record.chapter_id = payload.chapter_id
    record.scroll_progress = payload.scroll_progress
    record.updated_at = datetime.now()


def _profile_response(db: Session, user: User) -> ProfileResponse:
    followed_topics = [
        row.topic
        for row in (
            db.query(UserFollowTopic)
            .filter(UserFollowTopic.user_id == user.id)
            .order_by(UserFollowTopic.sort_order, UserFollowTopic.id)
            .all()
        )
    ]
    return ProfileResponse(
        id=user.id,
        phone=user.phone,
        nickname=user.nickname,
        avatar_path=user.avatar_path,
        bio=user.bio,
        favorites_count=db.query(func.count(UserFavoriteArticle.id)).filter(UserFavoriteArticle.user_id == user.id).scalar() or 0,
        history_count=db.query(func.count(UserBrowsingHistory.id)).filter(UserBrowsingHistory.user_id == user.id).scalar() or 0,
        ai_records_count=db.query(func.count(UserAiUsageRecord.id)).filter(UserAiUsageRecord.user_id == user.id).scalar() or 0,
        followed_topics=followed_topics,
        created_at=user.created_at,
    )


def _apply_article_payload(record: UserFavoriteArticle | UserBrowsingHistory, payload: ArticleRecordRequest, db: Session) -> None:
    article = db.query(ContentArticle).filter(ContentArticle.article_id == payload.article_id).first()
    for field in ("topic", "title", "desc", "sources", "read_time"):
        value = getattr(payload, field)
        if value is None and article is not None:
            value = getattr(article, field)
            if field == "topic":
                value = value or article.category
        if value is not None:
            setattr(record, field, value)


def _clean_topics(topics: list[str]) -> list[str]:
    cleaned = []
    seen_folded: set[str] = set()
    for topic in topics:
        value = topic.strip()[:64]
        folded = value.casefold()
        if value and folded not in seen_folded:
            seen_folded.add(folded)
            cleaned.append(value)
    return cleaned


def _today_checklist_item(article: ContentArticle, viewed_article_ids: set[str]) -> TodayChecklistItemResponse:
    return TodayChecklistItemResponse(
        id=article.article_id,
        article_id=article.article_id,
        category=article.category,
        topic=article.topic or article.category,
        title=article.title,
        desc=article.desc,
        source=article.sources,
        sources=article.sources,
        read_time=article.read_time,
        image=article.image,
        relation=article.relation,
        viewed=article.article_id in viewed_article_ids,
        updated_at=article.updated_at,
    )


@router.get("/me", response_model=ProfileResponse)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ProfileResponse:
    return _profile_response(db, current_user)


@router.patch("/me", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    if payload.nickname is not None:
        current_user.nickname = payload.nickname
    if payload.bio is not None:
        current_user.bio = payload.bio

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return _profile_response(db, current_user)


def _delete_user_related_records(db: Session, user_id: int, phone: str | None) -> None:
    db.query(UserFavoriteArticle).filter(UserFavoriteArticle.user_id == user_id).delete(synchronize_session=False)
    db.query(UserBrowsingHistory).filter(UserBrowsingHistory.user_id == user_id).delete(synchronize_session=False)
    db.query(UserAiUsageRecord).filter(UserAiUsageRecord.user_id == user_id).delete(synchronize_session=False)
    db.query(UserAiDailyUsage).filter(UserAiDailyUsage.user_id == user_id).delete(synchronize_session=False)
    db.query(UserFollowTopic).filter(UserFollowTopic.user_id == user_id).delete(synchronize_session=False)
    db.query(UserReadingPosition).filter(UserReadingPosition.user_id == user_id).delete(synchronize_session=False)
    db.query(ReadingBatch).filter(ReadingBatch.user_id == user_id).delete(synchronize_session=False)
    db.query(ReadingInterval).filter(ReadingInterval.user_id == user_id).delete(synchronize_session=False)
    db.query(ArticleReadingDay).filter(ArticleReadingDay.user_id == user_id).delete(synchronize_session=False)
    if phone:
        db.query(SmsCodeIssue).filter(SmsCodeIssue.phone == phone).delete(synchronize_session=False)


@router.delete("/me", response_model=MessageResponse)
def delete_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    user = db.query(User).filter(User.id == current_user.id).with_for_update().first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录")

    user_id = user.id
    phone = user.phone
    avatar_path = user.avatar_path

    # 先置为失效并提升 token_version 提交，立即阻断并发请求继续写入子表。
    user.is_active = False
    user.token_version = int(user.token_version or 0) + 1
    db.add(user)
    try:
        db.commit()
    except StaleDataError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录") from exc

    for attempt in range(2):
        _delete_user_related_records(db, user_id, phone)
        target = db.query(User).filter(User.id == user_id).first()
        if target is None:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录")
        db.delete(target)
        try:
            db.commit()
            break
        except StaleDataError as exc:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录") from exc
        except IntegrityError:
            db.rollback()
            if attempt:
                raise

    _remove_old_avatar(avatar_path)
    return MessageResponse(message="账号已注销，相关数据已清除")


@router.get("/topics", response_model=list[str])
def list_follow_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[str]:
    return [
        row.topic
        for row in (
            db.query(UserFollowTopic)
            .filter(UserFollowTopic.user_id == current_user.id)
            .order_by(UserFollowTopic.sort_order, UserFollowTopic.id)
            .all()
        )
    ]


@router.put("/topics", response_model=list[str])
def save_follow_topics(
    payload: FollowTopicsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[str]:
    topics = _clean_topics(payload.topics)
    # 并发保存时另一个请求可能刚插入了同一 (user, topic)：重试一次，改成更新顺序。
    for attempt in range(2):
        db.query(UserFollowTopic).filter(UserFollowTopic.user_id == current_user.id).delete()
        for index, topic in enumerate(topics):
            db.add(UserFollowTopic(user_id=current_user.id, topic=topic, sort_order=index))
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            if attempt:
                raise
    return topics


@router.get("/today-checklist", response_model=TodayChecklistResponse)
def get_today_checklist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TodayChecklistResponse:
    articles = ensure_daily_articles(db)
    article_ids = [article.article_id for article in articles]
    viewed_article_ids = {
        row.article_id
        for row in (
            db.query(UserBrowsingHistory.article_id)
            .filter(UserBrowsingHistory.user_id == current_user.id, UserBrowsingHistory.article_id.in_(article_ids))
            .all()
        )
    }
    items = [_today_checklist_item(article, viewed_article_ids) for article in articles]
    read_count = sum(1 for item in items if item.viewed)
    return TodayChecklistResponse(
        articles=items,
        total_count=len(items),
        read_count=read_count,
        is_complete=bool(items) and read_count == len(items),
    )


def _validate_png_bytes(content: bytes) -> bool:
    if len(content) < 33 or content[:8] != b"\x89PNG\r\n\x1a\n":
        return False
    if content[8:16] != b"\x00\x00\x00\x0dIHDR":
        return False
    width, height = struct.unpack(">II", content[16:24])
    if not (1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION):
        return False
    return b"IEND" in content


def _validate_jpeg_bytes(content: bytes) -> bool:
    if len(content) < 4 or content[:3] != b"\xff\xd8\xff":
        return False
    pos = 2
    length = len(content)
    found_sof = False
    while pos < length:
        if content[pos] != 0xFF:
            return False
        while pos < length and content[pos] == 0xFF:
            pos += 1
        if pos >= length:
            return False
        marker = content[pos]
        pos += 1
        if marker == 0xD9:
            return found_sof
        if marker == 0xDA:
            return found_sof and b"\xff\xd9" in content[pos:]
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if pos + 2 > length:
            return False
        seg_len = int.from_bytes(content[pos : pos + 2], "big")
        if seg_len < 2 or pos + seg_len > length:
            return False
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            if seg_len < 7:
                return False
            height = int.from_bytes(content[pos + 3 : pos + 5], "big")
            width = int.from_bytes(content[pos + 5 : pos + 7], "big")
            if not (1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION):
                return False
            found_sof = True
        pos += seg_len
    return False


def _validate_webp_bytes(content: bytes) -> bool:
    if len(content) < 20 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
        return False
    riff_size = int.from_bytes(content[4:8], "little")
    if riff_size < 12 or riff_size + 8 > len(content):
        return False
    chunk = content[12:16]
    if chunk == b"VP8 " and len(content) >= 30:
        if content[23:26] != b"\x9d\x01\x2a":
            return False
        width = int.from_bytes(content[26:28], "little") & 0x3FFF
        height = int.from_bytes(content[28:30], "little") & 0x3FFF
        return 1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION
    if chunk == b"VP8L" and len(content) >= 25:
        if content[20] != 0x2F:
            return False
        bits = int.from_bytes(content[21:25], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return 1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION
    if chunk == b"VP8X" and len(content) >= 30:
        width = int.from_bytes(content[24:27], "little") + 1
        height = int.from_bytes(content[27:30], "little") + 1
        return 1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION
    return False


def _validate_avatar_content(content: bytes, extension: str) -> None:
    expected_format = _EXTENSION_IMAGE_FORMAT.get(extension)
    if expected_format == "JPEG":
        magic_ok = content[:3] == b"\xff\xd8\xff"
    elif expected_format == "PNG":
        magic_ok = content[:8] == b"\x89PNG\r\n\x1a\n"
    elif expected_format == "WEBP":
        magic_ok = len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    else:
        magic_ok = False

    if not magic_ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件格式无效，请上传真实图片")

    if Image is not None:
        try:
            with Image.open(io.BytesIO(content)) as img:
                img_format = (img.format or "").upper()
                width, height = img.size
                img.verify()
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件内容无效，请重新选择图片") from exc
        if img_format != expected_format or not (1 <= width <= _MAX_IMAGE_DIMENSION and 1 <= height <= _MAX_IMAGE_DIMENSION):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件格式与扩展名不匹配")
        return

    validators = {
        "JPEG": _validate_jpeg_bytes,
        "PNG": _validate_png_bytes,
        "WEBP": _validate_webp_bytes,
    }
    if not validators[expected_format](content):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件内容无效，请重新选择图片")


@router.post("/me/avatar", response_model=ProfileResponse)
def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    # Sync ``def`` on purpose: FastAPI runs it in the thread pool, so the disk
    # writes below never block the event loop.
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_AVATAR_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像仅支持 jpg、png、webp 格式")
    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if not content_type or content_type == "image/svg+xml" or content_type not in ALLOWED_AVATAR_CONTENT_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="请上传有效的 jpg、png、webp 图片文件")

    avatar_dir = Path(settings.UPLOAD_DIR) / "avatars"
    avatar_dir.mkdir(parents=True, exist_ok=True)
    filename = f"user_{current_user.id}_{uuid4().hex}{extension}"
    avatar_file = avatar_dir / filename

    content = file.file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像大小不能超过 2MB")
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像文件不能为空")

    _validate_avatar_content(content, extension)

    previous_avatar = current_user.avatar_path
    avatar_file.write_bytes(content)
    current_user.avatar_path = f"/uploads/avatars/{filename}"
    db.add(current_user)
    try:
        db.commit()
    except Exception:
        db.rollback()
        try:
            avatar_file.unlink(missing_ok=True)
        except OSError:
            logger.warning("Failed to clean up uncommitted avatar %s", avatar_file, exc_info=True)
        raise
    db.refresh(current_user)
    _remove_old_avatar(previous_avatar)
    return _profile_response(db, current_user)


def _remove_old_avatar(avatar_path: str | None) -> None:
    """Delete a replaced avatar, but only inside the uploads directory."""
    if not avatar_path:
        return
    upload_root = Path(settings.UPLOAD_DIR).resolve()
    relative = avatar_path.removeprefix("/uploads/").lstrip("/")
    if not relative:
        return
    candidate = (upload_root / relative).resolve()
    # ``is_relative_to`` rejects '../' escapes and absolute paths outside root.
    if candidate == upload_root or not candidate.is_relative_to(upload_root):
        return
    if not candidate.is_file():
        return
    try:
        candidate.unlink()
    except OSError:
        logger.warning("Failed to delete replaced avatar %s", candidate, exc_info=True)


@router.get("/favorites", response_model=list[FavoriteArticleResponse])
def list_favorites(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserFavoriteArticle]:
    return (
        db.query(UserFavoriteArticle)
        .filter(UserFavoriteArticle.user_id == current_user.id)
        .order_by(desc(UserFavoriteArticle.created_at))
        .all()
    )


@router.get("/favorites/{article_id}", response_model=FavoriteArticleResponse | None)
def get_favorite_status(
    article_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserFavoriteArticle | None:
    return (
        db.query(UserFavoriteArticle)
        .filter(UserFavoriteArticle.user_id == current_user.id, UserFavoriteArticle.article_id == article_id)
        .first()
    )


@router.post("/favorites", response_model=FavoriteArticleResponse, status_code=status.HTTP_201_CREATED)
def save_favorite(
    payload: ArticleRecordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserFavoriteArticle:
    record = (
        db.query(UserFavoriteArticle)
        .filter(UserFavoriteArticle.user_id == current_user.id, UserFavoriteArticle.article_id == payload.article_id)
        .first()
    )
    if record is None:
        record = UserFavoriteArticle(user_id=current_user.id, article_id=payload.article_id)
    _apply_article_payload(record, payload, db)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        # 并发请求同时插入同一 (user, article) 时以唯一约束为准：回滚后改更新已有行。
        db.rollback()
        record = db.query(UserFavoriteArticle).filter(
            UserFavoriteArticle.user_id == current_user.id, UserFavoriteArticle.article_id == payload.article_id
        ).first()
        if record is None:
            raise
        _apply_article_payload(record, payload, db)
        db.commit()
    db.refresh(record)
    return record


@router.delete("/favorites/{article_id}", response_model=MessageResponse)
def delete_favorite(
    article_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    record = (
        db.query(UserFavoriteArticle)
        .filter(UserFavoriteArticle.user_id == current_user.id, UserFavoriteArticle.article_id == article_id)
        .first()
    )
    if record:
        db.delete(record)
        db.commit()
    return MessageResponse(message="收藏已取消")


@router.get("/history", response_model=list[BrowsingHistoryResponse])
def list_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserBrowsingHistory]:
    return (
        db.query(UserBrowsingHistory)
        .filter(UserBrowsingHistory.user_id == current_user.id)
        .order_by(desc(UserBrowsingHistory.visited_at))
        .limit(80)
        .all()
    )


@router.post("/history", response_model=BrowsingHistoryResponse, status_code=status.HTTP_201_CREATED)
def save_history(
    payload: ArticleRecordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserBrowsingHistory:
    user = db.query(User).filter(User.id == current_user.id).with_for_update().first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录")
    record = (
        db.query(UserBrowsingHistory)
        .filter(UserBrowsingHistory.user_id == current_user.id, UserBrowsingHistory.article_id == payload.article_id)
        .with_for_update().first()
    )
    if record is None:
        record = UserBrowsingHistory(user_id=current_user.id, article_id=payload.article_id)
    _apply_article_payload(record, payload, db)
    record.visited_at = datetime.now()
    # 阅读清单按内容日期（06:00 换日）归档，和 /today 的文章组保持同一天。
    day = get_content_date()
    daily = db.query(ArticleReadingDay).filter_by(
        user_id=current_user.id, article_id=payload.article_id, content_date=day
    ).with_for_update().first()
    if daily is None:
        daily = ArticleReadingDay(user_id=current_user.id, article_id=payload.article_id, content_date=day)
    daily.title = record.title or payload.article_id
    daily.topic = record.topic
    db.add(daily)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/history", response_model=MessageResponse)
def clear_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    user = db.query(User).filter(User.id == current_user.id).with_for_update().first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态已失效，请重新登录")
    db.query(UserBrowsingHistory).filter(UserBrowsingHistory.user_id == current_user.id).delete()
    db.query(ReadingInterval).filter(ReadingInterval.user_id == current_user.id, ReadingInterval.kind == "article").delete()
    db.query(ArticleReadingDay).filter(ArticleReadingDay.user_id == current_user.id).delete()
    db.commit()
    return MessageResponse(message="浏览记录已清空")


@router.get("/ai-records", response_model=list[AiUsageRecordResponse])
def list_ai_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserAiUsageRecord]:
    return (
        db.query(UserAiUsageRecord)
        .filter(UserAiUsageRecord.user_id == current_user.id)
        .order_by(desc(UserAiUsageRecord.created_at))
        .limit(80)
        .all()
    )


@router.post("/ai-records", response_model=AiUsageRecordResponse, status_code=status.HTTP_201_CREATED)
def save_ai_record(
    payload: AiUsageRecordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserAiUsageRecord:
    record = UserAiUsageRecord(
        user_id=current_user.id,
        question=payload.question,
        answer=payload.answer,
        sources=payload.sources,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.delete("/ai-records", response_model=MessageResponse)
def clear_ai_records(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    db.query(UserAiUsageRecord).filter(UserAiUsageRecord.user_id == current_user.id).delete()
    db.commit()
    return MessageResponse(message="问问记录已清空")
