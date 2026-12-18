from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class SessionResponse(BaseModel):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageCreate(BaseModel):
    role: str = Field(min_length=1, max_length=20)
    content: str = Field(min_length=1)
    tokens: int = Field(default=0, ge=0)


class MessageResponse(BaseModel):
    id: int
    session_id: int
    role: str
    content: str
    tokens: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessagesResponse(BaseModel):
    session_id: int
    messages: list[MessageResponse]