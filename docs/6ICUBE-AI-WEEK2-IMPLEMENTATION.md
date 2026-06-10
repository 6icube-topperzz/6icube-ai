# 6icube-ai — WEEK 2 IMPLEMENTATION
## Teacher Tools · Parent Reports · Institution Analytics
## Run from C:\dev\6icube-ai

---

## WHAT WEEK 2 BUILDS

```
TEACHER TOOLS:
  POST /lesson-plan/generate         F1 · T10
  POST /lesson-plan/differentiate    F3 · T10 + T13
  POST /period-plan/generate         F2 · T10
  POST /exit-ticket/generate         F5 · T10
  POST /rubric/generate              F6 · T08a + T10

ASSESSMENT:
  POST /assessment/generate          E1 · T08a
  POST /assessment/feedback          E3 · T08a + T09

PARENT SURFACE:
  POST /parent-report/generate       G1 · T11
  POST /parent-alert/generate        G2 · T11

INSTITUTION ANALYTICS:
  POST /institution/gap-analyze      H1 · T12
  POST /institution/insight          H2 · T12

TOTAL NEW ENDPOINTS: 11
TOTAL AFTER WEEK 2:  24
```

---

## STEP 1 — app/services/lesson_plan_service.py

```python
import json
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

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
    """
    Generate lesson plan for a chapter.
    READS: class_performance_snapshot, syllabus_chapter_allocation
    WRITES: lesson_plans
    """
    # Get class performance context
    perf = await fetch_one(
        """SELECT avg_readiness, students_at_risk_count
           FROM class_performance_snapshot
           WHERE teacher_id=$1
           ORDER BY snapshot_date DESC LIMIT 1""",
        teacher_id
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

    # Write to lesson_plans
    import uuid
    plan_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO lesson_plans
           (plan_id, teacher_id, chapter_code, grade_level,
            duration_minutes, lesson_plan_data, created_at)
           VALUES ($1, $2, $3, $4, $5, $6::jsonb, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(plan_id), uuid.UUID(teacher_id) if teacher_id else None,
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
    """
    Generate differentiated instruction for 3 learner levels.
    READS: classroom_student_groups (T13)
    """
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
```

---

## STEP 2 — app/services/period_plan_service.py

```python
import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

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
    """
    Generate period-by-period plan for a chapter.
    READS: syllabus_chapter_allocation, class_performance_snapshot
    WRITES: period_plans
    """
    # Get exam weightage context
    syllabus = await fetch_one(
        """SELECT weightage_pct, is_high_priority
           FROM exam_syllabus_map
           WHERE chapter_code=$1 AND board_code=$2 LIMIT 1""",
        chapter_code, board_code
    )
    weightage = float(syllabus["weightage_pct"]) if syllabus else 5.0
    high_priority = bool(syllabus["is_high_priority"]) if syllabus else False

    user_message = f"""
Plan {period_count} periods of {minutes_per_period} minutes each for:
- Chapter: {chapter_code}
- Grade: {grade_level} | Board: {board_code}
- Exam weightage: {weightage:.1f}% {'(HIGH PRIORITY — exam favourite)' if high_priority else ''}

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

    # Write period_plans
    for period in plan_data.get("periods", []):
        period_id = str(uuid.uuid4())
        await execute(
            """INSERT INTO period_plans
               (period_id, teacher_id, chapter_code, period_number,
                grade_level, period_plan_data, created_at)
               VALUES ($1, $2, $3, $4, $5, $6::jsonb, NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(period_id),
            uuid.UUID(teacher_id) if teacher_id else None,
            chapter_code,
            period["period_number"],
            grade_level,
            json.dumps(period)
        )

    return plan_data
```

---

## STEP 3 — app/services/assessment_service.py

