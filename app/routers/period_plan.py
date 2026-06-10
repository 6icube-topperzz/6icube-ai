from fastapi import APIRouter
from pydantic import BaseModel
from app.services.period_plan_service import generate_period_plan
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/period-plan", tags=["Period Plan"])


class PeriodPlanRequest(BaseModel):
    teacher_id: str = ""
    chapter_code: str
    period_count: int = 5
    minutes_per_period: int = 45
    grade_level: int
    board_code: str = "CBSE"


@router.post("/generate")
async def generate(req: PeriodPlanRequest):
    llm = get_llm_provider()
    return await generate_period_plan(
        req.teacher_id, req.chapter_code, req.period_count,
        req.minutes_per_period, req.grade_level, req.board_code, llm
    )
