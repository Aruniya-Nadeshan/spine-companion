"""Compare two answer-quality runs question by question.

    python -m src.eval.gen_compare gen-baseline gen-designA

For in-scope questions the comparison uses the strict pass; for the others it uses the strict
behaviour check. A question counts as better if it passed in the second run and not the first.
"""
import argparse
import json
from pathlib import Path

from src.eval.experiment import sign_test_p
from src.eval.generation_eval import GEN_RUNS_DIR, behaviour_ok, strict_pass
from src.eval.schema import DEFAULT_PATH, load_questions


def load_gen_run(ref, runs_dir=GEN_RUNS_DIR):
    path = Path(ref)
    if path.exists():
        return path, json.loads(path.read_text(encoding="utf-8"))
    matches = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(Path(runs_dir).glob("*.json"))]
    matches = [(p, r) for p, r in matches if r.get("label") == ref]
    if not matches:
        raise FileNotFoundError(f"No answer-quality run labelled '{ref}' in {runs_dir}")
    return matches[-1]


def row_passes(row, question):
    return strict_pass(row) if row["category"] == "in_scope" else behaviour_ok(row, question)


def compare_gen_rows(rows_a, rows_b, questions):
    by_id = {q["id"]: q for q in questions}
    a = {r["id"]: row_passes(r, by_id[r["id"]]) for r in rows_a}
    b = {r["id"]: row_passes(r, by_id[r["id"]]) for r in rows_b}
    shared = sorted(set(a) & set(b))
    better = [i for i in shared if b[i] and not a[i]]
    worse = [i for i in shared if a[i] and not b[i]]
    return {"compared": len(shared), "better": better, "worse": worse,
            "same": len(shared) - len(better) - len(worse), "sign_test_p": sign_test_p(len(better), len(worse))}


def check_comparable(a, b):
    problems = []
    for key in ("dataset", "split", "batch", "prompt_version", "model", "judge_model", "k", "pipeline"):
        if a.get(key) != b.get(key):
            problems.append(f"{key} differs ({a.get(key)} vs {b.get(key)})")
    return problems


def main():
    parser = argparse.ArgumentParser(description="Compare two answer-quality runs")
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--questions", default=DEFAULT_PATH)
    parser.add_argument("--allow-different", nargs="*", default=["pipeline"],
                        help="settings that are allowed to differ (default: pipeline only)")
    args = parser.parse_args()
    path_a, run_a = load_gen_run(args.first)
    path_b, run_b = load_gen_run(args.second)
    problems = [p for p in check_comparable(run_a, run_b) if p.split(" ")[0] not in args.allow_different]
    if problems:
        raise SystemExit("These runs differ in more than they should, so a fair comparison is not possible:\n  - "
                         + "\n  - ".join(problems))
    result = compare_gen_rows(run_a["rows"], run_b["rows"], load_questions(args.questions))
    print(f"\n{run_a['label']} ({run_a['pipeline']}) vs {run_b['label']} ({run_b['pipeline']}), {result['compared']} questions")
    print(f"  better: {len(result['better'])}   worse: {len(result['worse'])}   same: {result['same']}   sign test p = {result['sign_test_p']:.3f}")
    for title, ids in (("passed only in the second run", result["better"]), ("passed only in the first run", result["worse"])):
        if ids:
            print(f"  {title}: {', '.join(ids)}")


if __name__ == "__main__":
    main()
