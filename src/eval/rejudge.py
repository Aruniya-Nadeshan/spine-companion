"""Re-judge the answers in a saved run whose judge call failed or never happened.

Answers are NOT regenerated: the saved answer text is judged again against sources
re-retrieved with the same pipeline (checked to match the saved ones). The original
run file is untouched; a new run file labelled "...-rejudged" is written.

The free judge model allows about 20 requests a day, so judge a few answers per day:

    python -m src.eval.rejudge data\\eval\\gen_runs\\<run>.json --max-calls 9

Rows are taken in a fixed pseudo-random order (the same question ids come first in every
run), so two runs given the same --max-calls get judged on the same questions.
Run it again on the newest "-rejudged" file the next day to continue.
"""
import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace


def needs_judging(row):
    """An answer the judge has not successfully judged yet."""
    if row.get("response_type") != "answer":
        return False
    judge = row.get("judge")
    return judge is None or "error" in judge


def stable_order(row):
    """Same pseudo-random position for a question id in every run."""
    return hashlib.md5(row["id"].encode("utf-8")).hexdigest()


def pick_rows(rows, max_calls=0):
    """Rows still needing a verdict, in the shared order, cut to max_calls (0 = no limit)."""
    todo = sorted((r for r in rows if needs_judging(r)), key=stable_order)
    return todo[:max_calls] if max_calls else todo


def check_same_judge(record, judge_model):
    """Refuse to mix two judge models in one run. Returns a message, or None when it is fine."""
    earlier = record.get("judge_model")
    has_verdicts = any(r.get("judge") and "error" not in r["judge"] for r in record["rows"])
    if has_verdicts and earlier and earlier != judge_model:
        return (f"This run was judged by {earlier}; judging the rest with {judge_model} would mix two judges. "
                f"Set JUDGE_MODEL={earlier}, or start from the run made without a judge.")
    return None


def same_sources(hits, saved):
    """Do the re-retrieved hits match the (source_id, heading) list saved in the run?"""
    # run_generation saves each heading cut to 80 characters, so compare it cut the same way
    now = [(h["metadata"]["source_id"], h["metadata"]["heading"][:80]) for h in hits]
    then = [(s["source_id"], s["heading"]) for s in saved]
    return now == then


def judge_with_retries(call, waits, wait_429=65, sleep=time.sleep, retry_unparseable=1):
    """Call the judge. A reply that could not be read is asked for once more straight away (the model is not
    deterministic). A 503 (server overloaded) is retried after each wait in waits. A 429 (limit reached) is retried
    once after wait_429 seconds, in case it was the per-minute limit; a second 429 in a row means the daily quota is
    gone, so it gives up at once. Any other error (for example a rejected request, HTTP 400) is returned as it is."""
    verdict = call()
    waits, seen_429 = list(waits), False
    while True:
        error = verdict.get("error", "")
        if "unparseable" in error and retry_unparseable > 0:
            retry_unparseable -= 1
            verdict = call()
            continue
        if "could not be reached" not in error:
            return verdict
        if "HTTP 429" in error:
            if seen_429:
                return verdict
            seen_429, wait = True, wait_429
        elif waits:
            wait = waits.pop(0)
        else:
            return verdict
        print(f"    judge unavailable, waiting {wait}s")
        sleep(wait)
        verdict = call()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", help="path to a saved run .json")
    parser.add_argument("--max-calls", type=int, default=0, help="judge at most this many answers (0 = all)")
    parser.add_argument("--interval", type=float, default=15, help="seconds between model calls")
    parser.add_argument("--retries", type=int, default=2, help="retries per row after a 503: waits of 60s, 120s ...")
    parser.add_argument("--attempts", type=int, default=1, help="requests per judge call inside the model client "
                        "(1 = a failed call costs one request of the daily quota, not three)")
    parser.add_argument("--stop-after", type=int, default=2, help="stop after this many rows in a row still fail")
    parser.add_argument("--questions", default=None, help="question file the run used (default: the main dev/test file)")
    args = parser.parse_args()

    os.environ["LLM_MIN_INTERVAL"] = str(args.interval)
    from src.rag import llm as llm_module
    llm_module.MAX_ATTEMPTS = args.attempts
    from src.eval import generation_eval as ge
    from src.rag.chat import build_pipeline
    from src.rag.embed import Embedder

    record = json.loads(Path(args.run).read_text(encoding="utf-8"))
    todo = pick_rows(record["rows"], 0)
    print(f"{len(todo)} answers still need a verdict in {Path(args.run).name} (pipeline={record['pipeline']}); "
          f"judging at most {args.max_calls or 'all'}")
    if not todo:
        return
    from src.eval.judge_client import build_judge
    try:
        judge = build_judge()
    except Exception as exc:
        raise SystemExit(f"Could not set up the judge: {exc}")
    message = check_same_judge(record, judge.model)
    if message:
        raise SystemExit(message)
    retriever = build_pipeline(record["pipeline"], Embedder())
    waits = [60 * (i + 1) for i in range(args.retries)]

    in_a_row = calls = 0
    for n, row in enumerate(todo, start=1):
        if args.max_calls and calls >= args.max_calls:
            print(f"Reached --max-calls {args.max_calls}.")
            break
        hits = retriever(row["question"], record["k"])
        if not same_sources(hits, row["retrieved"]):
            print(f"[{n}/{len(todo)}] {row['id']} -> sources differ from the saved run, skipped")
            continue
        calls += 1
        answer = SimpleNamespace(text=row["answer"], retrieved=hits)
        verdict = judge_with_retries(lambda: ge.judge_answer(row["question"], answer, judge), waits)
        row["judge"] = verdict
        if "rejected the request" in verdict.get("error", ""):
            print(f"[{n}/{len(todo)}] {row['id']} -> {verdict['error']}")
            print("Stopping: the provider refused the request itself (HTTP 400, 401, 403 or 404), so waiting cannot help. "
                  "Check JUDGE_MODEL and the judge settings with: python -m src.eval.probe_judge")
            break
        in_a_row = in_a_row + 1 if "error" in verdict else 0
        print(f"[{n}/{len(todo)}] {row['id']} -> {verdict.get('faithful', verdict.get('error'))}")
        if in_a_row >= args.stop_after:
            print(f"Stopping: {in_a_row} rows in a row failed (a 429 twice in a row means the daily quota). Progress is saved below.")
            break

    ids = {r["id"] for r in record["rows"]}
    questions = [json.loads(line) for line in
                 Path(args.questions or ge.DEFAULT_PATH).read_text(encoding="utf-8").splitlines() if line.strip()]
    questions = [q for q in questions if q["id"] in ids]
    record["summary"] = ge.summarise_generation(record["rows"], questions)
    record["judge_model"] = judge.model
    record["rejudged_from"] = Path(args.run).name
    label = record["label"]
    record["label"] = label if label.endswith("-rejudged") else label + "-rejudged"
    print(ge.format_generation_report(record["summary"], record["label"]))
    saved = ge.save_run(record)
    print("Saved:", saved)
    if saved:
        review = Path(saved).with_name(Path(saved).stem + "-review.csv")
        ge.write_review_sheet(record["rows"], review, 15)
        print("Wrote answers to check by hand:", review)


if __name__ == "__main__":
    main()
