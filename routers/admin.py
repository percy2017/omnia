from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from database import get_session
from models import User, Plan, UsageLog, Provider
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
import secrets, os, httpx, asyncio

router = APIRouter(prefix="/api/admin", include_in_schema=False)

# ---------- Schemas ----------

class UserCreate(BaseModel):
    name: str
    email: str
    plan_id: Optional[int] = None

class PlanCreate(BaseModel):
    name: str
    monthly_price: float
    included_tokens: int

class PlanUpdate(BaseModel):
    name: Optional[str] = None
    monthly_price: Optional[float] = None
    included_tokens: Optional[int] = None

class ProviderCreate(BaseModel):
    name: str
    endpoint_url: str
    api_key: str
    default_model: str
    priority: int = 0
    active: bool = True

class ProviderUpdate(BaseModel):
    name: Optional[str] = None
    endpoint_url: Optional[str] = None
    api_key: Optional[str] = None
    default_model: Optional[str] = None
    priority: Optional[int] = None
    active: Optional[bool] = None

class PlanAssign(BaseModel):
    plan_id: int

class UserUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    plan_id: Optional[int] = None


# ---------- Users ----------

@router.post("/users")
async def create_user(data: UserCreate, session: AsyncSession = Depends(get_session)):
    """Crea usuario con API key generada automaticamente."""
    api_key = "sk-omnia-" + secrets.token_urlsafe(32)
    user = User(
        name=data.name,
        email=data.email,
        api_key=api_key,
        plan_id=data.plan_id,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "api_key": user.api_key,
        "plan_id": user.plan_id,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }

@router.get("/users")
async def list_users(session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(User, Plan)
        .outerjoin(Plan, User.plan_id == Plan.id)
        .order_by(User.created_at.desc())
    )
    users = []
    for user, plan in result.all():
        # Calcular uso del mes
        start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        usage_result = await session.execute(
            select(func.sum(UsageLog.total_tokens)).where(
                UsageLog.user_id == user.id,
                UsageLog.created_at >= start_of_month,
            )
        )
        monthly_tokens = usage_result.scalar() or 0
        
        users.append({
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "api_key": user.api_key,
            "is_active": user.is_active,
            "plan": {
                "id": plan.id,
                "name": plan.name,
                "monthly_price": plan.monthly_price,
                "included_tokens": plan.included_tokens,
            } if plan else None,
            "monthly_tokens": monthly_tokens,
            "tokens_remaining": max(0, plan.included_tokens - monthly_tokens) if plan else 0,
            "created_at": user.created_at,
        })
    return users

@router.get("/users/{user_id}")
async def get_user(user_id: int, session: AsyncSession = Depends(get_session)):
    result = await session.execute(
        select(User, Plan).outerjoin(Plan, User.plan_id == Plan.id).where(User.id == user_id)
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    user, plan = row
    
    # Uso del mes
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    usage_result = await session.execute(
        select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(
            UsageLog.user_id == user_id,
            UsageLog.created_at >= start_of_month,
        )
    )
    monthly_tokens, monthly_requests = usage_result.first() or (0, 0)
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0
    
    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "api_key": user.api_key,
            "is_active": user.is_active,
            "created_at": user.created_at,
        },
        "plan": {
            "id": plan.id,
            "name": plan.name,
            "monthly_price": plan.monthly_price,
            "included_tokens": plan.included_tokens,
        } if plan else None,
        "usage": {
            "monthly_tokens": monthly_tokens,
            "monthly_requests": monthly_requests,
            "tokens_remaining": max(0, plan.included_tokens - monthly_tokens) if plan else 0,
        },
    }

@router.put("/users/{user_id}")
async def update_user(user_id: int, data: UserUpdate, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if data.name is not None:
        user.name = data.name
    if data.email is not None:
        user.email = data.email
    if data.plan_id is not None:
        user.plan_id = data.plan_id
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "api_key": user.api_key,
        "plan_id": user.plan_id,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }

