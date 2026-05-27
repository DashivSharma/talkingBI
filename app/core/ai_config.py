"""
app/core/ai_config.py

AI Configuration — Gemini (primary LLM) + Ollama (LLM fallback)
                 + all-MiniLM-L6-v2 (embeddings, local sentence-transformers)

LLM call flow:    Gemini → Ollama fallback
Embedding flow:   all-MiniLM-L6-v2 (sentence-transformers, always local)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional


@dataclass
class AIConfig:

    # ------------------------------------------------------------------ #
    # Provider selection
    # ------------------------------------------------------------------ #
    provider: str = "gemini"
    """Primary LLM provider: gemini | ollama. Override with AI_PROVIDER."""

    # ------------------------------------------------------------------ #
    # Gemini settings (LLM only — not used for embeddings)
    # ------------------------------------------------------------------ #
    gemini_api_key: str = ""
    """Google AI Studio free key. Set via GEMINI_API_KEY."""

    gemini_model: str = "gemini-1.5-flash"
    """
    Free tier options:
      gemini-1.5-flash      ← recommended (fast, generous quota)
      gemini-1.5-flash-8b   ← highest RPM
      gemini-1.5-pro        ← smartest, lower free quota
    Override with GEMINI_MODEL.
    """

    # ------------------------------------------------------------------ #
    # Ollama fallback settings (LLM only — not used for embeddings)
    # ------------------------------------------------------------------ #
    ollama_base_url: str = "http://localhost:11434"
    """Ollama server URL. Override with OLLAMA_BASE_URL."""

    ollama_model: str = "llama3.2"
    """Ollama model. Pull with: ollama pull llama3.2"""

    ollama_timeout_seconds: float = 120.0
    """Ollama gets more time — local models are slow on first load."""

    # ------------------------------------------------------------------ #
    # Embeddings — all-MiniLM-L6-v2 via sentence-transformers
    # ------------------------------------------------------------------ #
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    """
    HuggingFace model name for sentence-transformers.
    Downloaded automatically on first use (~90MB, cached locally).
    Override with EMBEDDING_MODEL_NAME.

    Output: 384-dimensional float32 vectors.
    """

    embedding_device: str = "cpu"
    """
    Device for sentence-transformers inference.
    Options: cpu | cuda | mps (Apple Silicon)
    Override with EMBEDDING_DEVICE.
    Set to 'cuda' if you have a GPU for faster batch embedding.
    """

    embedding_batch_size: int = 32
    """
    Batch size when embedding multiple texts at once (e.g. during
    metadata ingestion). Override with EMBEDDING_BATCH_SIZE.
    """

    # ------------------------------------------------------------------ #
    # Shared generation settings
    # ------------------------------------------------------------------ #
    temperature: float = 0.1
    max_tokens: int = 2048

    # ------------------------------------------------------------------ #
    # Reliability
    # ------------------------------------------------------------------ #
    timeout_seconds: float = 30.0
    """Per-request timeout for Gemini."""

    max_retries: int = 2
    """Gemini retry attempts before falling back to Ollama."""

    retry_backoff_base: float = 2.0

    # ------------------------------------------------------------------ #
    # RAG / retrieval
    # ------------------------------------------------------------------ #
    rag_enabled: bool = False
    vector_store_type: str = "none"
    vector_store_url: Optional[str] = None

    # ------------------------------------------------------------------ #
    # Legacy property aliases — nothing else in the codebase breaks
    # ------------------------------------------------------------------ #
    @property
    def api_key(self) -> str:
        return self.gemini_api_key

    @property
    def model(self) -> str:
        if self.provider == "ollama":
            return self.ollama_model
        return self.gemini_model

    @property
    def base_url(self) -> Optional[str]:
        if self.provider == "ollama":
            return f"{self.ollama_base_url}/v1"
        return None

    # embedding_model kept as alias for anything that reads config.embedding_model
    @property
    def embedding_model(self) -> str:
        return self.embedding_model_name


@lru_cache(maxsize=1)
def get_ai_config() -> AIConfig:
    """
    Singleton — reads env vars once and caches.

    Key env vars:
        GEMINI_API_KEY              required for Gemini
        GEMINI_MODEL                gemini-1.5-flash (default)
        OLLAMA_BASE_URL             http://localhost:11434 (default)
        OLLAMA_MODEL                llama3.2 (default)
        EMBEDDING_MODEL_NAME        sentence-transformers/all-MiniLM-L6-v2 (default)
        EMBEDDING_DEVICE            cpu | cuda | mps (default: cpu)
        EMBEDDING_BATCH_SIZE        32 (default)
        AI_PROVIDER                 gemini (default)
        AI_TEMPERATURE              0.1 (default)
        AI_MAX_TOKENS               2048 (default)
        AI_TIMEOUT_SECONDS          30.0 (default)
        AI_MAX_RETRIES              2 (default)
    """
    return AIConfig(
        provider=os.getenv("AI_PROVIDER", "gemini"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2"),
        ollama_timeout_seconds=float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120.0")),
        embedding_model_name=os.getenv(
            "EMBEDDING_MODEL_NAME",
            "sentence-transformers/all-MiniLM-L6-v2",
        ),
        embedding_device=os.getenv("EMBEDDING_DEVICE", "cpu"),
        embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "32")),
        temperature=float(os.getenv("AI_TEMPERATURE", "0.1")),
        max_tokens=int(os.getenv("AI_MAX_TOKENS", "2048")),
        timeout_seconds=float(os.getenv("AI_TIMEOUT_SECONDS", "30.0")),
        max_retries=int(os.getenv("AI_MAX_RETRIES", "2")),
        retry_backoff_base=float(os.getenv("AI_RETRY_BACKOFF_BASE", "2.0")),
        rag_enabled=os.getenv("RAG_ENABLED", "false").lower() == "true",
        vector_store_type=os.getenv("VECTOR_STORE_TYPE", "none"),
        vector_store_url=os.getenv("VECTOR_STORE_URL") or None,
    )