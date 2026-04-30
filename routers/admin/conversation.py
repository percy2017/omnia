from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import User, Conversation

router = APIRouter(tags=["Admin - Conversation"])

@router.get("/conversation/{user_id}")
async def get_admin_conversation(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    result = await session.execute(select(Conversation).where(Conversation.user_id == user_id).order_by(Conversation.created_at.asc()))
    messages = result.scalars().all()
    return {"messages": [{"role": m.role, "content": m.content, "thinking": m.thinking, "tokens": m.tokens, "created_at": m.created_at} for m in messages]}
