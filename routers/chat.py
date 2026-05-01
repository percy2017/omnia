import json
import os
import secrets
from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from db.schemas import ChatRequest, ChatResponse, ChatMessageOutput, HistoryEntry, UsageOutput, ChatMessageInput, FileOutput
from db.models import Provider, UsageLog, Plan, Conversation, GlobalConfig, File
from services.ollama import generate, generate_stream
from db.database import get_session
from db.dependencies import get_current_user, require_active_plan
from tools import execute_tool, TOOLS_SCHEMAS
from datetime import datetime

router = APIRouter()

DEFAULT_SYSTEM = "Eres un asistente útil y amigable. Responde siempre en español."

UPLOAD_DIR = "uploads"


async def _get_global_config(session: AsyncSession) -> GlobalConfig:
    result = await session.execute(select(GlobalConfig).limit(1))
    config = result.scalar_one_or_none()
    if not config:
        config = GlobalConfig(system_prompt=DEFAULT_SYSTEM, temperature=0.7, stream=False)
        session.add(config)
        await session.commit()
        await session.refresh(config)
    return config


async def _get_monthly_usage(session: AsyncSession, user_id: int, plan: Plan) -> dict:
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    result = await session.execute(
        select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(
            UsageLog.user_id == user_id,
            UsageLog.created_at >= start_of_month,
        )
    )
    monthly_tokens, monthly_requests = result.first() or (0, 0)
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0
    return {
        "monthly_tokens": monthly_tokens,
        "monthly_requests": monthly_requests,
        "tokens_remaining": max(0, plan.included_tokens - monthly_tokens),
    }


async def _pick_provider(session: AsyncSession) -> Provider:
    result = await session.execute(
        select(Provider).where(Provider.active == True).order_by(Provider.priority)
    )
    provider = result.scalars().first()
    if not provider:
        raise HTTPException(status_code=503, detail="Servicio temporalmente no disponible. Todos los proveedores LLM están inactivos. Contacta al administrador.")
    return provider


def _normalize_tool_calls(raw_tool_calls):
    if not raw_tool_calls:
        return None
    normalized = []
    for tc in raw_tool_calls:
        func = tc.get("function", {})
        arguments = func.get("arguments", {})
        if isinstance(arguments, dict):
            arguments = json.dumps(arguments)
        normalized.append({
            "id": tc.get("id", ""),
            "type": "function",
            "function": {
                "name": func.get("name", ""),
                "arguments": arguments
            }
        })
    return normalized


async def _build_payload(session: AsyncSession, user, request: ChatRequest, gconfig: GlobalConfig) -> list:
    messages = []
    system_content = None
    for m in request.messages:
        if m.role == "system":
            system_content = m.content
            break
    messages.append({"role": "system", "content": system_content or gconfig.system_prompt})

    result = await session.execute(
        select(Conversation)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.asc())
    )
    for conv in result.scalars().all():
        msg = {"role": conv.role, "content": conv.content}
        if conv.role == "assistant" and conv.tool_calls:
            msg["tool_calls"] = json.loads(conv.tool_calls)
        if conv.role == "tool" and conv.tool_calls:
            msg["tool_name"] = conv.tool_calls
        messages.append(msg)

    user_msg = [m for m in request.messages if m.role == "user"]
    if user_msg:
        msg = {"role": "user", "content": user_msg[-1].content}
        if user_msg[-1].images:
            msg["images"] = user_msg[-1].images
        messages.append(msg)

    return messages


def _trim_messages(messages: list, max_context: int) -> list:
    max_allowed = int(max_context * 0.9)
    total_chars = sum(len(m.get("content", "")) for m in messages)
    estimated_tokens = int(total_chars * 0.25) + len(messages) * 5
    if estimated_tokens <= max_allowed:
        return messages
    preserved = {0, len(messages) - 1}
    trimmed = [messages[0]]
    budget = max_allowed - (len(messages[0].get("content", "")) * 0.25 + 5)
    for i in range(1, len(messages) - 1):
        msg_tokens = int(len(messages[i].get("content", "")) * 0.25) + 5
        if i in preserved or msg_tokens <= budget:
            trimmed.append(messages[i])
            if i not in preserved:
                budget -= msg_tokens
    trimmed.append(messages[-1])
    return trimmed


async def _chat_loop(messages: list, provider: Provider, tools_schemas: list):
    total_prompt = 0
    total_completion = 0
    current_messages = messages
    nuevos_mensajes = []

    while True:
        has_images = any(m.get("images") for m in current_messages)
        req = ChatRequest(
            messages=[ChatMessageInput(
                role=m["role"],
                content=m.get("content", ""),
                tool_calls=m.get("tool_calls"),
                tool_name=m.get("tool_name"),
                images=m.get("images"),
            ) for m in current_messages],
            stream=False,
            temperature=0.7,
            tools=[] if has_images else tools_schemas,
        )
        data = await generate(req, provider)
        msg = data.get("message", {})

        total_prompt += data.get("prompt_eval_count", 0)
        total_completion += data.get("eval_count", 0)

        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            return data, total_prompt, total_completion, nuevos_mensajes

        tool_msg = {"role": "assistant", "content": msg.get("content", ""), "thinking": msg.get("thinking"), "tool_calls": tool_calls}
        current_messages.append(tool_msg)
        nuevos_mensajes.append(tool_msg)

        for tc in tool_calls:
            func_name = tc.get("function", {}).get("name", "")
            raw_args = tc.get("function", {}).get("arguments", {})
            if isinstance(raw_args, str):
                import json as j
                args = j.loads(raw_args)
            else:
                args = raw_args

            result = await execute_tool(func_name, args)
            tool_result = {"role": "tool", "content": json.dumps(result, ensure_ascii=False), "tool_name": func_name}
            current_messages.append(tool_result)
            nuevos_mensajes.append(tool_result)

    return None, total_prompt, total_completion, nuevos_mensajes


