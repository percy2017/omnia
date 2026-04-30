from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from models import Provider
from typing import List
from services.ollama import generate as ollama_generate, generate_stream as ollama_generate_stream
import asyncio

async def get_active_providers(session: AsyncSession) -> List[Provider]:
    """Obtiene proveedores activos ordenados por prioridad."""
    result = await session.execute(
        select(Provider).where(Provider.active == True).order_by(Provider.priority)
    )
    return result.scalars().all()

async def generate_with_best_provider(request, session: AsyncSession):
    providers = await get_active_providers(session)
    if not providers:
        raise RuntimeError("No active providers available")
    for provider in providers:
        try:
            return await ollama_generate(request, provider)
        except Exception as e:
            continue
    raise RuntimeError("All providers failed")

async def generate_stream_with_best_provider(request, session: AsyncSession):
    providers = await get_active_providers(session)
    if not providers:
        raise RuntimeError("No active providers available")
    for provider in providers:
        try:
            async for chunk in ollama_generate_stream(request, provider):
                yield chunk
            return
        except Exception as e:
            continue
    raise RuntimeError("All providers failed")
