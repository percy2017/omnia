import json
import os
import secrets
import logging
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
from tools.memory import read_profile, read_memory, _init_profile
from datetime import datetime

log = logging.getLogger("omnia.chat")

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
    system_prompt = system_content or gconfig.system_prompt
    now = datetime.utcnow()
    date_str = now.strftime("%Y-%m-%d %H:%M:%S UTC")
    context_info = (
        f"[Contexto del sistema]\n"
        f"Fecha y hora actual: {date_str}\n"
        f"Usuario: {user.name or user.email} (ID: {user.id})"
    )
    messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "system", "content": context_info})

    # Inject USER.md and MEMORY.md
    user_data = {
        "name": user.name, "email": user.email, "phone": user.phone,
    }
    if user.plan_id:
        plan = await session.get(Plan, user.plan_id)
        if plan:
            user_data["plan_name"] = plan.name
            user_data["plan_tokens"] = plan.included_tokens
    _init_profile(user.id, user_data)

    profile_content = read_profile(user.id)
    if profile_content:
        content = "--- Perfil del Usuario ---\n" + (profile_content or "")
        messages.append({"role": "system", "content": content})

    mem_content = read_memory(user.id)
    if mem_content:
        content = "--- Memoria de Conversaciones ---\n" + (mem_content or "")
        messages.append({"role": "system", "content": content})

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


def _estimate_tokens(messages: list) -> int:
    total = 0
    for m in messages:
        content = m.get("content", "")
        total += int(len(content) / 3.5) + 4
        tool_calls = m.get("tool_calls")
        if tool_calls:
            total += len(json.dumps(tool_calls)) // 3
        tool_name = m.get("tool_name")
        if tool_name:
            total += len(tool_name) // 3
    return total


def _trim_messages(messages: list, max_context: int):
    """Returns (trimmed_messages, removed_summary_text).
    Activation at 80% of context. When activated, cuts down to 40%.
    removed_summary_text is formatted conversation pairs that were removed,
    or empty string if nothing was removed."""
    trigger = int(max_context * 0.8)
    target = int(max_context * 0.4)
    estimated = _estimate_tokens(messages)
    if estimated <= trigger:
        return messages, ""

    # Identify preserved indices: system prompts (first 0-1)
    preserved_indices = {0}
    if len(messages) > 1 and messages[0]["role"] == "system":
        preserved_indices.add(1)

    last_user_idx = None
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            last_user_idx = i
            break
    last_user_tokens = 0
    if last_user_idx is not None:
        last_user_tokens = _estimate_tokens([messages[last_user_idx]])

    # Start with system messages
    system_indices = sorted(i for i in preserved_indices if i != last_user_idx)
    trimmed = [messages[i] for i in system_indices]
    trimmed_tokens = _estimate_tokens(trimmed)

    # Budget: fit within 40%, reserving room for last user message
    budget = target - last_user_tokens

    # Group non-preserved messages into conversation pairs
    pairs = []
    current_pair = []
    for i, m in enumerate(messages):
        if i in preserved_indices or i == last_user_idx:
            if current_pair:
                pairs.append(current_pair)
                current_pair = []
            continue
        if m["role"] == "user" and current_pair:
            pairs.append(current_pair)
            current_pair = []
        current_pair.append(m)
    if current_pair:
        pairs.append(current_pair)

    # Iterate pairs from NEWEST to OLDEST, keep as many as fit in budget (40%)
    removed_pairs = []
    for pair in reversed(pairs):
        pair_tokens = _estimate_tokens(pair)
        if trimmed_tokens + pair_tokens <= budget:
            trimmed.extend(pair)
            trimmed_tokens += pair_tokens
        else:
            removed_pairs.append(pair)

    # Append last user message at the end
    if last_user_idx is not None:
        trimmed.append(messages[last_user_idx])

    # Build summary text from removed pairs
    removed_pairs.reverse()
    removed_text = ""
    if removed_pairs:
        lines = []
        for pair in removed_pairs:
            for m in pair:
                role = m["role"]
                content = m.get("content", "")
                if content:
                    lines.append(f"[{role}]: {content[:500]}")
                if m.get("tool_calls"):
                    for tc in m["tool_calls"]:
                        fn = tc.get("function", {}).get("name", "")
                        lines.append(f"[assistant llamó a tool: {fn}]")
                if m.get("tool_name"):
                    lines.append(f"[tool result from: {m['tool_name']}]")
        removed_text = "\n".join(lines)

    return trimmed, removed_text


