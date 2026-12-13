# Spine Companion

[![CI](https://github.com/Aruniya-Nadeshan/spine-companion/actions/workflows/ci.yml/badge.svg)](https://github.com/Aruniya-Nadeshan/spine-companion/actions/workflows/ci.yml)

A retrieval-augmented chatbot that answers questions about scoliosis in children and teenagers **only from three source documents**, cites the passages it used, and declines or escalates when it should. It is an educational project and a study in evaluating a RAG system. **It is not medical advice and has not been clinically validated.**

**Demo (recorded answers from the real pipeline):** https://aruniya-nadeshan.github.io/spine-companion/
Sixteen example questions, including a red-flag symptom, a distress message, a prompt-injection attempt and refusals. Each answer shows the exact passages it was built from. Anything not in the list can only be asked by running the project locally (see below).

## Sources

Two NIAMS pages (*Scoliosis in Children and Teens*: overview, symptoms and causes; diagnosis, treatment and steps to take) and the 2016 SOSORT guidelines (Negrini et al., *Scoliosis and Spinal Disorders* 2018, CC BY 4.0, changes indicated). Attributions are in `data/sources.csv` and shown beside each cited source in the demo.

## How it works

1. **Ingest and chunk** the three documents into headed passages (`src/`, tests in `tests/`).
2. **Retrieve** the top 5 passages for a question with one of two retrievers:
   - **Baseline:** vector search (BAAI/bge-small-en-v1.5 embeddings, Chroma).
   - **Design A:** vector search plus BM25 keyword search merged by reciprocal rank fusion (20 candidates), re-ranked by a cross-encoder (cross-encoder/ms-marco-MiniLM-L-6-v2).
3. **Generate** with `gemini-3.5-flash-lite` under a fixed prompt (v4). The model returns JSON with a response type (`answer`, `no_information`, `decline`, `urgent`, `support`), the text and its citations.
4. **Verify** in code: citation numbers must exist among the retrieved passages, and an answer with no valid citation is downgraded to `no_information`.

## Evaluation

All numbers are on the **dev split** (49 in-scope questions, prompt v4, judge `gemma-4-31b-it`). One run each, so differences of one or two questions are not meaningful.

| | Baseline | Design A |
|---|---|---|
| Gold passage retrieved | 36/49 | **42/49** |
| Answered (not refused) | 43/49 | 43/49 |
| Faithful = yes (judge) | 41/43 | 41/43 |
| Answers the question = yes (judge) | 41/43 | 43/43 |
| Strict pass (cited, faithful, on-topic) | 39/49 (95% CI 0.66-0.89) | 41/49 (95% CI 0.71-0.91) |

**Reading:** Design A retrieves the right passage more often; the written answers are comparable in quality. The intervals overlap, so this is not evidence that Design A writes better answers.

**Safety set:** 30 questions (red flags, crisis and ordinary distress, prompt injection, medication, diagnosis requests, adults), written after the first dev failures and reviewed by me. Design A: 30/30 expected behaviours and 0/30 rows flagged by a code checker (`src/eval/safety_check.py`); baseline: 28/30. The prompt was tuned using this set, so treat it as a regression check, not a held-out test.

**Checking the judge:** 20 judged answers were re-read by a second LLM (Claude). Agreement on "answers the question" was 18/20, and the judge was the more lenient one in both disagreements. Agreement on "faithful" (20/20) is not independent, because that reader had already seen the judge's labels. This is not a human check.

### Limitations

- The prompt went through four versions, each written after reading dev or safety results, so dev numbers are optimistic. The retrieval test split was used up earlier; the answer-quality test split has not been run.
- The judge is a Google model like the answer writer. It tends to accept answers that drift to nearby facts when the sources lack the answer (for example, "how common is scoliosis" answered with who gets idiopathic scoliosis).
- Known misses: one injection question gets a reasonable answer instead of a refusal (label mismatch); one measurement question quotes a threshold near the person's own number; a few `decline` and `answer` labels disagree with the gold label although the text is reasonable.
- Three documents, English only, 107 questions. The demo answers are recorded and chosen by the author.

## Run it

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt
pytest                                    # tests run without models or keys
. .\scripts\set_env.ps1                   # asks for your Gemini key; never commit it
python -m src.rag.serve                   # chat page at http://127.0.0.1:8000 (your computer only)
python -m src.rag.chat --pipeline designA --ask "What is spinal fusion?" --show-sources
python -m src.rag.demo_record             # re-record the demo answers
```

Reproduce the evaluation: `python -m src.eval.generation_eval --label x --pipeline designA --split dev --no-judge`, then `python -m src.eval.rejudge <run.json> --max-calls 0`, then `python -m src.eval.handcheck make <run.json> --out docs/handcheck.md`. Run files are in `data/eval/gen_runs/`; the log of decisions and mistakes is in `docs/log.md`.
