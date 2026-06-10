# 6icube-ai — WEEK 1 IMPLEMENTATION
## DCAERO · CMI · Tutor (17 modes) · Study Plan · STT · TTS · Translate
## Run from /dev/6icube-ai
## No Claude in demo — Groq + Sarvam + AI4Bharat

---

## STEP 1 — UPDATE requirements.txt

```
fastapi==0.111.0
uvicorn[standard]==0.30.1
pydantic==2.7.4
pydantic-settings==2.3.0
python-dotenv==1.0.1
httpx==0.27.0
asyncpg==0.29.0

# LLM (demo: Groq · swap to Anthropic for prod)
groq==0.9.0

# Voice
# Sarvam and AI4Bharat via HTTP API (no SDK needed)

# Embeddings
sentence-transformers==3.0.1
torch==2.3.1

# PDF
weasyprint==62.3

# Redis (Upstash)
redis==5.0.7

# Utils
numpy==1.26.4
python-multipart==0.0.9
aiofiles==23.2.1
```

```bash
pip install -r requirements.txt --break-system-packages
```

---

## STEP 2 — ENVIRONMENT CONFIG

### app/config.py
```python
from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Server
    PORT: int = 5001
    APP_ENV: str = "development"

    # Database
    DATABASE_URL: str

    # LLM (demo: Groq)
    GROQ_API_KEY: str
    GROQ_MODEL: str = "llama-3.1-70b-versatile"

    # Voice
    SARVAM_API_KEY: str
    SARVAM_BASE_URL: str = "https://api.sarvam.ai"

    # AI4Bharat
    AI4BHARAT_API_KEY: str = ""
    AI4BHARAT_BASE_URL: str = "https://api.ai4bharat.org"

    # Redis (Upstash)
    UPSTASH_REDIS_URL: str
    UPSTASH_REDIS_TOKEN: str

    # Tutor session TTL
    VOICE_SESSION_TTL_SECONDS: int = 300   # 5 min
    TEXT_SESSION_TTL_SECONDS: int = 1800   # 30 min

    class Config:
        env_file = ".env"

@lru_cache()
def get_settings() -> Settings:
    return Settings()
```

### .env (create from .env.example)
```env
PORT=5001
APP_ENV=development
DATABASE_URL=

# Demo: Groq (free tier · no Claude)
GROQ_API_KEY=
GROQ_MODEL=llama-3.1-70b-versatile

# Voice (Indian languages)
SARVAM_API_KEY=
SARVAM_BASE_URL=https://api.sarvam.ai

# Translation (22 Indian languages)
AI4BHARAT_API_KEY=
AI4BHARAT_BASE_URL=https://api.ai4bharat.org

# Session state
UPSTASH_REDIS_URL=
UPSTASH_REDIS_TOKEN=
```

---

## STEP 3 — ILLMProvider (model-agnostic architecture)

### app/providers/llm_provider.py
```python
from abc import ABC, abstractmethod
from typing import Optional
from pydantic import BaseModel

class LLMMessage(BaseModel):
    role: str  # system | user | assistant
    content: str

class LLMResponse(BaseModel):
    content: str
    model: str
    tokens_used: int = 0

class ILLMProvider(ABC):
    """
    Model-agnostic LLM interface.
    GroqAdapter (demo) → ClaudeAdapter (production) → swap with 1 line.
    """
    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        response_format: Optional[str] = None  # 'json_object'
    ) -> LLMResponse:
        pass

    @abstractmethod
    def provider_name(self) -> str:
        pass
```

