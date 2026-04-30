from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import Conversation
from db.dependencies import get_current_user

router = APIRouter()

@router.get("/v1/conversation")
async def get_conversation(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.asc())
    )
    messages = result.scalars().all()
    return {
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "thinking": m.thinking,
                "tokens": m.tokens,
                "created_at": m.created_at,
            }
            for m in messages
        ]
    }

@router.delete("/v1/conversation")
async def delete_conversation(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await session.execute(
        Conversation.__table__.delete().where(Conversation.user_id == user.id)
    )
    await session.commit()
    return {"detail": "Historial eliminado correctamente"}
