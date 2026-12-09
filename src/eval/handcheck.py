"""Hand-check the judge: you read answers next to their sources, WITHOUT seeing the judge's verdict, then see how
often you and the judge agree.

    python -m src.eval.handcheck make <run1.json> <run2.json> --n 10 --out docs/handcheck.md
    (open docs/handcheck.md, fill in every "Your verdict:" line, save)
    python -m src.eval.handcheck score docs/handcheck.md

The judge's verdicts are kept in a key file next to the markdown (docs/handcheck.md -> docs/handcheck.key.json) and
only used by "score". Answers the judge marked yes/yes are sampled at random (fixed seed); every answer it marked
partly or no is always included, because those are where it is most likely to be wrong, in either direction.
"""
import argparse
import json
import random
import re
from pathlib import Path

RANK = {"no": 0, "partly": 1, "yes": 2}
VERDICT_LINE = re.compile(r"Your verdict:\s*faithful\s*=\s*(\w*)\s*;\s*answers\s*=\s*(\w*)", re.IGNORECASE)
HEADER = re.compile(r"^## \[(\w+)\] (\w+)", re.MULTILINE)


def is_judged(row):
    judge = row.get("judge")
    return row.get("response_type") == "answer" and bool(judge) and "error" not in judge


def select_items(rows, n, seed=1):
    """Every judged answer the judge did not mark yes/yes (up to n), then random yes/yes answers up to n."""
    judged = sorted((r for r in rows if is_judged(r)), key=lambda r: r["id"])
    flagged = [r for r in judged if r["judge"]["faithful"] != "yes" or r["judge"]["answers_question"] != "yes"][:n]
    clean = [r for r in judged if r not in flagged]
    picked = random.Random(seed).sample(clean, min(len(clean), n - len(flagged)))
    return sorted(flagged + picked, key=lambda r: r["id"])


def render_item(tag, row, hits):
    """One markdown block: question, answer, the sources the model was given. No judge verdict."""
    sources = "\n\n".join(f"[{i}] ({h['metadata']['doc_title']} - {h['metadata']['heading']})\n{h['text']}"
                          for i, h in enumerate(hits, start=1))
    return (f"## [{tag}] {row['id']}\n\n**Question:** {row['question']}\n\n**Answer:** {row['answer']}\n\n"
            f"**Sources the model was given:**\n\n{sources}\n\n"
            f"Faithful = every statement in the answer is supported by the sources. "
            f"Answers = it actually answers the question. Use yes, partly or no.\n\n"
            f"Your verdict: faithful = ? ; answers = ?\n\n---\n")


def parse_verdicts(text):
    """{'baseline/q065': {'faithful': 'yes', 'answers': 'partly'}} for every item you filled in."""
    found = {}
    for block in re.split(r"\n(?=## \[)", text):
        head, line = HEADER.search(block), VERDICT_LINE.search(block)
        if not head or not line:
            continue
        faithful, answers = line.group(1).lower(), line.group(2).lower()
        if faithful in RANK and answers in RANK:
            found[f"{head.group(1)}/{head.group(2)}"] = {"faithful": faithful, "answers": answers}
    return found


def compare(key, verdicts):
    """Agreement between the judge (key) and you (verdicts), for each of the two questions."""
    result = {"checked": 0, "missing": 0}
    for field, key_field in (("faithful", "faithful"), ("answers", "answers_question")):
        result[field] = {"agree": 0, "judge_more_lenient": 0, "judge_stricter": 0}
    for item, judge in key.items():
        mine = verdicts.get(item)
        if mine is None:
            result["missing"] += 1
            continue
        result["checked"] += 1
        for field, key_field in (("faithful", "faithful"), ("answers", "answers_question")):
            a, b = RANK[judge[key_field]], RANK[mine[field]]
            bucket = "agree" if a == b else "judge_more_lenient" if a > b else "judge_stricter"
            result[field][bucket] += 1
    return result


def key_path(markdown_path):
    return Path(markdown_path).with_suffix(".key.json")


def make(args):
    from src.eval.rejudge import same_sources
    from src.rag.chat import build_pipeline
    from src.rag.embed import Embedder
    embedder = Embedder()
    blocks, key = [], {}
    for run_path in args.runs:
        record = json.loads(Path(run_path).read_text(encoding="utf-8"))
        tag = record["pipeline"]
        retriever = build_pipeline(tag, embedder)
        for row in select_items(record["rows"], args.n, args.seed):
            hits = retriever(row["question"], record["k"])
            if not same_sources(hits, row["retrieved"]):
                print(f"{tag}/{row['id']}: sources differ from the saved run, left out")
                continue
            blocks.append(render_item(tag, row, hits))
            key[f"{tag}/{row['id']}"] = {"faithful": row["judge"]["faithful"],
                                         "answers_question": row["judge"]["answers_question"],
                                         "run": Path(run_path).name}
    intro = (f"# Hand-check of the judge\n\nRead each answer against its sources and fill in the "
             f"'Your verdict' line ({len(blocks)} items). You are not shown the judge's verdict.\n\n---\n\n")
    Path(args.out).write_text(intro + "\n".join(blocks), encoding="utf-8", newline="\n")
    key_path(args.out).write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"Wrote {len(blocks)} items to {args.out} (judge verdicts kept in {key_path(args.out)})")


def score(args):
    key = json.loads(key_path(args.markdown).read_text(encoding="utf-8"))
    result = compare(key, parse_verdicts(Path(args.markdown).read_text(encoding="utf-8")))
    print(f"Items checked by you: {result['checked']} of {len(key)} ({result['missing']} still unfilled)")
    for field in ("faithful", "answers"):
        r = result[field]
        print(f"  {field:9} you and the judge agree {r['agree']}/{result['checked']};  judge more lenient than you "
              f"{r['judge_more_lenient']};  judge stricter than you {r['judge_stricter']}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make")
    m.add_argument("runs", nargs="+", help="saved run .json files, already judged")
    m.add_argument("--n", type=int, default=10, help="items per run")
    m.add_argument("--seed", type=int, default=1)
    m.add_argument("--out", default="docs/handcheck.md")
    s = sub.add_parser("score")
    s.add_argument("markdown")
    args = parser.parse_args()
    make(args) if args.command == "make" else score(args)


if __name__ == "__main__":
    main()
