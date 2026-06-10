# 6icube-ai — ENV SETUP + DEPENDENCY FIXES
## Run from C:\dev\6icube-ai

---

## WHAT THIS DOES

```
1. Create .env from .env.example
2. Fix requirements.txt (fpdf2 · remove torch/numpy/weasyprint)
3. Update voice_service.py → use sarvamai SDK (not raw httpx)
4. Update main.py → remove weasyprint import if present
5. Install all dependencies
6. Verify server starts
```

---

## STEP 1 — Create .env file

Copy .env.example to .env:

```bash
copy .env.example .env
```

The .env file needs these keys filled in.
Leave blank for now — server will start but API calls will fail until keys added:

```env
PORT=5001
APP_ENV=development

# Neon PostgreSQL
DATABASE_URL=

# Groq (free · llama-3.1-70b-versatile)
# Sign up: console.groq.com
GROQ_API_KEY=
GROQ_MODEL=llama-3.1-70b-versatile

# Sarvam (STT · TTS · Indian languages)
# Sign up: dashboard.sarvam.ai
SARVAM_API_KEY=
SARVAM_BASE_URL=https://api.sarvam.ai

# AI4Bharat / Bhashini (translation · 22 languages)
# Sign up: bhashini.gov.in
AI4BHARAT_API_KEY=
AI4BHARAT_BASE_URL=https://api.ai4bharat.org

# Upstash Redis (tutor session state)
# Sign up: upstash.com → create Redis DB → copy REST URL + token
UPSTASH_REDIS_URL=
UPSTASH_REDIS_TOKEN=

# Session TTL
VOICE_SESSION_TTL_SECONDS=300
TEXT_SESSION_TTL_SECONDS=1800
```

---

## STEP 2 — Fix requirements.txt

Replace the entire requirements.txt with this content:

```
# Core API
fastapi
uvicorn[standard]
pydantic
pydantic-settings
python-dotenv

# HTTP + DB
httpx
asyncpg

# LLM (demo: Groq · no Claude)
groq

# Voice (Sarvam SDK)
sarvamai

# Session state (Upstash Redis)
redis

# File handling
python-multipart
aiofiles

# PDF generation (pure Python · no C deps · replaces WeasyPrint)
fpdf2

# DEFERRED TO WEEK 3 (semantic search · embeddings)
# sentence-transformers
# torch
# numpy
```

---

## STEP 3 — Update voice_service.py to use sarvamai SDK

Replace the entire content of app/services/voice_service.py with:

