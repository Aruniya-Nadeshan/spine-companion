# Spine Companion web page

A single static page (index.html + assets/). It never makes up answers in the browser. It gets them from one of two places:

| Mode | Where answers come from | When |
|---|---|---|
| **Live** | `POST /api/chat` on the local Python server (`src/rag/serve.py`) | you run the server on your own computer |
| **Recorded** | `demo/recorded.js`: saved outputs of the real pipeline | the page is opened from GitHub Pages or from a file |
| **Not connected** | nothing | neither is available; the page says so |

The page tries `/api/health` first (1.5 seconds), then falls back to recorded answers.

## Answer format (both modes)

```json
{
  "response_type": "answer | no_information | decline | urgent | support",
  "answer": "text shown in the chat bubble",
  "citations": [{"n": 1, "title": "...", "heading": "...", "source_id": "...", "excerpt": "exact passage the model was given"}],
  "note": "optional line shown under the answer (used for known limitations)"
}
```

`demo/recorded.js` sets `window.SC_RECORDED = {"meta": {...}, "items": [{"question": "...", ...the fields above...}]}`.

## Privacy

Conversation history and saved answers stay in the browser (localStorage). Nothing is sent anywhere except, in live mode, the question to the server on your own computer.

## Not medical advice

Spine Companion is an educational project. It does not diagnose or advise on treatment.

## Run it

Live, on your own computer (needs your API key, see scripts/set_env.ps1):

    python -m src.rag.serve            # then open http://127.0.0.1:8000

Record the answers for the public demo (reads web/demo/questions.json, writes web/demo/recorded.js):

    python -m src.rag.demo_record      # read the printed answers before you publish them

Publish web/ (including demo/recorded.js) on GitHub Pages; it works with no server and no key.
