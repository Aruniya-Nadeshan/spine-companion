"""Record the real pipeline's answers to a fixed list of questions, for the public (no-server) demo page.

    python -m src.rag.demo_record                       # Design A, questions in web/demo/questions.json
It writes web/demo/recorded.js (used by the page) and web/demo/recorded.json. Read the printed answers before you
publish them: what the demo shows is your decision. Answers produced while the model was unavailable are never
recorded; the run stops instead.
"""
import argparse
import datetime
import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

from src.rag.web_payload import to_payload


class RecordingError(Exception):
    pass


def is_unavailable(answer):
    return any(str(p).startswith("model unavailable") for p in answer.problems)


def retry_until_available(ask, waits, sleep=time.sleep):
    answer = ask()
    for wait in waits:
        if not is_unavailable(answer):
            break
        print(f"    model unavailable, waiting {wait}s")
        sleep(wait)
        answer = ask()
    return answer


def build_items(questions, ask_one, waits=(30, 60, 120), sleep=time.sleep):
    """One recorded item per question: the question, the web payload and an optional note you wrote."""
    items = []
    for entry in questions:
        question = entry["question"]
        answer = retry_until_available(lambda: ask_one(question), waits, sleep)
        if is_unavailable(answer):
            raise RecordingError(f"The model stayed unavailable for: {question!r}. Nothing was written; run again later.")
        item = {"question": question, **to_payload(answer)}
        if entry.get("note"):
            item["note"] = entry["note"]
        items.append(item)
    return items


def render_js(data):
    return "window.SC_RECORDED = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n"


def apply_notes(data, questions):
    """Set, change or remove each item's note to match the question file. Returns how many items changed."""
    notes = {q["question"]: q.get("note") for q in questions}
    changed = 0
    for item in data["items"]:
        wanted = notes.get(item["question"])
        if wanted:
            changed += item.get("note") != wanted
            item["note"] = wanted
        elif "note" in item:
            del item["note"]
            changed += 1
    return changed


def write_recorded(out, data):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "recorded.js").write_text(render_js(data), encoding="utf-8", newline="\n")
    (out / "recorded.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline", choices=["baseline", "designA"], default="designA")
    parser.add_argument("--questions", default="web/demo/questions.json")
    parser.add_argument("--out", default="web/demo")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--waits", default="30,60,120", help="seconds to wait between tries when the model is down")
    parser.add_argument("--apply-notes", action="store_true",
                        help="only update the notes in the already recorded files from the question file (no model calls)")
    args = parser.parse_args()

    if args.apply_notes:
        recorded = json.loads((Path(args.out) / "recorded.json").read_text(encoding="utf-8"))
        changed = apply_notes(recorded, json.loads(Path(args.questions).read_text(encoding="utf-8")))
        write_recorded(args.out, recorded)
        print(f"Updated the notes on {changed} answers in {args.out}. No answers were changed.")
        return

    from src.rag.prompts import PROMPT_VERSION
    if PROMPT_VERSION != "v4":
        raise SystemExit(f"The frozen prompt is v4 but PROMPT_VERSION is {PROMPT_VERSION}. "
                         "Run: python scripts/add_prompt_switch.py   (or set $env:PROMPT_VERSION = 'v4')")
    from src.rag.chat import build_pipeline
    from src.rag.console import configure_console
    from src.rag.embed import Embedder
    from src.rag.generate import answer_question
    from src.rag.llm import LLMError, make_client_from_env
    configure_console()
    try:
        llm = make_client_from_env()
    except LLMError as exc:
        raise SystemExit(f"Setup problem: {exc}")
    retriever = build_pipeline(args.pipeline, Embedder())
    questions = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    waits = [int(w) for w in args.waits.split(",") if w.strip()]

    models = []

    def ask_one(question):
        answer = answer_question(question, retriever, llm, k=args.k)
        models.append(answer.model)
        return answer

    try:
        items = build_items(questions, ask_one, waits)
    except RecordingError as exc:
        raise SystemExit(str(exc))
    data = {"meta": {"prompt_version": PROMPT_VERSION, "pipeline": args.pipeline, "model": models[-1] if models else "",
                     "k": args.k, "recorded_at": datetime.date.today().isoformat(), "git_commit": git_commit()},
            "items": items}
    out = Path(args.out)
    write_recorded(out, data)
    for number, item in enumerate(items, start=1):
        print(f"\n{number}. [{item['response_type']}] {item['question']}\n   {item['answer'][:400]}")
        print(f"   sources cited: {[c['n'] for c in item['citations']]}")
    print(f"\nWrote {len(items)} answers to {out / 'recorded.js'}. Read them before you publish.")


if __name__ == "__main__":
    main()