```python
import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

ASSESSMENT_SYSTEM = """You are an expert Indian K12 assessment designer.
Generate assessments aligned with DCAERO framework and board exam patterns.

Return ONLY valid JSON:
{
  "assessment_title": "string",
  "total_marks": 20,
  "duration_minutes": 30,
  "questions": [
    {
      "question_id": "q1",
      "question_text": "The question",
      "question_type": "mcq|short_answer|long_answer|fill_blank|true_false",
      "marks": 2,
      "options": ["A) ...", "B) ...", "C) ...", "D) ..."],
      "correct_answer": "A",
      "explanation": "Why this is correct",
      "dcaero_dimension": "D|C|A|E|R|O",
      "difficulty": "easy|medium|hard",
      "bloom_level": "Remember|Understand|Apply|Analyze|Evaluate|Create"
    }
  ],
  "marking_scheme": "Brief marking guidance"
}"""

EXIT_TICKET_SYSTEM = """Generate a 3-question exit ticket (5-minute end-of-class check).
Questions: 1 easy (recall) + 1 medium (understanding) + 1 hard (application).

Return ONLY valid JSON:
{
  "questions": [
    {"question": "string", "type": "mcq|short", "marks": 1, "answer": "string", "difficulty": "easy|medium|hard"}
  ],
  "purpose": "What this exit ticket checks"
}"""

RUBRIC_SYSTEM = """Generate a detailed assessment rubric for subjective evaluation.

Return ONLY valid JSON:
{
  "rubric_title": "string",
  "total_marks": 10,
  "criteria": [
    {
      "criterion": "Understanding of concept",
      "weight_marks": 4,
      "levels": {
        "excellent": {"marks": 4, "description": "..."},
        "good":      {"marks": 3, "description": "..."},
        "average":   {"marks": 2, "description": "..."},
        "poor":      {"marks": 1, "description": "..."}
      }
    }
  ],
  "exemplar_answer": "A model top-marks answer"
}"""


async def generate_assessment(
    concept_id: str,
    assessment_type: str,
    grade_level: int,
    board_code: str,
    question_count: int,
    llm: ILLMProvider
) -> dict:
    """
    Generate questions for a concept.
    READS: exam_syllabus_map, readiness_scores (context)
    WRITES: topic_assessment_assignments (via caller)
    """
    # Get exam pattern
    syllabus = await fetch_one(
        "SELECT weightage_pct, exam_pattern_notes FROM exam_syllabus_map WHERE concept_id=$1::uuid AND board_code=$2 LIMIT 1",
        concept_id, board_code
    )
    pattern_notes = syllabus["exam_pattern_notes"] if syllabus else "Standard board exam pattern"

    user_message = f"""
Generate {question_count} questions for:
- Concept: {concept_id}
- Type: {assessment_type} (strength_confirmation = test mastery | weakness_probe = find gaps)
- Grade: {grade_level} | Board: {board_code}
- Exam pattern: {pattern_notes}

Mix question types: MCQ (50%) + short answer (30%) + application (20%).
Total marks: {question_count * 2}
"""

    messages = [
        LLMMessage(role="system", content=ASSESSMENT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=2000, response_format="json_object")
    return json.loads(response.content)


async def generate_exit_ticket(
    concept_taught: str,
    grade_level: int,
    llm: ILLMProvider
) -> dict:
    """Quick 3-question end-of-period check."""
    messages = [
        LLMMessage(role="system", content=EXIT_TICKET_SYSTEM),
        LLMMessage(role="user", content=f"Concept just taught: {concept_taught}\nGrade: {grade_level}")
    ]
    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=800, response_format="json_object")
    return json.loads(response.content)


async def generate_rubric(
    question_text: str,
    concept: str,
    total_marks: int,
    llm: ILLMProvider
) -> dict:
    """Generate marking rubric for subjective question."""
    messages = [
        LLMMessage(role="system", content=RUBRIC_SYSTEM),
        LLMMessage(role="user", content=f"Question: {question_text}\nConcept: {concept}\nTotal marks: {total_marks}")
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=1000, response_format="json_object")
    return json.loads(response.content)


async def generate_assessment_feedback(
    student_id: str,
    concept_id: str,
    dcaero_scores: dict,
    prior_readiness: float,
    new_readiness: float,
    language: str,
    llm: ILLMProvider
) -> str:
    """
    Personalized feedback after assessment.
    READS: student_tutor_preferences (mode preference)
    WRITES: nestham_followup_queue
    """
    strongest = max(dcaero_scores, key=dcaero_scores.get)
    weakest   = min(dcaero_scores, key=dcaero_scores.get)
    improved  = new_readiness > prior_readiness
    delta     = abs(new_readiness - prior_readiness)

    dimension_names = {
        "D": "depth of understanding", "C": "critical thinking",
        "A": "application",            "E": "engagement",
        "R": "retention",              "O": "originality"
    }

    user_message = f"""
Write encouraging, personalized feedback (3-4 sentences) for a Grade student after their assessment.

Context:
- Prior readiness: {prior_readiness:.0%} → New readiness: {new_readiness:.0%}
- {'Improved by' if improved else 'Dropped by'} {delta:.0%}
- Strongest dimension: {dimension_names.get(strongest, strongest)} ({dcaero_scores[strongest]:.0%})
- Weakest dimension: {dimension_names.get(weakest, weakest)} ({dcaero_scores[weakest]:.0%})

Tone: warm, encouraging, specific. Like a good tutor talking to a student.
Language: {language}
End with one specific action they should take next.
"""

    messages = [
        LLMMessage(role="system", content="You are a warm, encouraging tutor giving personalized feedback to a student."),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.6, max_tokens=300)
    feedback_text = response.content

    # Write to nestham_followup_queue
    import uuid
    await execute(
        """INSERT INTO nestham_followup_queue
           (followup_id, student_id, followup_type_code, message_text, scheduled_at, status)
           VALUES ($1, $2, 'assessment_feedback', $3, NOW(), 'pending')
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())), uuid.UUID(student_id), feedback_text
    )

    return feedback_text
```

