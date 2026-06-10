# 6icube-ai — WEEK 3 IMPLEMENTATION
## Creator Tools · Studio Pack · Content AI
## Run from C:\dev\6icube-ai

---

## WHAT WEEK 3 BUILDS

```
STUDIO PACK (teachers + specialists):
  POST /studio/lesson-video-script   J1  · T14
  POST /studio/voiceover             J2  · T14
  POST /studio/story-generate        J9  · T14
  POST /studio/slide-content         J8  · T14
  POST /studio/concept-map           J5  · T14

CREATOR PACK (all creators):
  POST /creator/worksheet-generate   J13 · T14
  POST /creator/content-description  J14 · T14
  POST /creator/tags-suggest         J33 · T14
  POST /creator/story-generate       J34 · T14
  POST /creator/canvas-feedback      J11 · T14

TOTAL NEW ENDPOINTS: 10
TOTAL AFTER WEEK 3:  34
```

---

## STEP 1 — app/services/studio_service.py

```python
import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

# ─────────────────────────────────────────────
# LESSON VIDEO SCRIPT
# ─────────────────────────────────────────────
LESSON_VIDEO_SYSTEM = """You are an expert educational video scriptwriter for Indian K12 students.
Write engaging, curriculum-aligned video scripts.

Return ONLY valid JSON:
{
  "video_title": "string",
  "total_duration_seconds": 300,
  "target_grade": 9,
  "language": "en",
  "scenes": [
    {
      "scene_number": 1,
      "scene_type": "intro|concept|example|summary|quiz_prompt",
      "duration_seconds": 30,
      "narration": "Exact words the narrator speaks",
      "visual_description": "What appears on screen",
      "animation_hint": "Type of animation: fade_in|slide|highlight|diagram|none",
      "on_screen_text": "Key text shown on screen"
    }
  ],
  "full_narration_script": "Complete narration text for voiceover recording",
  "thumbnail_description": "What the video thumbnail should show",
  "chapter_concepts_covered": ["concept1", "concept2"]
}"""


# ─────────────────────────────────────────────
# STORY GENERATOR (Indian scientists/artists/athletes)
# ─────────────────────────────────────────────
STORY_SYSTEM = """You are a storyteller creating educational stories for Indian K12 students.
Stories must feature real Indian scientists, mathematicians, artists, or historical figures.
Weave the educational concept naturally into the narrative.

Return ONLY valid JSON:
{
  "story_title": "string",
  "character_name": "Real Indian person's name",
  "character_role": "Mathematician | Physicist | Artist | Athlete | etc.",
  "time_period": "string",
  "concept_embedded": "The educational concept in this story",
  "story_text": "The full story (500-800 words). Engaging narrative.",
  "moral_of_story": "What students should learn",
  "discussion_questions": [
    "Question 1 to ask after reading",
    "Question 2",
    "Question 3"
  ],
  "illustration_prompts": [
    "Scene 1: Description for illustrator",
    "Scene 2: Description for illustrator"
  ],
  "vocabulary_highlights": [
    {"word": "string", "meaning": "simple definition"}
  ]
}"""


# ─────────────────────────────────────────────
# SLIDE CONTENT SUGGESTER
# ─────────────────────────────────────────────
SLIDE_CONTENT_SYSTEM = """You are a presentation designer for educational content.
Suggest content for each slide in a presentation deck.

Return ONLY valid JSON:
{
  "presentation_title": "string",
  "total_slides": 10,
  "slides": [
    {
      "slide_number": 1,
      "slide_type": "title|content|diagram|example|activity|summary|quiz",
      "title": "Slide title",
      "bullet_points": ["Point 1", "Point 2", "Point 3"],
      "visual_suggestion": "What image/diagram to use",
      "speaker_notes": "What the teacher says while on this slide",
      "transition": "fade|slide|zoom|none"
    }
  ],
  "design_tips": ["Use high contrast", "One concept per slide"]
}"""


# ─────────────────────────────────────────────
# CONCEPT MAP GENERATOR
# ─────────────────────────────────────────────
CONCEPT_MAP_SYSTEM = """You are a knowledge mapping expert.
Generate a concept map as nodes and edges for visualization.

Return ONLY valid JSON:
{
  "root_concept": "Central concept",
  "nodes": [
    {
      "id": "n1",
      "label": "Concept name",
      "type": "root|main|sub|example|application",
      "description": "Brief description",
      "importance": "high|medium|low"
    }
  ],
  "edges": [
    {
      "source": "n1",
      "target": "n2",
      "label": "Relationship label",
      "type": "causes|leads_to|part_of|example_of|related_to|prerequisite_of"
    }
  ],
  "layout_hint": "radial|tree|force|circular"
}"""


async def generate_lesson_video_script(
    chapter_code: str,
    grade_level: int,
    duration_minutes: int,
    language: str,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Generate video script + scene breakdown.
    READS: lesson_plans (if exists for context)
    WRITES: creator_projects (content_data)
    """
    # Check if lesson plan exists for this chapter
    lesson_plan = await fetch_one(
        """SELECT lesson_plan_data FROM lesson_plans
           WHERE chapter_code=$1 AND grade_level=$2
           ORDER BY created_at DESC LIMIT 1""",
        chapter_code, grade_level
    )
    lesson_context = ""
    if lesson_plan and lesson_plan["lesson_plan_data"]:
        lp = lesson_plan["lesson_plan_data"]
        if isinstance(lp, str):
            lp = json.loads(lp)
        objectives = lp.get("learning_objectives", [])
        lesson_context = f"\nExisting lesson objectives: {', '.join(objectives[:3])}"

    user_message = f"""
Create a lesson video script for:
- Chapter/Topic: {chapter_code}
- Grade: {grade_level}
- Duration: {duration_minutes} minutes ({duration_minutes * 60} seconds)
- Language: {language}
{lesson_context}

Structure: Hook (10%) → Core concepts (70%) → Summary (10%) → Quiz prompt (10%)
Use Indian examples, analogies, and cultural references where possible.
Each scene should be self-contained and visually interesting.
"""

    messages = [
        LLMMessage(role="system", content=LESSON_VIDEO_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(
        messages=messages, temperature=0.5, max_tokens=3000,
        response_format="json_object"
    )
    script_data = json.loads(response.content)

    # Write to creator_projects
    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'lesson_video', $3, $4::jsonb, $5, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        script_data.get("video_title", chapter_code),
        json.dumps(script_data),
        [language]
    )

    # Log AI credit usage
    await execute(
        """INSERT INTO creator_ai_usage
           (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
           VALUES ($1, $2, $3, 'ai_lesson_video', 20, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        uuid.UUID(project_id)
    )

    return {"project_id": project_id, **script_data}


async def generate_story(
    character_hint: str,
    concept: str,
    grade_level: int,
    domain: str,
    language: str,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
    """
    Generate Indian scientist/artist/athlete story with embedded concept.
    WRITES: creator_projects
    """
    # Domain-specific character suggestions
    character_bank = {
        "mathematics":  ["Srinivasa Ramanujan", "Aryabhata", "Brahmagupta", "Shakuntala Devi"],
        "physics":      ["CV Raman", "Satyendra Nath Bose", "APJ Abdul Kalam", "Vikram Sarabhai"],
        "chemistry":    ["Prafulla Chandra Ray", "Yellapragada SubbaRow", "CNR Rao"],
        "biology":      ["Birbal Sahni", "Salim Ali", "GN Ramachandran", "Har Gobind Khorana"],
        "astronomy":    ["Aryabhata", "Brahmagupta", "Jayant Narlikar", "Meghnad Saha"],
        "arts":         ["Raja Ravi Varma", "Amrita Sher-Gil", "M.F. Husain", "Nandalal Bose"],
        "sports":       ["Dhyan Chand", "PT Usha", "Milkha Singh", "Mary Kom", "Vishwanathan Anand"],
        "default":      ["APJ Abdul Kalam", "Verghese Kurien", "C.V. Raman", "Homi Bhabha"]
    }

    suggested_character = character_hint or character_bank.get(domain.lower(), character_bank["default"])[0]

    user_message = f"""
Write an educational story featuring: {suggested_character}
Concept to embed in story: {concept}
Domain: {domain}
Grade level: {grade_level}
Language: {language}

The story should feel like a real biographical narrative.
The concept should emerge naturally through the character's experience.
End with clear takeaway questions for classroom discussion.
"""

    messages = [
        LLMMessage(role="system", content=STORY_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(
        messages=messages, temperature=0.7, max_tokens=2000,
        response_format="json_object"
    )
    story_data = json.loads(response.content)

    # Write to creator_projects
    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'story_deck', $3, $4::jsonb, $5, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        story_data.get("story_title", concept),
        json.dumps(story_data),
        [language]
    )

    return {"project_id": project_id, **story_data}


async def generate_slide_content(
    topic: str,
    grade_level: int,
    slide_count: int,
    language: str,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
    """Generate slide content for presentation deck."""
    user_message = f"""
Create content for a {slide_count}-slide presentation on:
Topic: {topic}
Grade: {grade_level}
Language: {language}

Include: title slide + content slides + summary + quiz slide
Keep each slide focused on ONE idea.
Speaker notes should be conversational, not a script.
"""

    messages = [
        LLMMessage(role="system", content=SLIDE_CONTENT_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(
        messages=messages, temperature=0.4, max_tokens=2500,
        response_format="json_object"
    )
    slide_data = json.loads(response.content)

    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'slide_deck', $3, $4::jsonb, $5, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        slide_data.get("presentation_title", topic),
        json.dumps(slide_data),
        [language]
    )

    return {"project_id": project_id, **slide_data}


async def generate_concept_map(
    concept: str,
    grade_level: int,
    depth: int,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
    """Generate concept map as nodes + edges JSON."""
    user_message = f"""
Create a concept map for: {concept}
Grade level: {grade_level}
Depth levels: {depth} (1=simple, 3=comprehensive)

Include: root concept → main branches → sub-concepts → examples → real-world applications
For Indian students: include at least 2 Indian real-world application examples.
"""

    messages = [
        LLMMessage(role="system", content=CONCEPT_MAP_SYSTEM),
        LLMMessage(role="user", content=user_message)
    ]

    response = await llm.complete(
        messages=messages, temperature=0.3, max_tokens=1500,
        response_format="json_object"
    )
    map_data = json.loads(response.content)

    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'mind_map', $3, $4::jsonb, $5, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        f"Concept Map: {concept}",
        json.dumps(map_data),
        ["en"]
    )

    return {"project_id": project_id, **map_data}
```

