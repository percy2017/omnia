from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import Plan
from pydantic import BaseModel
from typing import Optional

router = APIRouter(tags=["Admin - Plans"])

class PlanCreate(BaseModel):
    name: str
    monthly_price: float
    included_tokens: int

class PlanUpdate(BaseModel):
    name: Optional[str] = None
    monthly_price: Optional[float] = None
    included_tokens: Optional[int] = None

@router.post("/plans")
async def create_plan(data: PlanCreate, session: AsyncSession = Depends(get_session)):
    plan = Plan(**data.dict())
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return plan

@router.get("/plans")
async def list_plans(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Plan).order_by(Plan.created_at.desc()))
    return result.scalars().all()

@router.get("/plans/{plan_id}")
async def get_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan

@router.put("/plans/{plan_id}")
async def update_plan(plan_id: int, data: PlanUpdate, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    if data.name is not None: plan.name = data.name
    if data.monthly_price is not None: plan.monthly_price = data.monthly_price
    if data.included_tokens is not None: plan.included_tokens = data.included_tokens
    await session.commit()
    await session.refresh(plan)
    return plan

@router.delete("/plans/{plan_id}")
async def delete_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    await session.delete(plan)
    await session.commit()
    return {"detail": "Plan deleted"}
