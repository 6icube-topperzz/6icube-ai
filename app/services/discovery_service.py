import json
import uuid
from app.db.client import fetch_all, execute, fetch_one


async def build_interest_profile(student_id: str) -> dict:
    """
    Build student interest profile from behavior signals.
    READS: student_reading_progress, student_highlights, student_academic_class
    WRITES: student_content_interests
    Pure algorithmic — no LLM needed.
    """
    sid = uuid.UUID(student_id)

    reading = await fetch_all(
        """SELECT srp.content_id, srp.completion_pct, srp.time_spent_seconds
           FROM student_reading_progress srp
           WHERE srp.student_id=$1 AND srp.completion_pct > 0.3
           ORDER BY srp.updated_at DESC LIMIT 50""",
        sid
    )

    highlights = await fetch_all(
        """SELECT sh.concept_id
           FROM student_highlights sh
           WHERE sh.student_id=$1 AND sh.is_deleted=false
           ORDER BY sh.created_at DESC LIMIT 30""",
        sid
    )

    interest_map = {}

    for r in reading:
        cat = "academic"
        strength = float(r["completion_pct"]) * 0.6
        interest_map[cat] = max(interest_map.get(cat, 0), strength)

    for h in highlights:
        cat = "academic"
        interest_map[cat] = min(1.0, interest_map.get(cat, 0) + 0.1)

    interests_saved = []
    for category_slug, strength in interest_map.items():
        cat = await fetch_one(
            "SELECT category_id FROM content_categories WHERE slug=$1",
            category_slug
        )
        if not cat:
            continue

        await execute(
            """INSERT INTO student_content_interests
               (interest_id, student_id, category_id, interest_source, interest_strength, last_updated)
               VALUES ($1, $2, $3, 'behavior', $4, NOW())
               ON CONFLICT (student_id, category_id)
               DO UPDATE SET
                 interest_strength = GREATEST(student_content_interests.interest_strength, $4),
                 last_updated = NOW()""",
            uuid.UUID(str(uuid.uuid4())), sid, cat["category_id"], min(1.0, strength)
        )
        interests_saved.append({"category": category_slug, "strength": round(strength, 3)})

    return {
        "student_id": student_id,
        "interests_updated": len(interests_saved),
        "interests": interests_saved,
        "signals_processed": {
            "reading_items": len(reading),
            "highlights":    len(highlights)
        }
    }


async def recommend_content(
    student_id: str,
    limit: int = 10,
    content_type: str = None
) -> dict:
    """
    Recommend creator content based on student interests.
    READS: student_content_interests, creator_projects
    Returns ranked content list.
    """
    sid = uuid.UUID(student_id)

    interests = await fetch_all(
        """SELECT sci.category_id, sci.interest_strength, cc.slug
           FROM student_content_interests sci
           JOIN content_categories cc ON cc.category_id = sci.category_id
           WHERE sci.student_id=$1
           ORDER BY sci.interest_strength DESC""",
        sid
    )

    if not interests:
        popular = await fetch_all(
            """SELECT project_id, title, project_type, creator_id,
                      thumbnail_url, view_count, like_count
               FROM creator_projects
               WHERE status='published' AND visibility IN ('platform','marketplace')
               ORDER BY view_count DESC LIMIT $1""",
            limit
        )
        return {
            "student_id": student_id,
            "recommendation_type": "popular_fallback",
            "results": [dict(r) for r in popular]
        }

    top_categories = [str(i["category_id"]) for i in interests[:5]]
    type_filter = f"AND project_type = '{content_type}'" if content_type else ""

    recommendations = await fetch_all(
        f"""SELECT cp.project_id, cp.title, cp.project_type,
                   cp.thumbnail_url, cp.view_count, cp.like_count,
                   cp.primary_category_id, cp.languages
            FROM creator_projects cp
            WHERE cp.status='published'
            AND cp.visibility IN ('platform','marketplace')
            AND cp.primary_category_id = ANY($1::uuid[])
            {type_filter}
            ORDER BY cp.like_count DESC, cp.view_count DESC
            LIMIT $2""",
        top_categories, limit
    )

    return {
        "student_id":           student_id,
        "recommendation_type":  "interest_based",
        "interest_categories":  [i["slug"] for i in interests[:5]],
        "results":              [dict(r) for r in recommendations]
    }
