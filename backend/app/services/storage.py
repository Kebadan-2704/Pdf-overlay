from pathlib import Path
from typing import Optional
from uuid import uuid4

from app.core.config import get_settings


class PrivateStorageService:
    """Handles private file persistence outside public web roots."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.settings.ensure_storage_dirs()

    def _safe_resolve(self, relative_path: str) -> Path:
        root = self.settings.storage_path.resolve()
        target = (root / relative_path).resolve()
        if not target.is_relative_to(root):
            raise ValueError("Invalid storage path traversal attempt.")
        return target

    def save_bytes(
        self,
        category: str,
        user_id: str,
        extension: str,
        data: bytes,
        prefix: str = "",
    ) -> str:
        ext = extension if extension.startswith(".") else f".{extension}"
        filename = f"{prefix}{uuid4().hex}{ext}"
        rel_path = Path(category) / user_id / filename
        abs_path = self._safe_resolve(str(rel_path))
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(data)
        return rel_path.as_posix()

    def reserve_path(
        self,
        category: str,
        user_id: str,
        extension: str,
        prefix: str = "",
    ) -> tuple[str, Path]:
        ext = extension if extension.startswith(".") else f".{extension}"
        filename = f"{prefix}{uuid4().hex}{ext}"
        rel_path = Path(category) / user_id / filename
        abs_path = self._safe_resolve(str(rel_path))
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        return rel_path.as_posix(), abs_path

    def resolve_path(self, relative_path: Optional[str]) -> Optional[Path]:
        if not relative_path:
            return None
        return self._safe_resolve(relative_path)

    def delete_file(self, relative_path: Optional[str]) -> None:
        if not relative_path:
            return
        try:
            abs_path = self._safe_resolve(relative_path)
            if abs_path.exists() and abs_path.is_file():
                abs_path.unlink()
        except Exception:
            # Never propagate storage cleanup errors if path already absent
            pass

    def create_temp_workdir(self, job_id: str) -> Path:
        workdir = (self.settings.temporary_dir / f"job_{job_id}_{uuid4().hex[:8]}").resolve()
        workdir.mkdir(parents=True, exist_ok=True)
        return workdir
