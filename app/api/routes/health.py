from fastapi import APIRouter

from app.db.mongodb import mongo

router = APIRouter()


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "mongodb": "connected" if mongo.client else "disabled"}
