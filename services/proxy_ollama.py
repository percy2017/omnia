import os
import uuid
import time
import json
from typing import AsyncIterator
import httpx
from models import Provider
from schemas import ChatCompletionRequest

async def proxy_ollama_stream(provider: Provider, payload: ChatCompletionRequest) -> AsyncIterator[dict]:
    """
    Redirige solicitud de chat a Ollama Cloud con streaming NDJSON.
    Traduce el formato nativo de Ollama al SSE estandarizado de Omnia (OpenAI-like).
    Soporta: chat normal, thinking, tool_calls.
    """
    api_key = os.getenv(provider.key_env)
    if not api_key:
        raise RuntimeError(f"Missing API key env var: {provider.key_env}")

    base_url = provider.endpoint or os.getenv("OLLAMA_BASE_URL", "https://ollama.com/api")
    model = provider.default_model or "deepseek-v4-pro"

    # Normalizar mensajes al formato Ollama
    ollama_messages = []
    for m in payload.messages:
        msg = {"role": m.role}
        if m.content is not None:
            msg["content"] = m.content
        if m.tool_calls is not None:
            # Ollama espera tool_calls en message.tool_calls con formato especifico
            msg["tool_calls"] = m.tool_calls
        ollama_messages.append(msg)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": model,
        "messages": ollama_messages,
        "stream": True,
    }
    if payload.temperature is not None:
        body["options"] = body.get("options", {}) | {"temperature": payload.temperature}
    if payload.max_tokens is not None:
        body["options"] = body.get("options", {}) | {"num_predict": payload.max_tokens}
    if payload.tools is not None:
        # Traducir tools al formato Ollama
        ollama_tools = []
        for t in payload.tools:
            ollama_tools.append({
                "type": "function",
                "function": {
                    "name": t.function.name,
                    "description": t.function.description,
                    "parameters": t.function.parameters,
                }
            })
        body["tools"] = ollama_tools

    request_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
    created = int(time.time())
    input_tokens = 0
    output_tokens = 0

    async with httpx.AsyncClient() as client:
        async with client.stream(
            "POST",
            f"{base_url}/chat",
            headers=headers,
            json=body,
            timeout=300,
        ) as response:
            response.raise_for_status()

            accumulated_content = ""
            accumulated_thinking = ""
            accumulated_tool_calls = []
            tool_call_buffer = {}  # buffer para reconstruir tool_calls de chunks parciales

            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue

                msg = data.get("message", {})
                done = data.get("done", False)

                # Extraer datos del chunk de Ollama
                content_piece = msg.get("content", "") or ""
                thinking_piece = msg.get("thinking", "") or ""
                tool_calls_piece = msg.get("tool_calls", None)

                # Construir delta estandarizado
                delta = {}

                if thinking_piece:
                    accumulated_thinking += thinking_piece
                    delta["thinking"] = thinking_piece

                if content_piece:
                    accumulated_content += content_piece
                    delta["content"] = content_piece

                if tool_calls_piece:
                    # Ollama envia tool_calls completos en un chunk o parcialmente
                    for tc in tool_calls_piece:
                        tc_id = tc.get("id", "")
                        if tc_id not in tool_call_buffer:
                            # Primera vez que vemos este tool_call
                            standardized_tc = {
                                "id": tc_id,
                                "type": "function",
                                "function": {
                                    "name": tc["function"].get("name", ""),
                                    "arguments": json.dumps(tc["function"].get("arguments", {}))
                                }
                            }
                            accumulated_tool_calls.append(standardized_tc)
                            delta.setdefault("tool_calls", []).append(standardized_tc)
                        else:
                            # Actualizar argumentos si es necesario (caso parcial)
                            pass

                # Emitir chunk si hay contenido relevante
                if delta:
                    if not any(k in delta for k in ("content", "thinking", "tool_calls")):
                        continue
                    yield {
                        "id": request_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": "omnia-v1",
                        "choices": [{
                            "index": 0,
                            "delta": delta,
                            "finish_reason": None,
                        }],
                        "provider": provider.name,
                    }

                # Chunk final
                if done:
                    input_tokens = data.get("prompt_eval_count", 0)
                    output_tokens = data.get("eval_count", 0)
                    done_reason = data.get("done_reason", "stop")

                    # Normalizar finish_reason
                    if accumulated_tool_calls:
                        finish_reason = "tool_calls"
                    else:
                        finish_reason = done_reason if done_reason != "stop" else "stop"

                    yield {
                        "id": request_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": "omnia-v1",
                        "choices": [{
                            "index": 0,
                            "delta": {},
                            "finish_reason": finish_reason,
                        }],
                        "usage": {
                            "prompt_tokens": input_tokens,
                            "completion_tokens": output_tokens,
                            "total_tokens": input_tokens + output_tokens,
                        },
                        "provider": provider.name,
                    }
