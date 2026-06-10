import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute
from app.services.voice_service import translate_text

PARENT_REPORT_SYSTEM = """You are writing a weekly progress report for a parent.
The parent is NOT a teacher — use ZERO educational jargon.
Write warmly, like a caring tutor explaining their child's week.

Return ONLY valid JSON:
{
  "subject_line": "Your child's week at Topperzz",
  "greeting": "Dear [Parent Name],",
  "what_learned": "Plain-language summary of topics covered",
  "study_time": "How much time they studied (positive framing)",
  "strengths": "What they are getting good at",
  "attention_needed": "What needs work (constructive, not alarming)",
  "parent_actions": ["Specific thing parent can do at home"],
  "encouragement": "Closing encouraging line",
  "overall_emoji": "🟢|🟡|🔴"
}"""

PARENT_ALERT_SYSTEM = """Write a short WhatsApp-friendly alert for a parent about their child.
Max 3 sentences. No jargon. Warm but clear. End with one action for parent.

Return ONLY valid JSON:
{
  "message": "The full alert message",
  "urgency": "low|medium|high",
  "action_required": "What parent should do"
}"""

ALERT_CONTEXTS = {
    "risk_academic":   "Student's readiness scores have dropped significantly",
    "risk_engagement": "Student hasn't studied in several days",
    "milestone":       "Student achieved a learning milestone",
    "exam_countdown":  "Important exam is approaching",
    "streak_broken":   "Student's study streak was broken",
    "streak_achieved": "Student reached a great study streak"
}


async def generate_parent_report(
    student_id: str,
    parent_language: str,
    llm: ILLMProvider
) -> dict:
    sid = uuid.UUID(student_id)

    engagement = await fetch_one(
        "SELECT reading_streak_days, total_time_read_seconds, last_activity_date FROM student_engagement_stats WHERE student_id=$1",
        sid
    )

    readiness_rows = await fetch_all(
        """SELECT overall_readiness FROM readiness_scores
           WHERE student_id=$1 ORDER BY last_evaluated_at DESC LIMIT 5""",
        sid
    )
    avg_readiness = (
        sum(float(r["overall_readiness"]) for r in readiness_rows) / len(readiness_rows)
        if readiness_rows else 0.5
    )

    completed = await fetch_one(
        """SELECT COUNT(*) as count FROM study_plan_items spi
           JOIN study_plans sp ON spi.plan_id = sp.plan_id
           WHERE sp.student_id=$1 AND spi.status='completed'
           AND spi.completed_at >= NOW() - INTERVAL '7 days'""",
        sid
    )
    items_completed = int(completed["count"]) if completed else 0

    risk = await fetch_one(
        "SELECT risk_type FROM class_risk_flags WHERE student_id=$1 AND is_active=true ORDER BY created_at DESC LIMIT 1",
        sid
    )

    streak = int(engagement["reading_streak_days"]) if engagement else 0
    total_hours = int(engagement["total_time_read_seconds"]) // 3600 if engagement else 0

    if avg_readiness > 0.6 and not risk:
        status_label = "🟢 Good progress"
    elif not risk:
        status_label = "🟡 Needs attention"
    else:
        status_label = "🔴 Needs support"

    user_message = f"""
Generate a weekly parent report for a student with this data:
- Study streak: {streak} days
- Total study time this week: ~{min(total_hours, 14)} hours
- Topics completed this week: {items_completed}
- Average readiness score: {avg_readiness:.0%}
- Any concern: {risk["risk_type"] if risk else "None"}
- Overall status: {status_label}

Write for a parent who wants to know: Is my child learning? Are they putting in effort? What should I do?
"""

    messages = [
        LLMMessage(role="system", content=PARENT_REPORT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.5, max_tokens=800, response_format="json_object")
    report_data = json.loads(response.content)

    if parent_language != "en":
        for key in ["what_learned", "strengths", "attention_needed", "encouragement"]:
            if report_data.get(key):
                report_data[key] = await translate_text(report_data[key], "en", parent_language)

    report_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO parent_weekly_report
           (report_id, student_id, report_content, report_language, created_at)
           VALUES ($1, $2, $3::jsonb, $4, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(report_id), sid, json.dumps(report_data), parent_language
    )

    return {"report_id": report_id, **report_data}


async def generate_parent_alert(
    student_id: str,
    alert_type: str,
    parent_language: str,
    context: dict,
    llm: ILLMProvider
) -> dict:
    context_text = ALERT_CONTEXTS.get(alert_type, alert_type)
    extra = json.dumps(context) if context else ""

    messages = [
        LLMMessage(role="system", content=PARENT_ALERT_SYSTEM),
        LLMMessage(role="user", content=f"Alert reason: {context_text}\nExtra context: {extra}\nParent language: {parent_language}")
    ]

    response = await llm.complete(messages=messages, temperature=0.5, max_tokens=300, response_format="json_object")
    alert_data = json.loads(response.content)

    if parent_language != "en" and alert_data.get("message"):
        alert_data["message"] = await translate_text(alert_data["message"], "en", parent_language)

    notif_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO parent_notifications
           (notification_id, student_id, alert_type, message_text,
            urgency, action_required, language, created_at)
           VALUES ($1, $2, $3, $4, $5, $6, $7, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(notif_id), uuid.UUID(student_id),
        alert_type, alert_data["message"],
        alert_data["urgency"], alert_data["action_required"],
        parent_language
    )

    return {"notification_id": notif_id, **alert_data}
