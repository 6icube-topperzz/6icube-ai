import json
import uuid
from datetime import date
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

CURRICULUM_SYSTEM = """You are an expert curriculum designer.
Create a complete course curriculum for a specialist's offering.

Return ONLY valid JSON:
{
  "curriculum_title": "string",
  "learning_outcomes": [
    "By end of course, student will be able to..."
  ],
  "prerequisite_knowledge": ["string"],
  "total_modules": 8,
  "modules": [
    {
      "module_number": 1,
      "title": "Module title",
      "description": "What this module covers",
      "content_type": "video|live_session|assignment|quiz|reading|practice|project",
      "duration_minutes": 60,
      "key_topics": ["topic1", "topic2"],
      "prerequisite_module": null,
      "is_free_preview": false
    }
  ],
  "assessment_plan": {
    "formative": "How to assess during course",
    "summative": "Final assessment description",
    "certification_criteria": "What earns the certificate"
  },
  "teaching_approach": "Description of pedagogy",
  "industry_connections": ["Real-world applications for this domain"]
}"""

SESSION_DEBRIEF_SYSTEM = """You are a specialist tutor writing a session summary for a student.
Write clearly, warmly, and practically.

Return ONLY valid JSON:
{
  "session_summary": "2-3 sentence plain-language summary of what was covered",
  "key_takeaways": [
    "Most important thing learned"
  ],
  "action_items": [
    {
      "task": "What student should do",
      "deadline": "Before next session|This week|Optional",
      "resource_hint": "Optional resource suggestion"
    }
  ],
  "concepts_mastered": ["string"],
  "concepts_needing_work": ["string"],
  "next_session_preview": "Brief preview of what comes next",
  "encouragement": "Personalized motivating closing line"
}"""

PROPOSAL_SYSTEM = """You are a professional consultant writing an institutional engagement proposal.
Write formally but warmly. Be specific about value delivered.

Return ONLY valid JSON:
{
  "proposal_title": "string",
  "executive_summary": "3-4 sentence summary",
  "scope_of_work": {
    "what_we_deliver": ["string"],
    "sessions_count": 10,
    "duration_weeks": 4,
    "format": "Online|Physical|Hybrid"
  },
  "methodology": "Teaching approach and why it works",
  "learning_outcomes": ["string"],
  "specialist_bio": "Professional bio for proposal",
  "pricing_summary": "How pricing is structured",
  "timeline": [
    {"phase": "Phase 1", "week": "Week 1-2", "activities": "string"}
  ],
  "why_choose_us": ["Differentiator 1", "Differentiator 2"],
  "terms": "Standard terms (50% advance, balance on completion)"
}"""

ENGAGEMENT_SYSTEM = """You are an educational data analyst reviewing specialist course performance.
Identify patterns and give actionable recommendations.

Return ONLY valid JSON:
{
  "engagement_score": 7.5,
  "completion_rate": 0.68,
  "at_risk_students": [
    {
      "student_id": "string",
      "risk_reason": "Low attendance|No submissions|Falling behind",
      "recommended_action": "Send reminder|Schedule 1:1|Offer extension"
    }
  ],
  "content_gaps": [
    {
      "module": "Module title",
      "issue": "High dropout at this point",
      "suggestion": "How to improve this module"
    }
  ],
  "top_performers": 3,
  "overall_insight": "One paragraph summary for specialist",
  "quick_wins": ["Immediate action to improve engagement"]
}"""

WORKSHOP_SYSTEM = """You are a workshop facilitator and curriculum designer.
Design practical, engaging workshop activities.

Return ONLY valid JSON:
{
  "workshop_title": "string",
  "total_duration_minutes": 180,
  "participant_count": 25,
  "activities": [
    {
      "activity_name": "string",
      "activity_type": "icebreaker|deepwork|groupwork|reflection|demo|practice|debrief",
      "duration_minutes": 20,
      "instructions": "Step-by-step instructions for facilitator",
      "materials_needed": ["string"],
      "participant_instructions": "What participants are told",
      "debrief_questions": ["Question to ask after activity"],
      "learning_objective": "What this achieves",
      "energy_level": "low|medium|high"
    }
  ],
  "facilitator_notes": "Tips for running this workshop",
  "contingency_plan": "What to do if an activity runs short/long"
}"""

