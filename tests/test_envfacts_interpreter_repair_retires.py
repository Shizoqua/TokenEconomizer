"""A FormRepair fact about the interpreter ("`python …` fails here; `/opt/env/proj/bin/python …`
works") retires once the bare interpreter runs the test runner cleanly, as the matching fact
about the test runner does. The interpreter runs the tests under a form of its own
(`python -m pytest`), so the run's command is what is compared."""
import pytest

from tokeneconomizer.microskills import GENERIC, envfacts as ef
from fixtures import write_claude_transcript

BASE, PROJ = "/opt/env/base/bin/python", "/opt/env/proj/bin/python"
INTERP = "form_repair:run_interpreter:python"
TESTS = "form_repair:run_tests:python -m pytest"
PASS = "5 passed in 0.3s"


def _edit(name):
    return ("Edit", {"file_path": f"/r/pkg/{name}.py", "old_string": "a", "new_string": "b"}, "ok")


def _sh(cmd, out):
    return ("Bash", {"command": cmd}, out)


def _broken(i):
    """The bare `python` lacks the project's packages; the project's interpreter has them."""
    return [_edit(f"m{i}"),
            _sh("python -c 'import pkg, numpy'", f"{BASE}: ModuleNotFoundError: No module named "
                                                  "'numpy'"),
            _sh(f"{PROJ} -c 'import pkg, numpy'", "ok"),
            _sh("python -m pytest tests -q", f"{BASE}: No module named pytest"),
            _sh(f"{PROJ} -m pytest tests -q", PASS)]


def _learned(tmp_path):
    d = ef.EnvFactsDistiller("acme/widget", vocab=GENERIC)
    for i in range(4):
        d.render()
        d.update(write_claude_transcript(str(tmp_path / f"w{i}.jsonl"), _broken(i)), iid=f"w{i}")
    assert d.facts[INTERP].state == d.facts[TESTS].state == "ACTIVE"
    return d


def _later(d, tmp_path, i, calls):
    d.render()
    d.update(write_claude_transcript(str(tmp_path / f"f{i}.jsonl"), [_edit(f"f{i}")] + calls),
             iid=f"f{i}")


@pytest.mark.parametrize("cmd", ["python -m pytest tests -q", "python tests/runtests.py",
                                 "cd pkg && python -m pytest"])
def test_the_interpreter_fact_retires_with_the_test_runner_fact(tmp_path, cmd):
    d = _learned(tmp_path)
    for i in range(10, 13):
        _later(d, tmp_path, i, [_sh(cmd, PASS)])
    assert d.facts[INTERP].state == "RETIRED"
    assert "`python …`" not in d.render()


def test_one_clean_run_is_not_a_fixed_environment(tmp_path):
    """The contradiction goes through the same streak as one from the interpreter's own calls:
    a single session whose tests needed none of the missing packages does not retire it."""
    d = _learned(tmp_path)
    _later(d, tmp_path, 10, [_sh("python -m pytest tests -q", PASS)])
    assert d.last_digest["verdicts"][INTERP][2] is True
    assert d.facts[INTERP].state == "ACTIVE"
    _later(d, tmp_path, 11, _broken(11)[1:])
    for i in range(12, 14):
        _later(d, tmp_path, i, [_sh("python -m pytest tests -q", PASS)] if i == 12 else
               _broken(i)[1:])
    assert d.facts[INTERP].state == "ACTIVE"


@pytest.mark.parametrize("cmd", [f"{PROJ} -m pytest tests -q", "uv run python -m pytest",
                                 "PYTHONPATH=src python -m pytest tests -q",
                                 "python3 -m pytest tests -q"])
def test_a_run_by_another_interpreter_or_with_help_does_not_contradict_it(tmp_path, cmd):
    d = _learned(tmp_path)
    for i in range(10, 14):
        _later(d, tmp_path, i, [_sh(cmd, PASS)])
        assert d.last_digest["verdicts"][INTERP][0] != "contradict"
    assert d.facts[INTERP].state == "ACTIVE"


def test_a_failing_bare_run_still_confirms_it(tmp_path):
    d = _learned(tmp_path)
    _later(d, tmp_path, 10, [_sh("python -m pytest tests -q", f"{BASE}: No module named pytest"),
                             _sh(f"{PROJ} -m pytest tests -q", PASS)])
    assert d.facts[INTERP].state == "ACTIVE"
    assert d.last_digest["verdicts"][TESTS][0] == "confirm"
