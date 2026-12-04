"""A Bats run is a test run.

Bats runs a shell project's tests with `bats <tests>` (bats-core's `libexec/bats-core/bats`), and
the micro-skills observer counts `bats` among its test runners (`observe.GENERIC.runner_heads`),
but the loop guard did not: a turn that edited and then ran a failing `bats test/` counted no
verification, so it still ended green. `-c`/`--count` only counts the tests and `-v`/`--version`
prints the version; bats unpacks combined short flags (`-rc`), and after `--` every word is a
test path. Without a terminal Bats writes TAP, whose `not ok` lines the guard reads as failures."""
import pytest

from tokeneconomizer import loopguard as guard
from tokeneconomizer.loopguard import turn
from tokeneconomizer.microskills import observe

RUNS = ["bats test", "bats test/parser.bats", "bats -r test", "bats --tap test", "bats -j 4 test",
        "bats -F tap test", "bats --filter parse test", "bats -T test",
        "./test/bats/bin/bats test", "npx bats test", "bats -- -c.bats"]
NOT_RUNS = ["bats -c test", "bats --count test", "bats -rc test", "bats -v", "bats --version",
            "bats --help", "batsman run", "cat test/parser.bats"]
TAP_FAILED = ("1..3\nok 1 parses an empty file\nnot ok 2 parses one line\n"
              "# (in test file test/parser.bats, line 12)\n#   `[ \"$status\" -eq 0 ]' failed\n"
              "ok 3 parses two lines\n")
TAP_PASSED = "1..2\nok 1 parses an empty file\nok 2 parses one line\n"


def _ended_green(cmd, output, exit_code):
    g = guard.TurnGuard(turn_key="t")
    g.fold("Edit", {"file_path": "/w/acme/widget/bin/parse.sh", "old_string": "x",
                    "new_string": "y"}, "ok")
    g.fold("Bash", {"command": cmd}, output, exit_code)
    return g.verifications, g.resolved_proxy()


@pytest.mark.parametrize("cmd", RUNS)
def test_a_bats_run_is_a_test_run(cmd):
    assert turn.status_of_tests(cmd) == "own"


@pytest.mark.parametrize("cmd", NOT_RUNS)
def test_a_bats_command_that_runs_no_tests_is_not_one(cmd):
    assert turn.status_of_tests(cmd) is None


@pytest.mark.parametrize("cmd", [c for c in RUNS if not c.startswith(("npx", "./"))])
def test_the_loop_guard_and_the_observer_agree(cmd):
    [o] = observe.classify_command(cmd, vocab=observe.GENERIC)
    assert o.intent == "run_tests" and turn.status_of_tests(cmd) is not None


def test_a_failing_run_after_an_edit_does_not_end_green():
    assert _ended_green("bats test", TAP_FAILED, 1) == (1, False)


def test_a_failing_run_whose_status_a_pipe_replaced_does_not_end_green():
    assert turn.status_of_tests("bats test | tail -5") == "hidden"
    assert _ended_green("bats test | tail -5", TAP_FAILED, 0) == (1, False)


def test_a_passing_run_ends_green():
    assert _ended_green("bats test", TAP_PASSED, 0) == (1, True)


def test_counting_the_tests_is_no_verification():
    assert _ended_green("bats -c test", "3\n", 0) == (0, True)
