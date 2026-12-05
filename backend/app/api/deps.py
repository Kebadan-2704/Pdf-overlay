from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.user import User

TOOL_WORKSPACE_ID = "tool-workspace"
TOOL_WORKSPACE_EMAIL = "tool@workspace.local"


def get_workspace_profile(db: Session = Depends(get_db)) -> User:
    """Return the singleton anonymous local workspace profile used by the tool."""
    workspace = db.get(User, TOOL_WORKSPACE_ID)
    if workspace:
        return workspace
    legacy = db.query(User).filter(User.email == TOOL_WORKSPACE_EMAIL).first()
    if legacy:
        return legacy
    workspace = User(
        id=TOOL_WORKSPACE_ID,
        name="Local Tool",
        email=TOOL_WORKSPACE_EMAIL,
        password_hash="tool-only-no-auth",
        role="member",
        auth_provider="tool",
        is_active=True,
    )
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


def get_current_user(db: Session = Depends(get_db)) -> User:
    return get_workspace_profile(db)


def require_roles(*_allowed_roles: str):
    def _workspace_dep(current_user: User = Depends(get_current_user)) -> User:
        return current_user

    return _workspace_dep


def verify_ownership(resource_user_id: str, current_user: User) -> None:
    if resource_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this file.",
        )
