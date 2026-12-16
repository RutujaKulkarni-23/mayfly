from fastapi import APIRouter

from app.config import settings
from app.schemas import MetaOut

router = APIRouter(prefix="/api/meta", tags=["meta"])


@router.get("", response_model=MetaOut)
def get_meta() -> MetaOut:
    return MetaOut(
        app="mayfly-api",
        environment=settings.app_env,
        pr_number=settings.pr_number,
        commit_sha=settings.commit_sha,
        image_tag=settings.commit_sha,
    )
