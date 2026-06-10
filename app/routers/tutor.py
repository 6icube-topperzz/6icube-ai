import uuid
from fastapi import APIRouter, UploadFile, File, Form
from fastapi.responses import Response
from pydantic import BaseModel
from app.services.tutor_service import get_tutor_response, get_tutor_voice_response
from app.providers.groq_adapter import get_llm_provider
from app.db.redis_client import set_session, delete_session
from app.config import get_settings

router = APIRouter(prefix="/tutor", tags=["Tutor"])


class TutorRequest(BaseModel):
    student_id: str
    concept_id: str
    mode_id: int = 2
    student_message: str
    session_id: str
    language: str = "en"


class SessionCreateRequest(BaseModel):
    student_id: str
    concept_id: str
    mode_id: int = 2


@router.post("/session/create")
async def create_session(req: SessionCreateRequest):
    settings = get_settings()
    session_id = str(uuid.uuid4())
    await set_session(session_id, {
        "history": [],
        "student_id": req.student_id,
        "concept_id": req.concept_id,
        "mode_id": req.mode_id
    }, settings.TEXT_SESSION_TTL_SECONDS)
    return {"session_id": session_id}


@router.post("/message")
async def tutor_message(req: TutorRequest):
    llm = get_llm_provider()
    return await get_tutor_response(
        req.student_id, req.concept_id, req.mode_id,
        req.student_message, req.session_id, req.language, llm
    )


@router.delete("/session/{session_id}")
async def end_session(session_id: str):
    await delete_session(session_id)
    return {"status": "session_ended"}


@router.post("/voice")
async def tutor_voice(
    file: UploadFile = File(...),
    student_id: str = Form(""),
    concept_id: str = Form(""),
    mode_id: int = Form(2),
    session_id: str = Form(""),
    language: str = Form("en")
):
    llm = get_llm_provider()
    audio_bytes = await file.read()
    result = await get_tutor_voice_response(
        student_id, concept_id, mode_id,
        audio_bytes, session_id, language, llm
    )
    if result.get("audio_bytes"):
        return Response(
            content=result["audio_bytes"],
            media_type="audio/mpeg",
            headers={
                "X-Transcript": result.get("transcript", ""),
                "X-Turn-Count": str(result.get("turn_count", 1))
            }
        )
    return result
