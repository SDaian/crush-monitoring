"""The daily Action must commit everything the generators write.

`congress landing` regenerates the landing site's data every run, but the
workflow's commit step stages an explicit list of paths. When the two drift,
nothing fails: the generator succeeds, the log reports how many pages it
wrote, and the output is silently discarded because it was never staged.
That is exactly how `landing/src/data/tickers` went two months stale while
the tracker was current.

So this test does not hard-code the expected list. It RUNS the generators
into a temp directory, collects the paths they actually produced, and asserts
the workflow stages every one. Add a new output and this fails until the
workflow lists it.
"""

import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import textwrap
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from congress import cli
from congress import landing_data as ld

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "congress-trades.yml"
# Where `congress landing` writes, relative to the repo root (cli.py's
# DEFAULT_LANDING_DATA).
LANDING_DATA = "landing/src/data"


def _trade(member="Nancy Pelosi", ticker="NVDA", tx="2026-06-01",
           filed="2026-07-30", type="buy"):
    return {"member": member, "ticker": ticker, "type": type,
            "amount_lo": 1001, "amount_hi": 15000, "tx_date": tx,
            "filing_date": filed, "chamber": "house", "district": "CA-11",
            "state": "CA", "id": f"{ticker}:{tx}", "asset": f"{ticker} Inc."}


def generated_paths() -> set[str]:
    """Repo-relative paths a full `congress landing` run produces.

    The fixture is shaped to trigger every kind of output: a featured member
    (so member pages are written) trading one symbol enough times to clear
    TICKER_PAGE_MIN_TRADES (so ticker pages are written).
    """
    trades = [
        _trade(tx=f"2026-06-{day:02d}")
        for day in range(1, ld.TICKER_PAGE_MIN_TRADES + 6)
    ]
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        ld.write_files(trades, out, today=date(2026, 8, 1))
        members = ld.write_member_files(trades, {}, out,
                                        today_iso="2026-08-01")
        tickers = ld.write_ticker_files(trades, out)
        assert members, "fixture produced no member pages — test is not testing them"
        assert tickers, "fixture produced no ticker pages — test is not testing them"
        return {
            f"{LANDING_DATA}/{p.relative_to(out).as_posix()}"
            for p in out.rglob("*") if p.is_file()
        }


def staged_paths() -> set[str]:
    """Every path the workflow stages, from all its `git add` invocations.

    Handles the indirection: the commit step builds a FILES="..." variable and
    runs `git add $FILES`.
    """
    text = WORKFLOW.read_text(encoding="utf-8")
    variables = {
        name: value.split()
        for name, value in re.findall(r'^\s*(\w+)="([^"]*)"\s*$', text, re.M)
    }
    staged: set[str] = set()
    for args in re.findall(r"^\s*git add (.+)$", text, re.M):
        for token in args.split():
            if token.startswith("$"):
                staged.update(variables.get(token.lstrip("${").rstrip("}"), []))
            else:
                staged.add(token)
    return staged


def is_covered(path: str, staged: set[str]) -> bool:
    """A path is staged directly or via one of its parent directories."""
    candidate = Path(path)
    return any(
        str(parent) in staged for parent in (candidate, *candidate.parents)
    )


class TestWorkflowStagesGeneratedData(unittest.TestCase):
    def test_workflow_exists(self):
        self.assertTrue(WORKFLOW.exists(), f"missing {WORKFLOW}")

    def test_git_add_paths_are_parsed(self):
        # Guards the parser itself: if the workflow is restructured so no path
        # is found, every coverage assertion below would pass vacuously.
        staged = staged_paths()
        self.assertGreater(len(staged), 3)
        self.assertIn("docs/data/congress-trades.json", staged)

    def test_every_generated_landing_file_is_staged(self):
        staged = staged_paths()
        missing = sorted(
            p for p in generated_paths() if not is_covered(p, staged)
        )
        self.assertEqual(
            missing, [],
            "congress landing writes these, but the daily workflow never "
            "stages them, so the refresh is thrown away every run. Add them "
            f"to the commit step's FILES list in {WORKFLOW.name}: {missing}",
        )

    def test_ticker_pages_specifically(self):
        # The regression that prompted this test, named so a future reader
        # sees what it is protecting.
        self.assertTrue(
            is_covered(f"{LANDING_DATA}/tickers/nvda.json", staged_paths()),
            "landing/src/data/tickers is not staged by the daily workflow",
        )


