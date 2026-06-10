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
