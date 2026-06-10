import json
import uuid
from app.db.client import fetch_one, fetch_all, execute
from app.providers.llm_provider import ILLMProvider, LLMMessage

DCAERO_WEIGHTS = {
    "D": 0.25,
    "C": 0.20,
    "A": 0.20,
    "E": 0.15,
    "R": 0.15,
    "O": 0.05
}

CMI_SIGNAL_WEIGHTS = {
    "dcaero_avg":          0.35,
    "readiness_trend":     0.25,
    "plan_adherence":      0.15,
    "engagement_depth":    0.15,
    "doubt_resolution":    0.10
}


async def compute_cmi_delta(student_id: str) -> dict:
    """
    Compute CMI change for student after a learning event.
    Pure algorithmic — no LLM needed.
    READS: readiness_scores, study_plan_items, student_engagement_stats,
           doubt_sessions, concept_mastery_index
    WRITES: concept_mastery_index
    """
    sid = uuid.UUID(student_id)

    readiness_data = await fetch_all(
        """SELECT overall_readiness, d_score, c_score, a_score, e_score, r_score, o_score
           FROM readiness_scores WHERE student_id=$1""",
        sid
    )

    if not readiness_data:
        return {"cmi_delta": 0.0, "new_cmi": 0.0, "signals": {}}

    dcaero_avg = sum(r["overall_readiness"] for r in readiness_data) / len(readiness_data)

    trend_data = await fetch_all(
        """SELECT overall_readiness, last_evaluated_at
           FROM readiness_scores
           WHERE student_id=$1
           ORDER BY last_evaluated_at DESC LIMIT 20""",
        sid
    )
    readiness_trend = 0.5
    if len(trend_data) >= 2:
        recent = float(trend_data[0]["overall_readiness"])
        older = float(trend_data[-1]["overall_readiness"])
        readiness_trend = min(1.0, max(0.0, 0.5 + (recent - older)))

    plan_data = await fetch_one(
        """SELECT
             COUNT(*) FILTER (WHERE status='completed') as completed,
             COUNT(*) FILTER (WHERE scheduled_date <= CURRENT_DATE) as due
           FROM study_plan_items spi
           JOIN study_plans sp ON spi.plan_id = sp.plan_id
           WHERE sp.student_id=$1 AND sp.is_active=true""",
        sid
    )
    plan_adherence = 0.5
    if plan_data and plan_data["due"] and plan_data["due"] > 0:
        plan_adherence = min(1.0, plan_data["completed"] / plan_data["due"])

    engagement = await fetch_one(
        "SELECT reading_streak_days, total_time_read_seconds "
        "FROM student_engagement_stats WHERE student_id=$1",
        sid
    )
    engagement_depth = 0.3
    if engagement:
        streak_score = min(1.0, engagement["reading_streak_days"] / 30)
        time_score = min(1.0, engagement["total_time_read_seconds"] / (30 * 3600))
        engagement_depth = (streak_score + time_score) / 2

    doubt_data = await fetch_one(
        """SELECT
             COUNT(*) FILTER (WHERE resolution_status='resolved') as resolved,
             COUNT(*) as total
           FROM doubt_sessions WHERE student_id=$1""",
        sid
    )
    doubt_resolution = 0.5
    if doubt_data and doubt_data["total"] > 0:
        doubt_resolution = doubt_data["resolved"] / doubt_data["total"]

    signals = {
        "dcaero_avg":       dcaero_avg,
        "readiness_trend":  readiness_trend,
        "plan_adherence":   plan_adherence,
        "engagement_depth": engagement_depth,
        "doubt_resolution": doubt_resolution
    }

    new_cmi = sum(
        signals[k] * CMI_SIGNAL_WEIGHTS[k]
        for k in CMI_SIGNAL_WEIGHTS
    )

    existing = await fetch_one(
        "SELECT cmi_value FROM concept_mastery_index "
        "WHERE student_id=$1 ORDER BY computed_at DESC LIMIT 1",
        sid
    )
    old_cmi = float(existing["cmi_value"]) if existing else 0.0
    cmi_delta = new_cmi - old_cmi

    await execute(
        """INSERT INTO concept_mastery_index
           (student_id, cmi_value, cmi_delta, signal_breakdown, computed_at)
           VALUES ($1, $2, $3, $4::jsonb, NOW())""",
        sid, new_cmi, cmi_delta,
        json.dumps(signals)
    )

    return {
        "student_id": student_id,
        "new_cmi": round(new_cmi, 4),
        "cmi_delta": round(cmi_delta, 4),
        "signals": {k: round(v, 4) for k, v in signals.items()},
        "concept_count": len(readiness_data)
    }


