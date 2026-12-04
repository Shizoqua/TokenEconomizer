"""`yarn run test` and `pnpm run test` are test runs, read as `npm run test` is.

The generic reading reads a `package.json` script by its name: `npm run test` is a test run and
`npm run build` a build (`_RUN_SCRIPT_HEADS`). `yarn run` and `pnpm run` are also launchers
(`_TOOL_RUN_RE`), and that was matched first, so the script's name was read as a command:
`yarn run test` and `pnpm run lint` were not observed at all, while the loop guard counts
`yarn run test` and `pnpm run test` as test runs (`loopguard.turn.VERIFY_RE`). A test or build
script now goes the way `npm run`'s does; a binary run by its name (`yarn run jest`) and any other
script read as before."""
import pytest

from fixtures import write_codex_transcript
from tokeneconomizer.loopguard import turn
from tokeneconomizer.microskills import EnvFactsDistiller, observe

GENERIC = observe.GENERIC
VITEST = (" RUN  v3.2.4 /w/acme/widget\n\n ✓ src/parser.test.ts (3 tests) 4ms\n\n"
          " Test Files  1 passed (1)\n      Tests  3 passed (3)\n")


@pytest.mark.parametrize("cmd", ["yarn run test", "pnpm run test", "yarn run test:unit",
                                 "pnpm run test:e2e", "cd web && pnpm run test"])
def test_a_test_script_is_a_test_run(cmd):
    [o] = observe.classify_command(cmd, vocab=GENERIC)
    assert (o.intent, o.form) == ("run_tests", cmd)
    assert turn.status_of_tests(cmd) is not None


@pytest.mark.parametrize("cmd", ["yarn run build", "pnpm run lint", "pnpm run lint:ci",
                                 "yarn run typecheck"])
def test_a_build_or_check_script_is_a_build(cmd):
    [o] = observe.classify_command(cmd, vocab=GENERIC)
    assert (o.intent, o.form) == ("run_build", cmd)


@pytest.mark.parametrize("manager", ["npm", "yarn", "pnpm"])
@pytest.mark.parametrize("script", ["test", "test:unit", "build", "lint"])
def test_the_three_managers_read_a_script_the_same_way(manager, script):
    [o] = observe.classify_command(f"{manager} run {script}", vocab=GENERIC)
    [n] = observe.classify_command(f"npm run {script}", vocab=GENERIC)
    assert o.intent == n.intent and o.form == f"{manager} run {script}"


@pytest.mark.parametrize("cmd,read", [
    ("yarn run jest", [("run_tests", "yarn run jest")]),
    ("pnpm run vitest", [("run_tests", "pnpm run vitest")]),
    ("yarn run tsc", [("run_build", "yarn run tsc")]),
    ("pnpm exec vitest run", [("run_tests", "pnpm exec vitest")]),
    ("yarn run dev", []),
    ("pnpm run start", []),
    ("yarn test", [("run_tests", "yarn test")]),
])
def test_what_was_read_before_reads_as_before(cmd, read):
    assert [(o.intent, o.form) for o in observe.classify_command(cmd, vocab=GENERIC)] == read


def test_the_node_vocabulary_is_unchanged():
    assert observe.classify_command("pnpm run test", vocab=observe.NODE_WEB) == []


def test_a_passing_run_shows_its_form_works(tmp_path):
    p = str(tmp_path / "t.jsonl")
    write_codex_transcript(p, [{"type": "command_execution", "command": "pnpm run test",
                                "aggregated_output": VITEST, "exit_code": 0}])
    [o] = observe.observe_task(p, GENERIC)["obs"]
    assert o.tests_ran and observe.form_worked(o)


def test_a_pnpm_project_teaches_the_working_form(tmp_path):
    """Sessions where `vitest` is not on PATH and `pnpm run test` passes: the fact injected into
    the next session names `pnpm run test`."""
    def cmd(command, output, code):
        return {"type": "command_execution", "command": command,
                "aggregated_output": output, "exit_code": code}

    d = EnvFactsDistiller("acme/widget", vocab=GENERIC)
    for i in range(4):
        p = str(tmp_path / f"t{i}.jsonl")
        write_codex_transcript(p, [
            {"type": "file_change", "changes": [{"path": f"src/m{i}.ts", "kind": "update"}]},
            cmd("vitest run", "bash: vitest: command not found", 127),
            cmd("pnpm run test", VITEST, 0)])
        d.render()
        d.update(p, iid=f"w-{i}", resolved=True)
    [fact] = [f for f in d.facts.values() if f.family == "form_repair"]
    assert fact.params["a"] == "vitest"
    assert fact.working_form() == "pnpm run test"
    assert "`vitest …` fails here with command not found; `pnpm run test …` works." in d.render()