@router.patch("/users/{user_id}/status")
async def toggle_user_status(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = not user.is_active
    await session.commit()
    await session.refresh(user)
    return {
        "id": user.id,
        "is_active": user.is_active,
    }

@router.delete("/users/{user_id}")
async def delete_user(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    await session.delete(user)
    await session.commit()
    return {"detail": "User deleted"}

@router.post("/users/{user_id}/plan")
async def assign_plan(user_id: int, data: PlanAssign, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    plan = await session.get(Plan, data.plan_id)
    if not user or not plan:
        raise HTTPException(status_code=404, detail="User or Plan not found")
    user.plan_id = data.plan_id
    await session.commit()
    await session.refresh(user)
    return {"user_id": user_id, "plan_id": data.plan_id, "plan_name": plan.name}


# ---------- Plans ----------

@router.post("/plans")
async def create_plan(data: PlanCreate, session: AsyncSession = Depends(get_session)):
    plan = Plan(**data.dict())
    session.add(plan)
    await session.commit()
    await session.refresh(plan)
    return plan

@router.get("/plans")
async def list_plans(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Plan).order_by(Plan.created_at.desc()))
    return result.scalars().all()

@router.get("/plans/{plan_id}")
async def get_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan

@router.put("/plans/{plan_id}")
async def update_plan(plan_id: int, data: PlanUpdate, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    if data.name is not None:
        plan.name = data.name
    if data.monthly_price is not None:
        plan.monthly_price = data.monthly_price
    if data.included_tokens is not None:
        plan.included_tokens = data.included_tokens
    await session.commit()
    await session.refresh(plan)
    return plan

@router.delete("/plans/{plan_id}")
async def delete_plan(plan_id: int, session: AsyncSession = Depends(get_session)):
    plan = await session.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    await session.delete(plan)
    await session.commit()
    return {"detail": "Plan deleted"}


# ---------- Providers ----------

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
    for field in ("name", "endpoint_url", "api_key", "default_model", "priority", "active"):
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
            tags_resp = await client.get(
                f"{base_url}/api/tags",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=15,
            )
            tags_resp.raise_for_status()
            tags_data = tags_resp.json()
            model_names = [m["name"] for m in tags_data.get("models", [])]

            async def get_detail(name):
                try:
                    r = await client.post(
                        f"{base_url}/api/show",
                        json={"model": name},
                        headers={"Authorization": f"Bearer {api_key}"},
                        timeout=15,
                    )
                    if r.status_code == 200:
                        d = r.json()
                        caps = d.get("capabilities", [])
                        info = d.get("model_info", {})
                        ctx = (
                            info.get("deepseek4.context_length")
                            or info.get("llama.context_length")
                            or info.get("qwen2.context_length")
                            or info.get("gemma3.context_length")
                            or info.get("glm4.context_length")
                            or info.get("kimi-k2.context_length")
                            or info.get("deepseek2.context_length")
                            or info.get("qwen3vlmoe.context_length")
                            or info.get("ministral.context_length")
                            or info.get("nemotron.context_length")
                            or None
                        )
                        return {
                            "name": name,
                            "vision": "vision" in caps,
                            "tools": "tools" in caps,
                            "thinking": "thinking" in caps,
                            "context": ctx,
                            "params": d.get("details", {}).get("parameter_size", ""),
                        }
                except Exception:
                    pass
                return {"name": name, "vision": False, "tools": False, "thinking": False, "context": None, "params": ""}

            models = await asyncio.gather(*[get_detail(n) for n in model_names])
            models.sort(key=lambda m: m["name"])
            return {"models": models, "current": provider.default_model}
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Failed to fetch models: {str(e)}")


# ---------- Usage ----------

@router.get("/usage/{user_id}")
async def get_user_usage(user_id: int, session: AsyncSession = Depends(get_session)):
    from models import Plan
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    plan = await session.get(Plan, user.plan_id) if user.plan_id else None
    plan_tokens = plan.included_tokens if plan else 0

    # Logs recientes
    result = await session.execute(
        select(UsageLog).where(UsageLog.user_id == user_id).order_by(UsageLog.created_at.desc()).limit(50)
    )
    logs = result.scalars().all()
    
    # Totales
    total_usage = await session.execute(
        select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(UsageLog.user_id == user_id)
    )
    total_tokens, total_requests = total_usage.first() or (0, 0)
    
    # Este mes
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_usage = await session.execute(
        select(func.sum(UsageLog.total_tokens), func.count(UsageLog.id)).where(
            UsageLog.user_id == user_id,
            UsageLog.created_at >= start_of_month,
        )
    )
    monthly_tokens, monthly_requests = monthly_usage.first() or (0, 0)
    
    monthly_tokens = monthly_tokens or 0
    monthly_requests = monthly_requests or 0

    return {
        "user_id": user_id,
        "plan_tokens": plan_tokens,
        "tokens_remaining": max(0, plan_tokens - monthly_tokens),
        "total_tokens": total_tokens or 0,
        "total_requests": total_requests or 0,
        "monthly_tokens": monthly_tokens,
        "monthly_requests": monthly_requests,
        "logs": [
            {
                "id": l.id,
                "prompt_tokens": l.prompt_tokens,
                "completion_tokens": l.completion_tokens,
                "total_tokens": l.total_tokens,
                "created_at": l.created_at,
            }
            for l in logs
        ],
    }


# ---------- Conversation ----------

@router.get("/conversation/{user_id}")
async def get_admin_conversation(user_id: int, session: AsyncSession = Depends(get_session)):
    from models import Conversation
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    result = await session.execute(
        select(Conversation)
        .where(Conversation.user_id == user_id)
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


# ---------- Global Config ----------

@router.get("/global-config")
async def get_global_config(session: AsyncSession = Depends(get_session)):
    from models import GlobalConfig
    result = await session.execute(select(GlobalConfig).limit(1))
    config = result.scalar_one_or_none()
    if not config:
        config = GlobalConfig(system_prompt="Eres un asistente útil y amigable. Responde siempre en español.", temperature=0.7, stream=False)
        session.add(config)
        await session.commit()
        await session.refresh(config)
    return {
        "system_prompt": config.system_prompt,
        "temperature": config.temperature,
        "stream": config.stream,
    }

@router.put("/global-config")
async def update_global_config(data: dict, session: AsyncSession = Depends(get_session)):
    from models import GlobalConfig
    result = await session.execute(select(GlobalConfig).limit(1))
    config = result.scalar_one_or_none()
    if not config:
        config = GlobalConfig()
        session.add(config)
    if "system_prompt" in data:
        config.system_prompt = data["system_prompt"]
    if "temperature" in data:
        config.temperature = data["temperature"]
    if "stream" in data:
        config.stream = data["stream"]
    await session.commit()
    await session.refresh(config)
    return {"detail": "Configuración guardada"}


# ---------- Dashboard Stats ----------

@router.get("/stats")
async def get_stats(session: AsyncSession = Depends(get_session)):
    users_count = await session.execute(select(func.count()).select_from(User))
    plans_count = await session.execute(select(func.count()).select_from(Plan))
    usage_count = await session.execute(select(func.count()).select_from(UsageLog))
    total_tokens = await session.execute(select(func.sum(UsageLog.total_tokens)))
    
    return {
        "total_users": users_count.scalar(),
        "total_plans": plans_count.scalar(),
        "total_requests": usage_count.scalar() or 0,
        "total_tokens": total_tokens.scalar() or 0,
    }
