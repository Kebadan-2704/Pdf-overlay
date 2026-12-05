from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, generate_uuid, utc_now


class LetterheadTemplate(Base):
    __tablename__ = "letterhead_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Stored relative to STORAGE_ROOT
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    preview_image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    page_width: Mapped[float] = mapped_column(Float, nullable=False)
    page_height: Mapped[float] = mapped_column(Float, nullable=False)
    page_size_name: Mapped[str] = mapped_column(String(32), default="A4", nullable=False)
    orientation: Mapped[str] = mapped_column(String(24), default="portrait", nullable=False)

    # Safe area & header/footer protection in PDF points (1 pt = 1/72 inch)
    safe_area_json: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {
            "top": 100.0,
            "bottom": 85.0,
            "left": 42.0,
            "right": 42.0,
            "header_height": 96.0,
            "footer_height": 82.0,
            "protected_zones": [],
        },
        nullable=False,
    )

    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, index=True, nullable=False
    )

    owner = relationship("User", back_populates="templates")
