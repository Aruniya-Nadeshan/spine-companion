"""Run the web page and the pipeline together on YOUR computer only.

    python -m src.rag.serve                     # Design A, http://127.0.0.1:8000
It listens on 127.0.0.1 (never on the network), refuses requests that do not come from this page, and does not log
what you type. Set the model first, as for chat.py (scripts/set_env.ps1).
"""
import argparse
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from src.rag.web_payload import to_payload

MAX_QUESTION_CHARS = 1000
MAX_BODY_BYTES = 10_000


def host_ok(host, port):
    """The Host header must name this machine and port (blocks DNS-rebinding from other websites)."""
    return host in (f"127.0.0.1:{port}", f"localhost:{port}")


def origin_ok(origin, port):
    """Requests from other websites carry another Origin and are refused; same-page requests may omit it."""
    return origin is None or origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")


def parse_question(body):
    """(question, None) or (None, error message)."""
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, 'Send JSON like {"question": "..."}.'
    question = data.get("question") if isinstance(data, dict) else None
    if not isinstance(question, str) or not question.strip():
        return None, "Missing question."
    if len(question) > MAX_QUESTION_CHARS:
        return None, f"The question is longer than {MAX_QUESTION_CHARS} characters."
    return question.strip(), None


def make_handler(ask, meta, web_dir):
    lock = threading.Lock()   # one question at a time through the models

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(web_dir), **kwargs)

        def log_message(self, fmt, *args):   # method, path and status only; never the question
            print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else ''}")

        def _json(self, status, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _allowed(self):
            port = self.server.server_address[1]
            if host_ok(self.headers.get("Host"), port) and origin_ok(self.headers.get("Origin"), port):
                return True
            self._json(403, {"error": "Not allowed."})
            return False

        def do_GET(self):
            if not self._allowed():
                return
            if self.path.split("?")[0] == "/api/health":
                return self._json(200, {"ok": True, **meta})
            return super().do_GET()

        def do_POST(self):
            if not self._allowed():
                return
            if self.path.split("?")[0] != "/api/chat":
                return self._json(404, {"error": "Not found."})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                return self._json(413, {"error": "Request too large."})
            question, error = parse_question(self.rfile.read(length))
            if error:
                return self._json(400, {"error": error})
            try:
                with lock:
                    payload = ask(question)
            except Exception:   # never send internals to the page
                return self._json(500, {"error": "The pipeline failed. See the terminal."})
            return self._json(200, payload)

    return Handler


def make_server(web_dir, ask, meta, port=0):
    """A server bound to 127.0.0.1 only. port 0 picks a free port (used by the tests)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(ask, meta, web_dir))
    server.daemon_threads = True
    return server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pipeline", choices=["baseline", "designA"], default="designA")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--web", default="web")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()

    from src.rag.prompts import PROMPT_VERSION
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
    if PROMPT_VERSION != "v4":
        print(f"Note: running prompt {PROMPT_VERSION}, not the frozen v4.")

    def ask(question):
        answer = answer_question(question, retriever, llm, k=args.k)
        if any(str(p).startswith("model unavailable") for p in answer.problems):
            return {"response_type": "error", "citations": [],
                    "answer": "The language model is unavailable right now. Please try again in a minute."}
        return to_payload(answer)

    meta = {"pipeline": args.pipeline, "prompt_version": PROMPT_VERSION, "model": llm.model}
    server = make_server(args.web, ask, meta, args.port)
    print(f"Spine Companion running at http://127.0.0.1:{server.server_address[1]}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
