import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

PERIOD_PLAN_SYSTEM = """You are a curriculum planning expert for Indian K12 schools.
Create a period-by-period teaching plan for a chapter.

Return ONLY valid JSON:
{
  "chapter_title": "string",
  "total_periods": 5,
  "periods": [
    {
      "period_number": 1,
      "concept": "Concept to teach",
      "teaching_method": "Lecture|Discussion|Activity|Demonstration|Lab",
      "key_points": ["Point 1", "Point 2", "Point 3"],
      "activity": "Specific classroom activity",
      "assessment": "Quick check at end of period",
      "materials": ["What you need"],
      "estimated_minutes": 45
    }
  ],
  "revision_period": {
    "when": "After period 3 or at end",
    "strategy": "How to revise"
  },
  "exam_tips": ["What to emphasize for board exams"]
}"""


async def generate_period_plan(
    teacher_id: str,
    chapter_code: str,
    period_count: int,
    minutes_per_period: int,
    grade_level: int,
    board_code: str,
    llm: ILLMProvider
) -> dict:
    syllabus = await fetch_one(
        """SELECT weightage_pct, is_high_priority
           FROM exam_syllabus_map
           WHERE chapter_code=$1 AND board_code=$2 LIMIT 1""",
        chapter_code, board_code
    )
    weightage = float(syllabus["weightage_pct"]) if syllabus else 5.0
    high_priority = bool(syllabus["is_high_priority"]) if syllabus else False

    priority_note = " (HIGH PRIORITY — exam favourite)" if high_priority else ""
    user_message = f"""
Plan {period_count} periods of {minutes_per_period} minutes each for:
- Chapter: {chapter_code}
- Grade: {grade_level} | Board: {board_code}
- Exam weightage: {weightage:.1f}%{priority_note}

Distribute concepts logically across periods.
Period 1: Introduction + overview
Middle periods: Core concepts one by one
Last period: Consolidation + Q&A
Include one demonstration or lab if applicable.
"""

    messages = [
        LLMMessage(role="system", content=PERIOD_PLAN_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=2000, response_format="json_object")
    plan_data = json.loads(response.content)

    for period in plan_data.get("periods", []):
        await execute(
            """INSERT INTO period_plans
               (period_id, teacher_id, chapter_code, period_number,
                grade_level, period_plan_data, created_at)
               VALUES ($1, $2, $3, $4, $5, $6::jsonb, NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(str(uuid.uuid4())),
            uuid.UUID(teacher_id) if teacher_id else None,
            chapter_code,
            period["period_number"],
            grade_level,
            json.dumps(period)
        )

    return plan_data
