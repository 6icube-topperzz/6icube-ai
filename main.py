from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.client import get_db_pool
from app.routers import (
    dcaero, cmi, tutor, study_plan, voice, docs,
    lesson_plan, period_plan, assessment, parent, institution,
    studio, creator, discovery, specialist
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await get_db_pool()
    except Exception as e:
        print(f"DB pool skipped: {e}")
    yield
    from app.db.client import _pool
    if _pool:
        await _pool.close()


settings = get_settings()

app = FastAPI(
    title="6icube-ai",
    description="AI intelligence service · All 13 ZZ apps",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "6icube-ai",
        "port": settings.PORT,
        "model": f"groq/{settings.GROQ_MODEL}",
        "voice": "sarvam",
        "translation": "ai4bharat"
    }


app.include_router(dcaero.router)
app.include_router(cmi.router)
app.include_router(tutor.router)
app.include_router(study_plan.router)
app.include_router(voice.router)
app.include_router(docs.router)
app.include_router(lesson_plan.router)
app.include_router(period_plan.router)
app.include_router(assessment.router)
app.include_router(parent.router)
app.include_router(institution.router)
app.include_router(studio.router)
app.include_router(creator.router)
app.include_router(discovery.router)
app.include_router(specialist.router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
