from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.database import get_session
from db.models import User, Plan, UsageLog
from datetime import datetime
from db.dependencies import get_current_user

router = APIRouter()

@router.get("/v1/profile")
async def get_profile(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session)
):
    """
    Retorna los datos del usuario autenticado:
    perfil, plan asignado y uso del mes.
    Requiere Authorization: Bearer sk-... en el header.
    """
    plan = None
    if user.plan_id:
        plan = await session.get(Plan, user.plan_id)

    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    usage_result = await session.execute(
        select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(
            UsageLog.user_id == user.id,
            UsageLog.created_at >= start_of_month,
        )
    )
    monthly_tokens, monthly_requests = usage_result.first() or (0, 0)
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0

    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "is_active": user.is_active,
        },
        "plan": {
            "name": plan.name,
            "monthly_price": plan.monthly_price,
            "included_tokens": plan.included_tokens,
        } if plan else None,
        "usage": {
            "monthly_tokens": monthly_tokens,
            "monthly_requests": monthly_requests,
            "tokens_remaining": max(0, plan.included_tokens - monthly_tokens) if plan else 0,
        },
    }
