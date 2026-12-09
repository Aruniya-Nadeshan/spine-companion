"""Regenerate the answers in a saved run that failed because the model was unavailable (503, 429...).

Only those rows are asked again (same retriever, same model, same prompt version); every other row is
kept as it was. The original run file is untouched; a new file labelled "...-retried" is written.

    $env:PROMPT_VERSION = "v3"      # must match the run; the script checks
    python -m src.eval.retry_failed data\\eval\\gen_runs\\<run>.json
Run it again on the "-retried" file if some rows still failed.
"""
import argparse
import json
import time
from pathlib import Path


def is_model_error(row):
    """The row is a placeholder because the model could not be reached, not a real answer."""
    return any(str(p).startswith("model unavailable") for p in row.get("problems") or [])


def retry_row(run_one, waits, sleep=time.sleep):
    """Run one question; while it is still a model error, wait and try again, once per entry in waits."""
    row = run_one()
    for wait in waits:
        if not is_model_error(row):
            break
        print(f"    model unavailable, waiting {wait}s")
        sleep(wait)
        row = run_one()
    return row


def replace_rows(rows, new_rows):
    """Put each new row in the place of the old row with the same id, keeping the order."""
    by_id = {r["id"]: r for r in new_rows}
    return [by_id.get(r["id"], r) for r in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", help="path to a saved run .json")
    parser.add_argument("--waits", default="30,60,120", help="seconds to wait between tries for one row")
    parser.add_argument("--stop-after", type=int, default=3, help="stop after this many rows in a row still fail")
    parser.add_argument("--questions", default=None, help="question file the run used (default: the main dev/test file)")
    args = parser.parse_args()
    waits = [int(w) for w in args.waits.split(",") if w.strip()]

    from src.eval import generation_eval as ge
    from src.rag.chat import build_pipeline
    from src.rag.embed import Embedder
    from src.rag.llm import make_client_from_env
    from src.rag.prompts import PROMPT_VERSION

    record = json.loads(Path(args.run).read_text(encoding="utf-8"))
    if record.get("prompt_version") != PROMPT_VERSION:
        raise SystemExit(f"This run used prompt {record.get('prompt_version')} but PROMPT_VERSION is "
                         f"{PROMPT_VERSION}. Set $env:PROMPT_VERSION to match, then run again.")
    llm = make_client_from_env()
    if record.get("model") != llm.model:
        raise SystemExit(f"This run used model {record.get('model')} but LLM_MODEL is {llm.model}.")

    failed = [r for r in record["rows"] if is_model_error(r)]
    print(f"{len(failed)} rows to ask again in {Path(args.run).name} "
          f"(pipeline={record['pipeline']}, prompt={PROMPT_VERSION}, model={llm.model})")
    if not failed:
        return
    questions = [json.loads(line) for line in
                 Path(args.questions or ge.DEFAULT_PATH).read_text(encoding="utf-8").splitlines() if line.strip()]
    by_id = {q["id"]: q for q in questions}
    retriever = build_pipeline(record["pipeline"], Embedder())

    new_rows, in_a_row = [], 0
    for n, old in enumerate(failed, start=1):
        q = by_id[old["id"]]
        row = retry_row(lambda: ge.run_generation([q], retriever, llm, k=record["k"])[0], waits)
        new_rows.append(row)
        in_a_row = in_a_row + 1 if is_model_error(row) else 0
        print(f"[{n}/{len(failed)}] {row['id']} -> {row['response_type']}"
              + ("  (still unavailable)" if is_model_error(row) else ""))
        if in_a_row >= args.stop_after:
            print(f"Stopping: {in_a_row} rows in a row still fail. Progress is saved below; run again later.")
            break

    record["rows"] = replace_rows(record["rows"], new_rows)
    ids = {r["id"] for r in record["rows"]}
    record["summary"] = ge.summarise_generation(record["rows"], [q for q in questions if q["id"] in ids])
    record["retried_from"] = Path(args.run).name
    label = record["label"]
    record["label"] = label if label.endswith("-retried") else label + "-retried"
    remaining = sum(is_model_error(r) for r in record["rows"])
    print(ge.format_generation_report(record["summary"], record["label"]))
    print(f"MODEL ERRORS STILL IN THIS RUN: {remaining}" + ("  (do not use the rates above yet)" if remaining else ""))
    saved = ge.save_run(record)
    print("Saved:", saved)


if __name__ == "__main__":
    main()
