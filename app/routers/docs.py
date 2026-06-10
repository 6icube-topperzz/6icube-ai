from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel
from app.services.docs_service import (
    generate_certificate,
    generate_worksheet,
    generate_parent_report
)

router = APIRouter(prefix="/docs", tags=["Documents"])


class CertificateRequest(BaseModel):
    student_name: str
    course_title: str
    specialist_name: str
    completion_date: str
    verification_code: str


class WorksheetRequest(BaseModel):
    title: str
    subject: str
    grade: int
    questions: list[dict]
    include_answer_key: bool = False


class ParentReportRequest(BaseModel):
    student_name: str
    report_week: str
    report_content: str


@router.post("/certificate")
async def certificate(req: CertificateRequest):
    pdf_bytes = generate_certificate(
        req.student_name, req.course_title,
        req.specialist_name, req.completion_date,
        req.verification_code
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=certificate.pdf"}
    )


@router.post("/worksheet")
async def worksheet(req: WorksheetRequest):
    pdf_bytes = generate_worksheet(
        req.title, req.subject, req.grade,
        req.questions, req.include_answer_key
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=worksheet.pdf"}
    )


@router.post("/parent-report")
async def parent_report(req: ParentReportRequest):
    pdf_bytes = generate_parent_report(
        req.student_name, req.report_week, req.report_content
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=report.pdf"}
    )
