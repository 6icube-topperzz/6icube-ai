from fastapi import APIRouter
from pydantic import BaseModel
from app.services.dcaero_service import score_dcaero
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/dcaero", tags=["DCAERO"])


class ScoreRequest(BaseModel):
    student_id: str
    concept_id: str
    question_text: str
    student_response: str
    assessment_type: str = "weakness_probe"


@router.post("/score")
async def score_endpoint(req: ScoreRequest):
    llm = get_llm_provider()
    return await score_dcaero(
        req.student_id, req.concept_id,
        req.question_text, req.student_response,
        req.assessment_type, llm
    )
