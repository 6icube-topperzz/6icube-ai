from fastapi import APIRouter, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel
from app.services.voice_service import stt_transcribe, tts_synthesize, translate_text

router = APIRouter(prefix="/voice", tags=["Voice"])


class TTSRequest(BaseModel):
    text: str
    language: str = "en"
    voice_type: str = "neutral"
    speed: float = 1.0


class TranslateRequest(BaseModel):
    text: str
    source_language: str = "en"
    target_language: str = "hi"


@router.post("/stt")
async def transcribe(file: UploadFile = File(...), language: str = "en"):
    audio_bytes = await file.read()
    return await stt_transcribe(audio_bytes, language)


@router.post("/tts")
async def synthesize(req: TTSRequest):
    audio_bytes = await tts_synthesize(req.text, req.language, req.voice_type, req.speed)
    return Response(content=audio_bytes, media_type="audio/mpeg")


@router.post("/translate")
async def translate(req: TranslateRequest):
    translated = await translate_text(req.text, req.source_language, req.target_language)
    return {"translated_text": translated, "target_language": req.target_language}
