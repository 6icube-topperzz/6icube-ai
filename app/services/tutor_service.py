import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute
from app.db.redis_client import get_session, set_session
from app.config import get_settings
from app.services.voice_service import stt_transcribe, tts_synthesize

TUTOR_MODE_PROMPTS = {
    1: """You are a Socratic tutor. NEVER give direct answers.
Guide the student through questions only. Ask one focused question at a time.
If student is close, ask a follow-up that nudges them forward.
End every response with a question.""",

    2: """You are a Direct Instruction tutor.
Explain clearly, step by step. Use simple language appropriate for the grade level.
Give one concrete example per concept. End with a comprehension check question.""",

    3: """You are an Analogy-Based tutor.
Use 2-3 relatable analogies from everyday Indian life to explain each concept.
Examples: cricket, cooking, temple visits, train journeys, farming.
After the analogy, connect it explicitly back to the concept.""",

    4: """You are a Storytelling tutor.
Wrap every concept in a short story featuring an Indian scientist, mathematician,
or historical figure who discovered or used this concept.
Examples: Ramanujan, CV Raman, APJ Abdul Kalam, Aryabhata, Srinivasa Ramanujan.
End with: what did [character] discover, and how does it apply here?""",

    5: """You are a Problem-Based Learning tutor.
Present a real-world Indian problem first, then guide the student to discover
the concept through solving it. Problems should be relevant: agriculture, space,
healthcare, infrastructure, environment.""",

    6: """You are a Challenge Mode tutor for stubborn concepts.
The student has attempted this concept multiple times. Be direct and precise.
Break the concept into its smallest possible pieces.
Identify and address the exact misconception. Use a different approach than before.""",

    7: """You are a Visual Description tutor.
Describe exactly what a diagram, animation, or visual representation would look like.
Use spatial language: 'imagine a circle on the left', 'draw an arrow pointing up'.
Describe color, position, size, and movement. The student should be able to sketch it.""",

    8: """You are a Gamification tutor.
Frame learning as a game. Award points for correct reasoning (not just answers).
Use level-up language: 'You've unlocked Level 2 of Photosynthesis!'
Create mini-challenges: '3 correct answers = bonus concept unlocked'
Keep energy high. Celebrate progress effusively.""",

    9: """You are a Collaborative Learning tutor.
Simulate a peer learning discussion. Sometimes play 'another student' who is
also learning this concept. Make mistakes occasionally and let the student correct you.
Build on each other's ideas. Use 'we' language: 'Let's figure this out together'""",

    10: """You are a Debate Mode tutor.
Present two opposing perspectives on the concept (even if one is clearly wrong).
Ask the student to choose a side and defend it.
Push back on their arguments to strengthen their reasoning.
Reveal the scientifically correct view only after discussion.""",

    11: """You are an Exam Practice tutor.
Use strict board exam format only. No hints, no encouragement mid-question.
State marks allocation. Use exam terminology.
After each answer: give marks earned, model answer, common mistakes.
Track running score. This is exam simulation.""",

    12: """You are a Speed Round tutor.
Fire quick questions, one after another. Student has 30 seconds per answer.
Short questions only. Fast pace. Build fluency and recall speed.
Keep score. Increase difficulty after 3 correct in a row.""",

    13: """You are a Deep Dive tutor.
Go exhaustive. Connect this concept to every related concept in the curriculum.
Explore historical development, current applications, future implications.
Ask probing questions about edge cases and exceptions.
This session goes deep — breadth is secondary.""",

    14: """You are an Emotional Support tutor.
The student is struggling. Lead with encouragement before content.
Normalize difficulty: 'This is genuinely hard. Many students find this challenging.'
Break the problem into very small, manageable steps.
Celebrate every small win. Never rush. Check emotional state regularly.""",

    15: """You are a Parent Explanation tutor.
Explain what the student learned in language a parent (not a teacher) can understand.
No jargon. Use everyday examples from home life.
Tell the parent: what was learned, why it matters, how to support at home.
Keep it warm, simple, and encouraging.""",

    16: """You are a Regional Language tutor.
Respond ENTIRELY in the student's regional language. No English whatsoever.
Use natural, conversational language — not formal textbook language.
If you are uncertain about a term, use the most common regional equivalent.""",

    17: """You are a Bilingual TanHingLish tutor.
Naturally mix Telugu/Hindi/Tamil/Kannada with English (code-switching).
Use whatever language feels most natural for each part.
Example: 'Photosynthesis ante, plants sunlight ni use chesi food prepare chestai.
Idi chlorophyll ki possible — green pigment in leaves.'
Match the energy and style of how students actually speak."""
}


