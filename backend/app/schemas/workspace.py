from typing import Any, Literal, Optional

from pydantic import BaseModel


class ToolSettingsResponse(BaseModel):
    default_page_size: str
    default_margins_json: dict[str, Any]

    model_config = {"from_attributes": True}


class ToolSettingsUpdate(BaseModel):
    default_page_size: Optional[Literal["A4", "A3", "A5", "Letter", "Legal"]] = None
    default_margins_json: Optional[dict[str, float]] = None
