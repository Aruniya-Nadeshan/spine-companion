from src.eval.gold_rank import gold_ranks, norm

QUESTION = {"evidence": [{"source_id": "a", "contains": "Run in  families"},
                         {"source_id": "b", "contains": "missing phrase"}]}


def hit(source_id, text):
    return {"text": text, "metadata": {"source_id": source_id}}


def test_norm_ignores_case_and_spacing():
    assert norm("Run   IN\nfamilies") == "run in families"


def test_rank_is_first_matching_hit_and_none_when_absent():
    hits = [hit("b", "run in families"), hit("a", "x"), hit("a", "it can run in families.")]
    ranks = gold_ranks(QUESTION, hits)
    assert ranks[0][2] == 3      # right source and phrase; rank 1 is the wrong source
    assert ranks[1][2] is None
