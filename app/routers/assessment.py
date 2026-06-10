from fastapi import APIRouter
from pydantic import BaseModel
from app.services.assessment_service import (
    generate_assessment, generate_exit_ticket,
    generate_rubric, generate_assessment_feedback,
    grade_subjective_answer
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/assessment", tags=["Assessment"])


class AssessmentRequest(BaseModel):
    concept_id: str
    assessment_type: str = "weakness_probe"
    grade_level: int = 9
    board_code: str = "CBSE"
    question_count: int = 5


class ExitTicketRequest(BaseModel):
    concept_taught: str
    grade_level: int = 9


class RubricRequest(BaseModel):
    question_text: str
    concept: str
    total_marks: int = 10


class FeedbackRequest(BaseModel):
    student_id: str
    concept_id: str
    dcaero_scores: dict
    prior_readiness: float
    new_readiness: float
    language: str = "en"


@router.post("/generate")
async def generate(req: AssessmentRequest):
    llm = get_llm_provider()
    return await generate_assessment(
        req.concept_id, req.assessment_type,
        req.grade_level, req.board_code, req.question_count, llm
    )


@router.post("/exit-ticket")
async def exit_ticket(req: ExitTicketRequest):
    llm = get_llm_provider()
    return await generate_exit_ticket(req.concept_taught, req.grade_level, llm)


@router.post("/rubric")
async def rubric(req: RubricRequest):
    llm = get_llm_provider()
    return await generate_rubric(req.question_text, req.concept, req.total_marks, llm)


@router.post("/feedback")
async def feedback(req: FeedbackRequest):
    llm = get_llm_provider()
    return await generate_assessment_feedback(
        req.student_id, req.concept_id, req.dcaero_scores,
        req.prior_readiness, req.new_readiness, req.language, llm
    )


class GradeSubjectiveRequest(BaseModel):
    question_text: str
    student_answer: str
    rubric: dict = {}
    concept_id: str = ""
    total_marks: int = 10


@router.post("/grade-subjective")
async def grade_subjective(req: GradeSubjectiveRequest):
    llm = get_llm_provider()
    return await grade_subjective_answer(
        req.question_text, req.student_answer,
        req.rubric, req.concept_id, req.total_marks, llm
    )