### app/providers/groq_adapter.py
```python
from groq import AsyncGroq
from app.providers.llm_provider import ILLMProvider, LLMMessage, LLMResponse
from app.config import get_settings

class GroqAdapter(ILLMProvider):
    """
    Groq API adapter (Llama 3.1-70B).
    Free tier · fast · no Claude needed for demo.
    """
    def __init__(self):
        settings = get_settings()
        self.client = AsyncGroq(api_key=settings.GROQ_API_KEY)
        self.model = settings.GROQ_MODEL

    def provider_name(self) -> str:
        return f"groq/{self.model}"

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        response_format: Optional[str] = None
    ) -> LLMResponse:
        kwargs = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format == "json_object":
            kwargs["response_format"] = {"type": "json_object"}

        response = await self.client.chat.completions.create(**kwargs)
        return LLMResponse(
            content=response.choices[0].message.content,
            model=self.model,
            tokens_used=response.usage.total_tokens
        )

# Singleton
_groq_adapter: Optional[GroqAdapter] = None

def get_llm_provider() -> ILLMProvider:
    global _groq_adapter
    if _groq_adapter is None:
        _groq_adapter = GroqAdapter()
    return _groq_adapter
```

---

## STEP 4 — DATABASE CLIENT

### app/db/client.py
```python
import asyncpg
from app.config import get_settings

_pool: asyncpg.Pool = None

async def get_db_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = await asyncpg.create_pool(
            settings.DATABASE_URL,
            min_size=2,
            max_size=10
        )
    return _pool

async def fetch_one(query: str, *args):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        return await conn.fetchrow(query, *args)

async def fetch_all(query: str, *args):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        return await conn.fetch(query, *args)

async def execute(query: str, *args):
    pool = await get_db_pool()
    async with pool.acquire() as conn:
        return await conn.execute(query, *args)
```

---

## STEP 5 — REDIS SESSION CLIENT

### app/db/redis_client.py
```python
import redis.asyncio as aioredis
import json
from app.config import get_settings

_redis: aioredis.Redis = None

async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        settings = get_settings()
        _redis = aioredis.Redis.from_url(
            settings.UPSTASH_REDIS_URL,
            password=settings.UPSTASH_REDIS_TOKEN,
            decode_responses=True
        )
    return _redis

async def get_session(session_id: str) -> dict | None:
    r = await get_redis()
    data = await r.get(f"session:{session_id}")
    return json.loads(data) if data else None

async def set_session(session_id: str, data: dict, ttl_seconds: int = 1800):
    r = await get_redis()
    await r.setex(f"session:{session_id}", ttl_seconds, json.dumps(data))

async def delete_session(session_id: str):
    r = await get_redis()
    await r.delete(f"session:{session_id}")
```

---

## STEP 6 — DCAERO SCORING SERVICE

### app/services/dcaero_service.py
```python
import json
import uuid
from datetime import datetime
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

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
    # Get context from DB
    existing_readiness = await fetch_one(
        "SELECT overall_readiness FROM readiness_scores "
        "WHERE student_id=$1 AND concept_id=$2",
        uuid.UUID(student_id), concept_id
    )
    prior_readiness = float(existing_readiness["overall_readiness"]) if existing_readiness else 0.0

    # Build context message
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
        temperature=0.1,  # Low temperature for consistent scoring
        max_tokens=512,
        response_format="json_object"
    )

    scores = json.loads(response.content)

    # Write to dcaero_evaluation_log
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

    # Update readiness_scores (upsert)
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
```

---

## STEP 7 — CMI COMPUTATION SERVICE

