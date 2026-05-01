from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from db.database import get_session
from db.models import User, File

router = APIRouter(tags=["Admin - Files"])

@router.get("/files/{user_id}")
async def get_admin_files(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    result = await session.execute(select(File).where(File.user_id == user_id).order_by(File.created_at.desc()))
    files = result.scalars().all()
    return {
        "files": [
            {
                "id": f.id,
                "name": f.original_name,
                "stored_name": f.stored_name,
                "url": f"/uploads/{user_id}/{f.stored_name}",
                "type": f.mime_type,
                "size": f.size,
                "created_at": f.created_at,
            }
            for f in files
        ]
    }
