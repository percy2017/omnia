import os
import uuid
import time
from typing import AsyncIterator
from openai import AsyncOpenAI
from anthropic import AsyncAnthropic
from models import Provider
from schemas import ChatCompletionRequest

async def proxy_openai_stream(provider: Provider, payload: ChatCompletionRequest) -> AsyncIterator[dict]:
    api_key = os.getenv(provider.key_env)
    if not api_key:
        raise RuntimeError(f"Missing API key env var: {provider.key_env}")
    
    client = AsyncOpenAI(api_key=api_key)
    messages = [{"role": m.role, "content": m.content} for m in payload.messages]
    
    extra_params = {}
    if payload.temperature is not None:
        extra_params["temperature"] = payload.temperature
    if payload.max_tokens is not None:
        extra_params["max_tokens"] = payload.max_tokens
    
    try:
        stream = await client.chat.completions.create(
            model="gpt-4o",
            messages=messages,
            stream=True,
            **extra_params,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta
            finish_reason = chunk.choices[0].finish_reason
            usage = getattr(chunk, 'usage', None)
            yield {
                "id": chunk.id,
                "object": "chat.completion.chunk",
                "created": chunk.created,
                "model": "omnia-v1",
                "choices": [{"delta": {"content": delta.content or ""}, "index": 0, "finish_reason": finish_reason}],
                "provider": provider.name,
                "usage": {
                    "input_tokens": usage.prompt_tokens if usage else 0,
                    "output_tokens": usage.completion_tokens if usage else 0,
                } if usage else None,
            }
    except Exception:
        raise
    finally:
        await client.close()

async def proxy_anthropic_stream(provider: Provider, payload: ChatCompletionRequest) -> AsyncIterator[dict]:
    api_key = os.getenv(provider.key_env)
    if not api_key:
        raise RuntimeError(f"Missing API key env var: {provider.key_env}")
    
    client = AsyncAnthropic(api_key=api_key)
    messages = []
    system_msg = None
    for m in payload.messages:
        if m.role == "system":
            system_msg = m.content
        else:
            messages.append({"role": m.role, "content": m.content})
    
    try:
        async with client.messages.stream(
            model="claude-3-5-sonnet-20241022",
            max_tokens=payload.max_tokens or 1024,
            messages=messages,
            system=system_msg,
        ) as stream:
            async for text in stream.text_stream:
                yield {
                    "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                    "object": "chat.completion.chunk",
                    "created": int(time.time()),
                    "model": "omnia-v1",
                    "choices": [{"delta": {"content": text}, "index": 0, "finish_reason": None}],
                    "provider": provider.name,
                    "usage": None,
                }
            message = await stream.get_final_message()
            usage = message.usage if message else None
            input_tokens = usage.input_tokens if usage else 0
            output_tokens = usage.output_tokens if usage else 0
            yield {
                "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": "omnia-v1",
                "choices": [{"delta": {}, "index": 0, "finish_reason": "stop"}],
                "provider": provider.name,
                "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
            }
    except Exception:
        raise
    finally:
        await client.close()

def choose_proxy(provider: Provider):
    name = provider.name.lower()
    if name == "openai":
        return proxy_openai_stream
    elif name == "anthropic":
        return proxy_anthropic_stream
    elif name == "ollama":
        from services.proxy_ollama import proxy_ollama_stream
        return proxy_ollama_stream
    return None