### app/services/cmi_service.py
```python
import uuid
from app.db.client import fetch_one, fetch_all, execute

# CMI dimension weights (sum = 1.0)
DCAERO_WEIGHTS = {
    "D": 0.25,  # Depth of understanding
    "C": 0.20,  # Critical thinking
    "A": 0.20,  # Application
    "E": 0.15,  # Engagement
    "R": 0.15,  # Retention
    "O": 0.05   # Originality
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

    # Signal 1: DCAERO average (across all concepts)
    readiness_data = await fetch_all(
        """SELECT overall_readiness, d_score, c_score, a_score, e_score, r_score, o_score
           FROM readiness_scores WHERE student_id=$1""",
        sid
    )

    if not readiness_data:
        return {"cmi_delta": 0.0, "new_cmi": 0.0, "signals": {}}

    dcaero_avg = sum(r["overall_readiness"] for r in readiness_data) / len(readiness_data)

    # Signal 2: Readiness trend (improving or declining)
    trend_data = await fetch_all(
        """SELECT overall_readiness, last_evaluated_at
           FROM readiness_scores
           WHERE student_id=$1
           ORDER BY last_evaluated_at DESC LIMIT 20""",
        sid
    )
    readiness_trend = 0.5  # neutral default
    if len(trend_data) >= 2:
        recent = float(trend_data[0]["overall_readiness"])
        older = float(trend_data[-1]["overall_readiness"])
        readiness_trend = min(1.0, max(0.0, 0.5 + (recent - older)))

    # Signal 3: Study plan adherence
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

    # Signal 4: Engagement depth
    engagement = await fetch_one(
        "SELECT reading_streak_days, total_time_read_seconds "
        "FROM student_engagement_stats WHERE student_id=$1",
        sid
    )
    engagement_depth = 0.3  # default
    if engagement:
        streak_score = min(1.0, engagement["reading_streak_days"] / 30)
        time_score = min(1.0, engagement["total_time_read_seconds"] / (30 * 3600))
        engagement_depth = (streak_score + time_score) / 2

    # Signal 5: Doubt resolution rate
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

    # Compute CMI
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

    # Get existing CMI
    existing = await fetch_one(
        "SELECT cmi_value FROM concept_mastery_index "
        "WHERE student_id=$1 ORDER BY computed_at DESC LIMIT 1",
        sid
    )
    old_cmi = float(existing["cmi_value"]) if existing else 0.0
    cmi_delta = new_cmi - old_cmi

    # Write new CMI record
    await execute(
        """INSERT INTO concept_mastery_index
           (student_id, cmi_value, cmi_delta, signal_breakdown, computed_at)
           VALUES ($1, $2, $3, $4::jsonb, NOW())""",
        sid, new_cmi, cmi_delta,
        str(signals).replace("'", '"')  # basic jsonb
    )

    return {
        "student_id": student_id,
        "new_cmi": round(new_cmi, 4),
        "cmi_delta": round(cmi_delta, 4),
        "signals": {k: round(v, 4) for k, v in signals.items()},
        "concept_count": len(readiness_data)
    }
```

---

## STEP 8 — AI TUTOR SERVICE (17 modes)

### app/services/tutor_service.py
```python
import uuid
import json
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute
from app.db.redis_client import get_session, set_session
from app.config import get_settings

# 17 Tutor Mode System Prompts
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

    # Load session history from Redis
    session = await get_session(session_id) or {
        "history": [],
        "student_id": student_id,
        "concept_id": concept_id,
        "mode_id": mode_id
    }

    # Get student context from DB
    readiness = await fetch_one(
        "SELECT overall_readiness, d_score, c_score FROM readiness_scores "
        "WHERE student_id=$1 AND concept_id=$2",
        uuid.UUID(student_id), concept_id
    )

    # Build system prompt for the mode
    mode_prompt = TUTOR_MODE_PROMPTS.get(mode_id, TUTOR_MODE_PROMPTS[2])

    # Add context to system prompt
    readiness_level = "beginner"
    if readiness:
        r = float(readiness["overall_readiness"])
        readiness_level = "beginner" if r < 0.3 else "developing" if r < 0.6 else "proficient" if r < 0.85 else "advanced"

    context_suffix = f"""

Student Context:
- Concept: {concept_id}
- Readiness Level: {readiness_level}
- Preferred Language: {language}
- Response Length: Keep responses focused (2-4 paragraphs max)"""

    full_system_prompt = mode_prompt + context_suffix

    # Build messages with history
    messages = [LLMMessage(role="system", content=full_system_prompt)]

    # Add last 8 exchanges from history
    for exchange in session["history"][-8:]:
        messages.append(LLMMessage(role="user", content=exchange["user"]))
        messages.append(LLMMessage(role="assistant", content=exchange["assistant"]))

    messages.append(LLMMessage(role="user", content=student_message))

    # Get LLM response
    response = await llm.complete(messages=messages, temperature=0.7)
    tutor_response = response.content

    # Update session history in Redis
    session["history"].append({
        "user": student_message,
        "assistant": tutor_response
    })
    ttl = settings.TEXT_SESSION_TTL_SECONDS
    await set_session(session_id, session, ttl)

    # Log to doubt_sessions (upsert)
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
```