@router.post("/v1/chat/completions", response_model=ChatResponse)
async def chat_completions(
    request: ChatRequest,
    session: AsyncSession = Depends(get_session),
    auth = Depends(require_active_plan),
):
    user, plan, _ = auth
    provider = await _pick_provider(session)
    gconfig = await _get_global_config(session)

    # Process files from request
    uploaded_files = []
    for m in request.messages:
        if m.files:
            for f in m.files:
                uuid = secrets.token_hex(8)
                ext = os.path.splitext(f.name)[1]
                stored_name = f"{uuid}_{f.name}"
                user_dir = os.path.join(UPLOAD_DIR, str(user.id))
                os.makedirs(user_dir, exist_ok=True)
                filepath = os.path.join(user_dir, stored_name)

                import base64
                raw_data = f.data
                if raw_data.startswith("data:"):
                    raw_bytes = base64.b64decode(raw_data.split(",", 1)[1])
                else:
                    raw_bytes = base64.b64decode(raw_data)
                size = len(raw_bytes)

                with open(filepath, "wb") as fh:
                    fh.write(raw_bytes)

                file_record = File(
                    user_id=user.id,
                    original_name=f.name,
                    stored_name=stored_name,
                    mime_type=f.type,
                    size=size,
                )
                session.add(file_record)
                await session.commit()
                await session.refresh(file_record)

                uploaded_files.append(FileOutput(
                    id=file_record.id,
                    name=f.name,
                    url=f"/uploads/{user.id}/{stored_name}",
                    type=f.type,
                    size=size,
                ))

    # Build payload
    payload_messages = await _build_payload(session, user, request, gconfig)

    # Add images from files to the LAST user message if provider has vision
    if provider.vision:
        import base64
        for m in request.messages:
            if m.role == "user" and m.files:
                for f in m.files:
                    if f.type.startswith("image/"):
                        # Strip data:image/...;base64, prefix if present (Ollama expects raw base64)
                        raw = f.data
                        if "," in raw:
                            raw = raw.split(",", 1)[1]
                        for pm in reversed(payload_messages):
                            if pm["role"] == "user":
                                pm.setdefault("images", []).append(raw)
                                break

    payload_messages = _trim_messages(payload_messages, provider.context_length)

    user_msg = [m for m in request.messages if m.role == "user"]
    if user_msg:
        files_json = json.dumps([f.model_dump() for f in uploaded_files], ensure_ascii=False) if uploaded_files else None
        session.add(Conversation(
            user_id=user.id, role="user",
            content=user_msg[-1].content,
            files=files_json,
        ))
        await session.commit()

    final_data, total_prompt, total_completion, tool_history = await _chat_loop(
        payload_messages, provider, TOOLS_SCHEMAS
    )

    if final_data is None:
        raise HTTPException(status_code=500, detail="El LLM no pudo completar la solicitud después de múltiples intentos.")

    msg = final_data.get("message", {})
    total_tokens = total_prompt + total_completion

    for th in tool_history:
        if th["role"] == "assistant":
            session.add(Conversation(user_id=user.id, role="assistant", content=th.get("content", ""), tool_calls=json.dumps(th["tool_calls"], ensure_ascii=False), tokens=0))
        elif th["role"] == "tool":
            session.add(Conversation(user_id=user.id, role="tool", content=th.get("content", ""), tool_calls=th.get("tool_name", ""), tokens=0))

    session.add(UsageLog(user_id=user.id, prompt_tokens=total_prompt, completion_tokens=total_completion, total_tokens=total_tokens))
    session.add(Conversation(user_id=user.id, role="assistant", content=msg.get("content", ""), thinking=msg.get("thinking"), tokens=total_tokens))
    await session.commit()

    plan = await session.get(Plan, user.plan_id)
    usage = await _get_monthly_usage(session, user.id, plan)

    history = []
    for th in tool_history:
        if th["role"] == "assistant":
            history.append(ChatMessageOutput(role="assistant", content=th.get("content", ""), thinking=th.get("thinking"), tool_calls=_normalize_tool_calls(th.get("tool_calls"))))
        elif th["role"] == "tool":
            history.append(HistoryEntry(role="tool", content=th.get("content", ""), tool_name=th.get("tool_name")))

    return ChatResponse(
        message=ChatMessageOutput(
            role="assistant",
            content=msg.get("content", ""),
            thinking=msg.get("thinking"),
            tool_calls=_normalize_tool_calls(msg.get("tool_calls")),
        ),
        files=uploaded_files,
        history=history,
        usage=UsageOutput(**usage),
    )
