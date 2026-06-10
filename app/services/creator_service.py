import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import execute
from app.services.voice_service import tts_synthesize

WORKSHEET_SYSTEM = """You are an expert worksheet designer for Indian K12 students.
Create a complete, print-ready worksheet.

Return ONLY valid JSON:
{
  "worksheet_title": "string",
  "subject": "string",
  "grade": 9,
  "total_marks": 25,
  "duration_minutes": 30,
  "sections": [
    {
      "section_name": "Section A: Fill in the Blanks",
      "section_type": "fill_blank|mcq|short_answer|long_answer|match|diagram",
      "marks_per_question": 1,
      "questions": [
        {
          "question_number": 1,
          "question_text": "string",
          "options": [],
          "answer": "string",
          "marks": 1
        }
      ]
    }
  ],
  "answer_key": [
    {"question_number": 1, "answer": "string", "marks": 1}
  ]
}"""

DESCRIPTION_SYSTEM = """You are an SEO and content marketing expert for educational content.
Generate compelling descriptions and metadata for educational content.

Return ONLY valid JSON:
{
  "seo_title": "string (60 chars max)",
  "seo_description": "string (150 chars max)",
  "long_description": "string (400-500 chars · engaging · for content page)",
  "key_topics": ["topic1", "topic2", "topic3"],
  "target_audience": "string",
  "difficulty_label": "Beginner|Intermediate|Advanced",
  "estimated_time": "string (e.g. 45 minutes)"
}"""

TAGS_SYSTEM = """Generate relevant tags for educational content.
Tags should be: specific, searchable, curriculum-aligned.

Return ONLY valid JSON:
{
  "tags": ["tag1", "tag2", "..."],
  "primary_category": "string",
  "sub_categories": ["string"],
  "grade_tags": ["Grade 9", "Class 9"],
  "board_tags": ["CBSE", "ICSE"],
  "exam_tags": ["NEET", "JEE"]
}"""

CANVAS_FEEDBACK_SYSTEM = """You are a visual design expert reviewing educational content.
Give specific, actionable feedback on design quality.

Return ONLY valid JSON:
{
  "overall_score": 7.5,
  "strengths": ["What works well"],
  "improvements": [
    {
      "area": "Visual Hierarchy|Color|Typography|Layout|Content",
      "issue": "What's wrong",
      "fix": "How to fix it"
    }
  ],
  "accessibility_notes": "Notes on readability for students",
  "age_appropriateness": "Is this suitable for the target grade?",
  "quick_wins": ["One small change that makes a big difference"]
}"""


async def generate_worksheet(
    title: str,
    subject: str,
    grade_level: int,
    chapter_code: str,
    question_count: int,
    include_answer_key: bool,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
    user_message = f"""
Create a worksheet:
- Title: {title}
- Subject: {subject}
- Grade: {grade_level}
- Chapter/Topic: {chapter_code}
- Total questions: {question_count}
- Include answer key: {include_answer_key}

Mix question types:
  Fill in blanks (30%) · MCQ (40%) · Short answer (20%) · Application (10%)
Align with CBSE/Indian board pattern.
"""

    messages = [
        LLMMessage(role="system", content=WORKSHEET_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=3000, response_format="json_object")
    worksheet_data = json.loads(response.content)

    project_id = str(uuid.uuid4())
    cid = uuid.UUID(creator_id) if creator_id else uuid.uuid4()

    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title, subject_codes,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'worksheet', $3, $4, $5::jsonb, $6, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id), cid,
        worksheet_data.get("worksheet_title", title),
        [subject.lower()],
        json.dumps(worksheet_data),
        ["en"]
    )

    await execute(
        """INSERT INTO creator_ai_usage
           (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
           VALUES ($1, $2, $3, 'worksheet_generate', 10, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())), cid, uuid.UUID(project_id)
    )

    return {"project_id": project_id, **worksheet_data}


async def generate_content_description(
    title: str,
    content_type: str,
    subject: str,
    grade_level: int,
    sample_content: str,
    language: str,
    llm: ILLMProvider
) -> dict:
    user_message = f"""
Generate description and metadata for:
- Title: {title}
- Content type: {content_type}
- Subject: {subject}
- Grade: {grade_level}
- Language: {language}
- Sample content preview: {sample_content[:300] if sample_content else 'Not provided'}

Target audience: Indian K12 students and teachers.
Make it compelling and searchable.
"""

    messages = [
        LLMMessage(role="system", content=DESCRIPTION_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=600, response_format="json_object")
    return json.loads(response.content)


async def suggest_tags(
    title: str,
    description: str,
    content_type: str,
    subject: str,
    grade_level: int,
    llm: ILLMProvider
) -> dict:
    user_message = f"""
Suggest tags for educational content:
- Title: {title}
- Description: {description[:200] if description else ''}
- Type: {content_type}
- Subject: {subject}
- Grade: {grade_level}

Include: curriculum tags, topic tags, skill tags, exam tags.
Max 15 tags total. Make them specific and searchable.
"""

    messages = [
        LLMMessage(role="system", content=TAGS_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=500, response_format="json_object")
    return json.loads(response.content)


async def canvas_design_feedback(
    content_description: str,
    content_type: str,
    target_grade: int,
    design_goals: str,
    llm: ILLMProvider
) -> dict:
    user_message = f"""
Review this educational design:
- Content type: {content_type}
- Target grade: {target_grade}
- Design description: {content_description}
- Creator's goals: {design_goals}

Provide specific, actionable design feedback.
Focus on: clarity for students, educational effectiveness, visual appeal.
"""

    messages = [
        LLMMessage(role="system", content=CANVAS_FEEDBACK_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]
    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=800, response_format="json_object")
    return json.loads(response.content)


async def generate_creator_voiceover(
    text: str,
    language: str,
    voice_type: str,
    speed: float,
    creator_id: str,
    project_id: str
) -> dict:
    audio_bytes = await tts_synthesize(text, language, voice_type, speed)

    asset_id = str(uuid.uuid4())
    cid = uuid.UUID(creator_id) if creator_id else uuid.uuid4()
    pid = uuid.UUID(project_id) if project_id else uuid.uuid4()

    if audio_bytes:
        await execute(
            """INSERT INTO creator_project_assets
               (asset_id, project_id, creator_id, asset_type,
                file_url, r2_key, is_ai_generated, mime_type, created_at)
               VALUES ($1, $2, $3, 'audio', $4, $5, true, 'audio/mpeg', NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(asset_id), pid, cid,
            f"https://r2.6icube.dev/voiceover/{asset_id}.mp3",
            f"voiceover/{creator_id}/{asset_id}.mp3"
        )

        await execute(
            """INSERT INTO creator_ai_usage
               (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
               VALUES ($1, $2, $3, 'ai_voiceover', 10, NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(str(uuid.uuid4())), cid, pid
        )

    return {
        "asset_id":        asset_id,
        "language":        language,
        "character_count": len(text),
        "audio_available": bool(audio_bytes),
        "r2_key":          f"voiceover/{creator_id}/{asset_id}.mp3"
    }
