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

class PlanUpdateRequest(BaseModel):
    plan_id: int

@router.post("/v1/register", tags=["Usuarios"])
async def register(
    data: RegisterRequest,
    session: AsyncSession = Depends(get_session),
):
    """Crea un nuevo usuario y devuelve su API key."""
    api_key = "sk-omnia-" + secrets.token_urlsafe(32)
    user = User(
        name=data.name,
        email=data.email,
        phone=data.phone,
        api_key=api_key,
        plan_id=data.plan_id,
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
