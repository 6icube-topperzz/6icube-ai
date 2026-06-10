import uuid
import json
from datetime import date, timedelta
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

STUDY_PLAN_SYSTEM = """You are an expert educational planner specializing in Indian K12 curriculum.
Create a realistic, adaptive study plan for a student.

Given the student's current readiness scores and exam date, create a daily study schedule.
Prioritize concepts by: (1 - readiness) × exam_weightage

Return ONLY valid JSON:
{
  "plan_overview": "Brief 2-sentence description",
  "daily_hours_recommended": 2.5,
  "priority_order": ["concept_id_1", "concept_id_2"],
  "items": [
    {
      "concept_id": "string",
      "session_type": "new_learning|revision|practice|assessment",
      "scheduled_day_offset": 1,
      "estimated_minutes": 45,
      "mode_id": 2,
      "notes": "Why this concept now"
    }
  ],
  "milestones": [
    {"day": 7, "target": "Complete Chapter 3 concepts"},
    {"day": 14, "target": "First mock assessment"}
  ]
}"""


async def generate_study_plan(
    student_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Generate adaptive study plan for student.
    READS: student_academic_class, readiness_scores, exam_syllabus_map,
           student_content_access_context
    WRITES: study_plans, study_plan_items
    """
    sid = uuid.UUID(student_id)

    academic = await fetch_one(
        """SELECT sac.grade_level, sac.institution_id,
                  up.display_name
           FROM student_academic_class sac
           JOIN user_profiles up ON up.user_id = sac.student_id
           WHERE sac.student_id=$1 AND sac.status='active'
           ORDER BY sac.created_at DESC LIMIT 1""",
        sid
    )

    readiness_rows = await fetch_all(
        """SELECT concept_id, overall_readiness
           FROM readiness_scores WHERE student_id=$1""",
        sid
    )
    readiness_map = {
        str(r["concept_id"]): float(r["overall_readiness"])
        for r in readiness_rows
    }

    access_context = await fetch_one(
        """SELECT period_type, exam_date, exam_board_code, exam_subject_codes
           FROM student_content_access_context
           WHERE student_id=$1 AND is_active=true""",
        sid
    )

    exam_date_str = str(access_context["exam_date"]) if access_context and access_context["exam_date"] else None
    days_to_exam = None
    if exam_date_str:
        exam_dt = date.fromisoformat(exam_date_str)
        days_to_exam = (exam_dt - date.today()).days

    syllabus_rows = await fetch_all(
        """SELECT concept_id, weightage_pct
           FROM exam_syllabus_map
           WHERE board_code=$1 AND is_in_scope=true
           ORDER BY weightage_pct DESC
           LIMIT 50""",
        access_context["exam_board_code"] if access_context else "CBSE"
    )

    concept_priorities = []
    for row in syllabus_rows:
        cid = str(row["concept_id"])
        readiness = readiness_map.get(cid, 0.3)
        weightage = float(row["weightage_pct"])
        priority = (1 - readiness) * weightage
        concept_priorities.append({
            "concept_id": cid,
            "readiness": readiness,
            "weightage": weightage,
            "priority": priority
        })
    concept_priorities.sort(key=lambda x: x["priority"], reverse=True)

    user_message = f"""
Student: Grade {academic["grade_level"] if academic else "9"}
Exam date: {exam_date_str or "End of term"}
Days to exam: {days_to_exam or 90}
Total concepts to cover: {len(concept_priorities)}

Top 20 priority concepts (concept_id: readiness score):
{json.dumps([{"id": c["concept_id"], "readiness": c["readiness"], "priority": round(c["priority"], 2)} for c in concept_priorities[:20]], indent=2)}

Create a realistic study plan for the next {min(days_to_exam or 90, 60)} days.
Include both low-readiness (priority) and revision of high-readiness concepts.
Recommend appropriate tutor mode per concept based on readiness.
"""

    messages = [
        LLMMessage(role="system", content=STUDY_PLAN_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=3000)
    plan_data = json.loads(response.content)

    plan_id = str(uuid.uuid4())
    today = date.today()
    await execute(
        """INSERT INTO study_plans
           (plan_id, student_id, plan_type, plan_overview,
            daily_hours_recommended, is_active, created_at)
           VALUES ($1, $2, $3, $4, $5, true, NOW())""",
        uuid.UUID(plan_id),
        sid,
        "exam_countdown" if days_to_exam and days_to_exam < 90 else "academic",
        plan_data["plan_overview"],
        plan_data["daily_hours_recommended"]
    )

    for item in plan_data["items"][:100]:
        item_id = str(uuid.uuid4())
        scheduled_date = today + timedelta(days=item["scheduled_day_offset"])
        await execute(
            """INSERT INTO study_plan_items
               (item_id, plan_id, concept_id, session_type,
                scheduled_date, estimated_minutes, tutor_mode_override, notes)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8)""",
            uuid.UUID(item_id),
            uuid.UUID(plan_id),
            item["concept_id"],
            item["session_type"],
            scheduled_date,
            item["estimated_minutes"],
            item.get("mode_id"),
            item.get("notes", "")
        )

    return {
        "plan_id": plan_id,
        "overview": plan_data["plan_overview"],
        "items_count": len(plan_data["items"]),
        "daily_hours": plan_data["daily_hours_recommended"],
        "milestones": plan_data.get("milestones", [])
    }


REBALANCE_SYSTEM = """You are an adaptive learning planner.
Rebalance a student's study plan based on their actual progress.

