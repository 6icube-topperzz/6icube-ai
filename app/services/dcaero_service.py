import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, fetch_all, execute

DCAERO_SYSTEM_PROMPT = """You are an educational assessment expert evaluating a student's response.

Score the response on exactly 6 dimensions of the DCAERO framework (0.0 to 1.0 each):

D - Depth of Understanding: Does the student show conceptual depth beyond surface facts?
    0.0 = only recalled facts | 0.5 = some understanding | 1.0 = deep conceptual grasp

C - Critical Thinking: Does the student analyze, question, or make inferences?
    0.0 = no analysis | 0.5 = some analysis | 1.0 = strong reasoning

A - Application: Does the student connect concept to real-world or other contexts?
    0.0 = no application | 0.5 = basic application | 1.0 = creative real-world connection

E - Engagement Quality: How engaged and thoughtful is the response?
    0.0 = minimal effort | 0.5 = adequate | 1.0 = highly engaged, detailed

R - Retention: Does the student correctly recall prerequisite concepts?
    0.0 = prerequisite gaps | 0.5 = partial recall | 1.0 = strong foundation

O - Originality: Does the student show novel connections or creative thinking?
    0.0 = no originality | 0.5 = some personal insight | 1.0 = novel connections

Return ONLY valid JSON:
{
  "D": 0.0,
  "C": 0.0,
  "A": 0.0,
  "E": 0.0,
  "R": 0.0,
  "O": 0.0,
  "overall_readiness": 0.0,
  "feedback_text": "Brief feedback in 2 sentences",
  "strongest_dimension": "D",
  "weakest_dimension": "C"
}

overall_readiness = (D*0.25 + C*0.20 + A*0.20 + E*0.15 + R*0.15 + O*0.05)"""


async def score_dcaero(
    student_id: str,
    concept_id: str,
    question_text: str,
    student_response: str,
    assessment_type: str,  # strength_confirmation | weakness_probe
    llm: ILLMProvider
) -> dict:
    """
    Score student response on 6 DCAERO dimensions.
    READS: dcaero_dimension_config, readiness_scores (context)
    WRITES: dcaero_evaluation_log, readiness_scores
    """
    existing_readiness = await fetch_one(
        "SELECT overall_readiness FROM readiness_scores "
        "WHERE student_id=$1 AND concept_id=$2",
        uuid.UUID(student_id), concept_id
    )
    prior_readiness = float(existing_readiness["overall_readiness"]) if existing_readiness else 0.0

    user_message = f"""
Concept being assessed: {concept_id}
Assessment type: {assessment_type}
Student's prior readiness (0-1): {prior_readiness:.2f}
Question: {question_text}
Student's response: {student_response}

Score this response on the DCAERO framework. The prior readiness provides context about the student's level.
"""

    messages = [
        LLMMessage(role="system", content=DCAERO_SYSTEM_PROMPT),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(
        messages=messages,
        temperature=0.1,
        max_tokens=512,
        response_format="json_object"
    )

    scores = json.loads(response.content)

    eval_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO dcaero_evaluation_log
           (log_id, student_id, concept_id, assessment_type,
            d_score, c_score, a_score, e_score, r_score, o_score,
            overall_readiness, feedback_text, model_used)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)""",
        uuid.UUID(eval_id),
        uuid.UUID(student_id),
        concept_id,
        assessment_type,
        scores["D"], scores["C"], scores["A"],
        scores["E"], scores["R"], scores["O"],
        scores["overall_readiness"],
        scores["feedback_text"],
        response.model
    )

    await execute(
        """INSERT INTO readiness_scores
           (student_id, concept_id, overall_readiness, d_score, c_score,
            a_score, e_score, r_score, o_score, last_evaluated_at)
           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW())
           ON CONFLICT (student_id, concept_id)
           DO UPDATE SET
             overall_readiness = $3,
             d_score = $4, c_score = $5, a_score = $6,
             e_score = $7, r_score = $8, o_score = $9,
             last_evaluated_at = NOW()""",
        uuid.UUID(student_id), concept_id,
        scores["overall_readiness"],
        scores["D"], scores["C"], scores["A"],
        scores["E"], scores["R"], scores["O"]
    )

    return {
        "eval_id": eval_id,
        "scores": {
            "D": scores["D"],
            "C": scores["C"],
            "A": scores["A"],
            "E": scores["E"],
            "R": scores["R"],
            "O": scores["O"],
        },
        "overall_readiness": scores["overall_readiness"],
        "feedback_text": scores["feedback_text"],
        "strongest_dimension": scores["strongest_dimension"],
        "weakest_dimension": scores["weakest_dimension"],
        "prior_readiness": prior_readiness,
        "readiness_delta": scores["overall_readiness"] - prior_readiness
    }


CALIBRATE_SYSTEM = """You are an AI prompt engineering expert analyzing tutor performance.
Identify which DCAERO dimensions are consistently under-scored and suggest prompt improvements.

Return ONLY valid JSON:
{
  "weak_dimensions": ["D", "C"],
  "patterns_found": "Description of what's going wrong",
  "prompt_improvements": [
    {
      "dimension": "D",
      "current_issue": "What the current prompt misses",
      "suggested_addition": "Specific text to add to the system prompt"
    }
  ],
  "calibration_confidence": "high|medium|low"
}"""


async def calibrate_prompts(
    mode_id: int,
    concept_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Self-calibrate tutor prompts based on accuracy patterns.
    READS: tutor_accuracy_scores, dcaero_evaluation_log
    WRITES: tutor_accuracy_scores (calibration_notes)
    """
    accuracy_data = await fetch_all(
        """SELECT d_score, c_score, a_score, e_score, r_score, o_score
           FROM dcaero_evaluation_log
           WHERE concept_id=$1
           ORDER BY evaluated_at DESC LIMIT 20""",
        concept_id
    )

    if len(accuracy_data) < 5:
        return {"status": "insufficient_data", "minimum_required": 5, "current": len(accuracy_data)}

    dim_avgs = {}
    for dim in ["d", "c", "a", "e", "r", "o"]:
        vals = [float(r[f"{dim}_score"]) for r in accuracy_data if r[f"{dim}_score"]]
        dim_avgs[dim.upper()] = sum(vals) / len(vals) if vals else 0

    weak_dims = [d for d, avg in dim_avgs.items() if avg < 0.45]

    if not weak_dims:
        return {"status": "no_calibration_needed", "all_dimensions_healthy": True, "averages": dim_avgs}

    user_message = f"""
Tutor Mode {mode_id} performance on concept {concept_id}:
Dimension averages: {json.dumps(dim_avgs)}
Consistently weak dimensions: {weak_dims}

These dimensions score below 0.45 average across 20 student sessions.
Suggest specific prompt improvements to boost these dimensions.
"""

    messages = [
        LLMMessage(role="system", content=CALIBRATE_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=800, response_format="json_object")
    result = json.loads(response.content)
    result["dimension_averages"] = dim_avgs
    result["samples_analyzed"] = len(accuracy_data)
    return result
