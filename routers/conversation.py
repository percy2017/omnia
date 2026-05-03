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
    result = []
    for m in messages:
        entry = {"role": m.role, "content": m.content, "created_at": m.created_at.isoformat() if m.created_at else None}

        if m.role == "assistant":
            if m.thinking:
                entry["thinking"] = m.thinking
            if m.tool_calls:
                try:
                    entry["tool_calls"] = json.loads(m.tool_calls)
                except (json.JSONDecodeError, TypeError):
                    pass
            if m.tokens:
                entry["tokens"] = m.tokens

        elif m.role == "user":
            if m.files:
                try:
                    entry["files"] = json.loads(m.files)
                except (json.JSONDecodeError, TypeError):
                    pass

        elif m.role == "tool":
            if m.tool_calls:
                entry["tool_name"] = m.tool_calls

        result.append({k: v for k, v in entry.items() if v is not None})

    return result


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
        writer.writerow(["role", "content", "thinking", "tool_calls", "tool_name", "tokens", "created_at"])
        for m in serialized:
            writer.writerow([
                m["role"],
                m["content"],
                m.get("thinking") or "",
                json.dumps(m.get("tool_calls"), ensure_ascii=False) if m.get("tool_calls") else "",
                m.get("tool_name") or "",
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
    # Delete DB records (conversations + files)
    await session.execute(Conversation.__table__.delete().where(Conversation.user_id == user.id))
    await session.execute(File.__table__.delete().where(File.user_id == user.id))
    await session.commit()

    # Remove uploaded files but preserve USER.md and MEMORY.md
    user_dir = os.path.join(UPLOAD_DIR, str(user.id))
    if os.path.exists(user_dir):
        preserved = {"USER.md", "MEMORY.md"}
        for item in os.listdir(user_dir):
            if item not in preserved:
                item_path = os.path.join(user_dir, item)
                if os.path.isfile(item_path):
                    os.remove(item_path)
                elif os.path.isdir(item_path):
                    import shutil
                    shutil.rmtree(item_path)

    return {"detail": "Historial y archivos eliminados correctamente. La memoria persistente (USER.md, MEMORY.md) se ha conservado."}