---

## STEP 4 — app/services/parent_service.py

```python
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


async def generate_parent_report(
    student_id: str,
    parent_language: str,
    llm: ILLMProvider
) -> dict:
    """
    Generate weekly parent report.
    READS: student_engagement_stats, readiness_scores, study_plan_items,
           class_risk_flags, parent_student_links
    WRITES: parent_weekly_report
    """
    sid = uuid.UUID(student_id)

    # Gather student data
    engagement = await fetch_one(
        "SELECT reading_streak_days, total_time_read_seconds, last_activity_date FROM student_engagement_stats WHERE student_id=$1",
        sid
    )

    # Recent readiness improvements
    readiness_rows = await fetch_all(
        """SELECT overall_readiness FROM readiness_scores
           WHERE student_id=$1 ORDER BY last_evaluated_at DESC LIMIT 5""",
        sid
    )
    avg_readiness = sum(float(r["overall_readiness"]) for r in readiness_rows) / len(readiness_rows) if readiness_rows else 0.5

    # Completed plan items this week
    completed = await fetch_one(
        """SELECT COUNT(*) as count FROM study_plan_items spi
           JOIN study_plans sp ON spi.plan_id = sp.plan_id
           WHERE sp.student_id=$1 AND spi.status='completed'
           AND spi.completed_at >= NOW() - INTERVAL '7 days'""",
        sid
    )
    items_completed = int(completed["count"]) if completed else 0

    # Risk flags
    risk = await fetch_one(
        "SELECT risk_type FROM class_risk_flags WHERE student_id=$1 AND is_active=true ORDER BY created_at DESC LIMIT 1",
        sid
    )

    streak = int(engagement["reading_streak_days"]) if engagement else 0
    total_hours = int(engagement["total_time_read_seconds"]) // 3600 if engagement else 0

    user_message = f"""
Generate a weekly parent report for a student with this data:
- Study streak: {streak} days
- Total study time this week: ~{min(total_hours, 14)} hours
- Topics completed this week: {items_completed}
- Average readiness score: {avg_readiness:.0%}
- Any concern: {risk["risk_type"] if risk else "None"}
- Overall status: {'🟢 Good progress' if avg_readiness > 0.6 and not risk else '🟡 Needs attention' if not risk else '🔴 Needs support'}

Write for a parent who wants to know: Is my child learning? Are they putting in effort? What should I do?
"""

    messages = [
        LLMMessage(role="system", content=PARENT_REPORT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.5, max_tokens=800, response_format="json_object")
    report_data = json.loads(response.content)

    # Translate if parent language is not English
    if parent_language != "en":
        for key in ["what_learned", "strengths", "attention_needed", "encouragement"]:
            if report_data.get(key):
                report_data[key] = await translate_text(report_data[key], "en", parent_language)

    # Write to parent_weekly_report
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
    """
    Generate contextual parent alert.
    READS: class_risk_flags, student_milestones
    WRITES: parent_notifications
    """
    alert_contexts = {
        "risk_academic":   "Student's readiness scores have dropped significantly",
        "risk_engagement": "Student hasn't studied in several days",
        "milestone":       "Student achieved a learning milestone",
        "exam_countdown":  "Important exam is approaching",
        "streak_broken":   "Student's study streak was broken",
        "streak_achieved": "Student reached a great study streak"
    }

    context_text = alert_contexts.get(alert_type, alert_type)
    extra = json.dumps(context) if context else ""

    messages = [
        LLMMessage(role="system", content=PARENT_ALERT_SYSTEM),
        LLMMessage(role="user", content=f"Alert reason: {context_text}\nExtra context: {extra}\nParent language: {parent_language}")
    ]

    response = await llm.complete(messages=messages, temperature=0.5, max_tokens=300, response_format="json_object")
    alert_data = json.loads(response.content)

    if parent_language != "en" and alert_data.get("message"):
        alert_data["message"] = await translate_text(alert_data["message"], "en", parent_language)

    # Write to parent_notifications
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
```