class TestStagedPathsNotGitignored(unittest.TestCase):
    """A gitignored path in a `git add` fails the whole Action run.

    That is exactly how the report archive broke: the root .gitignore's
    Playwright rule ("reports/", unanchored) also matched
    landing/src/data/reports, `git add` refused it, the step exited 1, and
    every downstream step (prices, commit, verify) was skipped — while the
    verify guard itself was blind, because `git status` does not show
    ignored files. So check-ignore every staged path at test time.
    """

    def test_no_git_add_path_is_ignored(self):
        staged = sorted(staged_paths())
        result = subprocess.run(
            ["git", "check-ignore", "--no-index", *staged],
            capture_output=True, text=True, cwd=REPO_ROOT,
        )
        # Exit 1 = nothing ignored (what we want); 0 = some path matched.
        ignored = result.stdout.strip().splitlines()
        self.assertEqual(
            ignored, [],
            "these workflow-staged paths are gitignored — git add will fail "
            f"the daily run: {ignored}",
        )


class TestWorkflowCommands(unittest.TestCase):
    """Every command a workflow step runs must exist.

    Most steps are non-fatal (`... || echo "::warning::..."`), so a step that
    calls a module or a subcommand which no longer exists does not fail the
    run: it prints one warning a day and its work silently stops. Removing
    code is the moment this happens, so the removal has to fail a test.
    """

    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text(encoding="utf-8")

    def test_every_module_the_workflow_runs_exists(self):
        modules = set(re.findall(r"python3 -m (congress\.\w+)", self.text))
        self.assertIn("congress.daily_report", modules)   # the pattern works
        for mod in sorted(modules):
            self.assertIsNotNone(
                importlib.util.find_spec(mod),
                f"the workflow runs `python3 -m {mod}`, which does not exist")

    def test_every_subcommand_the_workflow_runs_is_registered(self):
        used = set(re.findall(r"python3 -m congress ([a-z][a-z-]*)", self.text))
        self.assertIn("fetch", used)                      # the pattern works
        sub = next(a for a in cli.build_parser()._actions
                   if isinstance(a, argparse._SubParsersAction))
        for name in sorted(used):
            self.assertIn(
                name, sub.choices,
                f"the workflow runs `python3 -m congress {name}`, "
                "which is not a registered command")

    def test_every_suite_the_workflow_runs_has_files(self):
        # unittest discovers nothing and still exits 0, so a renamed file
        # would switch the generated-data checks off in silence.
        here = Path(__file__).parent
        patterns = re.findall(r"unittest discover -s tests/congress -p '([^']+)'",
                              self.text)
        self.assertEqual(patterns, ["test_*.py", "check_*.py"])
        for pattern in patterns:
            self.assertTrue(list(here.glob(pattern)), pattern)

    def test_the_gate_reads_no_generated_page(self):
        # The gate runs before the refresh. A rule it checks against
        # yesterday's pages locks the pipeline when a page breaks it, because
        # only a run can rewrite the page. Such a rule goes in check_*.py.
        reads = re.compile(r'"src"\s*/\s*"data"')
        guilty = [f.name for f in sorted(Path(__file__).parent.glob("test_*.py"))
                  if reads.search(f.read_text(encoding="utf-8"))]
        self.assertEqual(guilty, [])


