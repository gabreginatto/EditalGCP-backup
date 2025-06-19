from pathlib import Path
from textwrap import dedent

_PROMPT_DIR = Path(__file__).parent / "prompts"

def get_prompt(name: str) -> str:
    path = _PROMPT_DIR / f"{name}.j2"
    return dedent(path.read_text())