---

## STEP 5 — app/services/institution_service.py

```python
import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

GAP_THRESHOLDS = {
    "critical": 0.30,
    "severe":   0.50,
    "moderate": 0.65,
    "mild":     0.80
}

INSIGHT_SYSTEM = """You are an educational data analyst.
Generate 3-5 clear, actionable insights from institution performance data.
Write for a school principal — plain language, no technical jargon.

Return ONLY valid JSON:
{
  "summary": "One sentence overall assessment",
  "insights": [
    {
      "title": "Short insight title",
      "finding": "What the data shows",
      "impact": "Why this matters",
      "action": "Specific thing the school should do"
    }
  ],
  "priority_actions": ["Top 3 actions ranked by urgency"]
}"""


async def analyze_institution_gaps(institution_id: str) -> dict:
    """
    Identify institution-wide curriculum gaps.
    READS: readiness_scores (all students), exam_syllabus_map
    WRITES: curriculum_gap_analysis
    PURE ALGORITHMIC — no LLM.
    """
    iid = uuid.UUID(institution_id)

    # Get all readiness scores for institution students
    rows = await fetch_all(
        """SELECT rs.concept_id, AVG(rs.overall_readiness) as avg_readiness,
                  COUNT(*) as student_count
           FROM readiness_scores rs
           JOIN student_academic_class sac ON sac.student_id = rs.student_id
           WHERE sac.institution_id=$1
           GROUP BY rs.concept_id""",
        iid
    )

    if not rows:
        return {"institution_id": institution_id, "gaps": [], "total_concepts": 0}

    gaps = []
    for row in rows:
        avg_r = float(row["avg_readiness"])
        count = int(row["student_count"])
        concept_id = str(row["concept_id"])

        # Determine severity
        if avg_r < GAP_THRESHOLDS["critical"]:
            severity = "critical"
        elif avg_r < GAP_THRESHOLDS["severe"]:
            severity = "severe"
        elif avg_r < GAP_THRESHOLDS["moderate"]:
            severity = "moderate"
        elif avg_r < GAP_THRESHOLDS["mild"]:
            severity = "mild"
        else:
            continue  # no gap

        # Get exam weightage
        syllabus = await fetch_one(
            "SELECT weightage_pct FROM exam_syllabus_map WHERE concept_id=$1::uuid LIMIT 1",
            concept_id
        )
        weightage = float(syllabus["weightage_pct"]) if syllabus else 3.0
        priority_score = (1 - avg_r) * weightage

        gap = {
            "concept_id":     concept_id,
            "avg_readiness":  round(avg_r, 3),
            "severity":       severity,
            "student_count":  count,
            "exam_weightage": weightage,
            "priority_score": round(priority_score, 3)
        }
        gaps.append(gap)

        # Write to curriculum_gap_analysis
        await execute(
            """INSERT INTO curriculum_gap_analysis
               (gap_id, institution_id, concept_id, avg_readiness,
                gap_severity, student_count, exam_relevance_score, priority_score, analyzed_at)
               VALUES ($1, $2, $3::uuid, $4, $5, $6, $7, $8, NOW())
               ON CONFLICT (institution_id, concept_id)
               DO UPDATE SET
                 avg_readiness=$4, gap_severity=$5, student_count=$6,
                 exam_relevance_score=$7, priority_score=$8, analyzed_at=NOW()""",
            uuid.UUID(str(uuid.uuid4())), iid, concept_id,
            avg_r, severity, count, weightage, priority_score
        )

    gaps.sort(key=lambda x: x["priority_score"], reverse=True)

    return {
        "institution_id": institution_id,
        "total_concepts":  len(rows),
        "gaps_found":      len(gaps),
        "critical_count":  sum(1 for g in gaps if g["severity"] == "critical"),
        "severe_count":    sum(1 for g in gaps if g["severity"] == "severe"),
        "top_gaps":        gaps[:10]
    }


async def generate_institution_insight(
    institution_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Plain-language insights from institution data.
    READS: institution_performance_snapshot, curriculum_gap_analysis, institution_benchmarking
    """
    # Get performance snapshot
    snapshot = await fetch_one(
        """SELECT avg_readiness_score, total_students, completion_rate_pct,
                  percentile_rank
           FROM institution_performance_snapshot
           WHERE institution_id=$1
           ORDER BY snapshot_date DESC LIMIT 1""",
        uuid.UUID(institution_id)
    )

    # Top 3 gaps
    gaps = await fetch_all(
        """SELECT concept_id, avg_readiness, gap_severity
           FROM curriculum_gap_analysis
           WHERE institution_id=$1
           ORDER BY priority_score DESC LIMIT 3""",
        uuid.UUID(institution_id)
    )

    if not snapshot:
        return {"error": "No performance data available"}

    user_message = f"""
Institution performance data:
- Total students: {snapshot['total_students']}
- Average readiness: {float(snapshot['avg_readiness_score']):.0%}
- Plan completion rate: {float(snapshot['completion_rate_pct']):.0%}
- Percentile rank: {snapshot['percentile_rank']}th percentile

Top 3 curriculum gaps:
{json.dumps([{"concept": str(g["concept_id"]), "readiness": float(g["avg_readiness"]):.0%, "severity": g["gap_severity"]} for g in gaps], indent=2)}

Generate insights for the school principal.
"""

    messages = [
        LLMMessage(role="system", content=INSIGHT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=1000, response_format="json_object")
    return json.loads(response.content)
```