class TestWarmPricesWorkflow(unittest.TestCase):
    """The night workflow and the daily one meet only through a cache entry.

    Nothing fails when they stop agreeing: the daily run finds no entry, and
    waits for the price source again.
    """

    def test_the_two_workflows_agree(self):
        night = (WORKFLOW.parent / "warm-prices.yml").read_text(encoding="utf-8")
        daily = WORKFLOW.read_text(encoding="utf-8")
        folder = "/tmp/price-histories"
        for text in (night, daily):
            self.assertIn(f"PRICE_CACHE_DIR: {folder}\n", text)
            self.assertIn(f"path: {folder}\n", text)
            # One API key, one limit: never both at once.
            self.assertIn("concurrency:\n  group: congress-trades\n"
                          "  cancel-in-progress: false\n", text)
        self.assertIn("actions/cache/save@", night)
        self.assertIn("key: price-histories-${{", night)
        self.assertIn("restore-keys: price-histories-\n", daily)
        # The Pi's script sends `scheduled`; GitHub refuses an unknown input.
        self.assertRegex(night, r"inputs:\n      scheduled:")
        self.assertIn("python3 -m congress warm-prices", night)


def refresh_scripts() -> dict[str, str]:
    """Every ``run`` script of the refresh job, by step name."""
    job = WORKFLOW.read_text(encoding="utf-8").split("\n  refresh:\n")[1]
    out = {}
    for step in re.split(r"\n      - ", job)[1:]:
        name = re.match(r"name: (.+)", step)
        run = re.search(r"\n        run: (?:\|\n((?:          .*\n|\n)+)|(.+))", step + "\n")
        if name and run:
            out[name[1]] = textwrap.dedent(run[1] or run[2])
    return out