async def _chat_loop(messages: list, provider: Provider, tools_schemas: list, tool_context: dict = None):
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

            log.info("tool_call name=%s args=%s", func_name, json.dumps(args, ensure_ascii=False)[:500])
            result = await execute_tool(func_name, args, context=tool_context)
            is_error = "error" in result
            log.info("tool_result name=%s success=%s content_len=%d",
                     func_name, not is_error, len(json.dumps(result, ensure_ascii=False)))
            if is_error:
                log.warning("tool_error name=%s error=%s", func_name, result.get("error", ""))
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

    log.info("user=%s plan=%s provider=%s messages=%d", user.email, plan.name, provider.name, len(request.messages))
    if request.messages:
        last = request.messages[-1]
        log.info("last_msg role=%s content_len=%d has_images=%s has_files=%s",
                 last.role, len(last.content),
                 bool(last.images), bool(last.files))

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

    payload_messages, removed_text = _trim_messages(payload_messages, provider.context_length)

    # If conversations were trimmed, generate a summary and save to MEMORY.md
    if removed_text:
        log.info("context_trimmed: generating summary for user=%s (est=%d chars removed)", user.email, len(removed_text))
        try:
            summary_messages = [
                {"role": "system", "content": "Eres un asistente que resume conversaciones de forma concisa. Extrae solo los puntos clave: decisiones tomadas, datos importantes, preferencias del usuario. Máximo 5 líneas."},
                {"role": "user", "content": f"Resume esta conversación:\n\n{removed_text[:3000]}"},
            ]
            summary_req = ChatRequest(
                messages=[ChatMessageInput(**m) for m in summary_messages],
                temperature=0.3,
            )
            summary_data = await generate(summary_req, provider)
            summary_msg = summary_data.get("message", {})
            summary_content = summary_msg.get("content", "").strip()
            if summary_content:
                from tools.memory import _write_file as _mem_write
                _mem_write(user.id, "MEMORY.md", summary_content)
                log.info("summary_saved to MEMORY.md for user=%s", user.email)
                summary_prompt = summary_data.get("prompt_eval_count", 0)
                summary_completion = summary_data.get("eval_count", 0)
                total_prompt += summary_prompt
                total_completion += summary_completion
                session.add(UsageLog(user_id=user.id, prompt_tokens=summary_prompt, completion_tokens=summary_completion, total_tokens=summary_prompt + summary_completion))
                await session.commit()
        except Exception as e:
            log.warning("summary_generation_failed: %s", str(e))

    user_msg = [m for m in request.messages if m.role == "user"]
    if user_msg:
        files_json = json.dumps([f.model_dump() for f in uploaded_files], ensure_ascii=False) if uploaded_files else None
        session.add(Conversation(
            user_id=user.id, role="user",
            content=user_msg[-1].content,
            files=files_json,
        ))
        await session.commit()

    # Build tool context: user info + integrations (injected without LLM seeing them)
    tool_context = {"memory": {"user_id": user.id}}
    if request.integrations:
        tool_context.update({
            name: creds.model_dump(exclude_none=True, by_alias=False)
            for name, creds in request.integrations.items()
        })
        log.info("integrations provided: %s", list(request.integrations.keys()))

    final_data, total_prompt, total_completion, tool_history = await _chat_loop(
        payload_messages, provider, TOOLS_SCHEMAS, tool_context=tool_context
    )

    if final_data is None:
        raise HTTPException(status_code=500, detail="El LLM no pudo completar la solicitud después de múltiples intentos.")

    msg = final_data.get("message", {})
    total_tokens = total_prompt + total_completion

    for th in tool_history:
        if th["role"] == "assistant":
            session.add(Conversation(
                user_id=user.id, role="assistant",
                content=th.get("content", ""),
                thinking=th.get("thinking"),
                tool_calls=json.dumps(th["tool_calls"], ensure_ascii=False),
                tokens=0
            ))
        elif th["role"] == "tool":
            session.add(Conversation(
                user_id=user.id, role="tool",
                content=th.get("content", ""),
                tool_calls=th.get("tool_name", ""),
                tokens=0
            ))

    session.add(UsageLog(user_id=user.id, prompt_tokens=total_prompt, completion_tokens=total_completion, total_tokens=total_tokens))
    session.add(Conversation(user_id=user.id, role="assistant", content=msg.get("content", ""), thinking=msg.get("thinking"), tokens=total_tokens))
    await session.commit()

    plan = await session.get(Plan, user.plan_id)
    usage = await _get_monthly_usage(session, user.id, plan)

    history = []
    for th in tool_history:
        if th["role"] == "assistant":
            history.append(HistoryEntry(role="assistant", content=th.get("content", ""), thinking=th.get("thinking"), tool_calls=_normalize_tool_calls(th.get("tool_calls"))))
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
