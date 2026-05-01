from pydantic import BaseModel
from typing import List, Optional, Literal, Any, Dict


class FileInput(BaseModel):
    name: str
    data: str
    type: str

class FileOutput(BaseModel):
    id: int
    name: str
    url: str
    type: str
    size: int

class ChatMessageInput(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    images: Optional[List[str]] = None
    files: Optional[List[FileInput]] = None
    tool_calls: Optional[List[Dict]] = None
    tool_name: Optional[str] = None

class ChatRequest(BaseModel):
    messages: List[ChatMessageInput]
    stream: bool = False
    temperature: Optional[float] = 0.7
    max_tokens: Optional[int] = None
    tools: Optional[List[Dict]] = None


class ChatMessageOutput(BaseModel):
    role: Literal["assistant"]
    content: str
    thinking: Optional[str] = None
    tool_calls: Optional[List[Dict]] = None

class HistoryEntry(BaseModel):
    role: str
    content: str
    thinking: Optional[str] = None
    tool_calls: Optional[List[Dict]] = None
    tool_name: Optional[str] = None

class UsageOutput(BaseModel):
    monthly_tokens: int
    monthly_requests: int
    tokens_remaining: int

class ChatResponse(BaseModel):
    message: ChatMessageOutput
    files: List[FileOutput] = []
    history: List[HistoryEntry] = []
    usage: UsageOutput