---

## STEP 9 — STUDY PLAN GENERATOR

### app/services/study_plan_service.py
```python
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

    # Get student academic context
    academic = await fetch_one(
        """SELECT sac.grade_level, sac.institution_id,
                  up.display_name
           FROM student_academic_class sac
           JOIN user_profiles up ON up.user_id = sac.student_id
           WHERE sac.student_id=$1 AND sac.status='active'
           ORDER BY sac.created_at DESC LIMIT 1""",
        sid
    )

    # Get readiness scores (all concepts)
    readiness_rows = await fetch_all(
        """SELECT concept_id, overall_readiness
           FROM readiness_scores WHERE student_id=$1""",
        sid
    )
    readiness_map = {
        str(r["concept_id"]): float(r["overall_readiness"])
        for r in readiness_rows
    }

    # Get exam context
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

    # Get exam syllabus (priority concepts)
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

    # Build LLM prompt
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

    # Write study_plans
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

    # Write study_plan_items
    for item in plan_data["items"][:100]:  # cap at 100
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
```

---

## STEP 10 — STT + TTS + TRANSLATE SERVICES

### app/services/voice_service.py
```python
import httpx
import base64
from app.config import get_settings

SARVAM_LANGUAGE_CODES = {
    "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN",
    "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN",
    "gu": "gu-IN", "bn": "bn-IN", "pa": "pa-IN",
    "or": "or-IN", "en": "en-IN"
}

async def stt_transcribe(
    audio_bytes: bytes,
    language_hint: str = "en",
    mode: str = "realtime"
) -> dict:
    """
    Speech-to-text via Sarvam API.
    WRITES: nothing (returns transcript to caller)
    """
    settings = get_settings()
    lang_code = SARVAM_LANGUAGE_CODES.get(language_hint, "en-IN")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.SARVAM_BASE_URL}/speech-to-text",
            headers={"api-subscription-key": settings.SARVAM_API_KEY},
            json={
                "model": "saarika:v1",
                "language_code": lang_code,
                "audio": base64.b64encode(audio_bytes).decode()
            },
            timeout=30.0
        )
        data = response.json()

    return {
        "transcript": data.get("transcript", ""),
        "confidence": data.get("confidence", 0.9),
        "detected_language": data.get("language_code", lang_code)
    }


async def tts_synthesize(
    text: str,
    language: str = "en",
    voice_type: str = "neutral",
    speed: float = 1.0
) -> bytes:
    """
    Text-to-speech via Sarvam API.
    READS: nothing (text provided directly)
    WRITES: nothing (returns audio bytes to caller)
    """
    settings = get_settings()
    lang_code = SARVAM_LANGUAGE_CODES.get(language, "en-IN")

    # Voice name mapping (Sarvam voices)
    voice_map = {
        "male":    {"en": "meera", "hi": "ankit", "te": "vidya"},
        "female":  {"en": "meera", "hi": "anushka", "te": "pavithra"},
        "neutral": {"en": "meera", "hi": "anushka", "te": "pavithra"}
    }
    speaker = voice_map.get(voice_type, voice_map["neutral"]).get(language, "meera")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.SARVAM_BASE_URL}/text-to-speech",
            headers={"api-subscription-key": settings.SARVAM_API_KEY},
            json={
                "inputs": [text],
                "target_language_code": lang_code,
                "speaker": speaker,
                "speech_sample_rate": 22050,
                "model": "bulbul:v1",
                "pace": speed
            },
            timeout=30.0
        )
        data = response.json()

    audio_b64 = data.get("audios", [""])[0]
    return base64.b64decode(audio_b64) if audio_b64 else b""


async def translate_text(
    text: str,
    source_language: str,
    target_language: str
) -> str:
    """
    Translate text between 22 Indian languages via AI4Bharat IndicTrans2.
    WRITES: nothing (returns translated text)
    """
    settings = get_settings()

    # AI4Bharat language codes (flores format)
    lang_map = {
        "en": "eng_Latn", "hi": "hin_Deva", "te": "tel_Telu",
        "ta": "tam_Taml", "kn": "kan_Knda", "ml": "mal_Mlym",
        "mr": "mar_Deva", "gu": "guj_Gujr", "bn": "ben_Beng",
        "pa": "pan_Guru", "or": "ory_Orya", "as": "asm_Beng",
        "ur": "urd_Arab", "mai": "mai_Deva", "kok": "kok_Deva",
        "ne": "npi_Deva", "sa": "san_Deva"
    }

    src = lang_map.get(source_language, "eng_Latn")
    tgt = lang_map.get(target_language, "eng_Latn")

    if src == tgt:
        return text

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.AI4BHARAT_BASE_URL}/translate",
            headers={"Authorization": f"Bearer {settings.AI4BHARAT_API_KEY}"},
            json={
                "source_language": src,
                "target_language": tgt,
                "input": [{"source": text}]
            },
            timeout=30.0
        )
        data = response.json()

    return data.get("output", [{}])[0].get("target", text)
```

