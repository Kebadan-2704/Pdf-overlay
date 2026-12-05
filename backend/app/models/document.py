from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, generate_uuid, utc_now


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    template_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("letterhead_templates.id", ondelete="SET NULL"), nullable=True
    )
    continuation_template_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("letterhead_templates.id", ondelete="SET NULL"), nullable=True
    )

    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)  # pdf, docx, txt
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)

    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    detected_width: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    detected_height: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    detected_orientation: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    processing_mode: Mapped[str] = mapped_column(String(32), default="pdf_overlay", nullable=False)

    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )

    owner = relationship("User", back_populates="documents")
    template = relationship("LetterheadTemplate", foreign_keys=[template_id])
    continuation_template = relationship("LetterheadTemplate", foreign_keys=[continuation_template_id])
    jobs = relationship("ProcessingJob", back_populates="document", cascade="all, delete-orphan")