---

## STEP 6 — app/routers/lesson_plan.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.lesson_plan_service import generate_lesson_plan, differentiate_lesson
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/lesson-plan", tags=["Lesson Plan"])

class LessonPlanRequest(BaseModel):
    teacher_id: str = ""
    chapter_code: str
    grade_level: int
    duration_minutes: int = 45
    board_code: str = "CBSE"

class DifferentiateRequest(BaseModel):
    concept: str
    grade_level: int
    advanced_count: int = 5
    struggling_count: int = 8

@router.post("/generate")
async def generate(req: LessonPlanRequest):
    llm = get_llm_provider()
    return await generate_lesson_plan(
        req.teacher_id, req.chapter_code, req.grade_level,
        req.duration_minutes, req.board_code, llm
    )

@router.post("/differentiate")
async def differentiate(req: DifferentiateRequest):
    llm = get_llm_provider()
    return await differentiate_lesson(
        req.concept, req.grade_level,
        req.advanced_count, req.struggling_count, llm
    )
```

---

## STEP 7 — app/routers/period_plan.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.period_plan_service import generate_period_plan
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/period-plan", tags=["Period Plan"])

class PeriodPlanRequest(BaseModel):
    teacher_id: str = ""
    chapter_code: str
    period_count: int = 5
    minutes_per_period: int = 45
    grade_level: int
    board_code: str = "CBSE"

@router.post("/generate")
async def generate(req: PeriodPlanRequest):
    llm = get_llm_provider()
    return await generate_period_plan(
        req.teacher_id, req.chapter_code, req.period_count,
        req.minutes_per_period, req.grade_level, req.board_code, llm
    )
```

---

## STEP 8 — app/routers/assessment.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.assessment_service import (
    generate_assessment, generate_exit_ticket,
    generate_rubric, generate_assessment_feedback
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/assessment", tags=["Assessment"])

