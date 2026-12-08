"""Where do one question's gold passages rank, for each pipeline?

    python -m src.eval.gold_rank --id q005 --k 10
"""
import argparse
import json
from pathlib import Path

QUESTIONS = Path("data/eval/questions.jsonl")


def norm(text):
    return " ".join(text.lower().split())


def load_question(qid, path=QUESTIONS):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            q = json.loads(line)
            if q["id"] == qid:
                return q
    raise SystemExit(f"{qid} not found in {path}")


def gold_ranks(question, hits):
    """For each gold evidence item, the 1-based rank of the first hit that holds it, or None."""
    ranks = []
    for ev in question["evidence"]:
        found = None
        for rank, hit in enumerate(hits, start=1):
            same_source = hit["metadata"]["source_id"] == ev["source_id"]
            if same_source and norm(ev["contains"]) in norm(hit["text"]):
                found = rank
                break
        ranks.append((ev["source_id"], ev["contains"], found))
    return ranks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", required=True)
    parser.add_argument("--k", type=int, default=10)
    args = parser.parse_args()

    from src.rag.embed import Embedder
    from src.rag.chat import build_pipeline

    question = load_question(args.id)
    print(f"{question['id']}: {question['question']}")
    embedder = Embedder()
    for name in ("baseline", "designA"):
        hits = build_pipeline(name, embedder)(question["question"], args.k)
        print(f"\n{name} (top {args.k})")
        for source_id, contains, rank in gold_ranks(question, hits):
            where = f"rank {rank}" if rank else "NOT in top-k"
            print(f"  {where:13} {source_id}: {contains[:50]}")


if __name__ == "__main__":
    main()
