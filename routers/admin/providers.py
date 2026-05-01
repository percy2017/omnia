from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import Provider
from pydantic import BaseModel
from typing import Optional
import httpx, asyncio

router = APIRouter(tags=["Admin - Providers"])

class ProviderCreate(BaseModel):
    name: str
    endpoint_url: str
    api_key: str
    default_model: str
    priority: int = 0
    active: bool = True
    vision: bool = False

class ProviderUpdate(BaseModel):
    name: Optional[str] = None
    endpoint_url: Optional[str] = None
    api_key: Optional[str] = None
    default_model: Optional[str] = None
    priority: Optional[int] = None
    active: Optional[bool] = None
    vision: Optional[bool] = None

@router.post("/providers")
async def create_provider(data: ProviderCreate, session: AsyncSession = Depends(get_session)):
    provider = Provider(**data.dict())
    session.add(provider)
    await session.commit()
    await session.refresh(provider)
    return provider

@router.get("/providers")
async def list_providers(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Provider).order_by(Provider.priority, Provider.created_at.desc()))
    return result.scalars().all()

@router.get("/providers/{provider_id}")
async def get_provider(provider_id: int, session: AsyncSession = Depends(get_session)):
    provider = await session.get(Provider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    return provider

@router.put("/providers/{provider_id}")
async def update_provider(provider_id: int, data: ProviderUpdate, session: AsyncSession = Depends(get_session)):
    provider = await session.get(Provider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    for field in ("name", "endpoint_url", "api_key", "default_model", "vision", "priority", "active"):
        value = getattr(data, field, None)
        if value is not None:
            setattr(provider, field, value)
    await session.commit()
    await session.refresh(provider)
    return provider

@router.patch("/providers/{provider_id}/toggle")
async def toggle_provider(provider_id: int, session: AsyncSession = Depends(get_session)):
    provider = await session.get(Provider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    provider.active = not provider.active
    await session.commit()
    await session.refresh(provider)
    return {"id": provider.id, "active": provider.active}

@router.delete("/providers/{provider_id}")
async def delete_provider(provider_id: int, session: AsyncSession = Depends(get_session)):
    provider = await session.get(Provider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    await session.delete(provider)
    await session.commit()
    return {"detail": "Provider deleted"}

@router.get("/providers/{provider_id}/ollama-models")
async def get_ollama_models(provider_id: int, session: AsyncSession = Depends(get_session)):
    provider = await session.get(Provider, provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    base_url = provider.endpoint_url.rstrip("/api").rstrip("/")
    api_key = provider.api_key
    if not api_key:
        raise HTTPException(status_code=502, detail="API key not configured")
    async with httpx.AsyncClient() as client:
        try:
            tags_resp = await client.get(f"{base_url}/api/tags", headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
            tags_resp.raise_for_status()
            model_names = [m["name"] for m in tags_resp.json().get("models", [])]
            async def get_detail(name):
                try:
                    r = await client.post(f"{base_url}/api/show", json={"model": name}, headers={"Authorization": f"Bearer {api_key}"}, timeout=15)
                    if r.status_code == 200:
                        d = r.json()
                        caps = d.get("capabilities", [])
                        info = d.get("model_info", {})
                        ctx = (info.get("deepseek4.context_length") or info.get("llama.context_length") or info.get("qwen2.context_length") or info.get("gemma3.context_length") or info.get("glm4.context_length") or info.get("kimi-k2.context_length") or info.get("deepseek2.context_length") or info.get("qwen3vlmoe.context_length") or info.get("ministral.context_length") or info.get("nemotron.context_length") or None)
                        return {"name": name, "vision": "vision" in caps, "tools": "tools" in caps, "thinking": "thinking" in caps, "context": ctx, "params": d.get("details", {}).get("parameter_size", "")}
                except Exception:
                    pass
                return {"name": name, "vision": False, "tools": False, "thinking": False, "context": None, "params": ""}
            models = sorted(await asyncio.gather(*[get_detail(n) for n in model_names]), key=lambda m: m["name"])
            return {"models": models, "current": provider.default_model}
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Failed to fetch models: {str(e)}")
