"""Thin client for any OpenAI-compatible chat and embeddings API."""
import httpx

from app.config import get_settings


class LLMError(RuntimeError):
    """The language model call failed or returned an unexpected response."""


class LLMNotConfigured(LLMError):
    """No API key is set, so AI features are unavailable."""


def _headers() -> dict[str, str]:
    api_key = get_settings().llm_api_key
    if not api_key:
        raise LLMNotConfigured("LLM_API_KEY is not set. Add it to .env to enable AI features.")
    return {"Authorization": f"Bearer {api_key}"}


def chat(messages: list[dict]) -> str:
    settings = get_settings()
    headers = _headers()
    try:
        response = httpx.post(
            f"{settings.llm_base_url.rstrip('/')}/chat/completions",
            headers=headers,
            json={"model": settings.llm_model, "messages": messages, "temperature": 0},
            timeout=60,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPError as exc:
        raise LLMError(f"LLM request failed: {exc}") from exc
    except (KeyError, IndexError, ValueError) as exc:
        raise LLMError("Unexpected response from the LLM provider") from exc


def embed(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    headers = _headers()
    try:
        response = httpx.post(
            f"{settings.llm_base_url.rstrip('/')}/embeddings",
            headers=headers,
            json={"model": settings.embedding_model, "input": texts},
            timeout=60,
        )
        response.raise_for_status()
        return [item["embedding"] for item in response.json()["data"]]
    except httpx.HTTPError as exc:
        raise LLMError(f"Embedding request failed: {exc}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise LLMError("Unexpected response from the embeddings provider") from exc