```python
import base64
from sarvamai import SarvamAI
from app.config import get_settings
import httpx

# Sarvam language codes
SARVAM_LANGUAGE_CODES = {
    "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN",
    "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN",
    "gu": "gu-IN", "bn": "bn-IN", "pa": "pa-IN",
    "or": "or-IN", "en": "en-IN", "sa": "sa-IN"
}

# Sarvam speaker voices per language
SARVAM_SPEAKERS = {
    "hi": "anushka", "te": "pavithra", "ta": "nithya",
    "kn": "deepa",   "ml": "sobha",    "mr": "aarohi",
    "gu": "manisha",  "bn": "riya",     "en": "meera"
}

# AI4Bharat flores language codes (for translation)
AI4BHARAT_LANG_CODES = {
    "en":  "eng_Latn", "hi":  "hin_Deva", "te":  "tel_Telu",
    "ta":  "tam_Taml", "kn":  "kan_Knda", "ml":  "mal_Mlym",
    "mr":  "mar_Deva", "gu":  "guj_Gujr", "bn":  "ben_Beng",
    "pa":  "pan_Guru", "or":  "ory_Orya", "as":  "asm_Beng",
    "ur":  "urd_Arab", "mai": "mai_Deva", "kok": "kok_Deva",
    "ne":  "npi_Deva", "sa":  "san_Deva", "bho": "bho_Deva",
    "doi": "doi_Deva", "ks":  "kas_Arab", "mni": "mni_Mtei",
    "sat": "sat_Olck"
}


def _get_sarvam_client() -> SarvamAI:
    settings = get_settings()
    return SarvamAI(api_subscription_key=settings.SARVAM_API_KEY)


async def stt_transcribe(
    audio_bytes: bytes,
    language_hint: str = "en",
    mode: str = "realtime"
) -> dict:
    """
    Speech-to-text via Sarvam SDK.
    Supports TanHingLish + major Indian languages.
    """
    settings = get_settings()

    # Use Sarvam SDK
    client = _get_sarvam_client()
    lang_code = SARVAM_LANGUAGE_CODES.get(language_hint, "en-IN")

    try:
        response = client.speech_to_text.transcribe(
            file=("audio.wav", audio_bytes, "audio/wav"),
            language_code=lang_code,
            model="saarika:v2",
        )
        return {
            "transcript":         response.transcript,
            "confidence":         0.95,
            "detected_language":  lang_code
        }
    except Exception as e:
        return {
            "transcript":        "",
            "confidence":        0.0,
            "detected_language": lang_code,
            "error":             str(e)
        }


async def tts_synthesize(
    text: str,
    language: str = "en",
    voice_type: str = "neutral",
    speed: float = 1.0
) -> bytes:
    """
    Text-to-speech via Sarvam SDK.
    Returns MP3 audio bytes.
    """
    client = _get_sarvam_client()
    lang_code  = SARVAM_LANGUAGE_CODES.get(language, "en-IN")
    speaker    = SARVAM_SPEAKERS.get(language, "meera")

    try:
        response = client.text_to_speech.convert(
            text=text,
            target_language_code=lang_code,
            model="bulbul:v2",
            speaker=speaker,
            pace=speed
        )
        # response.audios is list of base64 strings
        if response.audios:
            return base64.b64decode(response.audios[0])
        return b""
    except Exception as e:
        print(f"TTS error: {e}")
        return b""


async def translate_text(
    text: str,
    source_language: str,
    target_language: str
) -> str:
    """
    Translate text via Sarvam translate API.
    Falls back to AI4Bharat if Sarvam doesn't cover the language pair.
    Supports all 22 Indian languages.
    """
    if source_language == target_language:
        return text

    settings = get_settings()

    # Try Sarvam first (covers major Indian languages)
    client = _get_sarvam_client()
    try:
        response = client.text.translate(
            input=text,
            source_language_code=SARVAM_LANGUAGE_CODES.get(source_language, "en-IN"),
            target_language_code=SARVAM_LANGUAGE_CODES.get(target_language, "hi-IN"),
        )
        return response.translated_text
    except Exception:
        pass

    # Fallback: AI4Bharat IndicTrans2 via Bhashini API
    if not settings.AI4BHARAT_API_KEY:
        return text

    src = AI4BHARAT_LANG_CODES.get(source_language, "eng_Latn")
    tgt = AI4BHARAT_LANG_CODES.get(target_language, "eng_Latn")

    try:
        async with httpx.AsyncClient() as http:
            r = await http.post(
                f"{settings.AI4BHARAT_BASE_URL}/translate",
                headers={"Authorization": f"Bearer {settings.AI4BHARAT_API_KEY}"},
                json={
                    "source_language": src,
                    "target_language": tgt,
                    "input": [{"source": text}]
                },
                timeout=30.0
            )
            data = r.json()
        return data.get("output", [{}])[0].get("target", text)
    except Exception:
        return text
```

---

## STEP 4 — Create app/services/docs_service.py

Create this new file using fpdf2 (replaces WeasyPrint):

```python
# app/services/docs_service.py
# PDF generation using fpdf2 (pure Python · no C deps)
# Replaces WeasyPrint which requires GTK/Cairo on Windows

from fpdf import FPDF
import uuid
from datetime import datetime


class TopperzPDF(FPDF):
    """Base PDF class with Topperzz branding."""

    def header(self):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(99, 102, 241)  # brand-primary #6366F1
        self.cell(0, 10, "Topperzz Vriddhi EdTech", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(99, 102, 241)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()} | topperzz.com", align="C")


def generate_certificate(
    student_name: str,
    course_title: str,
    specialist_name: str,
    completion_date: str,
    verification_code: str
) -> bytes:
    """Generate completion certificate PDF."""
    pdf = TopperzPDF(orientation="L", format="A4")
    pdf.add_page()

    # Title
    pdf.set_font("Helvetica", "B", 32)
    pdf.set_text_color(30, 41, 59)
    pdf.ln(15)
    pdf.cell(0, 15, "Certificate of Completion", align="C", new_x="LMARGIN", new_y="NEXT")

    # Subtitle
    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 10, "This is to certify that", align="C", new_x="LMARGIN", new_y="NEXT")

    # Student name
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(99, 102, 241)
    pdf.cell(0, 15, student_name, align="C", new_x="LMARGIN", new_y="NEXT")

    # Course
    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 10, "has successfully completed", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, course_title, align="C", new_x="LMARGIN", new_y="NEXT")

    # Details
    pdf.ln(10)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 8, f"Instructor: {specialist_name}   |   Completed: {completion_date}", align="C", new_x="LMARGIN", new_y="NEXT")

    # Verification
    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 8, f"Verification Code: {verification_code}   |   Verify at: topperzz.com/verify/{verification_code}", align="C")

    return bytes(pdf.output())


def generate_worksheet(
    title: str,
    subject: str,
    grade: int,
    questions: list[dict],
    include_answer_key: bool = False
) -> bytes:
    """Generate worksheet PDF with questions."""
    pdf = TopperzPDF()
    pdf.add_page()

    # Header info
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 12, title, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(80, 8, f"Subject: {subject}  |  Grade: {grade}")
    pdf.cell(0, 8, "Name: _______________________  Date: _________", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Questions
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(30, 41, 59)
    for i, q in enumerate(questions, 1):
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(0, 8, f"Q{i}. {q.get('question', '')}", new_x="LMARGIN", new_y="NEXT")
        if q.get("options"):
            pdf.set_font("Helvetica", "", 10)
            for opt in q["options"]:
                pdf.cell(10, 7, "")
                pdf.cell(0, 7, opt, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)

    # Answer key (separate page)
    if include_answer_key:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 12, "Answer Key", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        for i, q in enumerate(questions, 1):
            answer = q.get("answer", "")
            if answer:
                pdf.cell(0, 8, f"Q{i}: {answer}", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def generate_parent_report(
    student_name: str,
    report_week: str,
    report_content: str
) -> bytes:
    """Generate weekly parent report PDF."""
    pdf = TopperzPDF()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 12, f"Weekly Progress Report — {student_name}", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 8, f"Week of: {report_week}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(0, 8, report_content)

    return bytes(pdf.output())
```

