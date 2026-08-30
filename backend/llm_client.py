"""
LLMClient — thin, provider-agnostic LLM abstraction for DevRamp.

Provider selection is controlled by the LLM_PROVIDER environment variable:

    LLM_PROVIDER=watsonx    IBM watsonx.ai (preferred)
    LLM_PROVIDER=openai     OpenAI
    LLM_PROVIDER=anthropic  Anthropic Claude
    LLM_PROVIDER=static     Deterministic static fallback (no credentials needed)
    (unset)                 Automatically falls back to static

When a provider is configured but its credentials are missing, the client
logs a warning and falls back to the static provider transparently so that
tests and demos work without any API keys.

All analyzers call only LLMClient.complete() — no analyzer imports a
provider SDK directly.

Provider selection now happens lazily at LLMClient instantiation time
(not at module-import time) so that environment variables loaded from a
.env file via load_dotenv() are visible regardless of import order.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("devramp.llm")

_STATIC_SENTINEL = "__STATIC_FALLBACK__"


def is_llm_response(text: str) -> bool:
    """
    Return True when *text* is a genuine LLM response that should replace
    the deterministic fallback.

    Filters out:
    - The internal sentinel string.
    - Empty / whitespace-only strings.
    """
    if not text:
        return False
    if text.strip() == _STATIC_SENTINEL:
        return False
    if not text.strip():
        return False
    return True


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

class LLMClient:
    """
    Provider-agnostic LLM wrapper.

    Provider selection is deferred to __init__() so that dotenv loading
    in main.py is visible here without import-order constraints.

    Usage
    -----
    client = LLMClient()
    text = client.complete(prompt="...", system="You are a code analyst.")
    """

    def __init__(self) -> None:
        # Read at instantiation time, not at module-import time.
        self._provider = os.getenv("LLM_PROVIDER", "static").lower()
        logger.info("LLMClient initialised with provider=%r", self._provider)

    def complete(self, prompt: str, system: str = "") -> str:
        """
        Send *prompt* to the configured LLM and return the response text.

        Falls back to the static sentinel on any error so callers never
        need to handle provider failures themselves.  Callers should use
        ``is_llm_response()`` to decide whether to use the returned value
        or their deterministic fallback.

        Parameters
        ----------
        prompt:
            The user-facing prompt text.
        system:
            Optional system/instruction prompt.

        Returns
        -------
        str
            The model's response text, or ``_STATIC_SENTINEL`` when no
            provider is configured or the call fails.
        """
        try:
            if self._provider == "watsonx":
                return self._call_watsonx(prompt, system)
            if self._provider == "openai":
                return self._call_openai(prompt, system)
            if self._provider == "anthropic":
                return self._call_anthropic(prompt, system)
        except Exception as exc:
            logger.warning(
                "LLM call failed (%s), falling back to static: %s",
                self._provider,
                exc,
            )

        return self._static_fallback(prompt)

    # ------------------------------------------------------------------
    # Provider implementations
    # ------------------------------------------------------------------

    @staticmethod
    def _call_watsonx(prompt: str, system: str) -> str:
        """Call IBM watsonx.ai Generative AI API."""
        try:
            from ibm_watsonx_ai import Credentials  # type: ignore[import]
            from ibm_watsonx_ai.foundation_models import ModelInference  # type: ignore[import]
        except ImportError as exc:
            raise RuntimeError(
                "ibm-watsonx-ai is not installed. "
                "Run: pip install ibm-watsonx-ai"
            ) from exc

        api_key = os.getenv("WATSONX_API_KEY")
        project_id = os.getenv("WATSONX_PROJECT_ID")
        url = os.getenv("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")
        model_id = os.getenv("WATSONX_MODEL_ID", "ibm/granite-13b-instruct-v2")

        if not api_key or not project_id:
            raise RuntimeError(
                "WATSONX_API_KEY and WATSONX_PROJECT_ID must be set for the watsonx provider."
            )

        credentials = Credentials(url=url, api_key=api_key)
        model = ModelInference(
            model_id=model_id,
            credentials=credentials,
            project_id=project_id,
        )

        full_prompt = f"{system}\n\n{prompt}" if system else prompt
        response = model.generate_text(prompt=full_prompt)
        return response

    @staticmethod
    def _call_openai(prompt: str, system: str) -> str:
        """Call OpenAI Chat Completions API."""
        try:
            import openai  # type: ignore[import]
        except ImportError as exc:
            raise RuntimeError(
                "openai is not installed. Run: pip install openai"
            ) from exc

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY must be set for the openai provider.")

        client = openai.OpenAI(api_key=api_key)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        resp = client.chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=messages,
            max_tokens=2048,
        )
        return resp.choices[0].message.content or ""

    @staticmethod
    def _call_anthropic(prompt: str, system: str) -> str:
        """Call Anthropic Messages API."""
        try:
            import anthropic  # type: ignore[import]
        except ImportError as exc:
            raise RuntimeError(
                "anthropic is not installed. Run: pip install anthropic"
            ) from exc

        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY must be set for the anthropic provider.")

        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-3-haiku-20240307"),
            max_tokens=2048,
            system=system or "You are a helpful software engineering assistant.",
            messages=[{"role": "user", "content": prompt}],
        )
        return resp.content[0].text

    @staticmethod
    def _static_fallback(prompt: str) -> str:  # noqa: ARG004
        """
        Return the internal sentinel so callers know no LLM text is available.

        The sentinel is NEVER surfaced to end-users.  Every call site guards
        against it with ``is_llm_response()`` and falls back to deterministic
        output instead.
        """
        return _STATIC_SENTINEL
