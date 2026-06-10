import json
import uuid
from app.db.client import fetch_one, fetch_all, execute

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
