from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime
from typing import Optional, List

class Plan(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: Optional[str] = Field(default=None)
    monthly_price: float
    included_tokens: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    users: List["User"] = Relationship(back_populates="plan")

    def __repr__(self):
        return self.name

    def __str__(self):
        return self.name

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str = Field(index=True)
    phone: Optional[str] = Field(default=None)
    api_key: str = Field(unique=True, index=True)
    plan_id: Optional[int] = Field(default=None, foreign_key="plan.id")
    is_active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)
    plan: Optional["Plan"] = Relationship(back_populates="users", sa_relationship_kwargs={"lazy": "selectin"})

class Provider(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    endpoint_url: str
    api_key: str
    default_model: str = "deepseek-v4-pro"
    context_length: int = 4096
    vision: bool = False
    priority: int = 0
    active: bool = True
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Conversation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    role: str
    content: str
    thinking: Optional[str] = Field(default=None)
    tool_calls: Optional[str] = Field(default=None)
    files: Optional[str] = Field(default=None)
    tokens: Optional[int] = Field(default=None)
    created_at: datetime = Field(default_factory=datetime.utcnow)

class UsageLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)

class File(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    original_name: str
    stored_name: str
    mime_type: str
    size: int
    created_at: datetime = Field(default_factory=datetime.utcnow)

class GlobalConfig(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    system_prompt: str = "Eres un asistente útil y amigable. Responde siempre en español."
    temperature: float = 0.7
    stream: bool = False