CMI_TRAJECTORY_SYSTEM = """You are an educational data analyst.
Predict a student's CMI trajectory based on their learning patterns.

Return ONLY valid JSON:
{
  "current_cmi": 0.45,
  "projections": {
    "30_days":  {"cmi": 0.55, "confidence": "high|medium|low"},
    "60_days":  {"cmi": 0.65, "confidence": "high|medium|low"},
    "90_days":  {"cmi": 0.72, "confidence": "medium"}
  },
  "at_risk_concepts": ["concept_id_1", "concept_id_2"],
  "milestone_predictions": [
    {"milestone": "Reach 0.60 CMI", "estimated_days": 25}
  ],
  "recommendation": "What student should focus on to improve trajectory"
}"""


async def compute_cmi_trajectory(student_id: str, llm: ILLMProvider) -> dict:
    """
    Predict CMI over next 30/60/90 days.
    READS: concept_mastery_index (history), study_plan_items, exam_syllabus_map
    """
    sid = uuid.UUID(student_id)

    cmi_history = await fetch_all(
        """SELECT cmi_value, cmi_delta, computed_at
           FROM concept_mastery_index
           WHERE student_id=$1
           ORDER BY computed_at DESC LIMIT 30""",
        sid
    )

    if not cmi_history:
        return {"error": "No CMI history found", "student_id": student_id}

    current_cmi  = float(cmi_history[0]["cmi_value"])
    history_vals = [float(r["cmi_value"]) for r in cmi_history]

    if len(history_vals) >= 2:
        recent_trend = (history_vals[0] - history_vals[-1]) / len(history_vals)
    else:
        recent_trend = 0.0

    weak_concepts = await fetch_all(
        """SELECT concept_id FROM readiness_scores
           WHERE student_id=$1 AND overall_readiness < 0.4
           ORDER BY overall_readiness ASC LIMIT 5""",
        sid
    )
    at_risk = [str(r["concept_id"]) for r in weak_concepts]

    plan_data = await fetch_one(
        """SELECT
             COUNT(*) FILTER (WHERE status='completed') as done,
             COUNT(*) FILTER (WHERE scheduled_date <= CURRENT_DATE) as due
           FROM study_plan_items spi
           JOIN study_plans sp ON spi.plan_id = sp.plan_id
           WHERE sp.student_id=$1 AND sp.is_active=true""",
        sid
    )
    adherence = (plan_data["done"] / plan_data["due"]) if plan_data and plan_data["due"] else 0.5

    user_message = f"""
Predict CMI trajectory for a student:
- Current CMI: {current_cmi:.3f}
- Recent trend (per day): {recent_trend:+.4f}
- Plan adherence: {float(adherence):.0%}
- At-risk concepts count: {len(at_risk)}
- Data points available: {len(history_vals)} days

Project realistic 30/60/90-day CMI values.
Consider: current momentum + adherence + concept gaps.
"""

    messages = [
        LLMMessage(role="system", content=CMI_TRAJECTORY_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.2, max_tokens=600, response_format="json_object")
    result = json.loads(response.content)
    result["at_risk_concepts"] = at_risk
    result["current_cmi"] = current_cmi
    return result


async def get_cmi_radar_data(student_id: str) -> dict:
    """
    Generate CMI radar chart data (6 DCAERO dimensions).
    READS: dcaero_evaluation_log, readiness_scores
    Pure algorithmic — no LLM.
    """
    sid = uuid.UUID(student_id)

    scores = await fetch_one(
        """SELECT
             AVG(d_score) as d_avg, AVG(c_score) as c_avg,
             AVG(a_score) as a_avg, AVG(e_score) as e_avg,
             AVG(r_score) as r_avg, AVG(o_score) as o_avg,
             AVG(overall_readiness) as overall_avg,
             COUNT(DISTINCT concept_id) as concepts_assessed
           FROM dcaero_evaluation_log
           WHERE student_id=$1""",
        sid
    )

    if not scores or not scores["concepts_assessed"]:
        return {
            "student_id": student_id,
            "radar_data": {
                "depth_of_understanding": 0,
                "critical_thinking": 0,
                "application_skill": 0,
                "engagement_quality": 0,
                "retention_rate": 0,
                "originality_index": 0
            },
            "overall_cmi": 0,
            "concepts_assessed": 0
        }

    return {
        "student_id": student_id,
        "radar_data": {
            "depth_of_understanding": round(float(scores["d_avg"] or 0), 3),
            "critical_thinking":      round(float(scores["c_avg"] or 0), 3),
            "application_skill":      round(float(scores["a_avg"] or 0), 3),
            "engagement_quality":     round(float(scores["e_avg"] or 0), 3),
            "retention_rate":         round(float(scores["r_avg"] or 0), 3),
            "originality_index":      round(float(scores["o_avg"] or 0), 3)
        },
        "overall_cmi":        round(float(scores["overall_avg"] or 0), 3),
        "concepts_assessed":  int(scores["concepts_assessed"])
    }
