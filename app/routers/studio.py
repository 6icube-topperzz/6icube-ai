from fastapi import APIRouter
from pydantic import BaseModel
from app.services.studio_service import (
    generate_lesson_video_script,
    generate_story,
    generate_slide_content,
    generate_concept_map
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/studio", tags=["Studio"])


class LessonVideoRequest(BaseModel):
    chapter_code: str
    grade_level: int
    duration_minutes: int = 5
    language: str = "en"
    creator_id: str = ""


class StoryRequest(BaseModel):
    character_hint: str = ""
    concept: str
    grade_level: int = 9
    domain: str = "science"
    language: str = "en"
    creator_id: str = ""


class SlideContentRequest(BaseModel):
    topic: str
    grade_level: int = 9
    slide_count: int = 10
    language: str = "en"
    creator_id: str = ""


class ConceptMapRequest(BaseModel):
    concept: str
    grade_level: int = 9
    depth: int = 2
    creator_id: str = ""


@router.post("/lesson-video-script")
async def lesson_video_script(req: LessonVideoRequest):
    llm = get_llm_provider()
    return await generate_lesson_video_script(
        req.chapter_code, req.grade_level, req.duration_minutes,
        req.language, req.creator_id, llm
    )


@router.post("/story-generate")
async def story_generate(req: StoryRequest):
    llm = get_llm_provider()
    return await generate_story(
        req.character_hint, req.concept, req.grade_level,
        req.domain, req.language, req.creator_id, llm
    )


@router.post("/slide-content")
async def slide_content(req: SlideContentRequest):
    llm = get_llm_provider()
    return await generate_slide_content(
        req.topic, req.grade_level, req.slide_count,
        req.language, req.creator_id, llm
    )


@router.post("/concept-map")
async def concept_map(req: ConceptMapRequest):
    llm = get_llm_provider()
    return await generate_concept_map(
        req.concept, req.grade_level, req.depth,
        req.creator_id, llm
    )
