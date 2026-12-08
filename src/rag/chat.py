"""Talk to the chatbot from the command line.

    python -m src.rag.chat                          # interactive, plain vector retrieval
    python -m src.rag.chat --pipeline designA       # hybrid search + reranker
    python -m src.rag.chat --ask "What is a Cobb angle?" --show-sources

Set the model first (PowerShell). Anthropic:
    $env:ANTHROPIC_API_KEY = "..."      # never commit it or paste it into chat
Google Gemini:
    $env:LLM_PROVIDER = "gemini"
    $env:GEMINI_API_KEY = "..."
    $env:LLM_MODEL = "<a current Gemini model name from Google AI Studio>"
    $env:LLM_REASONING_EFFORT = "low"
Nothing you type is saved by this program.
"""
import argparse

from src.rag.console import configure_console
from src.rag.generate import answer_question, format_answer
from src.rag.llm import LLMError, make_client_from_env


def build_pipeline(name, embedder):
    from src.rag.retrieve import Retriever, load_reranker
    if name == "baseline":
        return Retriever(embedder)
    if name == "designA":
        return Retriever(embedder, hybrid=True, reranker=load_reranker(), candidates=20)
    raise ValueError(f"unknown pipeline '{name}'")


def show_sources(answer):
    for n, hit in enumerate(answer.retrieved, start=1):
        meta = hit["metadata"]
        print(f"   [{n}] {hit['score']:.3f} {meta['source_id']} > {meta['heading'][:70]}")


def main():
    parser = argparse.ArgumentParser(description="Spine Companion chat")
    parser.add_argument("--pipeline", choices=["baseline", "designA"], default="baseline")
    parser.add_argument("--ask", help="ask one question and exit")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--show-sources", action="store_true")
    parser.add_argument("--debug", action="store_true", help="also print the model's raw reply and token counts")
    args = parser.parse_args()
    configure_console()

    try:
        llm = make_client_from_env()
    except LLMError as exc:
        raise SystemExit(f"Setup problem: {exc}")
    from src.rag.embed import Embedder
    retriever = build_pipeline(args.pipeline, Embedder())

    def respond(question):
        answer = answer_question(question, retriever, llm, k=args.k)
        print("\n" + format_answer(answer))
        if args.show_sources:
            print("\nRetrieved:")
            show_sources(answer)
        if answer.problems:
            print(f"\n(checks: {'; '.join(answer.problems)})")
        if args.debug:
            print(f"\n[debug] model={answer.model} tokens in/out={answer.input_tokens}/{answer.output_tokens} "
                  f"llm_ms={answer.llm_ms:.0f}\n[debug] raw reply:\n{answer.raw}")
        print()

    if args.ask:
        respond(args.ask)
        return
    print("Spine Companion (type 'quit' to leave). General information only, not medical advice.\n")
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"quit", "exit"}:
            break
        if question:
            respond(question)


if __name__ == "__main__":
    main()
