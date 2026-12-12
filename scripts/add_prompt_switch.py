"""Patch: lets PROMPT_VERSION=v1|v2|v3|v4 select a prompt. Prompt v1 stays untouched in prompts.py.
Run from the repo root (safe to run again; it replaces its own block at the end of the file):
    python scripts/add_prompt_switch.py
"""
from pathlib import Path

PATH = Path("src/rag/prompts.py")
MARKER = "# --- prompt versions"
BLOCK = '''# --- prompt versions: the frozen prompt v4 is the default; set PROMPT_VERSION to v1, v2 or v3 to reproduce older runs ---
import os

from src.rag.prompts_v2 import SYSTEM_PROMPT_V2
from src.rag.prompts_v3 import SYSTEM_PROMPT_V3
from src.rag.prompts_v4 import SYSTEM_PROMPT_V4

SYSTEM_PROMPT_V1 = SYSTEM_PROMPT
_VERSIONS = {"v1": SYSTEM_PROMPT_V1, "v2": SYSTEM_PROMPT_V2, "v3": SYSTEM_PROMPT_V3, "v4": SYSTEM_PROMPT_V4}
PROMPT_VERSION = os.environ.get("PROMPT_VERSION", "v4")
if PROMPT_VERSION not in _VERSIONS:
    raise ValueError(f"PROMPT_VERSION must be one of {sorted(_VERSIONS)}, not {PROMPT_VERSION!r}")
SYSTEM_PROMPT = _VERSIONS[PROMPT_VERSION]
'''

text = PATH.read_text(encoding="utf-8")
cut = text.find(MARKER)
head = (text[:cut] if cut != -1 else text).rstrip("\n") + "\n"
PATH.write_text(head + "\n\n" + BLOCK, encoding="utf-8", newline="\n")
print("Patched src/rag/prompts.py (v1 text unchanged).")
