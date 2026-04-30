from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import GlobalConfig

router = APIRouter(tags=["Admin - Config"])

@router.get("/global-config")
async def get_global_config(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(GlobalConfig).limit(1))
    config = result.scalar_one_or_none()
    if not config:
        config = GlobalConfig(system_prompt="Eres un asistente útil y amigable. Responde siempre en español.", temperature=0.7, stream=False)
        session.add(config)
        await session.commit()
        await session.refresh(config)
    return {"system_prompt": config.system_prompt, "temperature": config.temperature, "stream": config.stream}

@router.put("/global-config")
async def update_global_config(data: dict, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(GlobalConfig).limit(1))
    config = result.scalar_one_or_none()
    if not config:
        config = GlobalConfig()
        session.add(config)
    if "system_prompt" in data: config.system_prompt = data["system_prompt"]
    if "temperature" in data: config.temperature = data["temperature"]
    if "stream" in data: config.stream = data["stream"]
    await session.commit()
    await session.refresh(config)
    return {"detail": "Configuración guardada"}
