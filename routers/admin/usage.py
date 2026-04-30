from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.database import get_session
from db.models import User, Plan, UsageLog
from datetime import datetime

router = APIRouter(tags=["Admin - Usage"])

@router.get("/usage/{user_id}")
async def get_user_usage(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    plan = await session.get(Plan, user.plan_id) if user.plan_id else None
    plan_tokens = plan.included_tokens if plan else 0

    result = await session.execute(select(UsageLog).where(UsageLog.user_id == user_id).order_by(UsageLog.created_at.desc()).limit(50))
    logs = result.scalars().all()

    total_usage = await session.execute(select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(UsageLog.user_id == user_id))
    total_tokens, total_requests = total_usage.first() or (0, 0)

    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_usage = await session.execute(select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(UsageLog.user_id == user_id, UsageLog.created_at >= start_of_month))
    monthly_tokens, monthly_requests = monthly_usage.first() or (0, 0)
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0

    return {"user_id": user_id, "plan_tokens": plan_tokens, "tokens_remaining": max(0, plan_tokens - monthly_tokens), "total_tokens": total_tokens or 0, "total_requests": total_requests or 0, "monthly_tokens": monthly_tokens, "monthly_requests": monthly_requests, "logs": [{"id": l.id, "prompt_tokens": l.prompt_tokens, "completion_tokens": l.completion_tokens, "total_tokens": l.total_tokens, "created_at": l.created_at} for l in logs]}