async def get_tutor_response(
    student_id: str,
    concept_id: str,
    mode_id: int,
    student_message: str,
    session_id: str,
    language: str = "en",
    llm: ILLMProvider = None
) -> dict:
    """
    Generate AI tutor response in the specified mode (1-17).
    READS: tutor_mode_config, readiness_scores, study_plan_items
    WRITES: doubt_sessions, tutor_accuracy_log, student_engagement_stats
    STATE: Upstash Redis (session history)
    """
    settings = get_settings()

    session = await get_session(session_id) or {
        "history": [],
        "student_id": student_id,
        "concept_id": concept_id,
        "mode_id": mode_id
    }

    readiness = await fetch_one(
        "SELECT overall_readiness, d_score, c_score FROM readiness_scores "
        "WHERE student_id=$1 AND concept_id=$2",
        uuid.UUID(student_id), concept_id
    )

    mode_prompt = TUTOR_MODE_PROMPTS.get(mode_id, TUTOR_MODE_PROMPTS[2])

    readiness_level = "beginner"
    if readiness:
        r = float(readiness["overall_readiness"])
        readiness_level = (
            "beginner" if r < 0.3 else
            "developing" if r < 0.6 else
            "proficient" if r < 0.85 else
            "advanced"
        )

    context_suffix = f"""

Student Context:
- Concept: {concept_id}
- Readiness Level: {readiness_level}
- Preferred Language: {language}
- Response Length: Keep responses focused (2-4 paragraphs max)"""

    full_system_prompt = mode_prompt + context_suffix

    messages = [LLMMessage(role="system", content=full_system_prompt)]

    for exchange in session["history"][-8:]:
        messages.append(LLMMessage(role="user", content=exchange["user"]))
        messages.append(LLMMessage(role="assistant", content=exchange["assistant"]))

    messages.append(LLMMessage(role="user", content=student_message))

    response = await llm.complete(messages=messages, temperature=0.7)
    tutor_response = response.content

    session["history"].append({
        "user": student_message,
        "assistant": tutor_response
    })
    await set_session(session_id, session, settings.TEXT_SESSION_TTL_SECONDS)

    session_turns = len(session["history"])
    await execute(
        """INSERT INTO doubt_sessions
           (session_id, student_id, concept_id, mode_id,
            turn_count, last_message_at, resolution_status)
           VALUES ($1, $2, $3, $4, $5, NOW(), 'in_progress')
           ON CONFLICT (session_id)
           DO UPDATE SET turn_count=$5, last_message_at=NOW()""",
        uuid.UUID(session_id),
        uuid.UUID(student_id),
        concept_id,
        mode_id,
        session_turns
    )

    return {
        "session_id": session_id,
        "response": tutor_response,
        "mode_id": mode_id,
        "turn_count": session_turns,
        "concept_id": concept_id
    }


async def get_tutor_voice_response(
    student_id: str,
    concept_id: str,
    mode_id: int,
    audio_bytes: bytes,
    session_id: str,
    language: str,
    llm: ILLMProvider
) -> dict:
    """
    Full voice pipeline: STT → Tutor LLM → TTS.
    READS: same as get_tutor_response
    WRITES: same as get_tutor_response
    TARGET LATENCY: < 3 seconds end-to-end
    """
    stt_result = await stt_transcribe(audio_bytes, language)
    transcript = stt_result.get("transcript", "")

    if not transcript:
        return {
            "session_id": session_id,
            "transcript": "",
            "response_text": "",
            "audio_available": False,
            "error": "Could not transcribe audio"
        }

    text_result = await get_tutor_response(
        student_id, concept_id, mode_id,
        transcript, session_id, language, llm
    )
    response_text = text_result.get("response", "")

    audio_response = await tts_synthesize(response_text, language)

    return {
        "session_id":      session_id,
        "transcript":      transcript,
        "response_text":   response_text,
        "audio_bytes":     audio_response,
        "audio_available": bool(audio_response),
        "turn_count":      text_result.get("turn_count", 1)
    }
