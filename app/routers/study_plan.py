from fastapi import APIRouter
from pydantic import BaseModel
from app.services.study_plan_service import generate_study_plan
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/study-plan", tags=["Study Plan"])


class PlanRequest(BaseModel):
    student_id: str


@router.post("/generate")
async def generate_plan(req: PlanRequest):
    llm = get_llm_provider()
    return await generate_study_plan(req.student_id, llm)
