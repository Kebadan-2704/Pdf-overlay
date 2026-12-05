from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_workspace_profile
from app.db.session import get_db
from app.models.user import User
from app.schemas.workspace import ToolSettingsResponse, ToolSettingsUpdate

router = APIRouter(prefix="/workspace", tags=["Workspace Tool Settings"])


@router.get("/settings", response_model=ToolSettingsResponse)
def get_tool_settings(
    workspace: User = Depends(get_workspace_profile),
) -> ToolSettingsResponse:
    return ToolSettingsResponse.model_validate(workspace)


@router.patch("/settings", response_model=ToolSettingsResponse)
def update_tool_settings(
    payload: ToolSettingsUpdate,
    workspace: User = Depends(get_workspace_profile),
    db: Session = Depends(get_db),
) -> ToolSettingsResponse:
    if payload.default_page_size is not None:
        workspace.default_page_size = payload.default_page_size
    if payload.default_margins_json is not None:
        workspace.default_margins_json = payload.default_margins_json
    db.commit()
    db.refresh(workspace)
    return ToolSettingsResponse.model_validate(workspace)
