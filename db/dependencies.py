from fastapi import Request, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.database import get_session
from db.models import User, Plan, UsageLog
from datetime import datetime

async def get_api_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    key = request.headers.get("x-api-key")
    if key:
        return key
    raise HTTPException(status_code=401, detail="API key no proporcionada. Usa Authorization: Bearer sk-omnia-<key> o x-api-key.")

async def get_current_user(
    api_key: str = Depends(get_api_key),
    session: AsyncSession = Depends(get_session),
) -> User:
    result = await session.execute(
        select(User).where(User.api_key == api_key, User.is_active == True)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="API key inválida o usuario bloqueado. Verifica en tu panel de administración.")
    return user

async def require_active_plan(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not user.plan_id:
        raise HTTPException(status_code=402, detail="No tienes un plan activo. Adquiere uno en omnia.ai/planes.")
    plan = await session.get(Plan, user.plan_id)
    if not plan:
        raise HTTPException(status_code=402, detail="Tu plan ya no está disponible. Contacta a soporte.")
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    usage_result = await session.execute(
        select(func.sum(UsageLog.total_tokens)).where(
            UsageLog.user_id == user.id,
            UsageLog.created_at >= start_of_month,
        )
    )
    monthly_tokens = usage_result.scalar() or 0
    if monthly_tokens >= plan.included_tokens:
        raise HTTPException(status_code=429, detail="Alcanzaste tu límite mensual de tokens. Espera al próximo mes o mejora tu plan.")
    return user, plan, max(0, plan.included_tokens - monthly_tokens)