WEBINAR_SYSTEM = """You are a webinar producer and content strategist.
Write a complete webinar runbook.

Return ONLY valid JSON:
{
  "webinar_title": "string",
  "total_duration_minutes": 60,
  "audience_size_expected": 100,
  "agenda": [
    {
      "time_offset_minutes": 0,
      "segment": "Welcome & Introduction",
      "duration_minutes": 5,
      "speaker_notes": "What to say",
      "slide_reference": "Slide 1-2",
      "interaction": "none|poll|qa|chat_prompt|breakout"
    }
  ],
  "poll_questions": [
    {"timing": "After slide 5", "question": "string", "options": ["A", "B", "C"]}
  ],
  "qa_management": {
    "when": "Last 15 minutes",
    "moderation_strategy": "How to handle questions",
    "common_questions_prep": ["Anticipated Q and A"]
  },
  "technical_checklist": ["Test mic", "Backup slides ready", "..."],
  "follow_up_plan": "What to send participants after webinar"
}"""


async def generate_curriculum(
    specialist_id: str,
    offering_type: str,
    domain: str,
    title: str,
    target_grade: int,
    duration_hours: float,
    languages: list,
    llm: ILLMProvider
) -> dict:
    """
    Generate complete course curriculum.
    READS: specialist_profiles (expertise_areas)
    WRITES: specialist_offering_modules
    """
    specialist = await fetch_one(
        "SELECT domains, expertise_tags, qualification FROM specialist_profiles WHERE user_id=$1::uuid",
        specialist_id
    )

    expertise    = specialist["expertise_tags"] if specialist else []
    qualification = specialist["qualification"]  if specialist else ""

    user_message = f"""
Design curriculum for:
- Offering type: {offering_type}
- Domain: {domain}
- Title: {title}
- Target grade/level: {target_grade}
- Total duration: {duration_hours} hours
- Languages: {', '.join(languages)}
- Specialist expertise: {', '.join(expertise[:5]) if expertise else domain}
- Qualification: {qualification}

Create {max(4, int(duration_hours / 2))} modules.
Each module should build on the previous one.
Include one free preview module.
Mix content types: video + live session + practice.
"""

    messages = [
        LLMMessage(role="system", content=CURRICULUM_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.4, max_tokens=3000,
        response_format="json_object"
    )
    return json.loads(response.content)


async def generate_session_debrief(
    specialist_id: str,
    student_id: str,
    session_notes: str,
    domain: str,
    language: str,
    llm: ILLMProvider
) -> dict:
    """
    Generate session debrief for student.
    READS: specialist_live_sessions, specialist_enrollments
    WRITES: specialist_session_notes, nestham_followup_queue
    """
    from app.services.voice_service import translate_text

    user_message = f"""
Write a session debrief for a student.
Domain: {domain}
Session notes from specialist: {session_notes}
Student's language: {language}

Be encouraging and specific. 3-5 action items max.
"""

    messages = [
        LLMMessage(role="system", content=SESSION_DEBRIEF_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.5, max_tokens=800,
        response_format="json_object"
    )
    debrief = json.loads(response.content)

    if language != "en":
        debrief["session_summary"] = await translate_text(
            debrief["session_summary"], "en", language
        )
        debrief["encouragement"] = await translate_text(
            debrief["encouragement"], "en", language
        )

    await execute(
        """INSERT INTO nestham_followup_queue
           (followup_id, student_id, followup_type_code, message_text, scheduled_at, status)
           VALUES ($1::uuid, $2::uuid, 'session_debrief', $3, NOW(), 'pending')
           ON CONFLICT DO NOTHING""",
        str(uuid.uuid4()), student_id,
        debrief.get("session_summary", "")
    )

    return debrief


async def generate_proposal(
    specialist_id: str,
    institution_name: str,
    engagement_type: str,
    domain: str,
    session_count: int,
    duration_weeks: int,
    student_count: int,
    total_fee_inr: float,
    llm: ILLMProvider
) -> dict:
    """
    Generate institutional engagement proposal.
    READS: specialist_profiles (bio, rating, qualifications)
    """
    specialist = await fetch_one(
        "SELECT display_name, bio_for_services, qualification, rating_avg, total_sessions FROM specialist_profiles WHERE user_id=$1::uuid",
        specialist_id
    )

    name     = specialist["display_name"]     if specialist else "Specialist"
    bio      = specialist["bio_for_services"] if specialist else ""
    qual     = specialist["qualification"]    if specialist else ""
    rating   = float(specialist["rating_avg"])   if specialist and specialist["rating_avg"]   else 4.5
    sessions = int(specialist["total_sessions"]) if specialist and specialist["total_sessions"] else 0

    user_message = f"""
Create a proposal for:
- Institution: {institution_name}
- Engagement type: {engagement_type}
- Domain: {domain}
- Sessions: {session_count} over {duration_weeks} weeks
- Students: {student_count}
- Total fee: ₹{total_fee_inr:,.0f}

Specialist:
- Name: {name}
- Qualification: {qual}
- Bio: {bio[:200] if bio else 'Expert in ' + domain}
- Rating: {rating}/5 from {sessions} sessions

Make it professional, specific, and compelling.
"""

    messages = [
        LLMMessage(role="system", content=PROPOSAL_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.4, max_tokens=2000,
        response_format="json_object"
    )
    return json.loads(response.content)


async def analyze_engagement(
    specialist_id: str,
    offering_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Analyze student engagement in specialist's offering.
    READS: specialist_enrollments, specialist_session_attendees
    """
    enrollments = await fetch_all(
        """SELECT student_id, completion_pct, status, last_activity_at
           FROM specialist_enrollments
           WHERE offering_id=$1::uuid""",
        offering_id
    )

    if not enrollments:
        return {"error": "No enrollments found", "offering_id": offering_id}

    total     = len(enrollments)
    completed = sum(1 for e in enrollments if e["status"] == "completed")
    dropped   = sum(1 for e in enrollments if e["status"] == "dropped")
    active    = sum(1 for e in enrollments if e["status"] == "active")

    completion_rate = completed / total if total else 0
    avg_progress    = sum(float(e["completion_pct"]) for e in enrollments) / total if total else 0

    at_risk_raw = [
        {
            "student_id":     str(e["student_id"]),
            "completion_pct": float(e["completion_pct"]),
            "days_inactive":  (date.today() - e["last_activity_at"].date()).days
                              if e["last_activity_at"] else 99
        }
        for e in enrollments
        if e["status"] == "active" and (
            float(e["completion_pct"]) < 0.3 or
            (e["last_activity_at"] and
             (date.today() - e["last_activity_at"].date()).days > 7)
        )
    ]

    user_message = f"""
Specialist offering engagement analysis:
- Total enrolled: {total}
- Completed: {completed} ({completion_rate:.0%})
- Active: {active}
- Dropped: {dropped}
- Average progress: {avg_progress:.0%}
- At-risk students: {len(at_risk_raw)}

At-risk details (sample):
{json.dumps(at_risk_raw[:5], default=str)}

Generate insights and recommendations for the specialist.
"""

    messages = [
        LLMMessage(role="system", content=ENGAGEMENT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.3, max_tokens=1000,
        response_format="json_object"
    )
    result = json.loads(response.content)
    result["stats"] = {
        "total_enrolled":  total,
        "completed":       completed,
        "active":          active,
        "dropped":         dropped,
        "completion_rate": round(completion_rate, 3),
        "avg_progress":    round(avg_progress, 3)
    }
    return result


async def design_workshop_activities(
    domain: str,
    title: str,
    duration_minutes: int,
    participant_count: int,
    delivery_type: str,
    grade_level: int,
    llm: ILLMProvider
) -> dict:
    """Design practical activities for a workshop."""
    user_message = f"""
Design activities for a workshop:
- Domain: {domain}
- Title: {title}
- Total duration: {duration_minutes} minutes
- Participants: {participant_count}
- Format: {delivery_type} (online/physical/hybrid)
- Level: Grade {grade_level} / equivalent

Structure: Opening (10%) → Core activities (70%) → Closing (20%)
Include at least 1 group activity and 1 individual practice.
For physical: include hands-on activities.
For online: include digital collaboration activities.
"""

    messages = [
        LLMMessage(role="system", content=WORKSHOP_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.5, max_tokens=2500,
        response_format="json_object"
    )
    return json.loads(response.content)


async def generate_webinar_script(
    title: str,
    domain: str,
    duration_minutes: int,
    audience_size: int,
    key_topics: list,
    specialist_id: str,
    llm: ILLMProvider
) -> dict:
    """Generate webinar runbook with agenda + Q&A plan."""
    user_message = f"""
Create a webinar runbook:
- Title: {title}
- Domain: {domain}
- Duration: {duration_minutes} minutes
- Expected audience: {audience_size}
- Key topics: {', '.join(key_topics)}

Structure: Welcome (5min) → Content (70%) → Q&A (20%) → Closing (5%)
Include 2-3 engagement moments (polls/questions) to maintain attention.
Q&A prep: anticipate 5 common questions with answers.
"""

    messages = [
        LLMMessage(role="system", content=WEBINAR_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(
        messages=messages, temperature=0.5, max_tokens=2500,
        response_format="json_object"
    )
    return json.loads(response.content)
