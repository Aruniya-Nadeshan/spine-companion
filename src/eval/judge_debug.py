"""Show the raw reply the judge gives for ONE saved answer, to find out why it could not be read.

    python -m src.eval.judge_debug <run.json> q003
    python -m src.eval.judge_debug <run.json> q003 --max-tokens 8000     # if the reply looks cut off
Uses one request. Never prints the key.
"""
import argparse
import json
from pathlib import Path

from src.eval.judge_client import strip_thought


def describe_reply(raw):
    """Facts about a raw judge reply that explain a parse failure."""
    text = raw if isinstance(raw, str) else getattr(raw, "text", str(raw))
    return {"chars": len(text), "opens_thought": "<thought>" in text, "closes_thought": "</thought>" in text,
            "brace_after_thought_removed": "{" in strip_thought(text), "head": text[:300], "tail": text[-500:]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("id")
    parser.add_argument("--max-tokens", type=int, default=3000)
    args = parser.parse_args()

    from src.eval import generation_eval as ge
    from src.eval.judge_client import build_judge
    from src.eval.rejudge import same_sources
    from src.rag.chat import build_pipeline
    from src.rag.embed import Embedder

    record = json.loads(Path(args.run).read_text(encoding="utf-8"))
    row = next((r for r in record["rows"] if r["id"] == args.id), None)
    if row is None:
        raise SystemExit(f"{args.id} is not in {args.run}")
    hits = build_pipeline(record["pipeline"], Embedder())(row["question"], record["k"])
    if not same_sources(hits, row["retrieved"]):
        print("Note: the sources differ from the saved run.")
    judge = build_judge()
    prompt = ge.build_judge_prompt(row["question"], row["answer"], hits)
    raw = judge.client.complete(ge.JUDGE_SYSTEM, prompt, max_tokens=args.max_tokens)
    raw = getattr(raw, "text", raw)
    info = describe_reply(raw)
    print(f"judge={judge.model} max_tokens={args.max_tokens}")
    print(f"reply: {info['chars']} characters; opens <thought>: {info['opens_thought']}; "
          f"closes </thought>: {info['closes_thought']}; has a {{ after the thought is removed: "
          f"{info['brace_after_thought_removed']}")
    print("\n--- start of the raw reply:\n" + info["head"])
    print("\n--- end of the raw reply:\n" + info["tail"])
    print("\n--- what the parser sees after the thought is removed (first 600 characters):\n"
          + str(strip_thought(raw))[:600])


if __name__ == "__main__":
    main()
