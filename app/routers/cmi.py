from fastapi import APIRouter
from pydantic import BaseModel
from app.services.cmi_service import compute_cmi_delta, compute_cmi_trajectory, get_cmi_radar_data
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/cmi", tags=["CMI"])


class CMIRequest(BaseModel):
    student_id: str


class TrajectoryRequest(BaseModel):
    student_id: str


class RadarRequest(BaseModel):
    student_id: str


@router.post("/compute")
async def compute_cmi(req: CMIRequest):
    return await compute_cmi_delta(req.student_id)


@router.post("/trajectory")
async def trajectory(req: TrajectoryRequest):
    llm = get_llm_provider()
    return await compute_cmi_trajectory(req.student_id, llm)


@router.post("/radar")
async def radar(req: RadarRequest):
    return await get_cmi_radar_data(req.student_id)
