import json
import uuid
from datetime import date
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
    Identify institution-wide curriculum gaps. Pure algorithmic — no LLM.
    READS: readiness_scores, exam_syllabus_map
    WRITES: curriculum_gap_analysis
    """
    iid = uuid.UUID(institution_id)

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
        avg_r     = float(row["avg_readiness"])
        count     = int(row["student_count"])
        concept_id = str(row["concept_id"])

        if avg_r < GAP_THRESHOLDS["critical"]:
            severity = "critical"
        elif avg_r < GAP_THRESHOLDS["severe"]:
            severity = "severe"
        elif avg_r < GAP_THRESHOLDS["moderate"]:
            severity = "moderate"
        elif avg_r < GAP_THRESHOLDS["mild"]:
            severity = "mild"
        else:
            continue

        syllabus = await fetch_one(
            "SELECT weightage_pct FROM exam_syllabus_map WHERE concept_id=$1::uuid LIMIT 1",
            concept_id
        )
        weightage      = float(syllabus["weightage_pct"]) if syllabus else 3.0
        priority_score = (1 - avg_r) * weightage

        gaps.append({
            "concept_id":     concept_id,
            "avg_readiness":  round(avg_r, 3),
            "severity":       severity,
            "student_count":  count,
            "exam_weightage": weightage,
            "priority_score": round(priority_score, 3)
        })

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
    snapshot = await fetch_one(
        """SELECT avg_readiness_score, total_students, completion_rate_pct, percentile_rank
           FROM institution_performance_snapshot
           WHERE institution_id=$1
           ORDER BY snapshot_date DESC LIMIT 1""",
        uuid.UUID(institution_id)
    )

    gaps = await fetch_all(
        """SELECT concept_id, avg_readiness, gap_severity
           FROM curriculum_gap_analysis
           WHERE institution_id=$1
           ORDER BY priority_score DESC LIMIT 3""",
        uuid.UUID(institution_id)
    )

    if not snapshot:
        return {"error": "No performance data available"}

    # Build gap summary outside the f-string to avoid format-spec-in-dict issues
    gap_summary = [
        {
            "concept":   str(g["concept_id"]),
            "readiness": f"{float(g['avg_readiness']):.0%}",
            "severity":  g["gap_severity"]
        }
        for g in gaps
    ]

    user_message = f"""
Institution performance data:
- Total students: {snapshot['total_students']}
- Average readiness: {float(snapshot['avg_readiness_score']):.0%}
- Plan completion rate: {float(snapshot['completion_rate_pct']):.0%}
- Percentile rank: {snapshot['percentile_rank']}th percentile

Top 3 curriculum gaps:
{json.dumps(gap_summary, indent=2)}

Generate insights for the school principal.
"""

    messages = [
        LLMMessage(role="system", content=INSIGHT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=1000, response_format="json_object")
    return json.loads(response.content)


RISK_SYSTEM = """You are an educational intervention specialist.
Based on student data patterns, identify at-risk students and suggest interventions.

Return ONLY valid JSON:
{
  "at_risk_students": [
    {
      "student_id": "string",
      "risk_score": 0.75,
      "risk_type": "academic|engagement|exam_readiness|wellbeing",
      "risk_indicators": ["Readiness dropped 20% in 2 weeks", "No activity for 5 days"],
      "recommended_intervention": "Specific action teacher should take",
      "urgency": "immediate|this_week|monitor"
    }
  ],
  "class_health_score": 0.65,
  "summary": "Brief summary for teacher"
}"""


async def analyze_class_risk(
    classroom_id: str,
    teacher_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Identify at-risk students in a classroom.
    READS: readiness_scores, student_engagement_stats, study_plan_items
    WRITES: class_risk_flags, teacher_interventions
    """
    students = await fetch_all(
        """SELECT sac.student_id
           FROM student_academic_class sac
           WHERE sac.classroom_id=$1::uuid AND sac.status='active'""",
        classroom_id
    )

    if not students:
        return {"error": "No students found in classroom", "classroom_id": classroom_id}

    student_risks = []
    for s in students:
        sid = s["student_id"]

        recent = await fetch_all(
            "SELECT overall_readiness FROM readiness_scores WHERE student_id=$1 ORDER BY last_evaluated_at DESC LIMIT 5",
            sid
        )
        avg_r = sum(float(r["overall_readiness"]) for r in recent) / len(recent) if recent else 0.5

        eng = await fetch_one(
            "SELECT reading_streak_days, last_activity_date FROM student_engagement_stats WHERE student_id=$1",
            sid
        )
        days_inactive = 0
        if eng and eng["last_activity_date"]:
            days_inactive = (date.today() - eng["last_activity_date"]).days

        overdue = await fetch_one(
            """SELECT COUNT(*) as cnt FROM study_plan_items spi
               JOIN study_plans sp ON spi.plan_id = sp.plan_id
               WHERE sp.student_id=$1 AND spi.status='pending'
               AND spi.scheduled_date < CURRENT_DATE""",
            sid
        )
        overdue_count = int(overdue["cnt"]) if overdue else 0

        risk_score = 0.0
        if avg_r < 0.4:         risk_score += 0.4
        if days_inactive > 3:   risk_score += 0.3
        if overdue_count > 5:   risk_score += 0.3
        risk_score = min(1.0, risk_score)

        if risk_score > 0.3:
            student_risks.append({
                "student_id": str(sid),
                "avg_readiness": round(avg_r, 3),
                "days_inactive": days_inactive,
                "overdue_items": overdue_count,
                "risk_score": round(risk_score, 3)
            })

    if not student_risks:
        return {"at_risk_students": [], "class_health_score": 1.0, "summary": "All students on track"}

    user_message = f"""
Classroom {classroom_id} risk analysis:
At-risk students data:
{json.dumps(student_risks[:15], indent=2)}

Generate intervention recommendations for each at-risk student.
Prioritize by risk_score (highest first).
"""

    messages = [
        LLMMessage(role="system", content=RISK_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=1500, response_format="json_object")
    result = json.loads(response.content)

    for student in result.get("at_risk_students", []):
        await execute(
            """INSERT INTO class_risk_flags
               (flag_id, student_id, teacher_id, risk_type, risk_score,
                risk_indicators, recommended_intervention, urgency, is_active, created_at)
               VALUES ($1, $2::uuid, $3::uuid, $4, $5, $6, $7, $8, true, NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(str(uuid.uuid4())),
            student["student_id"],
            teacher_id,
            student.get("risk_type", "academic"),
            student.get("risk_score", 0.5),
            json.dumps(student.get("risk_indicators", [])),
            student.get("recommended_intervention", ""),
            student.get("urgency", "monitor")
        )

    return result
