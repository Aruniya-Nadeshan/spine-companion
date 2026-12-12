"""Turn an Answer (src/rag/generate.py) into the JSON the web page shows."""


def to_payload(answer):
    """response_type, answer text and, for every cited source, the exact passage the model was given.

    A citation's number n is the 1-based position of the source among the retrieved passages, the same numbering
    the prompt and chat.py use.
    """
    citations = []
    for c in answer.citations:
        n = c["n"]
        if not 1 <= n <= len(answer.retrieved):
            continue
        hit = answer.retrieved[n - 1]
        citations.append({"n": n, "title": hit["metadata"].get("doc_title", ""), "heading": c.get("heading", ""),
                          "source_id": c.get("source_id", ""), "excerpt": hit["text"],
                          "attribution": c.get("attribution", ""), "url": c.get("url", "")})
    return {"response_type": answer.response_type, "answer": answer.text, "citations": citations}
