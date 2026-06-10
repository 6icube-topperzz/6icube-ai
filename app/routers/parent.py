from fastapi import APIRouter
from pydantic import BaseModel
from app.services.parent_service import generate_parent_report, generate_parent_alert
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/parent", tags=["Parent"])


class ParentReportRequest(BaseModel):
    student_id: str
    parent_language: str = "en"


class ParentAlertRequest(BaseModel):
    student_id: str
    alert_type: str
    parent_language: str = "en"
    context: dict = {}


@router.post("/report/generate")
async def report(req: ParentReportRequest):
    llm = get_llm_provider()
    return await generate_parent_report(req.student_id, req.parent_language, llm)


@router.post("/alert/generate")
async def alert(req: ParentAlertRequest):
    llm = get_llm_provider()
    return await generate_parent_alert(
        req.student_id, req.alert_type,
        req.parent_language, req.context, llm
    )
