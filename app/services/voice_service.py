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
    """Speech-to-text via Sarvam SDK."""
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
    """Text-to-speech via Sarvam SDK. Returns MP3 audio bytes."""
    client = _get_sarvam_client()
    lang_code = SARVAM_LANGUAGE_CODES.get(language, "en-IN")
    speaker   = SARVAM_SPEAKERS.get(language, "meera")

    try:
        response = client.text_to_speech.convert(
            text=text,
            target_language_code=lang_code,
            model="bulbul:v2",
            speaker=speaker,
            pace=speed
        )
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
    Translate via Sarvam SDK with AI4Bharat fallback.
    Supports all 22 Indian languages.
    """
    if source_language == target_language:
        return text

    settings = get_settings()

    # Try Sarvam first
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

    # Fallback: AI4Bharat IndicTrans2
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
