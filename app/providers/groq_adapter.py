from typing import Optional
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


_groq_adapter: Optional[GroqAdapter] = None


def get_llm_provider() -> ILLMProvider:
    global _groq_adapter
    if _groq_adapter is None:
        _groq_adapter = GroqAdapter()
    return _groq_adapter
