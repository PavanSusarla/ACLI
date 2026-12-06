"""Versioned system instructions for provider-neutral intelligence tasks."""

from pathlib import Path

PROMPT_VERSION = "1.0.0"
_PROMPT_DIR = Path(__file__).parent


def system_prompt(task: str) -> str:
    """Load a reviewed task-specific prompt without embedding customer data."""
    safe_task = task.replace(":", "_")
    path = _PROMPT_DIR / f"{safe_task}.txt"
    if not path.is_file():
        path = _PROMPT_DIR / "specialist.txt"
    return path.read_text(encoding="utf-8")
