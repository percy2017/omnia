from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.database import get_session
from db.models import User, Plan, UsageLog, Conversation, File
import os, shutil

UPLOAD_DIR = "uploads"
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
import secrets

router = APIRouter(tags=["Admin - Users"])

class UserCreate(BaseModel):
    name: str
    email: str
    plan_id: Optional[int] = None

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    plan_id: Optional[int] = None

class PlanAssign(BaseModel):
    plan_id: int

@router.post("/users")
async def create_user(data: UserCreate, session: AsyncSession = Depends(get_session)):
    api_key = "sk-omnia-" + secrets.token_urlsafe(32)
    user = User(name=data.name, email=data.email, api_key=api_key, plan_id=data.plan_id)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "api_key": user.api_key, "plan_id": user.plan_id, "is_active": user.is_active, "created_at": user.created_at}

@router.get("/users")
async def list_users(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(User, Plan).outerjoin(Plan, User.plan_id == Plan.id).order_by(User.created_at.desc()))
    users = []
    for user, plan in result.all():
        start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        usage_result = await session.execute(select(func.sum(UsageLog.total_tokens)).where(UsageLog.user_id == user.id, UsageLog.created_at >= start_of_month))
        monthly_tokens = usage_result.scalar() or 0
        users.append({"id": user.id, "name": user.name, "email": user.email, "api_key": user.api_key, "is_active": user.is_active, "plan": {"id": plan.id, "name": plan.name, "monthly_price": plan.monthly_price, "included_tokens": plan.included_tokens} if plan else None, "monthly_tokens": monthly_tokens, "tokens_remaining": max(0, plan.included_tokens - monthly_tokens) if plan else 0, "created_at": user.created_at})
    return users

@router.get("/users/{user_id}")
async def get_user(user_id: int, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(User, Plan).outerjoin(Plan, User.plan_id == Plan.id).where(User.id == user_id))
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    user, plan = row
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    usage_result = await session.execute(select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(UsageLog.user_id == user_id, UsageLog.created_at >= start_of_month))
    monthly_tokens, monthly_requests = usage_result.first() or (0, 0)
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0
    return {"user": {"id": user.id, "name": user.name, "email": user.email, "api_key": user.api_key, "is_active": user.is_active, "created_at": user.created_at}, "plan": {"id": plan.id, "name": plan.name, "monthly_price": plan.monthly_price, "included_tokens": plan.included_tokens} if plan else None, "usage": {"monthly_tokens": monthly_tokens, "monthly_requests": monthly_requests, "tokens_remaining": max(0, plan.included_tokens - monthly_tokens) if plan else 0}}

@router.put("/users/{user_id}")
async def update_user(user_id: int, data: UserUpdate, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if data.name is not None: user.name = data.name
    if data.email is not None: user.email = data.email
    if data.plan_id is not None: user.plan_id = data.plan_id
    await session.commit()
    await session.refresh(user)
    return {"id": user.id, "name": user.name, "email": user.email, "api_key": user.api_key, "plan_id": user.plan_id, "is_active": user.is_active, "created_at": user.created_at}

@router.patch("/users/{user_id}/status")
async def toggle_user_status(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = not user.is_active
    await session.commit()
    await session.refresh(user)
    return {"id": user.id, "is_active": user.is_active}

@router.delete("/users/{user_id}")
async def delete_user(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # DB: delete conversations, usage logs, files
    await session.execute(Conversation.__table__.delete().where(Conversation.user_id == user_id))
    await session.execute(UsageLog.__table__.delete().where(UsageLog.user_id == user_id))
    await session.execute(File.__table__.delete().where(File.user_id == user_id))

    # Disk: delete user's upload directory
    user_dir = os.path.join(UPLOAD_DIR, str(user_id))
    if os.path.exists(user_dir):
        shutil.rmtree(user_dir)

    await session.delete(user)
    await session.commit()
    return {"detail": "Usuario y todos sus datos eliminados correctamente"}

@router.post("/users/{user_id}/plan")
async def assign_plan(user_id: int, data: PlanAssign, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    plan = await session.get(Plan, data.plan_id)
    if not user or not plan:
        raise HTTPException(status_code=404, detail="User or Plan not found")
    user.plan_id = data.plan_id
    await session.commit()
    await session.refresh(user)
    return {"user_id": user_id, "plan_id": data.plan_id, "plan_name": plan.name}