---

## STEP 11 — API ROUTERS

### app/routers/dcaero.py
```python
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from app.services.dcaero_service import score_dcaero
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/dcaero", tags=["DCAERO"])

class ScoreRequest(BaseModel):
    student_id: str
    concept_id: str
    question_text: str
    student_response: str
    assessment_type: str = "weakness_probe"

@router.post("/score")
async def score_endpoint(req: ScoreRequest):
    llm = get_llm_provider()
    return await score_dcaero(
        req.student_id, req.concept_id,
        req.question_text, req.student_response,
        req.assessment_type, llm
    )
```

### app/routers/cmi.py
```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.cmi_service import compute_cmi_delta

router = APIRouter(prefix="/cmi", tags=["CMI"])

class CMIRequest(BaseModel):
    student_id: str

@router.post("/compute")
async def compute_cmi(req: CMIRequest):
    return await compute_cmi_delta(req.student_id)
```

### app/routers/tutor.py
```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.tutor_service import get_tutor_response
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/tutor", tags=["Tutor"])

class TutorRequest(BaseModel):
    student_id: str
    concept_id: str
    mode_id: int = 2  # Default: Direct Instruction
    student_message: str
    session_id: str
    language: str = "en"

class SessionCreateRequest(BaseModel):
    student_id: str
    concept_id: str
    mode_id: int = 2

@router.post("/session/create")
async def create_session(req: SessionCreateRequest):
    import uuid
    session_id = str(uuid.uuid4())
    from app.db.redis_client import set_session
    from app.config import get_settings
    settings = get_settings()
    await set_session(session_id, {
        "history": [],
        "student_id": req.student_id,
        "concept_id": req.concept_id,
        "mode_id": req.mode_id
    }, settings.TEXT_SESSION_TTL_SECONDS)
    return {"session_id": session_id}

@router.post("/message")
async def tutor_message(req: TutorRequest):
    llm = get_llm_provider()
    return await get_tutor_response(
        req.student_id, req.concept_id, req.mode_id,
        req.student_message, req.session_id, req.language, llm
    )

@router.delete("/session/{session_id}")
async def end_session(session_id: str):
    from app.db.redis_client import delete_session
    await delete_session(session_id)
    return {"status": "session_ended"}
```

### app/routers/study_plan.py
```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.study_plan_service import generate_study_plan
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/study-plan", tags=["Study Plan"])

class PlanRequest(BaseModel):
    student_id: str

@router.post("/generate")
async def generate_plan(req: PlanRequest):
    llm = get_llm_provider()
    return await generate_study_plan(req.student_id, llm)
```

