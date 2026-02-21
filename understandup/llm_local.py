"""Local LLM inference using llama-cpp-python with automatic model download.

This module provides a zero-configuration local AI experience:
- Downloads a small quantized model on first use (~400MB)
- Runs inference in-process (no server, no external dependencies)
- Caches the loaded model for fast repeated calls
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from huggingface_hub import hf_hub_download

logger = logging.getLogger(__name__)

# Default model configuration
DEFAULT_REPO_ID = "Qwen/Qwen2-0.5B-Instruct-GGUF"
DEFAULT_FILENAME = "qwen2-0_5b-instruct-q4_k_m.gguf"
DEFAULT_MODEL_DIR = Path.home() / ".understandup" / "models"

# Lazy-loaded singleton
_llm_instance: Any = None


def get_model_dir() -> Path:
    """Return the directory where models are stored."""
    return DEFAULT_MODEL_DIR


def get_model_path() -> Path:
    """Return the full path to the default model file."""
    return DEFAULT_MODEL_DIR / DEFAULT_FILENAME


def is_model_downloaded() -> bool:
    """Check if the default model has already been downloaded."""
    return get_model_path().exists()


def download_model(
    progress_callback: Any | None = None,
) -> Path:
    """Download the default model from HuggingFace Hub.

    Args:
        progress_callback: Optional callable(bytes_downloaded, total_bytes)
                          called during download to report progress.

    Returns:
        Path to the downloaded model file.
    """
    model_dir = get_model_dir()
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = get_model_path()

    if model_path.exists():
        logger.info("Model already exists at %s", model_path)
        return model_path

    logger.info(
        "Downloading model %s/%s to %s",
        DEFAULT_REPO_ID,
        DEFAULT_FILENAME,
        model_dir,
    )

    # hf_hub_download handles caching and resumable downloads.
    # We download to the HF cache first, then symlink/copy to our model dir.
    downloaded_path = hf_hub_download(
        repo_id=DEFAULT_REPO_ID,
        filename=DEFAULT_FILENAME,
        local_dir=str(model_dir),
    )

    logger.info("Model downloaded to %s", downloaded_path)
    return Path(downloaded_path)


def load_model(model_path: str | Path | None = None, n_ctx: int = 2048) -> Any:
    """Load the LLM model (lazy singleton).

    Args:
        model_path: Path to a GGUF model file. If None, uses the default.
        n_ctx: Context window size (tokens).

    Returns:
        A llama_cpp.Llama instance.

    Raises:
        FileNotFoundError: If the model file doesn't exist (call download_model first).
    """
    global _llm_instance  # noqa: PLW0603

    if _llm_instance is not None:
        return _llm_instance

    model_path = get_model_path() if model_path is None else Path(model_path)

    if not model_path.exists():
        msg = (
            f"Model not found at {model_path}. "
            "Call download_model() first or download via the Settings UI."
        )
        raise FileNotFoundError(msg)

    # Import here to avoid slow import at module level
    from llama_cpp import Llama

    logger.info("Loading model from %s", model_path)
    _llm_instance = Llama(
        model_path=str(model_path),
        n_ctx=n_ctx,
        n_threads=4,
        n_gpu_layers=-1,  # Use Metal/CUDA if available
        verbose=False,
    )
    logger.info("Model loaded successfully")
    return _llm_instance


def unload_model() -> None:
    """Unload the model from memory."""
    global _llm_instance  # noqa: PLW0603
    _llm_instance = None


def local_completion(
    messages: list[dict[str, str]],
    max_tokens: int = 200,
    temperature: float = 0.3,
) -> str:
    """Run a chat completion using the local model.

    Args:
        messages: List of message dicts with 'role' and 'content' keys.
                  e.g. [{"role": "user", "content": "Summarize this PR..."}]
        max_tokens: Maximum tokens in the response.
        temperature: Sampling temperature (lower = more deterministic).

    Returns:
        The assistant's response text.

    Raises:
        FileNotFoundError: If the model hasn't been downloaded yet.
    """
    llm = load_model()
    result = llm.create_chat_completion(
        messages=messages,  # type: ignore[arg-type]
        max_tokens=max_tokens,
        temperature=temperature,
    )
    choices = result.get("choices", [])
    if not choices:
        return ""
    message = choices[0].get("message", {})
    content: str = message.get("content", "").strip()
    return content
