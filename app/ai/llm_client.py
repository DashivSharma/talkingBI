"""
app/ai/llm_client.py

LLM Client — Gemini Free (primary) + Ollama (LLM fallback)
           + all-MiniLM-L6-v2 (embeddings via sentence-transformers)

Call flow:
    LLM:        Gemini → Ollama fallback
    Embeddings: sentence-transformers/all-MiniLM-L6-v2 (always local, no API)

The sentence-transformers model is loaded once into memory on first call
and reused for all subsequent embed() calls (singleton pattern).
Model is ~90MB and downloads automatically from HuggingFace on first use.

Output vector dimension: 384 (all-MiniLM-L6-v2 standard)
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional
from uuid import UUID

from google import genai
from google.genai import types as genai_types
import httpx

from app.core.ai_config import AIConfig, get_ai_config
from app.observability.observability_service import ObservabilityService

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Shared data classes (public interface — unchanged)
# ---------------------------------------------------------------------------

class TokenUsage:
    """Tracks prompt and completion tokens for a single LLM call."""

    def __init__(self, prompt_tokens: int = 0, completion_tokens: int = 0):
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = prompt_tokens + completion_tokens

    def __repr__(self):
        return (
            f"TokenUsage(prompt={self.prompt_tokens}, "
            f"completion={self.completion_tokens}, total={self.total_tokens})"
        )


class LLMResponse:
    """Structured response from the LLM client."""

    def __init__(
        self,
        content: str,
        usage: TokenUsage,
        model: str,
        latency_ms: float,
        retries: int = 0,
    ):
        self.content = content
        self.usage = usage
        self.model = model
        self.latency_ms = latency_ms
        self.retries = retries


class LLMClientError(Exception):
    """Raised when all providers fail after all retries."""
    pass


# ---------------------------------------------------------------------------
# Embedding model singleton
# ---------------------------------------------------------------------------

class _EmbeddingModel:
    """
    Lazy-loaded sentence-transformers model singleton.

    Loaded on first call to encode() — not at import time — so the app
    starts fast and the model only loads when embeddings are actually needed.

    Thread-safe for asyncio use via asyncio.to_thread().
    """

    def __init__(self):
        self._model = None          # SentenceTransformer instance
        self._model_name: str = ""
        self._lock = asyncio.Lock()

    async def encode(
        self,
        texts: list[str],
        model_name: str,
        device: str,
        batch_size: int,
    ) -> list[list[float]]:
        """
        Encode a list of texts into 384-dim embedding vectors.

        Loads the model on first call (blocks briefly — ~2s on CPU).
        Subsequent calls are fast (model stays in memory).

        Returns:
            List of float32 vectors, one per input text.
        """
        async with self._lock:
            if self._model is None or self._model_name != model_name:
                logger.info(
                    "Loading sentence-transformers model '%s' on device '%s'...",
                    model_name,
                    device,
                )
                self._model = await asyncio.to_thread(
                    self._load_model, model_name, device
                )
                self._model_name = model_name
                logger.info("Embedding model loaded successfully.")

        # Run inference in thread pool — CPU-bound, must not block event loop
        vectors = await asyncio.to_thread(
            self._encode_sync, texts, batch_size
        )
        return vectors

    def _load_model(self, model_name: str, device: str):
        """Synchronous model load — called via to_thread."""
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(model_name, device=device)

    def _encode_sync(self, texts: list[str], batch_size: int) -> list[list[float]]:
        """Synchronous encoding — called via to_thread."""
        embeddings = self._model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,   # L2 normalize → cosine sim = dot product
        )
        return embeddings.tolist()


# Module-level singleton — shared across all LLMClient instances
_embedding_singleton = _EmbeddingModel()


# ---------------------------------------------------------------------------
# Main client
# ---------------------------------------------------------------------------

class LLMClient:
    """
    Unified client: Gemini (LLM) → Ollama fallback (LLM)
                  + all-MiniLM-L6-v2 (embeddings, always local)

    Public interface (unchanged):
        await client.complete(messages, system_prompt, ...)  → LLMResponse
        await client.embed(text)                             → list[float]
    """

    GEMINI_RETRYABLE = (Exception,)

    def __init__(
        self,
        config: Optional[AIConfig] = None,
        observability: Optional[ObservabilityService] = None,
    ):
        self.config = config or get_ai_config()
        self.observability = observability

        if self.config.gemini_api_key:
            self._genai_client = genai.Client(api_key=self.config.gemini_api_key)
        else:
            self._genai_client = None
            logger.warning(
                "GEMINI_API_KEY not set — Gemini calls will fail and "
                "fall back to Ollama automatically."
            )

        self._ollama_base = self.config.ollama_base_url.rstrip("/")

    # ------------------------------------------------------------------
    # Public: LLM completion
    # ------------------------------------------------------------------

    async def complete(
        self,
        messages: list[dict],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        org_id: Optional[UUID] = None,
        trace_label: Optional[str] = None,
    ) -> LLMResponse:
        """
        Chat completion — Gemini primary, Ollama fallback.
        Public interface identical to original OpenAI version.
        """
        composed = self._compose_messages(messages, system_prompt)
        temp = temperature if temperature is not None else self.config.temperature
        tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        # Try Gemini first
        gemini_error: Optional[str] = None
        if self.config.gemini_api_key:
            result = await self._gemini_complete(
                messages=composed,
                temperature=temp,
                max_tokens=tokens,
                org_id=org_id,
                trace_label=trace_label,
            )
            if isinstance(result, LLMResponse):
                return result
            gemini_error = result

        # Fall back to Ollama
        logger.warning(
            "Gemini failed (%s) — falling back to Ollama (%s).",
            gemini_error or "no API key",
            self.config.ollama_model,
        )
        result = await self._ollama_complete(
            messages=composed,
            temperature=temp,
            max_tokens=tokens,
            org_id=org_id,
            trace_label=trace_label,
        )
        if isinstance(result, LLMResponse):
            return result

        raise LLMClientError(
            f"All LLM providers failed.\n"
            f"  Gemini: {gemini_error or 'no API key'}\n"
            f"  Ollama: {result}"
        )

    # ------------------------------------------------------------------
    # Public: Embeddings (all-MiniLM-L6-v2, always local)
    # ------------------------------------------------------------------

    async def embed(self, text: str) -> list[float]:
        """
        Embed a single text string using all-MiniLM-L6-v2.

        Returns:
            384-dimensional L2-normalised float vector.
            Falls back to zero vector if sentence-transformers is not
            installed — never crashes the pipeline.
        """
        return await self.embed_batch([text])[0] if False else (
            await self._embed_single(text)
        )

    async def _embed_single(self, text: str) -> list[float]:
        """Internal single-text embed."""
        try:
            vectors = await _embedding_singleton.encode(
                texts=[text],
                model_name=self.config.embedding_model_name,
                device=self.config.embedding_device,
                batch_size=1,
            )
            return vectors[0]
        except ImportError:
            logger.error(
                "sentence-transformers is not installed. "
                "Run: pip install sentence-transformers"
            )
            return [0.0] * 384
        except Exception as exc:
            logger.error("Embedding failed: %s — returning zero vector.", exc)
            return [0.0] * 384

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """
        Embed multiple texts in one batch — more efficient than calling
        embed() in a loop. Used by RAGService.prepare_embeddings().

        Returns:
            List of 384-dim vectors, one per input text.
        """
        if not texts:
            return []
        try:
            return await _embedding_singleton.encode(
                texts=texts,
                model_name=self.config.embedding_model_name,
                device=self.config.embedding_device,
                batch_size=self.config.embedding_batch_size,
            )
        except ImportError:
            logger.error(
                "sentence-transformers is not installed. "
                "Run: pip install sentence-transformers"
            )
            return [[0.0] * 384] * len(texts)
        except Exception as exc:
            logger.error("Batch embedding failed: %s — returning zero vectors.", exc)
            return [[0.0] * 384] * len(texts)

    # ------------------------------------------------------------------
    # Gemini LLM implementation
    # ------------------------------------------------------------------

    async def _gemini_complete(
        self,
        messages: list[dict],
        temperature: float,
        max_tokens: int,
        org_id: Optional[UUID],
        trace_label: Optional[str],
    ) -> LLMResponse | str:
        """Gemini chat completion. Returns LLMResponse or error string."""
        last_error: Optional[str] = None
        retries = 0
        start = time.monotonic()

        system_instruction, chat_messages = self._split_system(messages)
        gemini_history, last_user_message = self._to_gemini_format(chat_messages)

        for attempt in range(self.config.max_retries + 1):
            try:
                call_start = time.monotonic()

                response = await asyncio.to_thread(
                    self._gemini_send,
                    system_instruction,
                    gemini_history,
                    last_user_message,
                    temperature,
                    max_tokens,
                )

                latency_ms = (time.monotonic() - call_start) * 1000
                content = response.text or ""

                usage_meta = getattr(response, "usage_metadata", None)
                usage = TokenUsage(
                    prompt_tokens=getattr(usage_meta, "prompt_token_count", 0) or 0,
                    completion_tokens=getattr(usage_meta, "candidates_token_count", 0) or 0,
                )

                llm_response = LLMResponse(
                    content=content,
                    usage=usage,
                    model=self.config.gemini_model,
                    latency_ms=latency_ms,
                    retries=retries,
                )

                if self.observability:
                    await self.observability.record_llm_call(
                        org_id=org_id,
                        label=trace_label or "gemini_complete",
                        model=self.config.gemini_model,
                        latency_ms=latency_ms,
                        prompt_tokens=usage.prompt_tokens,
                        completion_tokens=usage.completion_tokens,
                        retries=retries,
                        success=True,
                    )

                return llm_response

            except self.GEMINI_RETRYABLE as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                retries += 1
                wait = self.config.retry_backoff_base ** attempt
                logger.warning(
                    "Gemini attempt %d/%d failed (%s). Retrying in %.1fs.",
                    attempt + 1, self.config.max_retries + 1,
                    type(exc).__name__, wait,
                )
                await asyncio.sleep(wait)

            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                logger.error("Gemini unexpected error: %s", exc)
                break

        total_ms = (time.monotonic() - start) * 1000
        if self.observability:
            await self.observability.record_llm_call(
                org_id=org_id,
                label=trace_label or "gemini_complete",
                model=self.config.gemini_model,
                latency_ms=total_ms,
                prompt_tokens=0, completion_tokens=0,
                retries=retries, success=False, error=last_error,
            )

        return last_error or "Gemini failed with unknown error"

    def _gemini_send(self,system_instruction: Optional[str],history: list,last_message: str,temperature: float,max_tokens: int,):
            """Sync Gemini call using new google-genai SDK."""
            contents = []
            for msg in history:
                role = msg["role"]
                parts = msg["parts"] if isinstance(msg.get("parts"), list) else [msg.get("content", "")]
                contents.append(genai_types.Content(role=role, parts=[genai_types.Part(text=p) for p in parts]))
            contents.append(genai_types.Content(role="user", parts=[genai_types.Part(text=last_message)]))

            config = genai_types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction=system_instruction,
            )
            return self._genai_client.models.generate_content(
                model=self.config.gemini_model,
                contents=contents,
                config=config,
            )

    # ------------------------------------------------------------------
    # Ollama LLM implementation
    # ------------------------------------------------------------------

    async def _ollama_complete(
        self,
        messages: list[dict],
        temperature: float,
        max_tokens: int,
        org_id: Optional[UUID],
        trace_label: Optional[str],
    ) -> LLMResponse | str:
        """Ollama chat completion. Returns LLMResponse or error string."""
        last_error: Optional[str] = None
        retries = 0
        start = time.monotonic()

        ollama_messages = self._to_ollama_format(messages)

        for attempt in range(self.config.max_retries + 1):
            try:
                call_start = time.monotonic()

                async with httpx.AsyncClient(
                    timeout=self.config.ollama_timeout_seconds
                ) as client:
                    response = await client.post(
                        f"{self._ollama_base}/v1/chat/completions",
                        json={
                            "model": self.config.ollama_model,
                            "messages": ollama_messages,
                            "temperature": temperature,
                            "max_tokens": max_tokens,
                            "stream": False,
                        },
                    )
                    response.raise_for_status()
                    data = response.json()

                latency_ms = (time.monotonic() - call_start) * 1000
                content = data["choices"][0]["message"]["content"] or ""

                usage_data = data.get("usage", {})
                usage = TokenUsage(
                    prompt_tokens=usage_data.get("prompt_tokens", 0),
                    completion_tokens=usage_data.get("completion_tokens", 0),
                )

                llm_response = LLMResponse(
                    content=content,
                    usage=usage,
                    model=self.config.ollama_model,
                    latency_ms=latency_ms,
                    retries=retries,
                )

                if self.observability:
                    await self.observability.record_llm_call(
                        org_id=org_id,
                        label=trace_label or "ollama_complete",
                        model=self.config.ollama_model,
                        latency_ms=latency_ms,
                        prompt_tokens=usage.prompt_tokens,
                        completion_tokens=usage.completion_tokens,
                        retries=retries,
                        success=True,
                    )

                return llm_response

            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                retries += 1
                wait = self.config.retry_backoff_base ** attempt
                logger.warning(
                    "Ollama attempt %d/%d failed (%s). Retrying in %.1fs.",
                    attempt + 1, self.config.max_retries + 1,
                    type(exc).__name__, wait,
                )
                await asyncio.sleep(wait)

            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                logger.error("Ollama error: %s", exc)
                break

        if self.observability:
            await self.observability.record_llm_call(
                org_id=org_id,
                label=trace_label or "ollama_complete",
                model=self.config.ollama_model,
                latency_ms=(time.monotonic() - start) * 1000,
                prompt_tokens=0, completion_tokens=0,
                retries=retries, success=False, error=last_error,
            )

        return last_error or "Ollama failed with unknown error"

    # ------------------------------------------------------------------
    # Message format helpers
    # ------------------------------------------------------------------

    def _compose_messages(
        self, messages: list[dict], system_prompt: Optional[str]
    ) -> list[dict]:
        if not system_prompt:
            return messages
        if messages and messages[0].get("role") == "system":
            return messages
        return [{"role": "system", "content": system_prompt}] + messages

    def _split_system(
        self, messages: list[dict]
    ) -> tuple[Optional[str], list[dict]]:
        """Pull system message out for Gemini's system_instruction field."""
        if messages and messages[0].get("role") == "system":
            return messages[0]["content"], messages[1:]
        return None, messages

    def _to_gemini_format(
        self, messages: list[dict]
    ) -> tuple[list[dict], str]:
        """Convert to Gemini history format. Last user message sent separately."""
        if not messages:
            return [], ""
        history = []
        for msg in messages[:-1]:
            role = "model" if msg["role"] == "assistant" else msg["role"]
            history.append({"role": role, "parts": [msg["content"]]})
        return history, messages[-1]["content"]

    def _to_ollama_format(self, messages: list[dict]) -> list[dict]:
        """Normalize roles for Ollama — 'model' → 'assistant'."""
        result = []
        for msg in messages:
            role = "assistant" if msg["role"] == "model" else msg["role"]
            result.append({"role": role, "content": msg["content"]})
        return result