from app.services.job_runner import cleanup_expired_artifacts, execute_processing_job
from app.workers.celery_app import celery_app


@celery_app.task(name="letterhead_studio.process_document_job")
def process_document_job_task(job_id: str) -> str:
    execute_processing_job(job_id)
    return job_id


@celery_app.task(name="letterhead_studio.cleanup_expired_artifacts")
def cleanup_expired_artifacts_task() -> dict[str, int]:
    return cleanup_expired_artifacts()
