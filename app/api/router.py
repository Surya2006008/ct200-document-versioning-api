from fastapi import APIRouter

from app.api.routes import documents, generations, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(generations.router, tags=["generations"])
