from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, generate_uuid, utc_now


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    processing_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="UPLOADED", index=True, nullable=False)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    output_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    preview_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processing_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, index=True, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    owner = relationship("User", back_populates="jobs")
    document = relationship("Document", back_populates="jobs")
    settings = relationship(
        "ProcessingSettings", back_populates="job", uselist=False, cascade="all, delete-orphan"
    )
    validation_report = relationship(
        "ValidationReport", back_populates="job", uselist=False, cascade="all, delete-orphan"
    )


class ProcessingSettings(Base):
    __tablename__ = "processing_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processing_jobs.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    first_template_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("letterhead_templates.id", ondelete="SET NULL"), nullable=True
    )
    continuation_template_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("letterhead_templates.id", ondelete="SET NULL"), nullable=True
    )
    use_continuation_template: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    page_size: Mapped[str] = mapped_column(String(32), default="match_template", nullable=False)
    custom_width: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    custom_height: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    orientation: Mapped[str] = mapped_column(String(24), default="auto", nullable=False)

    placement_mode: Mapped[str] = mapped_column(String(32), default="fit_safe_area", nullable=False)
    offset_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    offset_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    content_scale: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    margin_top: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    margin_bottom: Mapped[float] = mapped_column(Float, default=85.0, nullable=False)
    margin_left: Mapped[float] = mapped_column(Float, default=42.0, nullable=False)
    margin_right: Mapped[float] = mapped_column(Float, default=42.0, nullable=False)

    background_opacity: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    preserve_aspect_ratio: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    page_numbering_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    page_numbering_format: Mapped[str] = mapped_column(
        String(64), default="Page {page} of {total}", nullable=False
    )
    page_overrides_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    job = relationship("ProcessingJob", back_populates="settings")


class ValidationReport(Base):
    __tablename__ = "validation_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("processing_jobs.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    is_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overall_severity: Mapped[str] = mapped_column(String(16), default="error", nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    issues_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    page_metrics_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    job = relationship("ProcessingJob", back_populates="validation_report")
