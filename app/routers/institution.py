from fastapi import APIRouter
from pydantic import BaseModel
from app.services.institution_service import (
    analyze_institution_gaps, generate_institution_insight, analyze_class_risk
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/institution", tags=["Institution"])


class InstitutionRequest(BaseModel):
    institution_id: str


@router.post("/gap-analyze")
async def gap_analyze(req: InstitutionRequest):
    return await analyze_institution_gaps(req.institution_id)


@router.post("/insight")
async def insight(req: InstitutionRequest):
    llm = get_llm_provider()
    return await generate_institution_insight(req.institution_id, llm)


class ClassRiskRequest(BaseModel):
    classroom_id: str
    teacher_id: str = ""


@router.post("/class-risk")
async def class_risk(req: ClassRiskRequest):
    llm = get_llm_provider()
    return await analyze_class_risk(req.classroom_id, req.teacher_id, llm)