---

## STEP 5 — Add docs router

Create app/routers/docs.py:

```python
from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel
from app.services.docs_service import (
    generate_certificate,
    generate_worksheet,
    generate_parent_report
)

router = APIRouter(prefix="/docs", tags=["Documents"])

class CertificateRequest(BaseModel):
    student_name: str
    course_title: str
    specialist_name: str
    completion_date: str
    verification_code: str

class WorksheetRequest(BaseModel):
    title: str
    subject: str
    grade: int
    questions: list[dict]
    include_answer_key: bool = False

class ParentReportRequest(BaseModel):
    student_name: str
    report_week: str
    report_content: str

@router.post("/certificate")
async def certificate(req: CertificateRequest):
    pdf_bytes = generate_certificate(
        req.student_name, req.course_title,
        req.specialist_name, req.completion_date,
        req.verification_code
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=certificate.pdf"}
    )

@router.post("/worksheet")
async def worksheet(req: WorksheetRequest):
    pdf_bytes = generate_worksheet(
        req.title, req.subject, req.grade,
        req.questions, req.include_answer_key
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=worksheet.pdf"}
    )

@router.post("/parent-report")
async def parent_report(req: ParentReportRequest):
    pdf_bytes = generate_parent_report(
        req.student_name, req.report_week, req.report_content
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=report.pdf"}
    )
```

---

## STEP 6 — Register docs router in main.py

Add to main.py imports and router registrations:

```python
from app.routers import dcaero, cmi, tutor, study_plan, voice, docs

# Add this line with other app.include_router calls:
app.include_router(docs.router)
```

---

## STEP 7 — Install dependencies

```bash
python -m pip install fastapi uvicorn pydantic pydantic-settings python-dotenv httpx asyncpg groq redis python-multipart aiofiles sarvamai fpdf2
```

---

## STEP 8 — Verify import + start server

```bash
python -c "
from app.providers.groq_adapter import GroqAdapter
from app.services.dcaero_service import score_dcaero
from app.services.cmi_service import compute_cmi_delta
from app.services.tutor_service import get_tutor_response
from app.services.study_plan_service import generate_study_plan
from app.services.voice_service import tts_synthesize, stt_transcribe, translate_text
from app.services.docs_service import generate_certificate
print('All imports OK')
"
```

Start server (needs .env keys for full functionality):

```bash
uvicorn main:app --host 0.0.0.0 --port 5001 --reload
```

---

## REPORT

```
.env created:                    ✅ / ❌
requirements.txt fixed:          ✅ / ❌  (fpdf2 · no torch/weasyprint)
voice_service.py updated:        ✅ / ❌  (sarvamai SDK)
docs_service.py created:         ✅ / ❌  (fpdf2)
docs router created:             ✅ / ❌
main.py updated:                 ✅ / ❌
Dependencies installed:          ✅ / ❌
Import check:                    ✅ / ❌
Server starts:                   ✅ / ❌

All endpoints:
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
  POST /docs/certificate
  POST /docs/worksheet
  POST /docs/parent-report
```

---
*6icube-ai · ENV setup + dependency fixes*
*fpdf2 replaces WeasyPrint · sarvamai SDK replaces raw httpx*
*Paste into Claude Code from C:\dev\6icube-ai*
