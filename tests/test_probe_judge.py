from src.eval.probe_judge import build_variants


def test_variants_differ_only_in_effort_and_system_message():
    a, b, c = (payload for _, payload in build_variants("m", "low"))
    assert a["reasoning_effort"] == "low" and "reasoning_effort" not in b and "reasoning_effort" not in c
    assert [m["role"] for m in a["messages"]] == ["system", "user"] == [m["role"] for m in b["messages"]]
    assert [m["role"] for m in c["messages"]] == ["user"]
    assert "reasoning_effort" not in build_variants("m", None)[0][1]
