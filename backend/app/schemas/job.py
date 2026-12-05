from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: str
    user_id: str
    template_id: Optional[str]
    continuation_template_id: Optional[str]
    original_filename: str
    file_type: Literal["pdf", "docx", "txt"]
    mime_type: str
    file_size_bytes: int
    page_count: int
    detected_width: Optional[float]
    detected_height: Optional[float]
    detected_orientation: Optional[str]
    processing_mode: Literal["pdf_overlay", "smart_reflow"]
    created_at: datetime

    model_config = {"from_attributes": True}


class ProcessingSettingsPayload(BaseModel):
    first_template_id: Optional[str] = None
    continuation_template_id: Optional[str] = None
    use_continuation_template: bool = False
    page_size: Literal["match_template", "keep_content", "A4", "A3", "A5", "Letter", "Legal", "custom"] = "match_template"
    custom_width: Optional[float] = Field(None, gt=100.0, le=5000.0)
    custom_height: Optional[float] = Field(None, gt=100.0, le=5000.0)
    orientation: Literal["auto", "portrait", "landscape"] = "auto"
    placement_mode: Literal["fit_safe_area", "contain_page", "custom"] = "fit_safe_area"
    offset_x: float = Field(0.0, ge=-1000.0, le=1000.0)
    offset_y: float = Field(0.0, ge=-1000.0, le=1000.0)
    content_scale: float = Field(1.0, ge=0.25, le=2.5)
    margin_top: float = Field(100.0, ge=0.0, le=600.0)
    margin_bottom: float = Field(85.0, ge=0.0, le=600.0)
    margin_left: float = Field(42.0, ge=0.0, le=400.0)
    margin_right: float = Field(42.0, ge=0.0, le=400.0)
    background_opacity: float = Field(1.0, ge=0.05, le=1.0)
    preserve_aspect_ratio: bool = True
    page_numbering_enabled: bool = False
    page_numbering_format: str = Field("Page {page} of {total}", max_length=64)
    page_overrides_json: dict[str, Any] = Field(default_factory=dict)


class ProcessingSettingsUpdate(BaseModel):
    first_template_id: Optional[str] = None
    continuation_template_id: Optional[str] = None
    use_continuation_template: Optional[bool] = None
    page_size: Optional[Literal["match_template", "keep_content", "A4", "A3", "A5", "Letter", "Legal", "custom"]] = None
    custom_width: Optional[float] = Field(None, gt=100.0, le=5000.0)
    custom_height: Optional[float] = Field(None, gt=100.0, le=5000.0)
    orientation: Optional[Literal["auto", "portrait", "landscape"]] = None
    placement_mode: Optional[Literal["fit_safe_area", "contain_page", "custom"]] = None
    offset_x: Optional[float] = Field(None, ge=-1000.0, le=1000.0)
    offset_y: Optional[float] = Field(None, ge=-1000.0, le=1000.0)
    content_scale: Optional[float] = Field(None, ge=0.25, le=2.5)
    margin_top: Optional[float] = Field(None, ge=0.0, le=600.0)
    margin_bottom: Optional[float] = Field(None, ge=0.0, le=600.0)
    margin_left: Optional[float] = Field(None, ge=0.0, le=400.0)
    margin_right: Optional[float] = Field(None, ge=0.0, le=400.0)
    background_opacity: Optional[float] = Field(None, ge=0.05, le=1.0)
    preserve_aspect_ratio: Optional[bool] = None
    page_numbering_enabled: Optional[bool] = None
    page_numbering_format: Optional[str] = Field(None, max_length=64)
    page_overrides_json: Optional[dict[str, Any]] = None


class ProcessingSettingsResponse(ProcessingSettingsPayload):
    id: str
    job_id: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class ValidationIssue(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    page_number: Optional[int] = None
    message: str
    suggestion: Optional[str] = None
    bbox: Optional[list[float]] = None


class PageMetric(BaseModel):
    page_number: int
    width: float
    height: float
    orientation: str
    text_block_count: int
    image_count: int
    drawing_count: int
    is_blank: bool
    has_unembedded_fonts: bool
    min_font_size: Optional[float] = None
    effective_scale: float = 1.0


class ValidationReportResponse(BaseModel):
    id: str
    job_id: str
    is_valid: bool
    overall_severity: Literal["valid", "warning", "error"]
    error_count: int
    warning_count: int
    summary: str
    issues_json: list[dict[str, Any]]
    page_metrics_json: list[dict[str, Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class JobCreateRequest(BaseModel):
    document_id: str
    processing_mode: Optional[Literal["pdf_overlay", "smart_reflow"]] = None
    settings: Optional[ProcessingSettingsPayload] = None


class BatchJobCreateRequest(BaseModel):
    document_ids: list[str] = Field(..., min_length=1, max_length=25)
    processing_mode: Optional[Literal["pdf_overlay", "smart_reflow"]] = None
    settings: Optional[ProcessingSettingsPayload] = None


class JobResponse(BaseModel):
    id: str
    user_id: str
    document_id: str
    processing_mode: str
    status: str
    progress_pct: int
    page_count: int
    error_message: Optional[str]
    processing_ms: Optional[int]
    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    source_download_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    completed_at: Optional[datetime]
    document: Optional[DocumentResponse] = None
    settings: Optional[ProcessingSettingsResponse] = None
    validation_report: Optional[ValidationReportResponse] = None

    model_config = {"from_attributes": True}


from app.schemas.template import TemplateResponse


class DashboardStatsResponse(BaseModel):
    total_documents_processed: int
    saved_templates_count: int
    completed_jobs_count: int
    attention_jobs_count: int
    failed_jobs_count: int
    recent_jobs: list[JobResponse]
    recent_templates: list[TemplateResponse]
