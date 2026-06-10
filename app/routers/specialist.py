from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional
from app.services.specialist_service import (
    generate_curriculum,
    generate_session_debrief,
    generate_proposal,
    analyze_engagement,
    design_workshop_activities,
    generate_webinar_script
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/specialist", tags=["Specialist"])


class CurriculumRequest(BaseModel):
    specialist_id: str = ""
    offering_type: str = "course"
    domain: str
    title: str
    target_grade: int = 9
    duration_hours: float = 20.0
    languages: List[str] = ["en"]


class SessionDebriefRequest(BaseModel):
    specialist_id: str = ""
    student_id: str
    session_notes: str
    domain: str = ""
    language: str = "en"


class ProposalRequest(BaseModel):
    specialist_id: str = ""
    institution_name: str
    engagement_type: str = "workshop"
    domain: str
    session_count: int = 10
    duration_weeks: int = 4
    student_count: int = 30
    total_fee_inr: float = 50000.0


class EngagementRequest(BaseModel):
    specialist_id: str = ""
    offering_id: str


class WorkshopRequest(BaseModel):
    domain: str
    title: str
    duration_minutes: int = 180
    participant_count: int = 25
    delivery_type: str = "physical"
    grade_level: int = 9


class WebinarRequest(BaseModel):
    title: str
    domain: str
    duration_minutes: int = 60
    audience_size: int = 100
    key_topics: List[str] = []
    specialist_id: str = ""


@router.post("/curriculum-generate")
async def curriculum(req: CurriculumRequest):
    llm = get_llm_provider()
    return await generate_curriculum(
        req.specialist_id, req.offering_type, req.domain,
        req.title, req.target_grade, req.duration_hours,
        req.languages, llm
    )


@router.post("/session-debrief")
async def session_debrief(req: SessionDebriefRequest):
    llm = get_llm_provider()
    return await generate_session_debrief(
        req.specialist_id, req.student_id, req.session_notes,
        req.domain, req.language, llm
    )


@router.post("/proposal-generate")
async def proposal(req: ProposalRequest):
    llm = get_llm_provider()
    return await generate_proposal(
        req.specialist_id, req.institution_name, req.engagement_type,
        req.domain, req.session_count, req.duration_weeks,
        req.student_count, req.total_fee_inr, llm
    )


@router.post("/engagement-analyze")
async def engagement(req: EngagementRequest):
    llm = get_llm_provider()
    return await analyze_engagement(req.specialist_id, req.offering_id, llm)


@router.post("/workshop-activity")
async def workshop(req: WorkshopRequest):
    llm = get_llm_provider()
    return await design_workshop_activities(
        req.domain, req.title, req.duration_minutes,
        req.participant_count, req.delivery_type, req.grade_level, llm
    )


@router.post("/webinar-script")
async def webinar(req: WebinarRequest):
    llm = get_llm_provider()
    return await generate_webinar_script(
        req.title, req.domain, req.duration_minutes,
        req.audience_size, req.key_topics, req.specialist_id, llm
    )
