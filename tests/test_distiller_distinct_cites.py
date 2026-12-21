"""A proposed fact is grounded on MIN_CITE confirming sessions. A session the proposer cites
more than once is one session, so it counts once."""
import json

import pytest

from tokeneconomizer.microskills import GENERIC, distiller as dist
from fixtures import write_claude_transcript

BUILD_TEST = [("Bash", {"command": "make build"}, "built"),
              ("Bash", {"command": "make test"}, "ok  ./... 0.01s")]
OTHER = [("Bash", {"command": "ls"}, "src")]


def _fact(cite):
    return {"id": "build-before-test", "claim": "make build runs before make test.",
            "injection": "Run `make build` before `make test`.",
            "detector": {"scope": r"make test", "confirm": r"make build"}, "cite": list(cite)}


def _distiller(tmp_path, monkeypatch, sessions, runner=None):
    monkeypatch.setattr(dist, "PROPOSE_EVERY", 99)
    root = str(tmp_path / "state")
    for i, calls in enumerate(sessions):
        d = dist.Distiller.load("acme/tool", root, vocab=GENERIC)
        d.update(write_claude_transcript(str(tmp_path / f"s{i}.jsonl"), calls), iid=f"s{i}")
        d.save(root)
    return dist.Distiller.load("acme/tool", root, runner=runner, vocab=GENERIC)


@pytest.mark.parametrize("cite", [("s0", "s0"), ("s0", "s0", "s0"), ("s0", "s0", "s1")])
def test_one_confirming_session_cited_again_is_not_two(tmp_path, monkeypatch, cite):
    d = _distiller(tmp_path, monkeypatch, [BUILD_TEST, OTHER, OTHER])
    assert d._ground(_fact(cite)) == 1
    assert d._admit(_fact(cite)) == (False, f"grounding-fail(1/{dist.MIN_CITE})")


def test_two_confirming_sessions_are_still_enough(tmp_path, monkeypatch):
    d = _distiller(tmp_path, monkeypatch, [BUILD_TEST, BUILD_TEST, OTHER])
    assert d._ground(_fact(("s0", "s1", "s1"))) == 2
    assert d._admit(_fact(("s0", "s1"))) == (True, "admitted")


def test_a_proposal_citing_one_session_twice_is_not_admitted(tmp_path, monkeypatch):
    reply = json.dumps({"extractors": [], "facts": [_fact(("s0", "s0"))]})
    d = _distiller(tmp_path, monkeypatch, [BUILD_TEST, OTHER, OTHER],
                   runner=lambda prompt, model: (reply, 1.0))
    d._maybe_propose()
    assert "build-before-test" not in d.facts