### app/routers/voice.py
```python
from fastapi import APIRouter, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel
from app.services.voice_service import stt_transcribe, tts_synthesize, translate_text

router = APIRouter(prefix="/voice", tags=["Voice"])

class TTSRequest(BaseModel):
    text: str
    language: str = "en"
    voice_type: str = "neutral"
    speed: float = 1.0

class TranslateRequest(BaseModel):
    text: str
    source_language: str = "en"
    target_language: str = "hi"

@router.post("/stt")
async def transcribe(file: UploadFile = File(...), language: str = "en"):
    audio_bytes = await file.read()
    return await stt_transcribe(audio_bytes, language)

@router.post("/tts")
async def synthesize(req: TTSRequest):
    audio_bytes = await tts_synthesize(req.text, req.language, req.voice_type, req.speed)
    return Response(content=audio_bytes, media_type="audio/mpeg")

@router.post("/translate")
async def translate(req: TranslateRequest):
    translated = await translate_text(req.text, req.source_language, req.target_language)
    return {"translated_text": translated, "target_language": req.target_language}
```

---

## STEP 12 — UPDATE main.py

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.client import get_db_pool
from app.routers import dcaero, cmi, tutor, study_plan, voice

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: warm DB pool
    await get_db_pool()
    yield
    # Shutdown: close pool
    from app.db.client import _pool
    if _pool:
        await _pool.close()

settings = get_settings()

app = FastAPI(
    title="6icube-ai",
    description="AI intelligence service · All 13 ZZ apps",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health
@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "6icube-ai",
        "port": settings.PORT,
        "model": f"groq/{settings.GROQ_MODEL}",
        "voice": "sarvam",
        "translation": "ai4bharat"
    }

# Week 1 routers
app.include_router(dcaero.router)
app.include_router(cmi.router)
app.include_router(tutor.router)
app.include_router(study_plan.router)
app.include_router(voice.router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
```

---

## STEP 13 — VERIFY

```bash
cd /dev/6icube-ai

# Install deps
pip install -r requirements.txt --break-system-packages

# Check imports
python -c "
from app.providers.groq_adapter import GroqAdapter
from app.services.dcaero_service import score_dcaero
from app.services.cmi_service import compute_cmi_delta
from app.services.tutor_service import get_tutor_response
from app.services.study_plan_service import generate_study_plan
from app.services.voice_service import tts_synthesize, stt_transcribe
print('All imports OK')
"

# Start server (needs .env filled)
# uvicorn main:app --host 0.0.0.0 --port 5001 --reload
```

---

## REPORT

```
Files created:
  app/config.py                   ✅ / ❌
  app/providers/llm_provider.py   ✅ / ❌  (ILLMProvider interface)
  app/providers/groq_adapter.py   ✅ / ❌  (Groq · no Claude)
  app/db/client.py                ✅ / ❌  (asyncpg)
  app/db/redis_client.py          ✅ / ❌  (Upstash)
  app/services/dcaero_service.py  ✅ / ❌
  app/services/cmi_service.py     ✅ / ❌  (algorithmic)
  app/services/tutor_service.py   ✅ / ❌  (17 modes)
  app/services/study_plan_service.py ✅ / ❌
  app/services/voice_service.py   ✅ / ❌  (Sarvam + AI4Bharat)
  app/routers/dcaero.py           ✅ / ❌
  app/routers/cmi.py              ✅ / ❌
  app/routers/tutor.py            ✅ / ❌
  app/routers/study_plan.py       ✅ / ❌
  app/routers/voice.py            ✅ / ❌
  main.py (updated)               ✅ / ❌

Import check:   ✅ / ❌
Endpoints live:
  GET  /health
  POST /dcaero/score
  POST /cmi/compute
  POST /tutor/session/create
  POST /tutor/message
  DELETE /tutor/session/{id}
  POST /study-plan/generate
  POST /voice/stt
  POST /voice/tts
  POST /voice/translate
```

---
*6icube-ai Week 1 · Groq + Sarvam + AI4Bharat*
*DCAERO · CMI · 17 Tutor Modes · Study Plan · STT/TTS · Translate*
*Paste into Claude Code from /dev/6icube-ai*
