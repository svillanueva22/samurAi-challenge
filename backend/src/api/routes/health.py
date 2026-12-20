from fastapi import APIRouter

from src.config.dependencies import DbConnection

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: DbConnection) -> dict[str, str]:
    await db.execute("SELECT 1")
    return {"status": "ok"}
