"""RecallAI API. Run from the repo root:  uvicorn backend.app.main:app --reload"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, SessionLocal, engine
from .routers import auth, learning
from .seed import seed_content


@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed_content(db)
    yield


app = FastAPI(title="RecallAI - Personalized Spaced Repetition API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(","),
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(learning.router)


@app.get("/health", tags=["meta"])
def health():
    from .memory_service import PREDICTOR
    return {"status": "ok", "model_theta": PREDICTOR.theta.tolist(), "tau": PREDICTOR.tau}
