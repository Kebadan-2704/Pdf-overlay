from fastapi import APIRouter

from app.api.v1 import documents, downloads, jobs, system, templates, workspace

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(workspace.router)
api_router.include_router(templates.router)
api_router.include_router(documents.router)
api_router.include_router(jobs.router)
api_router.include_router(downloads.router)
