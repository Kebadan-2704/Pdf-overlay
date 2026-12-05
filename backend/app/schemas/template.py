from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class ProtectedZone(BaseModel):
    label: str = Field(..., min_length=1, max_length=80)
    x: float = Field(..., ge=0.0)
    y: float = Field(..., ge=0.0)
    width: float = Field(..., gt=0.0)
    height: float = Field(..., gt=0.0)


class SafeAreaConfig(BaseModel):
    top: float = Field(100.0, ge=0.0, le=600.0)
    bottom: float = Field(85.0, ge=0.0, le=600.0)
    left: float = Field(42.0, ge=0.0, le=400.0)
    right: float = Field(42.0, ge=0.0, le=400.0)
    header_height: float = Field(96.0, ge=0.0, le=600.0)
    footer_height: float = Field(82.0, ge=0.0, le=600.0)
    protected_zones: list[ProtectedZone] = Field(default_factory=list)


class TemplateUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=180)
    description: Optional[str] = Field(None, max_length=1000)
    is_default: Optional[bool] = None
    safe_area: Optional[SafeAreaConfig] = None


class TemplateDuplicateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=180)


class TemplateResponse(BaseModel):
    id: str
    user_id: str
    name: str
    description: Optional[str]
    original_filename: str
    original_mime_type: str
    page_width: float
    page_height: float
    page_size_name: str
    orientation: Literal["portrait", "landscape"]
    safe_area_json: dict
    is_default: bool
    preview_url: Optional[str] = None
    pdf_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
