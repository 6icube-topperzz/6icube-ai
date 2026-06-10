# 6icube-ai
**Port:** 5001 | **Runtime:** Python FastAPI

## What This Service Owns
All AI for all 13 ZZ apps. No app calls AI providers directly.

### Topperzz
- DCAERO scoring (per-dimension evaluation)
- CMI computation (index_feed_map traversal)
- Study plan generation
- Material + assessment generation
- Prompt evaluation (self-improving tutor)

### ComplainBox
- 5 complaint agents (intake · routing · intelligence · resolution · governance)
- 22-language pipeline (IndicConformer + IndicTrans2 + IndicF5)

### All Apps
- STT: Sarvam (TanHingLish) + IndicConformer (22 languages)
- TTS: ai4bharat IndicF5 (22 languages)
- LLM routing: Claude · GPT-4 · Llama
- Embeddings + semantic search (pgvector)
- Chat sessions (Redis state management)
- PDF generation (Puppeteer)
- Translation (IndicTrans2)

## Hard Laws
1. Never call AI providers from NestJS apps directly
2. All AI calls route through this service
3. Sarvam = voice-facing (TanHingLish)
4. AI4Bharat = 22-language Indic stack
5. Claude = reasoning + generation
