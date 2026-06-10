import json
import uuid
from app.providers.llm_provider import ILLMProvider, LLMMessage
from app.db.client import fetch_one, execute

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
      "animation_hint": "fade_in|slide|highlight|diagram|none",
      "on_screen_text": "Key text shown on screen"
    }
  ],
  "full_narration_script": "Complete narration text for voiceover recording",
  "thumbnail_description": "What the video thumbnail should show",
  "chapter_concepts_covered": ["concept1", "concept2"]
}"""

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

CHARACTER_BANK = {
    "mathematics":  ["Srinivasa Ramanujan", "Aryabhata", "Brahmagupta", "Shakuntala Devi"],
    "physics":      ["CV Raman", "Satyendra Nath Bose", "APJ Abdul Kalam", "Vikram Sarabhai"],
    "chemistry":    ["Prafulla Chandra Ray", "Yellapragada SubbaRow", "CNR Rao"],
    "biology":      ["Birbal Sahni", "Salim Ali", "GN Ramachandran", "Har Gobind Khorana"],
    "astronomy":    ["Aryabhata", "Brahmagupta", "Jayant Narlikar", "Meghnad Saha"],
    "arts":         ["Raja Ravi Varma", "Amrita Sher-Gil", "M.F. Husain", "Nandalal Bose"],
    "sports":       ["Dhyan Chand", "PT Usha", "Milkha Singh", "Mary Kom", "Vishwanathan Anand"],
    "default":      ["APJ Abdul Kalam", "Verghese Kurien", "C.V. Raman", "Homi Bhabha"]
}


async def _save_project(creator_id: str, project_type: str, title: str, data: dict, language: str) -> str:
    project_id = str(uuid.uuid4())
    await execute(
        """INSERT INTO creator_projects
           (project_id, creator_id, project_type, title,
            content_data, languages, status, created_at, updated_at)
           VALUES ($1, $2, $3, $4, $5::jsonb, $6, 'draft', NOW(), NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(project_id),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        project_type, title,
        json.dumps(data),
        [language]
    )
    return project_id


async def _log_ai_usage(creator_id: str, project_id: str, feature_code: str, credits: int) -> None:
    await execute(
        """INSERT INTO creator_ai_usage
           (usage_id, creator_id, project_id, feature_code, credits_used, created_at)
           VALUES ($1, $2, $3, $4, $5, NOW())
           ON CONFLICT DO NOTHING""",
        uuid.UUID(str(uuid.uuid4())),
        uuid.UUID(creator_id) if creator_id else uuid.uuid4(),
        uuid.UUID(project_id),
        feature_code, credits
    )


async def generate_lesson_video_script(
    chapter_code: str,
    grade_level: int,
    duration_minutes: int,
    language: str,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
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
        if objectives:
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
    response = await llm.complete(messages=messages, temperature=0.5, max_tokens=3000, response_format="json_object")
    script_data = json.loads(response.content)

    project_id = await _save_project(
        creator_id, "lesson_video",
        script_data.get("video_title", chapter_code),
        script_data, language
    )
    await _log_ai_usage(creator_id, project_id, "ai_lesson_video", 20)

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
    suggested_character = character_hint or CHARACTER_BANK.get(domain.lower(), CHARACTER_BANK["default"])[0]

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
    response = await llm.complete(messages=messages, temperature=0.7, max_tokens=2000, response_format="json_object")
    story_data = json.loads(response.content)

    project_id = await _save_project(
        creator_id, "story_deck",
        story_data.get("story_title", concept),
        story_data, language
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
    response = await llm.complete(messages=messages, temperature=0.4, max_tokens=2500, response_format="json_object")
    slide_data = json.loads(response.content)

    project_id = await _save_project(
        creator_id, "slide_deck",
        slide_data.get("presentation_title", topic),
        slide_data, language
    )

    return {"project_id": project_id, **slide_data}


async def generate_concept_map(
    concept: str,
    grade_level: int,
    depth: int,
    creator_id: str,
    llm: ILLMProvider
) -> dict:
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
    response = await llm.complete(messages=messages, temperature=0.3, max_tokens=1500, response_format="json_object")
    map_data = json.loads(response.content)

    project_id = await _save_project(
        creator_id, "mind_map",
        f"Concept Map: {concept}",
        map_data, "en"
    )

    return {"project_id": project_id, **map_data}