class TestOptionalCommands(unittest.TestCase):
    """Runs the real step scripts with every command failing.

    An optional command must not stop the run, and must not fail unseen. Both
    rules were once broken in silence: the steps piped into ``tee`` in
    GitHub's default shell, which has no pipefail, so the exit code was tee's
    and no warning could print.
    """

    REPORT = "Turn the run red if an optional command failed"

    def setUp(self):
        self._d = TemporaryDirectory()
        self.addCleanup(self._d.cleanup)
        self.dir = Path(self._d.name)
        (self.dir / "scripts").mkdir()
        shutil.copy2(REPO_ROOT / "scripts" / "optional.sh", self.dir / "scripts")
        (self.dir / "bin").mkdir()
        self.stub("pip", "exit 0")
        for name in ("python3", "node", "npm"):
            self.stub(name, f"echo {name} >> '{self.dir}/failed'; "
                            f"echo 'OSError: {name} is 100% down'; exit 1")
        self.stub("git", "exit 0")
        # Set here, or a test inside the Action would write to the real ones.
        self.env = {**os.environ, "RUNNER_TEMP": str(self.dir),
                    "GITHUB_STEP_SUMMARY": str(self.dir / "summary.md"),
                    "PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}"}

    def stub(self, name: str, body: str) -> None:
        path = self.dir / "bin" / name
        path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        path.chmod(0o755)

    def run_script(self, script: str) -> tuple[int, str]:
        # The flags GitHub uses: with `shell: bash` in the defaults, without it.
        strict = re.search(r"^defaults:\n  run:\n    shell: bash$",
                           WORKFLOW.read_text(encoding="utf-8"), re.M)
        step = self.dir / "step.sh"
        step.write_text(re.sub(r"\$\{\{.*?\}\}", "", script), encoding="utf-8")
        r = subprocess.run(
            ["bash", "--noprofile", "--norc", "-e",
             *(["-o", "pipefail"] if strict else []), str(step)],
            cwd=self.dir, capture_output=True, text=True, env=self.env)
        return r.returncode, r.stdout + r.stderr

    def reason(self, output: str, code: int = 1) -> str:
        """The reason optional.sh gives for a command that prints this."""
        (self.dir / "output").write_text(output, encoding="utf-8")
        self.stub("boom", f"cat '{self.dir}/output'; exit {code}")
        _, out = self.run_script('scripts/optional.sh "x failed" boom')
        return re.findall(r"^::warning::.*? Why: (.*)$", out, re.M)[-1]

    def test_every_optional_step_carries_on_and_the_run_ends_red(self):
        steps = {n: s for n, s in refresh_scripts().items() if "non-fatal" in n}
        self.assertGreater(len(steps), 8)               # the parser works
        for name, script in steps.items():
            with self.subTest(step=name):
                (self.dir / "failed").unlink(missing_ok=True)
                code, out = self.run_script(script)
                self.assertEqual(code, 0, f"an optional step stopped the run\n{out}")
                failed = (self.dir / "failed").read_text().split()
                self.assertEqual(out.count("::warning::"), len(failed),
                                 f"a command failed without a warning\n{out}")
        commands = sum(s.count("scripts/optional.sh") for s in steps.values())
        code, out = self.run_script(refresh_scripts()[self.REPORT])
        self.assertEqual(code, 1)
        errors = re.findall(r"^::error::(.*)$", out, re.M)
        self.assertEqual(len(errors), commands)
        for line in errors:                             # when, what and why
            self.assertRegex(line, r"^\d\d \w{3}, \d\d:\d\d UTC: \w.*\. "
                                   r"Why: OSError: \w+ is 100%25 down$")
        summary = (self.dir / "summary.md").read_text(encoding="utf-8")
        self.assertEqual(summary.count("\n**Why:** OSError"), commands)
        self.assertIn("python3 -m congress holdings", summary)

    def test_a_good_run_stays_green(self):
        for name in ("python3", "node", "npm"):
            self.stub(name, "echo fine")
        for script in refresh_scripts().values():
            if "optional.sh" in script:
                code, out = self.run_script(script)
                self.assertEqual((code, out.count("::")), (0, 0), out)
        self.assertFalse((self.dir / "summary.md").exists())

    def test_the_last_step_reports_even_after_a_hard_failure(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(list(refresh_scripts())[-1], self.REPORT)
        self.assertRegex(text, re.escape(self.REPORT)
                         + r"\n        if: \$\{\{ !cancelled\(\) \}\}\n")

    def test_the_first_step_needs_the_tests_and_the_packages(self):
        # Three commands at once: a background failure is lost unless the
        # step waits for each one by its process id.
        script = refresh_scripts()["Offline tests and dependencies"]
        for broken, stops in (("python3", True), ("pip", True), ("npm", False),
                              (None, False)):
            for name in ("python3", "pip", "npm"):
                self.stub(name, "sleep 0.2; exit 1" if name == broken else "exit 0")
            with self.subTest(broken=broken):
                code, out = self.run_script(script)
                self.assertEqual(code != 0, stops, out)
                self.assertEqual("npm ci failed" in out, broken == "npm")

    def test_the_fetch_step_stops_the_run(self):
        code, _ = self.run_script(refresh_scripts()["Fetch new filings"])
        self.assertNotEqual(code, 0)

    def test_the_reason_is_the_line_that_states_one(self):
        # A crash: the exception, not the frames above it.
        self.assertEqual(self.reason(
            "wrote 3 files\nTraceback (most recent call last):\n"
            '  File "x.py", line 3, in <module>\n'
            "requests.exceptions.ConnectionError: no route to host\n"),
            "requests.exceptions.ConnectionError: no route to host")
        # Our own warning, even when ordinary lines follow it.
        self.assertEqual(self.reason(
            "::warning::Buttondown broadcast failed: HTTP 500\n"
            "report delivered (12 disclosures)\n"),
            "Buttondown broadcast failed: HTTP 500")
        # npm ends with the path of its log; node ends with its version.
        self.assertEqual(self.reason(
            "npm error code ENOTFOUND\nnpm error network request failed\n"
            "npm error A complete log of this run can be found in: /x.log\n"),
            "npm error network request failed")
        self.assertEqual(self.reason(
            "Error: no #card element in og_template.html\n    at file:///x.mjs:1\n"
            "\nNode.js v20.1.0\n"), "Error: no #card element in og_template.html")
        self.assertEqual(self.reason(
            "### Social drafts (LIVE)\n- ❌ house:1: TypefullyError: HTTP 422\n"
            "- done: 0 drafted, 1 failed, 0 deferred\n"),
            "- ❌ house:1: TypefullyError: HTTP 422")
        # Nothing that looks like a reason: the last line. Nothing at all: say so.
        self.assertEqual(self.reason("indexnow: submitted 130 URLs → HTTP 429\n\n"),
                         "indexnow: submitted 130 URLs → HTTP 429")
        self.assertEqual(self.reason("", code=137), "no output")


if __name__ == "__main__":
    unittest.main()
