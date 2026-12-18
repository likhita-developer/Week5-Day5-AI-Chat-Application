from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app import models
from app.auth import verify_api_key
from app.routes import router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI Chat Application",
    description="Backend with PostgreSQL and API key authentication",
    version="1.0.0"
)

# Allow frontend applications to access the backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500",
        "http://127.0.0.1:3000",
        "http://localhost:3000"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/", dependencies=[Depends(verify_api_key)])
def home():
    return {
        "message": "AI Chat Application Backend is running"
    }


@app.get("/health", dependencies=[Depends(verify_api_key)])
def health():
    return {
        "status": "healthy"
    }