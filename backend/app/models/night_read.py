from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NightRead(Base):
    """每日同步的「人民日报夜读」文稿，按夜读所属日期（昨日）唯一存储。"""

    __tablename__ = "night_reads"
    __table_args__ = (UniqueConstraint("read_date", name="uq_night_read_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    read_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    content_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    paragraphs: Mapped[list] = mapped_column(JSON, nullable=False)
    author: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_mode: Mapped[str] = mapped_column(String(32), default="rss", nullable=False)
    source_name: Mapped[str] = mapped_column(String(128), default="人民日报夜读", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