Return ONLY valid JSON:
{
  "rebalance_summary": "Brief explanation of changes made",
  "items_rescheduled": 5,
  "items_dropped": 2,
  "items_intensified": 3,
  "new_daily_hours": 3.0,
  "updated_items": [
    {
      "concept_id": "string",
      "new_scheduled_day_offset": 1,
      "action": "reschedule|intensify|drop|keep"
    }
  ],
  "warning": "Any important note for student"
}"""

EXAM_COUNTDOWN_SYSTEM = """You are an exam preparation specialist for Indian competitive exams.
Create a focused countdown plan for the final exam push.

Return ONLY valid JSON:
{
  "countdown_strategy": "Brief overall strategy",
  "days_remaining": 30,
  "daily_schedule": [
    {
      "day_range": "Day 1-7",
      "focus": "What to focus on",
      "hours_per_day": 4,
      "session_breakdown": [
        {"concept_id": "string", "minutes": 45, "session_type": "revision|practice|mock"}
      ]
    }
  ],
  "mock_test_schedule": [
    {"day": 7, "type": "chapter_test|half_syllabus|full_mock"}
  ],
  "revision_strategy": "How to revise covered material"
}"""


async def rebalance_study_plan(student_id: str, llm: ILLMProvider) -> dict:
    """
    Rebalance active study plan when student is behind/ahead.
    READS: study_plan_items (overdue/completed), readiness_scores
    WRITES: study_plan_items (updated dates)
    """
    sid = uuid.UUID(student_id)

    plan = await fetch_one(
        "SELECT plan_id, daily_hours_recommended FROM study_plans WHERE student_id=$1 AND is_active=true",
        sid
    )
    if not plan:
        return {"error": "No active study plan found"}

    plan_id = plan["plan_id"]

    overdue = await fetch_all(
        """SELECT item_id, concept_id, scheduled_date, session_type
           FROM study_plan_items
           WHERE plan_id=$1 AND status='pending'
           AND scheduled_date < CURRENT_DATE
           ORDER BY scheduled_date ASC""",
        plan_id
    )

    upcoming = await fetch_all(
        """SELECT item_id, concept_id, scheduled_date
           FROM study_plan_items
           WHERE plan_id=$1 AND status='pending'
           AND scheduled_date >= CURRENT_DATE
           ORDER BY scheduled_date ASC LIMIT 30""",
        plan_id
    )

    readiness_rows = await fetch_all(
        "SELECT concept_id, overall_readiness FROM readiness_scores WHERE student_id=$1",
        sid
    )
    readiness_map = {str(r["concept_id"]): float(r["overall_readiness"]) for r in readiness_rows}

    overdue_summary = [
        {
            "concept": str(o["concept_id"]),
            "days_late": (date.today() - o["scheduled_date"]).days,
            "readiness": readiness_map.get(str(o["concept_id"]), 0)
        }
        for o in overdue[:10]
    ]

    user_message = f"""
