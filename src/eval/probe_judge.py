"""Find out why the judge model refuses requests: sends three tiny requests and prints the status and the start of
the reply body (never the key). Run in a terminal where scripts\\set_env.ps1 and JUDGE_MODEL are set:

    python -m src.eval.probe_judge
"""
import requests

SYSTEM = "You are a test."
USER = "Reply with the single word OK."


def build_variants(model, effort):
    """The three requests: as the client sends it, without reasoning effort, and without a system message."""
    as_client = {"model": model, "max_tokens": 20,
                 "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": USER}]}
    if effort:
        as_client["reasoning_effort"] = effort
    no_effort = {k: v for k, v in as_client.items() if k != "reasoning_effort"}
    no_system = {"model": model, "max_tokens": 20,
                 "messages": [{"role": "user", "content": f"{SYSTEM}\n\n{USER}"}]}
    return [("A: as the client sends it", as_client), ("B: without reasoning effort", no_effort),
            ("C: no system message, no effort", no_system)]


def main():
    from src.eval import generation_eval as ge
    judge, _ = ge.judge_client_from_env()
    if judge is None:
        raise SystemExit("No judge client: run . .\\scripts\\set_env.ps1 first.")
    url = judge.base_url.rstrip("/") + "/chat/completions"
    effort = getattr(judge, "reasoning_effort", None)
    print(f"judge model={judge.model}  reasoning_effort={effort!r}  url={url}")
    for name, payload in build_variants(judge.model, effort):
        response = requests.post(url, json=payload, timeout=60,
                                 headers={"Authorization": f"Bearer {judge.api_key}"})
        print(f"\n{name}\n  HTTP {response.status_code}\n  {response.text[:300]}")


    from types import SimpleNamespace
    from src.eval.judge_client import build_judge
    print("\nD: end to end, real judge prompt, no reasoning effort, thought removed")
    hits = [{"text": "Braces are worn to help stop curves from getting worse.",
             "metadata": {"doc_title": "Test document", "heading": "Braces"}}]
    answer = SimpleNamespace(text="Braces help stop curves from getting worse [1].", retrieved=hits)
    print("  ", ge.judge_answer("What are braces for?", answer, build_judge()))


if __name__ == "__main__":
    main()
