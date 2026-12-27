"""幂等同步全部经典书目（元数据、真实封面路径与新书目录），不覆盖已有全文。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal  # noqa: E402
from app.models.content import ClassicBook, ClassicBookChapter  # noqa: E402
from app.services.classic_fulltext import STATIC_BOOKS, upsert_book, upsert_chapter  # noqa: E402


def sync_books() -> int:
    db = SessionLocal()
    try:
        for book in STATIC_BOOKS:
            upsert_book(db, book)
            existing_count = (
                db.query(ClassicBookChapter.id)
                .filter(ClassicBookChapter.book_id == book.book_id)
                .count()
            )
            # 仅对尚无章节的新书写入权威目录，保留已有 5 本书的完整全文与章节 ID。
            if existing_count == 0 and book.chapters:
                for order, chapter in enumerate(book.chapters, start=1):
                    upsert_chapter(db, book.book_id, chapter, order)
        db.commit()
        return db.query(ClassicBook.id).filter(ClassicBook.is_featured.is_(True)).count()
    finally:
        db.close()


if __name__ == "__main__":
    total = sync_books()
    print(f"Synced featured classic books: {total}")