class AssessmentRequest(BaseModel):
    concept_id: str
    assessment_type: str = "weakness_probe"
    grade_level: int = 9
    board_code: str = "CBSE"
    question_count: int = 5

class ExitTicketRequest(BaseModel):
    concept_taught: str
    grade_level: int = 9

class RubricRequest(BaseModel):
    question_text: str
    concept: str
    total_marks: int = 10

class FeedbackRequest(BaseModel):
    student_id: str
    concept_id: str
    dcaero_scores: dict
    prior_readiness: float
    new_readiness: float
    language: str = "en"

@router.post("/generate")
async def generate(req: AssessmentRequest):
    llm = get_llm_provider()
    return await generate_assessment(
        req.concept_id, req.assessment_type,
        req.grade_level, req.board_code, req.question_count, llm
    )

@router.post("/exit-ticket")
async def exit_ticket(req: ExitTicketRequest):
    llm = get_llm_provider()
    return await generate_exit_ticket(req.concept_taught, req.grade_level, llm)

@router.post("/rubric")
async def rubric(req: RubricRequest):
    llm = get_llm_provider()
    return await generate_rubric(req.question_text, req.concept, req.total_marks, llm)

@router.post("/feedback")
async def feedback(req: FeedbackRequest):
    llm = get_llm_provider()
    return await generate_assessment_feedback(
        req.student_id, req.concept_id, req.dcaero_scores,
        req.prior_readiness, req.new_readiness, req.language, llm
    )
```

---

## STEP 9 — app/routers/parent.py

```python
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
```

---

## STEP 10 — app/routers/institution.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.institution_service import (
    analyze_institution_gaps, generate_institution_insight
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/institution", tags=["Institution"])

class InstitutionRequest(BaseModel):
    institution_id: str

@router.post("/gap-analyze")
async def gap_analyze(req: InstitutionRequest):
    return await analyze_institution_gaps(req.institution_id)

@router.post("/insight")
async def insight(req: InstitutionRequest):
    llm = get_llm_provider()
    return await generate_institution_insight(req.institution_id, llm)
```

---

## STEP 11 — Update main.py

Add all 5 new routers to main.py:

```python
# ADD to imports:
from app.routers import (
    dcaero, cmi, tutor, study_plan, voice, docs,
    lesson_plan, period_plan, assessment, parent, institution
)

# ADD these lines with other app.include_router calls:
app.include_router(lesson_plan.router)
app.include_router(period_plan.router)
app.include_router(assessment.router)
app.include_router(parent.router)
app.include_router(institution.router)
```

---

## STEP 12 — Verify

```bash
python -c "
from app.services.lesson_plan_service import generate_lesson_plan
from app.services.period_plan_service import generate_period_plan
from app.services.assessment_service import generate_assessment
from app.services.parent_service import generate_parent_report
from app.services.institution_service import analyze_institution_gaps
print('All Week 2 imports OK')
"

uvicorn main:app --host 0.0.0.0 --port 5001 --reload
```

---

## REPORT

```
Files created:
  app/services/lesson_plan_service.py   ✅ / ❌
  app/services/period_plan_service.py   ✅ / ❌
  app/services/assessment_service.py    ✅ / ❌
  app/services/parent_service.py        ✅ / ❌
  app/services/institution_service.py   ✅ / ❌
  app/routers/lesson_plan.py            ✅ / ❌
  app/routers/period_plan.py            ✅ / ❌
  app/routers/assessment.py             ✅ / ❌
  app/routers/parent.py                 ✅ / ❌
  app/routers/institution.py            ✅ / ❌
  main.py updated                       ✅ / ❌

Import check:   ✅ / ❌
Server starts:  ✅ / ❌

New endpoints (11):
  POST /lesson-plan/generate
  POST /lesson-plan/differentiate
  POST /period-plan/generate
  POST /assessment/generate
  POST /assessment/exit-ticket
  POST /assessment/rubric
  POST /assessment/feedback
  POST /parent/report/generate
  POST /parent/alert/generate
  POST /institution/gap-analyze
  POST /institution/insight

Total endpoints: 24
```

---
*6icube-ai Week 2 · Teacher Tools · Parent Reports · Institution Analytics*
*11 new endpoints · Groq LLM · pure algorithmic where possible*
*Paste into Claude Code from C:\dev\6icube-ai*