---

## STEP 2 — app/services/creator_service.py

```python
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
    """
    Generate complete worksheet.
    WRITES: creator_projects, triggers PDF via docs_service
    """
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

    response = await llm.complete(
        messages=messages, temperature=0.3, max_tokens=3000,
        response_format="json_object"
    )
    worksheet_data = json.loads(response.content)

    # Write to creator_projects
    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title, subject_codes,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, 'worksheet', $3, $4, $5::jsonb, $6, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        worksheet_data.get("worksheet_title", title),
        [subject.lower()],
        json.dumps(worksheet_data),
        ["en"]
    )

    # Log AI usage
    await execute(
        """INSERT INTO creator_ai_usage
           (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
           VALUES ($1, $2, $3, 'worksheet_generate', 10, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        uuid.UUID(project_id)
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
    """Generate SEO-optimized description + metadata for publishing."""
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

    response = await llm.complete(
        messages=messages, temperature=0.4, max_tokens=600,
        response_format="json_object"
    )
    return json.loads(response.content)


async def suggest_tags(
    title: str,
    description: str,
    content_type: str,
    subject: str,
    grade_level: int,
    llm: ILLMProvider
) -> dict:
    """Suggest tags for content discovery."""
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

    response = await llm.complete(
        messages=messages, temperature=0.3, max_tokens=500,
        response_format="json_object"
    )
    return json.loads(response.content)


async def canvas_design_feedback(
    content_description: str,
    content_type: str,
    target_grade: int,
    design_goals: str,
    llm: ILLMProvider
) -> dict:
    """
    AI design feedback for canvas creations.
    Uses text description (image analysis = Phase 2 with Gemini Vision)
    """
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

    response = await llm.complete(
        messages=messages, temperature=0.4, max_tokens=800,
        response_format="json_object"
    )
    return json.loads(response.content)


async def generate_creator_voiceover(
    text: str,
    language: str,
    voice_type: str,
    speed: float,
    creator_id: str,
    project_id: str
) -> dict:
    """
    Generate voiceover audio for creator content.
    WRITES: creator_project_assets, creator_ai_usage
    Uses Sarvam TTS (same as voice_service)
    """
    audio_bytes = await tts_synthesize(text, language, voice_type, speed)

    asset_id = str(uuid.uuid4())

    # In production: upload to Cloudflare R2, get URL
    # For now: return asset_id + signal success
    if audio_bytes:
        await execute(
            """INSERT INTO creator_project_assets
               (asset_id, project_id, creator_id, asset_type,
                file_url, r2_key, is_ai_generated, mime_type, created_at)
               VALUES ($1, $2, $3, 'audio', $4, $5, true, 'audio/mpeg', NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(asset_id),
            uuid.UUID(project_id) if project_id else uuid.uuid4(),
            uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
            f"https://r2.6icube.dev/voiceover/{asset_id}.mp3",
            f"voiceover/{creator_id}/{asset_id}.mp3"
        )

        await execute(
            """INSERT INTO creator_ai_usage
               (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
               VALUES ($1, $2, $3, 'ai_voiceover', 10, NOW())
               ON CONFLICT DO NOTHING""",
            uuid.UUID(str(uuid.uuid4())),
            uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
            uuid.UUID(project_id) if project_id else uuid.uuid4()
        )

    return {
        "asset_id": asset_id,
        "language": language,
        "character_count": len(text),
        "audio_available": bool(audio_bytes),
        "r2_key": f"voiceover/{creator_id}/{asset_id}.mp3"
    }
```

