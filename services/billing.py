from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from models import Subscription, Plan, UsageLog
from datetime import datetime, timedelta

async def get_active_subscription_info(session: AsyncSession, user_id: int):
    """Busca la suscripcion activa del usuario y su plan."""
    result = await session.execute(
        select(Subscription, Plan)
        .join(Plan, Subscription.plan_id == Plan.id)
        .where(Subscription.user_id == user_id)
        .where(Subscription.active == True)
        .where(
            (Subscription.expires_at == None) | (Subscription.expires_at > datetime.utcnow())
        )
    )
    row = result.first()
    if not row:
        return None, None
    return row.Subscription, row.Plan

async def count_monthly_tokens(session: AsyncSession, user_id: int, modality: str = "chat") -> int:
    """Suma tokens usados por el usuario en el mes actual para una modalidad."""
    now = datetime.utcnow()
    start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    result = await session.execute(
        select(UsageLog).where(
            UsageLog.user_id == user_id,
            UsageLog.modality == modality,
            UsageLog.created_at >= start_of_month,
        )
    )
    logs = result.scalars().all()
    return sum(l.tokens_input + l.tokens_output for l in logs)

async def log_usage(
    session: AsyncSession,
    user_id: int,
    api_key_id: int,
    provider_id: int,
    modality: str,
    model: str,
    tokens_input: int,
    tokens_output: int,
    cost_usd: float = 0.0,
):
    usage = UsageLog(
        user_id=user_id,
        api_key_id=api_key_id,
        provider_id=provider_id,
        modality=modality,
        model=model,
        tokens_input=tokens_input,
        tokens_output=tokens_output,
        cost_usd=cost_usd,
    )
    session.add(usage)
    await session.commit()
