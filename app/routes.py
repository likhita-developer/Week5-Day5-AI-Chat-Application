import os
import hashlib

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from google import genai

from app.auth import verify_api_key
from app.database import get_db
from app.models import (
    ChatSession,
    Message,
    RateLimitEvent,
    UsageRecord,
)
from app.schemas import (
    SessionResponse,
    MessagesResponse,
    MessageResponse,
    MessageCreate,
)
from app.memory import load_chat_history
from app.streaming import stream_chat_response


router = APIRouter(
    dependencies=[Depends(verify_api_key)]
)


# --------------------------------------------------
# CREATE SESSION
# --------------------------------------------------

@router.post(
    "/sessions",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED
)
def create_session(
    db: Session = Depends(get_db)
):
    session = ChatSession()

    db.add(session)
    db.commit()
    db.refresh(session)

    return session


# --------------------------------------------------
# CREATE MESSAGE
# --------------------------------------------------

@router.post(
    "/sessions/{session_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED
)
def create_message(
    session_id: int,
    message_data: MessageCreate,
    db: Session = Depends(get_db)
):
    session = db.get(ChatSession, session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    message = Message(
        session_id=session_id,
        role=message_data.role,
        content=message_data.content,
        tokens=message_data.tokens
    )

    db.add(message)
    db.commit()
    db.refresh(message)

    return message


# --------------------------------------------------
# GET SESSION MESSAGES
# --------------------------------------------------

@router.get(
    "/sessions/{session_id}/messages",
    response_model=MessagesResponse
)
def get_session_messages(
    session_id: int,
    db: Session = Depends(get_db)
):
    session = db.get(ChatSession, session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    statement = (
        select(Message)
        .where(Message.session_id == session_id)
        .order_by(Message.created_at, Message.id)
    )

    messages = db.scalars(statement).all()

    return MessagesResponse(
        session_id=session_id,
        messages=[
            MessageResponse.model_validate(message)
            for message in messages
        ]
    )


# --------------------------------------------------
# NORMAL GEMINI CHAT
# --------------------------------------------------

@router.post("/chat")
def chat(
    session_id: int,
    message_data: MessageCreate,
    db: Session = Depends(get_db)
):
    session = db.get(ChatSession, session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash"
    )

    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Gemini API key is not configured"
        )

    user_message = Message(
        session_id=session_id,
        role="user",
        content=message_data.content,
        tokens=message_data.tokens
    )

    db.add(user_message)
    db.commit()

    history = load_chat_history(
        db,
        session_id,
        window_size=10
    )

    contents = []

    for item in history:
        role = (
            "model"
            if item.role in ("assistant", "model")
            else "user"
        )

        contents.append({
            "role": role,
            "parts": [{"text": item.content}]
        })

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model=model_name,
            contents=contents
        )

        answer = response.text

        if not answer:
            raise ValueError(
                "Gemini returned an empty response"
            )

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Gemini request failed. Please try again."
        )

    assistant_message = Message(
        session_id=session_id,
        role="assistant",
        content=answer,
        tokens=0
    )

    db.add(assistant_message)
    db.commit()
    db.refresh(assistant_message)

    return {
        "session_id": session_id,
        "history_messages_loaded": len(history),
        "window_size": 10,
        "answer": answer
    }


# --------------------------------------------------
# DELETE SESSION
# --------------------------------------------------

@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: int,
    db: Session = Depends(get_db)
):
    session = db.get(ChatSession, session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    db.delete(session)
    db.commit()

    return {
        "message": "Session deleted successfully",
        "session_id": session_id
    }


# --------------------------------------------------
# STREAMING CHAT WITH RATE LIMITING
# --------------------------------------------------

@router.post("/sessions/{session_id}/chat")
def streaming_chat(
    session_id: int,
    message_data: MessageCreate,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    session = db.get(ChatSession, session_id)

    if not session:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    gemini_api_key = os.getenv("GEMINI_API_KEY")

    if not gemini_api_key:
        raise HTTPException(
            status_code=503,
            detail="AI service is not configured"
        )

    key_hash = hashlib.sha256(
        api_key.encode()
    ).hexdigest()

    now = datetime.now(timezone.utc)
    one_hour_ago = now - timedelta(hours=1)

    message_count = db.scalar(
        select(func.count(RateLimitEvent.id)).where(
            RateLimitEvent.api_key_hash == key_hash,
            RateLimitEvent.created_at >= one_hour_ago
        )
    ) or 0

    if message_count >= 20:

        oldest_event = db.scalar(
            select(RateLimitEvent.created_at)
            .where(
                RateLimitEvent.api_key_hash == key_hash,
                RateLimitEvent.created_at >= one_hour_ago
            )
            .order_by(
                RateLimitEvent.created_at.asc()
            )
            .limit(1)
        )

        if oldest_event.tzinfo is None:
            oldest_event = oldest_event.replace(
                tzinfo=timezone.utc
            )

        retry_after = max(
            1,
            int(
                (
                    oldest_event
                    + timedelta(hours=1)
                    - now
                ).total_seconds()
            )
        )

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={
                "Retry-After": str(retry_after)
            }
        )

    db.add(
        RateLimitEvent(
            api_key_hash=key_hash,
            created_at=now
        )
    )

    db.add(
        Message(
            session_id=session_id,
            role="user",
            content=message_data.content,
            tokens=message_data.tokens
        )
    )

    db.commit()

    return StreamingResponse(
        stream_chat_response(
            db,
            session_id,
            gemini_api_key,
            key_hash
        ),
        media_type="text/plain"
    )


# --------------------------------------------------
# BONUS: API KEY USAGE
# --------------------------------------------------

@router.get("/usage")
def get_usage(
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key)
):
    key_hash = hashlib.sha256(
        api_key.encode()
    ).hexdigest()

    records = db.scalars(
        select(UsageRecord).where(
            UsageRecord.api_key_hash == key_hash
        ).order_by(UsageRecord.created_at.desc())
    ).all()

    total_prompt_tokens = sum(
        record.prompt_tokens for record in records
    )

    total_completion_tokens = sum(
        record.completion_tokens for record in records
    )

    total_tokens = sum(
        record.total_tokens for record in records
    )

    total_cost = sum(
        record.cost_usd for record in records
    )

    return {
        "api_key_hash": key_hash[:12],
        "model": os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash"
        ),
        "total_requests": len(records),
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 8)
    }