---

## STEP 3 — app/routers/studio.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.studio_service import (
    generate_lesson_video_script,
    generate_story,
    generate_slide_content,
    generate_concept_map
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/studio", tags=["Studio"])

class LessonVideoRequest(BaseModel):
    chapter_code: str
    grade_level: int
    duration_minutes: int = 5
    language: str = "en"
    creator_id: str = ""

class StoryRequest(BaseModel):
    character_hint: str = ""
    concept: str
    grade_level: int = 9
    domain: str = "science"
    language: str = "en"
    creator_id: str = ""

class SlideContentRequest(BaseModel):
    topic: str
    grade_level: int = 9
    slide_count: int = 10
    language: str = "en"
    creator_id: str = ""

class ConceptMapRequest(BaseModel):
    concept: str
    grade_level: int = 9
    depth: int = 2
    creator_id: str = ""

@router.post("/lesson-video-script")
async def lesson_video_script(req: LessonVideoRequest):
    llm = get_llm_provider()
    return await generate_lesson_video_script(
        req.chapter_code, req.grade_level, req.duration_minutes,
        req.language, req.creator_id, llm
    )

@router.post("/story-generate")
async def story_generate(req: StoryRequest):
    llm = get_llm_provider()
    return await generate_story(
        req.character_hint, req.concept, req.grade_level,
        req.domain, req.language, req.creator_id, llm
    )

