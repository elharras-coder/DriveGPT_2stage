from fastapi import APIRouter
from app.api.endpoints import generations, admin, users, bot_api
router = APIRouter()
router.include_router(generations.router, prefix="/fitting", tags=["Fitting"])
router.include_router(admin.router, prefix="/admin", tags=["Admin"])
router.include_router(users.router, prefix="/users", tags=["Users"])
router.include_router(bot_api.router, prefix="/internal", tags=["Bot Internal"])
