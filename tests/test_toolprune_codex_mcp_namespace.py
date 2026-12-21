"""Outside code mode Codex records a namespaced tool call with its `name` and `namespace`
apart (`FunctionCall.namespace`, codex-rs/protocol/src/models.rs). Only Codex's own namespaces
count toward a package: an MCP server's tool of the same name (`mcp__slack`'s `send_message`)
is not the collaboration package."""
import json

import pytest

from tokeneconomizer import trace
from tokeneconomizer.toolprune import codex as cu
from test_live_hooks import codex_rollout, env, repo, run_session, store_for  # noqa: F401


def _call(path, name, namespace=None, i=0):
    payload = {"type": "function_call", "name": name, "arguments": "{}", "call_id": f"f{i}"}
    if namespace is not None:
        payload["namespace"] = namespace
    with open(path, "a") as fh:
        fh.write(json.dumps({"type": "response_item", "payload": payload}) + "\n")
    return path


def _completed(tmp_path, name, namespace):
    src = _call(codex_rollout(str(tmp_path / "r.jsonl"), "/r", 0), name, namespace)
    out = str(tmp_path / "cap.jsonl")
    trace.codex_capability_trace(src, out)
    return {k for k, v in cu.inspect_usage(out)["completed"].items() if v}


@pytest.mark.parametrize("name,namespace,package", [
    ("send_message", "mcp__slack", "collaboration"),
    ("spawn_agent", "mcp__agents", "collaboration"),
    ("view_image", "mcp__images", "image_media"),
    ("get_goal", "mcp__tracker", "goals"),
    ("send_message", "slack", "collaboration"),        # an MCP namespace without the prefix
])
def test_an_mcp_tool_of_the_same_name_is_not_the_package(tmp_path, name, namespace, package):
    assert package not in _completed(tmp_path, name, namespace)


@pytest.mark.parametrize("name,namespace,package", [
    ("get_goal", "goals", "goals"),
    ("spawn_agent", "multi_agent_v1", "collaboration"),
    ("send_message", "collaboration", "collaboration"),
    ("view_image", None, "image_media"),
    ("view_image", "functions", "image_media"),
    ("request_user_input", "", "request_user_input"),
])
def test_codex_own_tools_still_count(tmp_path, name, namespace, package):
    assert package in _completed(tmp_path, name, namespace)


def test_the_trace_keeps_the_namespace(tmp_path):
    src = _call(codex_rollout(str(tmp_path / "r.jsonl"), "/r", 0), "send_message", "mcp__slack")
    out = str(tmp_path / "cap.jsonl")
    trace.codex_capability_trace(src, out)
    items = [json.loads(ln)["item"] for ln in open(out) if '"function_call"' in ln]
    assert items[-1]["namespace"] == "mcp__slack"


def test_a_session_that_only_used_an_mcp_send_message_still_proposes_collaboration(
        env, repo, tmp_path):
    env = dict(env, TE_TOOLPRUNE="propose")
    for i in range(5):
        t = codex_rollout(str(tmp_path / f"rollout-{i}.jsonl"), repo, i, prompts=2)
        if i == 0:
            _call(t, "send_message", "mcp__slack", i)
        run_session(env, repo, f"cx{i}", t, host="codex")
    unt = store_for(env, repo, "codex").read("untool.json")
    assert "collaboration" in unt["proposal"]
