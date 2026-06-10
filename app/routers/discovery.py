from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from app.services.discovery_service import build_interest_profile, recommend_content

router = APIRouter(prefix="/discovery", tags=["Discovery"])


class InterestRequest(BaseModel):
    student_id: str


class RecommendRequest(BaseModel):
    student_id: str
    limit: int = 10
    content_type: Optional[str] = None


@router.post("/interests/build")
async def interests_build(req: InterestRequest):
    return await build_interest_profile(req.student_id)


@router.post("/content/recommend")
async def content_recommend(req: RecommendRequest):
    return await recommend_content(req.student_id, req.limit, req.content_type)
