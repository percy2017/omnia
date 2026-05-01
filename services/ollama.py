import json
import httpx
from typing import AsyncIterator, Dict, Any
from fastapi import HTTPException
from db.schemas import ChatRequest
from db.models import Provider


async def _call_ollama_stream(url: str, headers: dict, body: dict):
    async with httpx.AsyncClient() as client:
        try:
            async with client.stream("POST", url, headers=headers, json=body, timeout=300) as resp:
                if resp.status_code == 413:
                    raise HTTPException(status_code=413, detail="El historial de la conversación es demasiado largo para el modelo seleccionado.")
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="El LLM no respondió a tiempo. Intenta de nuevo.")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 413:
                raise HTTPException(status_code=413, detail="El historial de la conversación es demasiado largo para el modelo seleccionado.")
            raise HTTPException(status_code=502, detail=f"Error del proveedor LLM. El equipo está trabajando en ello. (Código: {e.response.status_code})")
        except httpx.RequestError:
            raise HTTPException(status_code=502, detail="No se pudo conectar con el proveedor LLM. Verifica la conexión.")
        except Exception:
            raise HTTPException(status_code=500, detail="Error interno del servicio LLM.")


async def _call_ollama_sync(url: str, headers: dict, body: dict) -> Dict[str, Any]:
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(url, headers=headers, json=body, timeout=300)
            if resp.status_code == 413:
                raise HTTPException(status_code=413, detail="El historial de la conversación es demasiado largo para el modelo seleccionado.")
            resp.raise_for_status()
            return resp.json()
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="El LLM no respondió a tiempo. Intenta de nuevo.")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 413:
                raise HTTPException(status_code=413, detail="El historial de la conversación es demasiado largo para el modelo seleccionado.")
            raise HTTPException(status_code=502, detail=f"Error del proveedor LLM. El equipo está trabajando en ello. (Código: {e.response.status_code})")
        except httpx.RequestError:
            raise HTTPException(status_code=502, detail="No se pudo conectar con el proveedor LLM. Verifica la conexión.")
        except Exception:
            raise HTTPException(status_code=500, detail="Error interno del servicio LLM.")


def _build_body(request: ChatRequest, provider: Provider, stream: bool) -> dict:
    raw_messages = []
    for m in request.messages:
        msg = {"role": m.role, "content": m.content}
        if m.tool_calls:
            msg["tool_calls"] = m.tool_calls
        if m.tool_name:
            msg["tool_name"] = m.tool_name
        if m.images:
            msg["images"] = m.images
        raw_messages.append(msg)

    body = {
        "model": provider.default_model,
        "messages": raw_messages,
        "stream": stream,
    }
    if request.temperature is not None:
        body["options"] = body.get("options", {}) | {"temperature": request.temperature}
    if request.max_tokens is not None:
        body["options"] = body.get("options", {}) | {"num_predict": request.max_tokens}
    if request.tools is not None and len(request.tools) > 0:
        body["tools"] = request.tools
    return body


async def generate(request: ChatRequest, provider: Provider) -> Dict[str, Any]:
    api_key = provider.api_key
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = _build_body(request, provider, stream=False)
    return await _call_ollama_sync(f"{provider.endpoint_url}/chat", headers, body)


async def generate_stream(request: ChatRequest, provider: Provider) -> AsyncIterator[Dict[str, Any]]:
    api_key = provider.api_key
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    body = _build_body(request, provider, stream=True)
    async for chunk in _call_ollama_stream(f"{provider.endpoint_url}/chat", headers, body):
        yield chunk