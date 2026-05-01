from fastapi import APIRouter
from .users import router as users_router
from .plans import router as plans_router
from .providers import router as providers_router
from .usage import router as usage_router
from .conversation import router as conversation_router
from .config import router as config_router
from .stats import router as stats_router
from .files import router as files_router

router = APIRouter(prefix="/api/admin", include_in_schema=False)
router.include_router(users_router)
router.include_router(plans_router)
router.include_router(providers_router)
router.include_router(usage_router)
router.include_router(conversation_router)
router.include_router(config_router)
router.include_router(stats_router)
router.include_router(files_router)