@router.post("/slide-content")
async def slide_content(req: SlideContentRequest):
    llm = get_llm_provider()
    return await generate_slide_content(
        req.topic, req.grade_level, req.slide_count,
        req.language, req.creator_id, llm
    )

@router.post("/concept-map")
async def concept_map(req: ConceptMapRequest):
    llm = get_llm_provider()
    return await generate_concept_map(
        req.concept, req.grade_level, req.depth,
        req.creator_id, llm
    )
```

---

## STEP 4 — app/routers/creator.py

```python
from fastapi import APIRouter
from pydantic import BaseModel
from app.services.creator_service import (
    generate_worksheet,
    generate_content_description,
    suggest_tags,
    canvas_design_feedback,
    generate_creator_voiceover
)
from app.providers.groq_adapter import get_llm_provider

router = APIRouter(prefix="/creator", tags=["Creator"])

class WorksheetRequest(BaseModel):
    title: str
    subject: str
    grade_level: int
    chapter_code: str
    question_count: int = 10
    include_answer_key: bool = True
    creator_id: str = ""

class DescriptionRequest(BaseModel):
    title: str
    content_type: str
    subject: str
    grade_level: int
    sample_content: str = ""
    language: str = "en"

class TagsRequest(BaseModel):
    title: str
    description: str = ""
    content_type: str
    subject: str
    grade_level: int