Rebalance study plan:
- Overdue items: {len(overdue)} (behind schedule)
- Upcoming items: {len(upcoming)}
- Current daily hours: {float(plan['daily_hours_recommended']):.1f}

Top overdue concepts with readiness:
{json.dumps(overdue_summary, default=str)}

Decide: reschedule | intensify (more time) | drop (low priority) for each overdue item.
"""

    messages = [
        LLMMessage(role="system", content=REBALANCE_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=1500, response_format="json_object")
    result = json.loads(response.content)

    for item in result.get("updated_items", []):
        if item["action"] in ("reschedule", "intensify"):
            new_date = date.today() + timedelta(days=item["new_scheduled_day_offset"])
            await execute(
                "UPDATE study_plan_items SET scheduled_date=$1 WHERE plan_id=$2 AND concept_id=$3 AND status='pending'",
                new_date, plan_id, item["concept_id"]
            )
        elif item["action"] == "drop":
            await execute(
                "UPDATE study_plan_items SET status='skipped' WHERE plan_id=$1 AND concept_id=$2 AND status='pending'",
                plan_id, item["concept_id"]
            )

    await execute(
        "UPDATE study_plans SET rebalanced_at=NOW(), daily_hours_recommended=$1 WHERE plan_id=$2",
        result.get("new_daily_hours", float(plan["daily_hours_recommended"])), plan_id
    )

    return {"plan_id": str(plan_id), **result}


async def generate_exam_countdown(student_id: str, llm: ILLMProvider) -> dict:
    """
    Generate exam-focused countdown plan.
    READS: student_content_access_context, exam_syllabus_map, readiness_scores
    WRITES: study_plans, study_plan_items (new exam plan)
    """
    sid = uuid.UUID(student_id)

    exam_ctx = await fetch_one(
        "SELECT exam_date, exam_board_code, exam_subject_codes FROM student_content_access_context WHERE student_id=$1 AND is_active=true",
        sid
    )
    if not exam_ctx or not exam_ctx["exam_date"]:
        return {"error": "No exam date found. Set exam date in profile first."}

    days_remaining = (exam_ctx["exam_date"] - date.today()).days
    if days_remaining <= 0:
        return {"error": "Exam date has passed"}

    gaps = await fetch_all(
        """SELECT rs.concept_id, rs.overall_readiness, esm.weightage_pct
           FROM readiness_scores rs
           JOIN exam_syllabus_map esm ON esm.concept_id = rs.concept_id
           WHERE rs.student_id=$1
           AND esm.board_code=$2 AND esm.is_in_scope=true
           ORDER BY (1 - rs.overall_readiness) * esm.weightage_pct DESC
           LIMIT 20""",
        sid, exam_ctx["exam_board_code"]
    )

    gaps_summary = [
        {
            "concept": str(g["concept_id"]),
            "readiness": round(float(g["overall_readiness"]), 2),
            "weightage": float(g["weightage_pct"])
        }
        for g in gaps
    ]

    user_message = f"""
Create exam countdown plan:
- Days remaining: {days_remaining}
- Exam board: {exam_ctx["exam_board_code"]}
- Top 20 priority gaps (concept_id, readiness, exam_weightage):
{json.dumps(gaps_summary, default=str)}

Focus on: high weightage + low readiness first.
Include mock tests starting from day {max(1, days_remaining - 14)}.
"""

    messages = [
        LLMMessage(role="system", content=EXAM_COUNTDOWN_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=2000, response_format="json_object")
    result = json.loads(response.content)

    plan_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO study_plans (plan_id, student_id, plan_type, plan_overview, is_active, created_at)
           VALUES ($1, $2, 'exam_countdown', $3, true, NOW())""",
        uuid.UUID(plan_id), sid, result.get("countdown_strategy", "")
    )

    return {"plan_id": plan_id, "days_remaining": days_remaining, **result}
