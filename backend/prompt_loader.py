"""
Prompt loading utility for DevRamp.

Loads prompt templates from backend/prompts/ and fills placeholders.
"""

from __future__ import annotations

from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(template_name: str, **kwargs: str) -> str:
    """
    Load a prompt template by filename (without extension) and fill in
    ``{placeholder}`` slots with *kwargs*.

    Parameters
    ----------
    template_name:
        Filename stem, e.g. ``"flow_summary"`` → loads
        ``backend/prompts/flow_summary.txt``.
    **kwargs:
        Placeholder values.  Missing placeholders are left as-is so the
        prompt is never silently broken.

    Returns
    -------
    str
        The filled prompt string.
    """
    path = _PROMPTS_DIR / f"{template_name}.txt"
    try:
        template = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return f"[Prompt template '{template_name}' not found]"

    for key, value in kwargs.items():
        template = template.replace("{" + key + "}", str(value))

    return template
