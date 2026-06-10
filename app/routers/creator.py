from fastapi import APIRouter
from pydantic import BaseModel
from app.services.creator_service import (
    generate_worksheet,
    generate_content_description,
    suggest_tags,
    canvas_design_feedback,
    generate_creator_voiceover
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/creator", tags=["Creator"])


class WorksheetRequest(BaseModel):
    title: str
    subject: str
    grade_level: int
    chapter_code: str
    question_count: int = 10
    include_answer_key: bool = True
    creator_id: str = ""


class DescriptionRequest(BaseModel):
    title: str
    content_type: str
    subject: str
    grade_level: int
    sample_content: str = ""
    language: str = "en"


class TagsRequest(BaseModel):
    title: str
    description: str = ""
    content_type: str
    subject: str
    grade_level: int


class CanvasFeedbackRequest(BaseModel):
    content_description: str
    content_type: str
    target_grade: int
    design_goals: str = "Clear, engaging, educational"


class VoiceoverRequest(BaseModel):
    text: str
    language: str = "en"
    voice_type: str = "neutral"
    speed: float = 1.0
    creator_id: str = ""
    project_id: str = ""


@router.post("/worksheet-generate")
async def worksheet(req: WorksheetRequest):
    llm = get_llm_provider()
    return await generate_worksheet(
        req.title, req.subject, req.grade_level,
        req.chapter_code, req.question_count,
        req.include_answer_key, req.creator_id, llm
    )


@router.post("/content-description")
async def content_description(req: DescriptionRequest):
    llm = get_llm_provider()
    return await generate_content_description(
        req.title, req.content_type, req.subject,
        req.grade_level, req.sample_content, req.language, llm
    )


@router.post("/tags-suggest")
async def tags_suggest(req: TagsRequest):
    llm = get_llm_provider()
    return await suggest_tags(
        req.title, req.description, req.content_type,
        req.subject, req.grade_level, llm
    )


@router.post("/canvas-feedback")
async def canvas_feedback(req: CanvasFeedbackRequest):
    llm = get_llm_provider()
    return await canvas_design_feedback(
        req.content_description, req.content_type,
        req.target_grade, req.design_goals, llm
    )


@router.post("/voiceover")
async def voiceover(req: VoiceoverRequest):
    return await generate_creator_voiceover(
        req.text, req.language, req.voice_type,
        req.speed, req.creator_id, req.project_id
    )
