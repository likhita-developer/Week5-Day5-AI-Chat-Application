from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from typing import Optional
import os
import asyncio
import secrets
import uuid

# Load environment variables
load_dotenv()

app = FastAPI(title="AI Chat Application")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# API key from .env
API_KEY = os.getenv("API_KEY_USER1", "likhita-demo-key")

# Store chat sessions
sessions = {}


# Request model
class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=2000)


# API key verification
def verify_api_key(x_api_key: Optional[str]):
    if not x_api_key:
        raise HTTPException(
            status_code=401,
            detail="API key missing"
        )

    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(
            status_code=403,
            detail="Invalid API key"
        )


# Health check
@app.get("/health")
def health():
    return {"status": "healthy"}


# Get all sessions
@app.get("/sessions")
def get_sessions(x_api_key: Optional[str] = Header(None)):
    verify_api_key(x_api_key)

    return {
        "sessions": [
            {"session_id": session_id}
            for session_id in sessions
        ]
    }


# Get messages from one session
@app.get("/sessions/{session_id}")
def get_session(
    session_id: str,
    x_api_key: Optional[str] = Header(None)
):
    verify_api_key(x_api_key)

    if session_id not in sessions:
        raise HTTPException(
            status_code=404,
            detail="Session not found"
        )

    return {
        "session_id": session_id,
        "messages": sessions[session_id]
    }


# Streaming chat endpoint
@app.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    x_api_key: Optional[str] = Header(None)
):
    # Verify API key
    verify_api_key(x_api_key)

    # Test rate-limit error
    if request.message.lower() == "test rate limit":
        raise HTTPException(
            status_code=429,
            detail="Rate limit reached. Please wait and try again."
        )

    # Create or reuse session
    session_id = request.session_id or str(uuid.uuid4())

    if session_id not in sessions:
        sessions[session_id] = []

    # Save user message
    sessions[session_id].append({
        "role": "user",
        "content": request.message
    })

    # Generate demo response progressively
    async def generate():
        answer = (
            f"You asked: {request.message}. "
            "This is a demo streaming response from your AI Chat Application."
        )

        for word in answer.split(" "):
            yield word + " "
            await asyncio.sleep(0.15)

        # Save assistant response
        sessions[session_id].append({
            "role": "assistant",
            "content": answer
        })

    return StreamingResponse(
        generate(),
        media_type="text/plain",
        headers={
            "X-Session-ID": session_id
        }
    )