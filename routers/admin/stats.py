from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.database import get_session
from db.models import User, Plan, UsageLog

router = APIRouter(tags=["Admin - Stats"])

@router.get("/stats")
async def get_stats(session: AsyncSession = Depends(get_session)):
    users_count = await session.execute(select(func.count()).select_from(User))
    plans_count = await session.execute(select(func.count()).select_from(Plan))
    usage_count = await session.execute(select(func.count()).select_from(UsageLog))
    total_tokens = await session.execute(select(func.sum(UsageLog.total_tokens)))
    return {"total_users": users_count.scalar(), "total_plans": plans_count.scalar(), "total_requests": usage_count.scalar() or 0, "total_tokens": total_tokens.scalar() or 0}
