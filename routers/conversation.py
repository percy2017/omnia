from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import Conversation, File
from db.dependencies import get_current_user
import json, csv, io, os, shutil

UPLOAD_DIR = "uploads"

router = APIRouter()


async def _get_messages(user, session):
    result = await session.execute(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.asc())
    )
    return result.scalars().all()


def _serialize(messages):
    return [
        {
            "role": m.role,
            "content": m.content,
            "thinking": m.thinking,
            "tool_calls": json.loads(m.tool_calls) if m.tool_calls and m.role == "assistant" else None,
            "tool_name": m.tool_calls if m.tool_calls and m.role == "tool" else None,
            "files": json.loads(m.files) if m.files else None,
            "tokens": m.tokens,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in messages
    ]


@router.get("/v1/conversation")
async def get_conversation(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    messages = await _get_messages(user, session)
    return {"messages": _serialize(messages)}


@router.get("/v1/conversation/export")
async def export_conversation(
    format: str = "json",
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    messages = await _get_messages(user, session)
    serialized = _serialize(messages)

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["role", "content", "thinking", "tokens", "created_at"])
        for m in serialized:
            writer.writerow([
                m["role"],
                m["content"],
                m.get("thinking") or "",
                m.get("tokens") or "",
                m.get("created_at") or "",
            ])
        content = output.getvalue()
        return StreamingResponse(
            iter([content]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=conversation.csv"},
        )

    return StreamingResponse(
        iter([json.dumps({"messages": serialized}, ensure_ascii=False, indent=2)]),
        media_type="application/json",
        headers={"Content-Disposition": "attachment; filename=conversation.json"},
    )


@router.delete("/v1/conversation")
async def delete_conversation(
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    await session.execute(Conversation.__table__.delete().where(Conversation.user_id == user.id))
    await session.execute(File.__table__.delete().where(File.user_id == user.id))
    await session.commit()

    user_dir = os.path.join(UPLOAD_DIR, str(user.id))
    if os.path.exists(user_dir):
        shutil.rmtree(user_dir)

    return {"detail": "Historial y archivos eliminados correctamente"}
