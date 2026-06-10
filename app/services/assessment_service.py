import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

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

DIMENSION_NAMES = {
    "D": "depth of understanding", "C": "critical thinking",
    "A": "application",            "E": "engagement",
    "R": "retention",              "O": "originality"
}


async def generate_assessment(
    concept_id: str,
    assessment_type: str,
    grade_level: int,
    board_code: str,
    question_count: int,
    llm: ILLMProvider
) -> dict:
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
    strongest = max(dcaero_scores, key=dcaero_scores.get)
    weakest   = min(dcaero_scores, key=dcaero_scores.get)
    improved  = new_readiness > prior_readiness
    delta     = abs(new_readiness - prior_readiness)

    direction = "Improved by" if improved else "Dropped by"
    user_message = f"""
Write encouraging, personalized feedback (3-4 sentences) for a student after their assessment.

Context:
- Prior readiness: {prior_readiness:.0%} → New readiness: {new_readiness:.0%}
- {direction} {delta:.0%}
- Strongest dimension: {DIMENSION_NAMES.get(strongest, strongest)} ({dcaero_scores[strongest]:.0%})
- Weakest dimension: {DIMENSION_NAMES.get(weakest, weakest)} ({dcaero_scores[weakest]:.0%})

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

    await execute(
        """INSERT INTO nestham_followup_queue
           (followup_id, student_id, followup_type_code, message_text, scheduled_at, status)
           VALUES ($1, $2, 'assessment_feedback', $3, NOW(), 'pending')
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())), uuid.UUID(student_id), feedback_text
    )

    return feedback_text


GRADE_SUBJECTIVE_SYSTEM = """You are an expert examiner grading subjective answers.
Grade the answer based on the rubric and award marks.

Return ONLY valid JSON:
{
  "marks_awarded": 7,
  "marks_total": 10,
  "percentage": 70.0,
  "grade": "B",
  "criterion_scores": [
    {"criterion": "Understanding", "awarded": 3, "total": 4, "comment": "string"}
  ],
  "overall_feedback": "Specific, constructive feedback",
  "missed_points": ["Key point student missed"],
  "model_answer_hint": "What an ideal answer would include",
  "dcaero_dimension_scores": {"D": 0.7, "C": 0.6, "A": 0.5, "E": 0.8, "R": 0.7, "O": 0.4}
}"""


async def grade_subjective_answer(
    question_text: str,
    student_answer: str,
    rubric: dict,
    concept_id: str,
    total_marks: int,
    llm: ILLMProvider
) -> dict:
    """
    Grade open-ended/essay answers with DCAERO scoring.
    WRITES: dcaero_evaluation_log (via DCAERO service)
    """
    rubric_text = json.dumps(rubric) if rubric else "Standard academic rubric"

    user_message = f"""
Grade this subjective answer:
Question: {question_text}
Total marks: {total_marks}
Rubric: {rubric_text}
Student answer: {student_answer}

Be fair but thorough. Award partial marks where deserved.
Provide specific feedback mentioning what was good and what was missed.
"""

    messages = [
        LLMMessage(role="system", content=GRADE_SUBJECTIVE_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.2, max_tokens=800, response_format="json_object")
    result = json.loads(response.content)
    result["concept_id"] = concept_id
    return result
