from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import User, Plan
from db.dependencies import get_current_user
from pydantic import BaseModel
from typing import Optional
import secrets

router = APIRouter()

class RegisterRequest(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    plan_id: Optional[int] = None

class CheckEmailRequest(BaseModel):
    email: str

class PlanUpdateRequest(BaseModel):
    plan_id: int


@router.post("/v1/check-email", tags=["Usuarios"])
async def check_email(
    data: CheckEmailRequest,
    session: AsyncSession = Depends(get_session),
):
    """Verifica si un email ya está registrado. Si existe, devuelve datos del usuario."""
    result = await session.execute(
        select(User, Plan).outerjoin(Plan, User.plan_id == Plan.id).where(User.email == data.email)
    )
    row = result.first()
    if not row:
        return {"exists": False}
    user, plan = row
    return {
        "exists": True,
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "api_key": user.api_key,
            "plan": {
                "id": plan.id,
                "name": plan.name,
                "monthly_price": plan.monthly_price,
                "included_tokens": plan.included_tokens,
            } if plan else None,
        },
    }

@router.post("/v1/register", tags=["Usuarios"])
async def register(
    data: RegisterRequest,
    session: AsyncSession = Depends(get_session),
):
    """Crea un nuevo usuario y devuelve su API key. Si el email ya existe, retorna el usuario existente."""
    existing = await session.execute(
        select(User, Plan).outerjoin(Plan, User.plan_id == Plan.id).where(User.email == data.email)
    )
    row = existing.first()
    if row:
        user, plan = row
        return {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "api_key": user.api_key,
            "plan_id": user.plan_id,
            "is_active": user.is_active,
        }

    api_key = "sk-omnia-" + secrets.token_urlsafe(32)
    user = User(
        name=data.name,
        email=data.email,
        phone=data.phone,
        api_key=api_key,
        plan_id=data.plan_id or 1,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "api_key": user.api_key,
        "plan_id": user.plan_id,
        "is_active": user.is_active,
    }

@router.get("/v1/plans", tags=["Usuarios"])
async def list_plans(
    session: AsyncSession = Depends(get_session),
):
    """Devuelve todos los planes disponibles."""
    result = await session.execute(select(Plan).order_by(Plan.monthly_price))
    plans = result.scalars().all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "monthly_price": p.monthly_price,
            "included_tokens": p.included_tokens,
        }
        for p in plans
    ]


@router.put("/v1/profile/plan", tags=["Usuarios"])
async def update_plan(
    data: PlanUpdateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Actualiza el plan del usuario autenticado."""
    plan = await session.get(Plan, data.plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan no encontrado")
    user.plan_id = data.plan_id
    await session.commit()
    await session.refresh(user)
    return {
        "user_id": user.id,
        "plan_id": user.plan_id,
        "plan_name": plan.name,
    }
