from fastapi import APIRouter
from pydantic import BaseModel
from app.services.cmi_service import compute_cmi_delta

router = APIRouter(prefix="/cmi", tags=["CMI"])


class CMIRequest(BaseModel):
    student_id: str


@router.post("/compute")
async def compute_cmi(req: CMIRequest):
    return await compute_cmi_delta(req.student_id)
