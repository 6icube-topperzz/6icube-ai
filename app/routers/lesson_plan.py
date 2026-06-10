from fastapi import APIRouter
from pydantic import BaseModel
from app.services.lesson_plan_service import generate_lesson_plan, differentiate_lesson
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/lesson-plan", tags=["Lesson Plan"])


class LessonPlanRequest(BaseModel):
    teacher_id: str = ""
    chapter_code: str
    grade_level: int
    duration_minutes: int = 45
    board_code: str = "CBSE"


class DifferentiateRequest(BaseModel):
    concept: str
    grade_level: int
    advanced_count: int = 5
    struggling_count: int = 8


@router.post("/generate")
async def generate(req: LessonPlanRequest):
    llm = get_llm_provider()
    return await generate_lesson_plan(
        req.teacher_id, req.chapter_code, req.grade_level,
        req.duration_minutes, req.board_code, llm
    )


@router.post("/differentiate")
async def differentiate(req: DifferentiateRequest):
    llm = get_llm_provider()
    return await differentiate_lesson(
        req.concept, req.grade_level,
        req.advanced_count, req.struggling_count, llm
    )
