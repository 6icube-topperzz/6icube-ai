import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

LESSON_PLAN_SYSTEM = """You are an expert K12 curriculum designer for Indian schools.
Generate a detailed, practical lesson plan that a teacher can use immediately.
Align with Indian board curriculum (CBSE/ICSE/State boards).

Return ONLY valid JSON:
{
  "lesson_title": "string",
  "duration_minutes": 45,
  "learning_objectives": ["By the end, students will be able to..."],
  "prerequisites": ["What students should already know"],
  "materials_needed": ["Textbook", "Blackboard", "..."],
  "sections": [
    {
      "name": "Warm Up",
      "duration_minutes": 5,
      "activity": "Description of activity",
      "teacher_action": "What teacher does",
      "student_action": "What students do"
    }
  ],
  "formative_assessment": "Quick check during lesson",
  "exit_ticket": "End-of-class question to check understanding",
  "homework": "Optional homework suggestion",
  "differentiation": {
    "advanced": "Extension for quick learners",
    "struggling": "Support for struggling students"
  },
  "bloom_levels_covered": ["Remember", "Understand", "Apply"]
}"""

DIFFERENTIATION_SYSTEM = """You are an expert in differentiated instruction for Indian K12 classrooms.
Generate three versions of the same lesson for different learner levels.

Return ONLY valid JSON:
{
  "concept": "string",
  "advanced": {
    "approach": "Description",
    "activity": "Specific activity",
    "questions": ["3 higher-order thinking questions"],
    "extension": "What to do if they finish early"
  },
  "on_level": {
    "approach": "Description",
    "activity": "Specific activity",
    "questions": ["3 standard questions"]
  },
  "struggling": {
    "approach": "Description",
    "activity": "Simplified activity with scaffolding",
    "questions": ["3 foundational questions"],
    "support_strategy": "How to provide extra support"
  }
}"""


async def generate_lesson_plan(
    teacher_id: str,
    chapter_code: str,
    grade_level: int,
    duration_minutes: int,
    board_code: str,
    llm: ILLMProvider
) -> dict:
    perf = await fetch_one(
        """SELECT avg_readiness, students_at_risk_count
           FROM class_performance_snapshot
           WHERE teacher_id=$1
           ORDER BY snapshot_date DESC LIMIT 1""",
        uuid.UUID(teacher_id)
    ) if teacher_id else None

    avg_readiness = float(perf["avg_readiness"]) if perf else 0.5
    at_risk_count = int(perf["students_at_risk_count"]) if perf else 0
    readiness_label = "low" if avg_readiness < 0.4 else "medium" if avg_readiness < 0.7 else "high"

    user_message = f"""
Generate a lesson plan for:
- Chapter/Topic: {chapter_code}
- Grade: {grade_level}
- Board: {board_code}
- Duration: {duration_minutes} minutes
- Class readiness level: {readiness_label} (avg: {avg_readiness:.0%})
- Students needing extra support: {at_risk_count}

Make activities practical for Indian classroom sizes (40-60 students).
Include at least one activity using local/Indian context examples.
"""

    messages = [
        LLMMessage(role="system", content=LESSON_PLAN_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=2000, response_format="json_object")
    plan_data = json.loads(response.content)

    plan_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO lesson_plans
           (plan_id, teacher_id, chapter_code, grade_level,
            duration_minutes, lesson_plan_data, created_at)
           VALUES ($1, $2, $3, $4, $5, $6::jsonb, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(plan_id),
        uuid.UUID(teacher_id) if teacher_id else None,
        chapter_code, grade_level, duration_minutes,
        json.dumps(plan_data)
    )

    return {"plan_id": plan_id, **plan_data}


async def differentiate_lesson(
    concept: str,
    grade_level: int,
    advanced_count: int,
    struggling_count: int,
    llm: ILLMProvider
) -> dict:
    user_message = f"""
Create differentiated instruction for:
- Concept: {concept}
- Grade: {grade_level}
- Advanced learners in class: {advanced_count}
- Struggling learners in class: {struggling_count}

Context: Indian K12 classroom. Use relatable examples.
"""
    messages = [
        LLMMessage(role="system", content=DIFFERENTIATION_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=1500, response_format="json_object")
    return json.loads(response.content)
