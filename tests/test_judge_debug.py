from src.eval.judge_debug import describe_reply


def test_a_reply_cut_off_inside_the_thought_is_described_as_such():
    info = describe_reply("<thought>" + "thinking " * 50)
    assert info["opens_thought"] and not info["closes_thought"] and not info["brace_after_thought_removed"]


def test_a_complete_reply_is_described_as_readable():
    info = describe_reply('<thought>hmm {not json}</thought>{"faithful": "yes"}')
    assert info["opens_thought"] and info["closes_thought"] and info["brace_after_thought_removed"]
    assert info["tail"].endswith('"yes"}') and info["chars"] > 10


def test_head_and_tail_are_limited():
    info = describe_reply("x" * 5000)
    assert len(info["head"]) == 300 and len(info["tail"]) == 500
