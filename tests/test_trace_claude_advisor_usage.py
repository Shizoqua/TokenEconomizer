"""The advisor tool runs as a sub-call billed at the advisor model's rates, and its tokens are
reported only in `usage.iterations[]` (type `advisor_message`, with its `model`): the top-level
counts are the executor's. A session's usage counts them under the advisor's model."""
import json

from tokeneconomizer import trace
from tokeneconomizer.plugin import accounting

EXECUTOR = "claude-sonnet-5-5"
ADVISOR = "claude-opus-5-5"


def _usage(top=(1760, 412, 0, 531), advisor=(823, 0, 0, 1612), model=ADVISOR):
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
            "output_tokens")
    its = [dict(type="message", **dict(zip(keys, (412, 0, 0, 89))))]
    if advisor:
        its.append(dict(type="advisor_message", model=model, **dict(zip(keys, advisor))))
    its.append(dict(type="message", **dict(zip(keys, (1348, 412, 0, 442)))))
    return dict(zip(keys, top), iterations=its)


def _write(path, messages):
    """One line per content block, as Claude Code writes a message."""
    with open(path, "w", encoding="utf-8") as fh:
        for mid, usage in messages:
            for text in ("plan", "done"):
                fh.write(json.dumps({"type": "assistant", "message": {
                    "id": mid, "model": EXECUTOR, "content": [{"type": "text", "text": text}],
                    "usage": usage}}) + "\n")
    return str(path)


def test_the_advisor_tokens_are_counted_under_the_advisors_model(tmp_path):
    u = trace.claude_session_usage(_write(tmp_path / "s.jsonl", [("msg_1", _usage())]))
    assert u["by_model"][ADVISOR] == {
        "input_tokens": 823, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        "output_tokens": 1612, "cache_creation_1h_input_tokens": 0}
    assert u["by_model"][EXECUTOR]["input_tokens"] == 1760
    assert (u["input_tokens"], u["output_tokens"]) == (1760 + 823, 531 + 1612)
    assert u["requests"] == 1 and u["model"] == EXECUTOR


def test_the_advisor_is_priced_as_its_own_model(tmp_path):
    with_advisor = trace.claude_session_usage(_write(tmp_path / "a.jsonl", [("m", _usage())]))
    without = trace.claude_session_usage(_write(tmp_path / "b.jsonl",
                                                [("m", _usage(advisor=None))]))
    alone = trace.claude_session_usage(_write(tmp_path / "c.jsonl", [("m", _usage(
        top=(823, 0, 0, 1612), advisor=None))]))
    alone["by_model"] = {ADVISOR: alone["by_model"][EXECUTOR]}
    eff, how = accounting.effective(with_advisor)
    assert how == "model"
    assert eff == accounting.effective(without)[0] + accounting.effective(alone)[0]


def test_each_message_counts_its_advisor_calls_once(tmp_path):
    u = trace.claude_session_usage(_write(tmp_path / "s.jsonl", [
        ("msg_1", _usage()), ("msg_2", _usage(advisor=(100, 800, 0, 50)))]))
    assert u["by_model"][ADVISOR]["input_tokens"] == 823 + 100
    assert u["by_model"][ADVISOR]["cache_read_input_tokens"] == 800
    assert u["requests"] == 2


def test_an_auto_compact_copy_with_zeroed_counts_adds_no_advisor_tokens(tmp_path):
    u = trace.claude_session_usage(_write(tmp_path / "s.jsonl", [
        ("msg_1", _usage(top=(0, 0, 0, 0)))]))
    assert ADVISOR not in u["by_model"]
    assert u["input_tokens"] == u["output_tokens"] == 0


def test_executor_iterations_are_not_counted_again(tmp_path):
    u = trace.claude_session_usage(_write(tmp_path / "s.jsonl", [
        ("msg_1", _usage(advisor=None))]))
    assert set(u["by_model"]) == {EXECUTOR}
    assert (u["input_tokens"], u["output_tokens"]) == (1760, 531)


def test_an_advisor_call_with_no_model_is_priced_on_the_fallback(tmp_path):
    usage = _usage()
    del usage["iterations"][1]["model"]
    u = trace.claude_session_usage(_write(tmp_path / "s.jsonl", [("msg_1", usage)]))
    assert u["by_model"][None]["output_tokens"] == 1612
