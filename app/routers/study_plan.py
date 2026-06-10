from fastapi import APIRouter
from pydantic import BaseModel
from app.services.study_plan_service import generate_study_plan, rebalance_study_plan, generate_exam_countdown
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/study-plan", tags=["Study Plan"])


class PlanRequest(BaseModel):
    student_id: str


class RebalanceRequest(BaseModel):
    student_id: str


class ExamCountdownRequest(BaseModel):
    student_id: str


@router.post("/generate")
async def generate_plan(req: PlanRequest):
    llm = get_llm_provider()
    return await generate_study_plan(req.student_id, llm)


@router.post("/rebalance")
async def rebalance(req: RebalanceRequest):
    llm = get_llm_provider()
    return await rebalance_study_plan(req.student_id, llm)


@router.post("/exam-countdown")
async def exam_countdown(req: ExamCountdownRequest):
    llm = get_llm_provider()
    return await generate_exam_countdown(req.student_id, llm)