class CanvasFeedbackRequest(BaseModel):
    content_description: str
    content_type: str
    target_grade: int
    design_goals: str = "Clear, engaging, educational"

class VoiceoverRequest(BaseModel):
    text: str
    language: str = "en"
    voice_type: str = "neutral"
    speed: float = 1.0
    creator_id: str = ""
    project_id: str = ""

@router.post("/worksheet-generate")
async def worksheet(req: WorksheetRequest):
    llm = get_llm_provider()
    return await generate_worksheet(
        req.title, req.subject, req.grade_level,
        req.chapter_code, req.question_count,
        req.include_answer_key, req.creator_id, llm
    )

@router.post("/content-description")
async def content_description(req: DescriptionRequest):
    llm = get_llm_provider()
    return await generate_content_description(
        req.title, req.content_type, req.subject,
        req.grade_level, req.sample_content, req.language, llm
    )

@router.post("/tags-suggest")
async def tags_suggest(req: TagsRequest):
    llm = get_llm_provider()
    return await suggest_tags(
        req.title, req.description, req.content_type,
        req.subject, req.grade_level, llm
    )

@router.post("/canvas-feedback")
async def canvas_feedback(req: CanvasFeedbackRequest):
    llm = get_llm_provider()
    return await canvas_design_feedback(
        req.content_description, req.content_type,
        req.target_grade, req.design_goals, llm
    )

@router.post("/voiceover")
async def voiceover(req: VoiceoverRequest):
    return await generate_creator_voiceover(
        req.text, req.language, req.voice_type,
        req.speed, req.creator_id, req.project_id
    )
```

---

## STEP 5 — Update main.py

Add the 2 new routers:

```python
# ADD to imports:
from app.routers import (
    dcaero, cmi, tutor, study_plan, voice, docs,
    lesson_plan, period_plan, assessment, parent, institution,
    studio, creator
)

# ADD these 2 lines with other app.include_router calls:
app.include_router(studio.router)
app.include_router(creator.router)
```

---

## STEP 6 — Verify

```bash
python -c "
from app.services.studio_service import generate_lesson_video_script, generate_story
from app.services.creator_service import generate_worksheet, generate_content_description
print('All Week 3 imports OK')
"

uvicorn main:app --host 0.0.0.0 --port 5001 --reload
```

---

## REPORT

```
Files created:
  app/services/studio_service.py    ✅ / ❌
  app/services/creator_service.py   ✅ / ❌
  app/routers/studio.py             ✅ / ❌
  app/routers/creator.py            ✅ / ❌
  main.py updated                   ✅ / ❌

Import check:  ✅ / ❌
Server starts: ✅ / ❌

New endpoints (10):
  POST /studio/lesson-video-script
  POST /studio/story-generate
  POST /studio/slide-content
  POST /studio/concept-map
  POST /creator/worksheet-generate
  POST /creator/content-description
  POST /creator/tags-suggest
  POST /creator/canvas-feedback
  POST /creator/voiceover

Total endpoints: 34
```

---
*6icube-ai Week 3 · Studio Pack + Creator Pack AI tools*
*10 new endpoints · Groq + Sarvam · no new packages*
*Paste into Claude Code from C:\dev\6icube-ai*
