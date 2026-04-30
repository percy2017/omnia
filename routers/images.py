from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from database import get_session
from schemas import ImageGenerationRequest, ImageGenerationResponse, ImageData
from dependencies import require_subscription_quota
import httpx
import time

router = APIRouter()

@router.post("/v1/images/generations")
async def generate_image(
    request: ImageGenerationRequest,
    auth=Depends(require_subscription_quota),
    session: AsyncSession = Depends(get_session),
):
    api_key, user, subscription, plan, used_tokens = auth
    
    # MVP: solo OpenAI para imagenes
    from models import Provider
    from services.router import get_provider_queue
    providers = await get_provider_queue(session, modality="image")
    
    last_error = None
    for provider in providers:
        if provider.name.lower() != "openai":
            continue
        try:
            import os
            openai_key = os.getenv(provider.key_env)
            if not openai_key:
                continue
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={
                        "prompt": request.prompt,
                        "n": request.n,
                        "size": request.size,
                        "model": "dall-e-3",
                    },
                    timeout=120,
                )
                resp.raise_for_status()
                data = resp.json()
                
                # registrar uso simple (1 imagen = 1 unidad aprox, tokens=0)
                from services.billing import log_usage
                await log_usage(
                    session=session,
                    user_id=user.id,
                    api_key_id=api_key.id,
                    provider_id=provider.id,
                    modality="image",
                    model="omnia-image-v1",
                    tokens_input=0,
                    tokens_output=0,
                    cost_usd=0.0,
                )
                
                return ImageGenerationResponse(
                    created=data.get("created", int(time.time())),
                    data=[ImageData(url=d.get("url"), revised_prompt=d.get("revised_prompt")) for d in data.get("data", [])]
                )
        except Exception as e:
            last_error = str(e)
            continue
    
    raise HTTPException(status_code=503, detail=f"No image provider available. Last error: {last_error}")
