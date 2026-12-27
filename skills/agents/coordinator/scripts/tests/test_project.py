"""project.py on a project.md shaped like a real coordinator's: blank lines between some
decisions, a Result section, notes under the Workers table, and a learning that runs
into the Listening heading. Each edit changes only its own lines, and a phase end resets
only the phase's sections.
Run: python3 -m unittest discover -s skills/agents/coordinator/scripts/tests"""
import contextlib, html, io, json, os, pathlib, re, subprocess, sys, tempfile, unittest, unittest.mock
from datetime import date, datetime, timedelta

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "project.py"
TODAY = date.today().isoformat()
sys.path.insert(0, str(SCRIPT.parent))
import project as p  # noqa: E402
import project_queue as q  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_tick import FAKE_GH, FAKE_T3, thread  # noqa: E402

PROJECT = """# ◆ audit

Coordinator: <t3-thread://v2/e/c> · Checkout: ~/skills

## Goal

Audit the suite.
Plan: ~/plan.md
Proof: five reports.
Follow-ups: none

## Result (interim, 2026-10-30)

Shipped: #149.

## Decisions

- 2026-10-29 · coordinator: pilot is teammate-reviews.

- 2026-10-30 · the user: "a" to "merge #202" → merged 31ddd00.

## Workers

| Worker | Proof | Thread | Branch or PR | State | Waits on | Last side effect |
|---|---|---|---|---|---|---|
| review (pilot) | a ranked report | <t3-thread://v2/e/r> · task t1 | — | done | — | report written |
| review-quality | — | <t3-thread://v2/e/q> · task t2 | — | running (slot 1) | — | launched |

Proofs:
- review: a ranked report.

## Learnings

- 2026-10-29 · review: comment substance is good.
Follow-ups from r3: delete the transition hooks.
## Listening

- Heartbeat: scheduled-task:hb
- Reminder: scheduled-task:ci (20:00, one-time)
- Watches: none
"""


class Fixture:
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = pathlib.Path(temporary.name) / "audit"  # one level down, so priority.md is this test's own
        self.dir.mkdir()
        (self.dir / "project.md").write_text(PROJECT)

    def project(self, *args, code=0, stdin=None):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.dir), *args], capture_output=True, text=True,
                                input=stdin)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def text(self):
        return (self.dir / "project.md").read_text()



class Project(Fixture, unittest.TestCase):
    def test_a_decision_goes_after_the_last_one(self):
        self.project("decide", "R5 asked: may a verifier record without a checkout? → a · source: the user: \"a\"")
        self.assertEqual(self.text(), PROJECT.replace(
            "merged 31ddd00.\n", f"merged 31ddd00.\n- {TODAY} · R5 asked: may a verifier record without a checkout?"
                                 " → a · source: the user: \"a\"\n"))

    def test_a_learning_from_stdin_keeps_a_blank_line_before_listening(self):
        self.project("learn", "-", stdin="r5: `a | b` names verify-work/SKILL.md\nand wraps\n")
        self.assertEqual(self.text(), PROJECT.replace(
            "transition hooks.\n## Listening",
            f"transition hooks.\n- {TODAY} · r5: `a | b` names verify-work/SKILL.md\n  and wraps\n\n## Listening"))

    def test_a_worker_row_changes_only_the_named_columns(self):
        self.project("worker", "review-quality", "--state", "done: #12 MERGED", "--last", "merged a1b2c3d, 15:40")
        self.assertEqual(self.text(), PROJECT.replace(
            "| running (slot 1) | — | launched |", "| done: #12 MERGED | — | merged a1b2c3d, 15:40 |"))
        self.project("worker", "review", "--waits", "the user's go | merge")  # matches `review (pilot)`
        self.assertIn("| review (pilot) | a ranked report | <t3-thread://v2/e/r> · task t1 | — | done | the user's go \\| merge |",
                      self.text())

    def test_a_new_row_without_a_state_is_refused_as_a_likely_typo(self):
        result = self.project("worker", "review-qualty", "--last", "pushed abc", code=1)
        self.assertEqual(result.stderr, "no Workers row matches 'review-qualty': a new row needs --state\n")
        self.assertEqual(self.text(), PROJECT)

    def test_a_worker_name_with_a_pipe_is_refused_so_its_row_stays_editable(self):
        result = self.project("worker", "api (pilot | checks)", "--state", "queued", code=1)
        self.assertEqual(result.stderr, "a worker name holds no |: 'api (pilot | checks)'\n")
        self.assertEqual(self.text(), PROJECT)

    def test_an_edit_keeps_the_files_mode(self):
        (self.dir / "project.md").chmod(0o644)
        self.project("decide", "x")
        self.assertEqual((self.dir / "project.md").stat().st_mode & 0o777, 0o644)

    def test_a_new_worker_row_goes_under_the_table(self):
        self.project("worker", "r5", "--proof", "#14 MERGED", "--thread", "<t3-thread://v2/e/5> · task t5",
                     "--state", "queued", "--waits", "slot")
        self.assertIn("| launched |\n| r5 | #14 MERGED | <t3-thread://v2/e/5> · task t5 | — | queued | slot | — |\n\nProofs:",
                      self.text())

    def test_a_state_outside_the_vocabulary_is_refused(self):
        for state in ["blocked", "in progress", "doneish", "replaced by"]:
            with self.subTest(state=state):
                result = self.project("worker", "review", "--state", state, code=1)
                self.assertIn("doesn't start with one of: queued, overdue", result.stderr)
        self.assertEqual(self.text(), PROJECT)
        for state in ["replaced by r5", "waiting (no slot), retry 1", "absorbed into r4"]:
            self.project("worker", "review", "--state", state)

    def test_a_row_short_of_a_cell_is_refused(self):
        short = PROJECT.replace("| running (slot 1) | — | launched |", "| running (slot 1) | launched |")
        (self.dir / "project.md").write_text(short)
        result = self.project("worker", "review-quality", "--last", "pushed abc", code=1)
        self.assertEqual(result.stderr, "the 'review-quality' row has 6 cells and the header 7: fix it by hand\n")
        self.assertEqual(self.text(), short)

    def test_an_issue_on_a_table_without_the_column_adds_it_and_keeps_every_other_cell(self):
        self.project("worker", "review-quality", "--issue", "[DEV-1](https://linear.app/a/issue/DEV-1)")
        added = PROJECT.replace("| Last side effect |\n|---|---|---|---|---|---|---|\n",
                                "| Last side effect | Issue |\n|---|---|---|---|---|---|---|---|\n") \
            .replace("| report written |\n", "| report written |  |\n") \
            .replace("| launched |\n", "| launched | [DEV-1](https://linear.app/a/issue/DEV-1) |\n")
        self.assertEqual(self.text(), added)
        self.project("worker", "review", "--issue", "DEV-2, DEV-3")  # the column exists now
        self.assertEqual(self.text(), added.replace("| report written |  |", "| report written | DEV-2, DEV-3 |"))
        self.project("worker", "r5", "--state", "queued")
        self.assertIn("| r5 | — | — | — | queued | — | — | — |\n", self.text())

    def test_listen_replaces_its_line_or_adds_one(self):
        self.project("listen", "Watches", "#1 (owner a)\n#2 (owner b)", code=1)
        self.project("listen", "Heartbeat", "none")
        self.project("listen", "Startup", "scheduled-task:st")
        self.assertEqual(self.text(), PROJECT.replace("- Heartbeat: scheduled-task:hb", "- Heartbeat: none")
                         .replace("- Watches: none\n", "- Watches: none\n- Startup: scheduled-task:st\n"))

    def test_init_writes_a_skeleton_the_edits_work_on(self):
        init = ["init", "--project", "p", "--coordinator", "<t3-thread://v2/e/c>", "--checkout", "~/p",
                "--goal", "Ship it.", "--proof", "a merged PR"]
        self.project(*init, code=1)  # it never overwrites
        self.assertEqual(self.text(), PROJECT)
        self.dir = self.dir / "new" / "p"  # a first start names a folder that doesn't exist yet
        self.project(*init)
        self.project("decide", "first")
        self.project("learn", "first")
        self.project("worker", "a", "--state", "running")
        text = self.text()
        self.assertTrue(text.startswith("# ◆ p\n\nCoordinator: <t3-thread://v2/e/c> · Checkout: ~/p\n\n## Goal\n\nShip it.\nProof: a merged PR\n"))
        self.assertIn(f"## Decisions\n\n- {TODAY} · first\n\n## Workers", text)
        self.assertIn("|---|---|---|---|---|---|---|\n| a | — | — | — | running | — | — |\n\n## Learnings", text)
        self.assertIn(f"## Learnings\n\n- {TODAY} · first\n\n## Listening\n\n- Heartbeat: none\n", text)
        self.assertIn("Follow-ups: none\n\n## Queue\n\nNext id: 1\n\n| # | Kind | Name | From | Since |\n"
                      "|---|---|---|---|---|\n\n## Decisions", text)
        self.assertEqual(self.project("queue", "show").stdout, "Nothing waits on the user.\n")


EXPORT = "export-v2 <t3-thread://v2/e/8f>"
CARD = ("--card", "Keep the v1 export?")


class OpenWork(unittest.TestCase):
    """`worker` writes that hid an open PR from the tick, replayed from an upstream coordinator's
    Dec 1, 2026 commands with names changed: a draft marked done while it waited on a review no
    one was asked for, and a ready PR marked done while it waited on approval."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name)
        (self.root / "bin").mkdir()
        (self.root / "bin" / "gh").write_text(FAKE_GH)
        (self.root / "bin" / "gh").chmod(0o755)
        checkout = self.root / "app"
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        subprocess.run(["git", "-C", str(checkout), "remote", "add", "origin", "git@github.com:acme/app.git"], check=True)
        (self.root / "project.md").write_text(PROJECT.replace("Checkout: ~/skills", f"Checkout: {checkout}").replace(
            "| review-quality | — | <t3-thread://v2/e/q> · task t2 | — | running (slot 1) | — | launched |",
            "| fix-picks | — | <t3-thread://v2/e/f> | acme/kit, local branch | running | none | launched |\n"
            "| narrow-paths | — | <t3-thread://v2/e/n> | #64 narrow-paths | running | none | launched |"))
        self.prs = {"acme/kit#183": {"state": "OPEN", "isDraft": True}, "acme/app#64": {"state": "OPEN", "isDraft": False}}

    def worker(self, *args, code=0):
        (self.root / "prs.json").write_text(json.dumps(self.prs))
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root), "worker", *args], capture_output=True,
                                text=True, env={**os.environ, "FAKE": str(self.root),
                                                "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}"})
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stderr

    def test_refuses_done_on_a_row_whose_pr_is_open(self):
        before = (self.root / "project.md").read_text()
        said = self.worker("fix-picks", "--pr", "acme/kit#183 card-check-unpickable-keys", "--state", "done",
                           "--waits", "the maintainer's review of draft #183", code=1)
        self.assertIn("acme/kit#183 is still open, so 'fix-picks' isn't done: the tick reads a PR only on an open row", said)
        said = self.worker("narrow-paths", "--state", "done", "--waits", "a code-owner approval on #64", code=1)
        self.assertIn("acme/app#64 is still open, so 'narrow-paths' isn't done", said)
        self.assertEqual((self.root / "project.md").read_text(), before)
        self.worker("narrow-paths", "--state", "waiting", "--waits", "a code-owner approval on #64")  # a ready PR
        self.prs["acme/app#64"]["state"] = "MERGED"
        self.worker("narrow-paths", "--state", "done", "--waits", "none")
        # Dec 3, 2026, upstream: a review row lists the teammate's PR it reviewed, which stays open after the review.
        self.prs["acme/kit#183"]["author"] = {"login": "teammate"}
        self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "done", "--waits", "none")
        self.worker("fix-picks", "--state", "waiting", "--waits", "the maintainer's review of draft #183")

    def test_reads_a_run_on_the_row_in_its_own_repo(self):
        # `acme/kit#186 · #189` names acme/kit#189, as the tick reads it, not the checkout's #189.
        self.prs["acme/kit#186"] = {"state": "MERGED", "isDraft": False}
        self.prs["acme/kit#189"] = {"state": "OPEN", "isDraft": False}
        said = self.worker("fix-picks", "--pr", "acme/kit#186 · #189", "--state", "done", code=1)
        self.assertIn("acme/kit#189 is still open, so 'fix-picks' isn't done", said)
        self.prs["acme/kit#12"] = self.prs["acme/kit#64"] = {"state": "MERGED", "isDraft": False}
        said = self.worker("fix-picks", "--pr", "acme/kit#12 - 15 · #64", "--state", "done", code=1)  # `#12 - 15` is no range
        self.assertIn("acme/app#64 is still open", said)

    def test_refuses_a_review_wait_on_a_draft(self):
        said = self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting",
                           "--waits", "the maintainer's review of draft #183", code=1)
        self.assertIn("acme/kit#183 is a draft with no reviewer requested, so nobody is asked for that review: queue "
                      "the call", said)
        self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting",
                    "--waits", "/review-loop, then the user's go to mark it ready")
        self.prs["acme/kit#183"]["isDraft"] = False
        self.worker("fix-picks", "--waits", "the maintainer's review, requested 17:47 CET")

    def test_judges_the_row_it_writes_by_any_name_and_after_any_column(self):
        self.prs["acme/app#12"] = {"state": "OPEN", "isDraft": True}
        said = self.worker("review (pilot)", "--pr", "#12", code=1)  # done already, now with an open PR
        self.assertIn("acme/app#12 is still open, so 'review (pilot)' isn't done", said)
        self.worker("review", "--state", "waiting", "--waits", "the maintainer's review")  # no PR on the row yet
        said = self.worker("review", "--pr", "#12", code=1)
        self.assertIn("acme/app#12 is a draft", said)

    def test_a_review_wait_holds_only_for_the_pr_it_names(self):
        self.prs["acme/app#13"] = {"state": "OPEN", "isDraft": True}
        self.worker("narrow-paths", "--pr", "#64 · #13", "--state", "waiting",
                    "--waits", "#64 ← code-owner review; #13 ← sandbox tests")
        said = self.worker("narrow-paths", "--waits", "#13 ← the maintainer's review", code=1)
        self.assertIn("acme/app#13 is a draft", said)

    def test_a_wait_that_names_no_review_of_the_draft_passes(self):
        for waits in ("review-loop's reviewer", "the user's approval to mark it ready", "preview deployment",
                      "Codex review round 2, then verify-work's verdict", "the user's approval to mark acme/kit#183 ready",
                      "waiting for review-loop review round 2", "/review-loop (counterpart review)",
                      "counterpart review round 2", "thermo-nuclear review round 2", "code-review findings"):
            with self.subTest(waits):
                self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting", "--waits", waits)

    def test_a_review_wait_in_any_form_is_refused_on_a_draft(self):
        for waits in ("ready for the maintainer's review", "waiting to be reviewed by the maintainer",
                      "web acme/kit#183 ← the maintainer's review",  # an arrow with no PR before it is free text
                      "the maintainer review of draft #183", "a reviewer", "a human reviewer", "an approving review",
                      "the maintainer re-review", "the maintainer’s review", "Frankie re-review at 6cc256b",
                      "review-loop, then the maintainer's review", "review-loop then maintainer review",
                      "review-loop then review by the maintainer", "review-loop and reviewers", "code-review then reviewers",
                      "review-loop's maintainer review", "/review-loop's code review by the maintainer"):
            with self.subTest(waits):
                said = self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting", "--waits", waits, code=1)
                self.assertIn("acme/kit#183 is a draft", said)

    def test_a_blocker_pr_is_no_review_whatever_its_repo_is_called(self):
        self.prs["acme/app#12"] = {"state": "OPEN", "isDraft": True}
        self.worker("narrow-paths", "--pr", "#12", "--state", "waiting", "--waits", "#12 ← acme/code-review#5")

    def test_a_review_wait_passes_on_a_draft_whose_reviewer_was_requested(self):
        # Dec 2, 2026, upstream: the user asked for a teammate's review on three drafts, and their rows wait on it.
        self.prs["acme/kit#183"]["reviewRequests"] = [{"login": "teammate"}]
        self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting",
                    "--waits", "the maintainer's re-review (re-requested 2026-12-01)")

    def test_only_a_review_someone_else_gives_counts_as_a_review_wait(self):
        # Real waits written on drafts with no reviewer requested, none of them a review of the PR.
        for waits in ("after review-loop + ready + request: the coordinator sends the approved reply in the thread",
                      "the user: plan approval (queue 5) since 2026-12-01", "the user: approve 3 replies",
                      "the user: push #6504 dismissing both approvals (queue 12)",
                      "build slot; after review-list (DEV-4227) since both edit the inbox",
                      "restack onto develop: a modify/delete conflict on bot-review-label.yml",
                      "the user's approval of the close drafts", "user call: approve plan + 14 additions",
                      "user call: push 2 tests (dismisses the maintainer's approval) or merge a520f47"):
            with self.subTest(waits):
                self.worker("fix-picks", "--pr", "acme/kit#183", "--state", "waiting", "--waits", waits)

    def test_passes_what_it_cant_read_and_writes_that_set_neither(self):
        self.worker("fix-picks", "--pr", "acme/kit#999", "--state", "done")  # gh can't read it
        self.worker("narrow-paths", "--last", "pushed 1a761bd")  # a row stands until its PR, state, or wait changes
        self.worker("narrow-paths", "--state", "running", "--waits", "Codex review round 2")


class Queue(Fixture, unittest.TestCase):
    def test_add_on_a_project_from_before_the_queue_starts_it_above_decisions(self):
        self.assertEqual(self.project("queue", "show").stdout,
                         "No Queue yet: queue every call still open with `queue add`.\n")
        self.project("queue", "add", *CARD, "call", "keep the v1 export", "--from", EXPORT)
        self.assertIn("Follow-ups: none\n\n## Result (interim, 2026-10-30)\n\nShipped: #149.\n\n## Queue\n\n"
                      "Next id: 2\n\n| # | Kind | Name | From | Since |\n|---|---|---|---|---|\n"
                      f"| 1 | call | keep the v1 export | {EXPORT} | ", self.text())
        self.assertTrue(self.text().endswith(PROJECT[PROJECT.index("## Decisions"):]))

    def test_items_come_stuck_runs_then_calls_then_do_items_oldest_first(self):
        for kind, name in [("do", "approve the deploy"), ("call", "keep the v1 export"),
                           ("stuck", "review-quality stalled"), ("call", "drop the beta flag")]:
            self.project("queue", "add", *CARD, kind, name)
        shown = self.project("queue", "show").stdout.split("\n")
        self.assertEqual([line.split(" · since ")[0] for line in shown[:5]], [
            "1 of 4 need you · review-quality stalled · coordinator",
            "  3 stuck · review-quality stalled · coordinator",
            "  2 call · keep the v1 export · coordinator",
            "  4 call · drop the beta flag · coordinator",
            "  1 do · approve the deploy · coordinator"])
        self.assertTrue(shown[1].startswith(f"  3 stuck · review-quality stalled · coordinator · since {TODAY} "))

    def test_done_records_the_answer_and_no_id_comes_back(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export", "--from", EXPORT)
        out = self.project("queue", "done", "1", "--answer", "-", stdin="yes, one release · the user: 'a'\n").stdout
        self.assertEqual(out, "done 1: call · keep the v1 export\nNothing waits on the user.\n")
        self.assertIn(f"merged 31ddd00.\n- {TODAY} · {EXPORT} asked keep the v1 export → yes, one release · "
                      "the user: 'a'\n", self.text())
        self.assertIn("queued 2: do · pull the dotfiles", self.project("queue", "add", *CARD, "do", "pull the dotfiles").stdout)
        self.assertIn("Next id: 3", self.text())
        self.project("queue", "done", "2", "--answer", "pulled · the user: 'done\r## Workers'")
        self.assertIn("the user: 'done\n  ## Workers'", self.text())
        self.assertEqual(self.text().count("\n## Workers"), 1)

    def test_done_opens_on_the_answered_item_and_marks_the_next_cards_strip(self):
        # Dec 3, 2026: a user answered one scope card, got a card on another subject whose
        # headline opened on the first, and asked which one it was about.
        self.project("queue", "add", *CARD, "call", "invoice journal scope", "--from", EXPORT)
        self.project("queue", "add", *CARD, "call", "multi-currency export scope")
        out = self.project("queue", "done", "1", "--answer", "keep it narrow · the user: 'a'").stdout
        self.assertTrue(out.startswith("done 1: call · invoice journal scope\n✅ **invoice journal scope**: \n"
                                       "multi-currency export scope 🟡 · 1 of 1 need you · coordinator\n"), out)
        self.assertTrue(self.project("queue", "show").stdout.startswith("1 of 1 need you · multi-currency export scope"),
                        "show, with nothing just answered, keeps the plain strip")
        out = self.project("queue", "done", "2", "--answer", "drop it · the user: 'b'").stdout
        self.assertEqual(out, "done 2: call · multi-currency export scope\nNothing waits on the user.\n",
                         "the queue's last item leaves no confirmation line and no strip")

    def test_the_confirmation_keeps_a_names_stars_inside_the_bold(self):
        self.project("queue", "add", *CARD, "call", "**AB** export")
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        self.assertIn("\n✅ **\\*\\*AB\\*\\* export**: \nkeep the v1 export 🟡 · 1 of 1 need you",
                      self.project("queue", "done", "1", "--answer", "a · the user: 'a'").stdout)

    def test_a_pipe_in_a_name_round_trips(self):
        self.project("queue", "add", *CARD, "call", "keep a | b", "--from", "x|y")
        self.assertIn("| 1 | call | keep a \\| b | x\\|y |", self.text())
        self.assertTrue(self.project("queue", "show").stdout.startswith("1 of 1 need you · keep a | b · x|y\n"))

    def test_a_refused_queue_edit_leaves_the_file_untouched(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        before = self.text()
        for args, code in [(["done", "7", "--answer", "a"], 1), (["done", "1", "--answer", "  "], 1),
                           (["add", *CARD, "call", "two\nlines"], 1), (["add", "call", "keep it", "--card", " "], 1),
                           (["add", "call", "keep it"], 2), (["add", *CARD, "blocked", "keep it"], 2)]:
            with self.subTest(args=args):
                self.project("queue", *args, code=code)
                self.assertEqual(self.text(), before)

    def test_a_phase_keeps_the_open_queue(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        queue = self.text()[self.text().index("## Queue"):self.text().index("## Decisions")]
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertIn(queue, self.text())


FINGERPRINT = re.compile(r" · fingerprint ([0-9a-f]{12})$", re.M)


class Cards(Fixture, unittest.TestCase):
    def card(self, ident):
        return (self.dir / "cards" / f"{ident}.md").read_text()

    def fingerprint(self, out):
        return FINGERPRINT.search(out)[1]

    def test_add_writes_the_card_and_prints_its_fingerprint(self):
        card = "**Keep the v1 export?**\n\na. Yes, for one release\nb. No, drop it"
        out = self.project("queue", "add", "call", "keep the v1 export", "--from", EXPORT, "--card", card).stdout
        self.assertEqual(self.card(1), card + "\n")
        self.assertTrue(out.startswith("queued 1: call · keep the v1 export · fingerprint "), out)
        self.project("queue", "add", "do", "pull the dotfiles", "--card", "-", stdin="1. Run `mise dot pull`.\n")
        self.assertEqual(self.card(2), "1. Run `mise dot pull`.\n")

    def test_the_same_ask_has_the_same_fingerprint_and_any_change_makes_a_new_one(self):
        first = self.fingerprint(self.project("queue", "add", *CARD, "call", "keep the v1 export").stdout)
        self.assertEqual(self.fingerprint(self.project("queue", "card", "1", CARD[1]).stdout), first)
        revised = self.fingerprint(self.project("queue", "card", "1", "Keep the v1 export for two releases?").stdout)
        self.assertNotEqual(revised, first)
        self.assertEqual(self.card(1), "Keep the v1 export for two releases?\n")
        self.project("queue", "batch", "post", "1")
        self.project("queue", "done", f"1@{revised}", "--answer", "a", code=1)

    def test_card_refuses_an_item_that_is_not_open(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        self.project("queue", "done", "1", "--answer", "yes · the user: 'a'")
        before = self.text()
        self.assertIn("no open Queue item 1", self.project("queue", "card", "1", "again?", code=1).stderr)
        self.assertEqual((self.text(), (self.dir / "cards" / "1.md").exists()), (before, False))

    def test_done_if_an_older_fingerprint_refuses_and_keeps_the_item(self):
        old = self.fingerprint(self.project("queue", "add", *CARD, "call", "keep the v1 export").stdout)
        new = self.fingerprint(self.project("queue", "card", "1", "Keep it with the new columns?").stdout)
        before = self.text()
        refused = self.project("queue", "done", f"1@{old}", "--answer", "yes · the user: 'a'", code=1).stderr
        self.assertIn(new, refused)
        self.assertEqual((self.text(), self.card(1)), (before, "Keep it with the new columns?\n"))

    def test_done_if_refuses_an_empty_or_malformed_fingerprint(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        before = self.text()
        for bad in ("", "abc"):
            refused = self.project("queue", "done", f"1@{bad}", "--answer", "yes · the user: 'a'", code=1).stderr
            self.assertIn("queue done takes <id> or <id>@<fingerprint>", refused)
        self.assertEqual((self.text(), self.card(1)), (before, CARD[1] + "\n"))

    def test_done_takes_a_stacks_layers_off_together_or_none_of_them(self):
        lower, upper = (self.fingerprint(self.project("queue", "add", *CARD, "call", f"merge layer {n}",
                                                      "--batch", "merge:export").stdout) for n in (1, 2))
        self.project("queue", "card", "2", "Merge the revised layer 2?")
        before = self.text()
        refused = self.project("queue", "done", f"1@{lower}", f"2@{upper}", "--answer", "merge both · the user: 'a'",
                               code=1).stderr
        self.assertIn("item 2 changed", refused)
        self.assertEqual(self.text(), before, "the unchanged layer stays too")
        now = self.fingerprint(self.project("queue", "card", "2", "Merge the revised layer 2?").stdout)
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        out = self.project("queue", "done", f"2@{now}", f"1@{lower}", "--answer", "merge both · the user: 'a'").stdout
        self.assertTrue(out.startswith("done 2: call · merge layer 2\ndone 1: call · merge layer 1\n"
                                       "✅ **merge layer 2**, **merge layer 1**: \nkeep the v1 export 🟡"), out)
        self.assertEqual(sorted(path.name for path in (self.dir / "cards").iterdir()), ["3.md"])

    def test_queue_show_names_items_queued_before_cards_until_each_gets_one(self):
        for name in ("keep the v1 export", "drop the beta flag"):
            self.project("queue", "add", *CARD, "call", name)
        self.assertNotIn("no card", self.project("queue", "show").stdout)
        for ident in (1, 2):
            (self.dir / "cards" / f"{ident}.md").unlink()
        self.assertIn("no card for items 1, 2, so a later turn has only the name", self.project("queue", "show").stdout)
        self.project("queue", "card", "1", "Keep it?")
        self.assertIn("no card for item 2, so", self.project("queue", "show").stdout)

    def test_done_refuses_every_item_when_one_is_already_gone(self):
        first, second = (self.fingerprint(self.project("queue", "add", *CARD, "call", f"merge layer {n}").stdout)
                         for n in (1, 2))
        self.project("queue", "done", "2", "--answer", "yes · the user: 'a'")
        before = self.text()
        refused = self.project("queue", "done", f"1@{first}", f"2@{second}", "--answer", "a", code=1).stderr
        self.assertIn("no open Queue item 2", refused)
        self.assertEqual((self.text(), self.card(1)), (before, CARD[1] + "\n"))

    def test_a_batched_item_is_answered_by_the_fingerprint_batch_printed(self):
        alone = self.fingerprint(self.project("queue", "add", *CARD, "call", "merge layer 1").stdout)
        batched = self.fingerprint(self.project("queue", "batch", "merge:export", "1").stdout)
        self.assertIn("item 1 changed", self.project("queue", "done", f"1@{alone}", "--answer", "a", code=1).stderr)
        self.project("queue", "done", f"1@{batched}", "--answer", "a")

    def test_a_card_with_windows_line_endings_keeps_the_fingerprint_add_printed(self):
        out = self.project("queue", "add", "call", "keep the v1 export", "--card", "Keep it?\r\n\r\na. Yes\r\nb. No").stdout
        self.assertEqual(self.card(1), "Keep it?\n\na. Yes\nb. No\n")
        self.project("queue", "done", f"1@{self.fingerprint(out)}", "--answer", "yes · the user: 'a'")

    def test_done_if_the_current_fingerprint_removes_the_row_and_the_card(self):
        now = self.fingerprint(self.project("queue", "add", *CARD, "call", "keep the v1 export").stdout)
        out = self.project("queue", "done", f"1@{now}", "--answer", "yes · the user: 'a'").stdout
        self.assertEqual(out, "done 1: call · keep the v1 export\nNothing waits on the user.\n")
        self.assertIn("asked keep the v1 export → yes · the user: 'a'", self.text())
        self.assertFalse((self.dir / "cards" / "1.md").exists())

    @unittest.skipIf(os.geteuid() == 0, "root writes into a read-only folder")
    def test_a_card_that_cant_be_removed_still_reports_the_recorded_answer(self):
        now = self.fingerprint(self.project("queue", "add", *CARD, "call", "keep the v1 export").stdout)
        (self.dir / "cards").chmod(0o555)
        try:
            done = self.project("queue", "done", f"1@{now}", "--answer", "yes · the user: 'a'")
        finally:
            (self.dir / "cards").chmod(0o755)
        self.assertEqual(done.stdout, "done 1: call · keep the v1 export\nNothing waits on the user.\n")
        self.assertIn("card 1 stays in", done.stderr)
        self.assertIn("asked keep the v1 export → yes · the user: 'a'", self.text())

    def test_an_item_without_a_card_file_reads_as_none(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        self.project("queue", "add", *CARD, "call", "drop the beta flag")
        for ident in (1, 2):
            (self.dir / "cards" / f"{ident}.md").unlink()
        self.project("queue", "done", "1", "--answer", "yes · the user: 'a'")
        refused = self.project("queue", "done", "2@000000000000", "--answer", "a", code=1).stderr
        [none] = set(re.findall(r"\b[0-9a-f]{12}\b", refused)) - {"000000000000"}
        self.project("queue", "done", f"2@{none}", "--answer", "yes · the user: 'a'")
        self.assertNotIn("drop the beta flag |", self.text())

    def test_a_card_that_cant_be_written_queues_nothing(self):
        cards_is_a_file = self.dir / "cards"
        cards_is_a_file.touch()
        before = self.text()
        err = self.project("queue", "add", *CARD, "call", "keep the v1 export", code=1).stderr
        self.assertIn("card 1 can't be written", err)
        self.assertEqual(self.text(), before)
        cards_is_a_file.unlink()
        out = self.project("queue", "add", *CARD, "call", "keep the v1 export").stdout
        self.assertTrue(out.startswith("queued 1: "), out)
        self.assertEqual(self.card(1), CARD[1] + "\n")



NOW = datetime(2026, 11, 18, 14, 5)


def held(*terms, said=NOW):
    return q.Priority(said, "audit", datetime(2999, 1, 1), terms, "w")


def skeleton(*items):
    lines = p.SKELETON.format(project="p", coordinator="c", checkout="x", goal="g", proof="p").split("\n")
    for kind, name in items:
        q.queue_add(lines, kind, name, "coordinator", NOW)
    return lines


class Batch(Fixture, unittest.TestCase):
    """Calls of one batch waiting at the same moment go on one card, so one go answers them."""

    def test_add_with_a_batch_puts_the_batch_on_one_card(self):
        self.project("queue", "add", *CARD, "call", "keep the v1 export")
        for name in ("post the reply to Ana on #41", "re-request Ana on #42"):
            self.project("queue", "add", *CARD, "call", name, "--from", "rv", "--batch", "post")
        self.assertIn("| # | Kind | Name | From | Since | Batch |", self.text())
        self.assertIn("| 1 | call | keep the v1 export | coordinator |", self.text())
        out = self.project("queue", "done", "1", "--answer", "keep · the user: 'a'").stdout
        self.assertIn("\n✅ **keep the v1 export**: \n2 of 2 need you, on one card 🟡 · post · 2 post the reply to Ana "
                      "on #41; 3 re-request Ana on #42\n", out)
        self.assertIn("--batch takes one word",
                      self.project("queue", "add", *CARD, "call", "post it", "--batch", "post it", code=1).stderr)
        self.project("queue", "add", *CARD, "call", "approve #43", "--from", "rv")
        self.assertIn("batched 4: post · approve #43", self.project("queue", "batch", "post", "4").stdout)

    def test_the_first_batched_add_writes_the_column_and_keeps_every_row(self):
        lines = skeleton(("call", "keep the v1 export"))
        q.queue_add(lines, "call", "post the reply to Ana on #41", "rv41", NOW, batch="post")
        at = lines.index("| # | Kind | Name | From | Since | Batch |")
        self.assertEqual(lines[at:at + 4], [
            "| # | Kind | Name | From | Since | Batch |", "|---|---|---|---|---|---|",
            "| 1 | call | keep the v1 export | coordinator | 2026-11-18 14:05 |  |",
            "| 2 | call | post the reply to Ana on #41 | rv41 | 2026-11-18 14:05 | post |"])
        self.assertEqual([(item.id, item.batch) for item in q.queued(lines)], [(1, ""), (2, "post")])
        self.assertEqual(q.queue_done(lines, 1).name, "keep the v1 export")

    def test_the_top_item_shares_its_card_with_its_batch_alone(self):
        lines = skeleton(("call", "keep the v1 export"))
        for name, batch in [("post the reply to Ana on #41", "post"), ("merge #12 and #13", "merge:receipts"),
                            ("re-request Ana on #42", "post"), ("approve #43 with two comments", "post")]:
            q.queue_add(lines, "call", name, "rv", NOW, batch=batch)
        self.assertTrue(q.queue_show(q.queued(lines)).startswith("1 of 5 need you · keep the v1 export · coordinator\n"),
                        "an unbatched top item shows alone")
        q.queue_done(lines, 1)
        self.assertEqual(q.queue_show(q.queued(lines)).splitlines()[0],
                         "3 of 4 need you, on one card · post · 2 post the reply to Ana on #41; "
                         "4 re-request Ana on #42; 5 approve #43 with two comments")
        for ident in (2, 4, 5):
            q.queue_done(lines, ident)
        self.assertTrue(q.queue_show(q.queued(lines)).startswith("1 of 1 need you · merge #12 and #13 · rv\n"),
                        "a batch of one is a card of one")

    def test_a_card_stays_in_its_priority_band(self):
        lines = skeleton()
        q.queue_add(lines, "call", "priority: post to Ana on #41", "rv41", NOW, batch="post")
        q.queue_add(lines, "call", "priority: settle the export", "w", NOW)
        q.queue_add(lines, "call", "post to Bo on #42", "rv42", NOW, batch="post")
        q.queue_add(lines, "call", "priority: post to Ana on #43", "rv43", NOW, batch="post")
        ranked = q.queued(lines, held("priority:"), NOW)
        self.assertEqual([item.id for item in q.card(ranked)], [1, 4], "Bo's post waits behind the priority's call")
        self.assertEqual([item.id for item in q.card(q.queued(lines))], [1, 3, 4], "with no priority, one band")

    def test_a_merge_card_takes_its_whole_stack_past_the_priority(self):
        lines = skeleton()
        for n in (12, 13, 14):
            q.queue_add(lines, "call", f"merge #{n}", "w", NOW, batch="merge:receipts")
        q.queue_add(lines, "call", "post to Bo on #42", "rv42", NOW, batch="post")
        q.queue_add(lines, "call", "post to Ana on #43", "rv43", NOW, batch="post")
        ranked = q.queued(lines, held("#14", "#43"), NOW)
        self.assertEqual([item.id for item in q.card(ranked)], [3, 1, 2])
        for ident in (1, 2, 3):
            q.queue_done(lines, ident)
        self.assertEqual([item.id for item in q.card(q.queued(lines, held("#43"), NOW))], [5],
                         "any other batch keeps to its band")

    def test_open_items_join_a_batch_and_keep_their_ids(self):
        lines = skeleton(("call", "post to Ana on #41"), ("do", "pull the dotfiles"), ("call", "post to Ana on #42"))
        self.assertEqual([item.id for item in q.queue_batch(lines, "post", [1, 3])], [1, 3])
        self.assertTrue(q.queue_show(q.queued(lines)).startswith(
            "2 of 3 need you, on one card · post · 1 post to Ana on #41; 3 post to Ana on #42\n"))
        with self.assertRaisesRegex(q.ProjectError, "no open Queue item 9"):
            q.queue_batch(lines, "post", [9])

    def test_a_table_it_cant_read_stays_as_it_is(self):
        swapped = ["## Queue", "", "Next id: 2", "", "| # | Kind | Name | Since | From |", "|---|---|---|---|---|",
                   "| 1 | call | post Ana | 2026-11-18 14:05 | rv41 |", "", "## Listening", ""]
        bad_row = ["## Queue", "", "Next id: 2", "", "| # | Kind | Name | From | Since |", "|---|---|---|---|---|",
                   "| 1 | blocked | post Ana | rv | 2026-11-18 14:05 |", "", "## Listening", ""]
        for table, error in [(swapped, "the Queue table's header isn't"), (bad_row, "a Queue row it can't read")]:
            for change in (lambda lines: q.queue_batch(lines, "post", [1]),
                           lambda lines: q.queue_add(lines, "call", "post Bo", "rv", NOW, batch="post")):
                lines = list(table)
                with self.assertRaisesRegex(q.ProjectError, error):
                    change(lines)
                self.assertEqual(lines, table)

    def test_a_batch_is_one_word(self):
        lines = skeleton()
        for batch in ["post replies", "x" * 41, "post|merge"]:
            with self.assertRaisesRegex(q.ProjectError, "--batch takes one word"):
                q.queue_add(lines, "call", "post the reply", "rv", NOW, batch=batch)
        self.assertNotIn("Batch", " ".join(lines))


class PriorityLine(unittest.TestCase):
    """The user's priority, said in one project, orders every project's queue on the machine."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name)
        self.heard, self.other = self.root / "audit", self.root / "export"
        for folder in (self.heard, self.other):
            folder.mkdir()
            (folder / "project.md").write_text(PROJECT.replace("| running (slot 1) | — | launched |",
                                                               "| running (slot 1) | — | launched |\n"
                                                               "| docs | — | — | — | queued | Ana's fix | — |\n"
                                                               "| ana-fixes | — | — | #41 by ana | queued | slot | — |"))
        for kind, name, source in [("call", "keep the v1 export", "export-v2"),
                                   ("call", "post the reply to Ana on #41", "rv41"),
                                   ("call", "approve #410 for Ben", "rv410")]:
            self.run_in(self.other, "queue", "add", *CARD, kind, name, "--from", source)

    def run_in(self, folder, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), str(folder), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def order(self):
        return [line.split()[0] for line in self.run_in(self.other, "queue", "show").stdout.splitlines()
                if line.startswith("  ")]

    def test_one_project_hears_it_and_another_reorders_with_no_message(self):
        self.assertEqual(self.order(), ["1", "2", "3"])
        said = self.run_in(self.heard, "priority", "set", "specifically Ana's PRs are the most important right now",
                           "--match", "Ana", "--match", "#41").stdout
        self.assertRegex(said, r'^- \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{6} · audit · until .* · match: Ana, #41 · "specifically')
        out = self.run_in(self.other, "queue", "show").stdout
        self.assertEqual(self.order(), ["2", "1", "3"], "#410 and Ben's name aren't Ana's #41")
        self.assertTrue(out.startswith("1 of 3 need you · post the reply to Ana on #41 · rv41\n"), out)
        self.assertIn("first here: 2 post the reply to Ana on #41; units ana-fixes\nNew here: echo it in one line", out)
        self.run_in(self.other, "listen", "Priority", said.split(" · ")[0][2:])
        out = self.run_in(self.other, "queue", "show").stdout
        self.assertNotIn("New here", out, "the coordinator echoes it once")
        self.assertIn('"specifically Ana\'s PRs are the most important right now" · first here: 2 post', out)
        self.assertIn("first here: units ana-fixes\nNew here", self.run_in(self.heard, "queue", "show").stdout)
        self.run_in(self.heard, "priority", "clear")
        self.assertEqual((self.order(), self.run_in(self.other, "priority", "show").stdout),
                         (["1", "2", "3"], "no priority holds\n"))

    def test_an_item_waiting_a_day_under_it_goes_first_so_none_starves(self):
        text = (self.other / "project.md").read_text()
        text = re.sub(r"(\| post the reply to Ana on #41 \| \S+ \| )[^|]+", r"\g<1>2020-01-01 09:00 ", text)
        (self.other / "project.md").write_text(text)
        self.run_in(self.heard, "priority", "set", "Ben first", "--match", "Ben")
        self.assertEqual(self.order(), ["3", "1", "2"], "an old item ages only from when the priority was said")
        line = (self.root / "priority.md").read_text()
        said = re.search(r"- (\S+ \S+) · ", line)[1]
        (self.root / "priority.md").write_text(line.replace(f"- {said} · ", "- 2026-01-01 09:00 · ").replace(
            re.search(r"until (\S+ \S+)", line)[1], "2999-01-01 00:00"))
        text = re.sub(r"(\| keep the v1 export \| \S+ \| )[^|]+", r"\g<1>2999-01-01 09:00 ", text)
        (self.other / "project.md").write_text(text)
        self.assertEqual(self.order(), ["2", "3", "1"], "what waited a day under it, then the priority's, then the rest")
        self.run_in(self.heard, "priority", "set", "nothing here", "--match", "zebra")
        self.assertIn("names nothing here", self.run_in(self.other, "queue", "show").stdout)
        self.assertEqual(self.order(), ["1", "2", "3"], "a priority that names nothing here leaves the order as before")

    def test_it_reads_pr_ranges_and_urls_keeps_the_words_and_echoes_each_line(self):
        self.run_in(self.other, "queue", "add", *CARD, "call", "mark #6242–#6244 ready", "--from", "w")
        self.run_in(self.other, "queue", "add", *CARD, "call", "post on https://github.com/o/r/pull/7001", "--from", "w")
        said = self.run_in(self.heard, "priority", "set", 'only the "urgent" PRs', "--match", "#6243", "#7001").stdout
        self.assertIn('match: #6243, #7001 · "only the "urgent" PRs"', said)
        self.assertEqual(self.order()[:2], ["4", "5"], "a range and a URL name their PRs")
        first = said.split(" · ")[0][2:]
        self.run_in(self.other, "listen", "Priority", first)
        path = self.root / "priority.md"
        path.write_text(path.read_text().replace(first, "2026-01-01 09:00:00"))
        self.assertIn("New here", self.run_in(self.other, "queue", "show").stdout,
                      "a second line set in the same minute is echoed too")

    def test_the_note_names_each_aged_item_even_behind_the_priority_own(self):
        self.run_in(self.heard, "priority", "set", "Ana first", "--match", "Ana")
        path = self.root / "priority.md"
        path.write_text(re.sub(r"- \S+ \S+ · (.*) · until \S+ \S+ ·", r"- 2026-01-01 09:00:00.000000 · \1 · until 2999-01-01 00:00 ·",
                               path.read_text()))
        text = (self.other / "project.md").read_text()
        for name, since in [("post the reply to Ana on #41", "2020-01-01 09:00"), ("keep the v1 export", "2020-06-01 09:00")]:
            text = re.sub(rf"(\| {name} \| \S+ \| )[^|]+", rf"\g<1>{since} ", text)
        (self.other / "project.md").write_text(text)
        self.assertEqual(self.order(), ["2", "1", "3"])
        self.assertIn("first here: 2 post the reply to Ana on #41, 1 keep the v1 export (waited a day under it); units",
                      self.run_in(self.other, "queue", "show").stdout)

    def test_pr_terms_drop_a_pr_prefix_and_refuse_what_reads_as_part_of_a_pr(self):
        for term in ("PR #41", "pr #41"):
            with self.subTest(term=term):
                said = self.run_in(self.heard, "priority", "set", "Ana first", "--match", term).stdout
                self.assertIn(" · match: #41 · ", said)
        self.assertEqual(self.order(), ["2", "1", "3"])
        for term in ("acme/api#20–#22", "#22–#20", "#1–#5000", "#20-22", "PR #22–#20", "acme/api#41?"):
            with self.subTest(term=term):
                refused = self.run_in(self.heard, "priority", "set", "Ana first", "--match", "Ana", term, code=1).stderr
                self.assertIn(f"--match '{term.removeprefix('PR ')}' is written like a PR but doesn't read as one", refused)
        self.assertIn(" · match: #41 · ", self.run_in(self.heard, "priority", "show").stdout, "a refused set keeps the last")
        for term in ("#20–#22", "#20-#22", "#20–22", "acme/api#20", "review #41", "https://github.com/o/r/pull/7",
                     "PR#41", "PR #41 ready", "packages/pull/README.md"):
            with self.subTest(term=term):
                said = self.run_in(self.heard, "priority", "set", "Ana first", "--match", term).stdout
                self.assertIn(f" · match: {term} · ", said, "kept as written")

    def test_a_priority_naming_nothing_here_needs_no_listening(self):
        text = (self.other / "project.md").read_text()
        (self.other / "project.md").write_text(text[:text.index("## Listening")])
        self.run_in(self.heard, "priority", "set", "Zed first", "--match", "Zed")
        self.assertIn("names nothing here", self.run_in(self.other, "queue", "show").stdout)

    def test_an_echo_compares_the_stamp_as_written(self):
        until = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        (self.root / "priority.md").write_text(f'- 2026-11-29 09:00 · audit · until {until} · match: Ana · "Ana first"\n')
        self.assertIn("listen Priority '2026-11-29 09:00'", self.run_in(self.other, "queue", "show").stdout)
        self.run_in(self.other, "listen", "Priority", "2026-11-29 09:00")
        self.assertNotIn("New here", self.run_in(self.other, "queue", "show").stdout)

    def test_matching_echo_and_aging_edges(self):
        for term, text, hit in [("#6242–#6244", "Review #6242–#6244", True), ("#6242–#6244", "Review #6243", True),
                                ("https://github.com/o/r/pull/7001", "Review o/r#7001", True),
                                ("#7001", "post on o/r#7001", True), ("#62", "Review #6243", False),
                                ("acme/beta#41", "Merge acme/alpha#41", False),
                                ("acme/beta#41", "Merge acme/beta#41", True),
                                ("beta#41", "https://github.com/acme/beta/pull/41", True),
                                ("review #41", "merge #41", False), ("review #41", "review #41 now", True),
                                ("#5602", "Review #5581–#5618 together", True),
                                ("#5581–#5618", "post on #5602", True), ("#41", "Merge acme/alpha#41", True),
                                ("alice/api#41", "Merge bob/api#41", False),
                                ("alice/api#41", "Merge alice/api#41", True),
                                ("alice/api#41", "https://github.com/bob/api/pull/41", False),
                                ("https://github.com/alice/api/pull/41", "Merge alice/api#41", True),
                                ("api#41", "Merge bob/api#41", True), ("alice/api#41", "Merge api#41", True),
                                ("https://github.com/acme/skills/pull/105", "Re-review skills#105", True),
                                ("#12", "#12 - 15 files", True), ("#13", "#12 - 15 files", False)]:
            self.assertEqual(held(term).matches(text), hit, (term, text))
        root = self.root / "same-second"
        root.mkdir()
        now = datetime(2026, 11, 28, 12, 0, 59)
        first = q.set_priority(root, "Ana first", ["Ana"], "audit", "2999-01-01", now)
        second = q.set_priority(root, "Ana now", ["Ana"], "audit", "2999-01-01", now.replace(microsecond=5))
        self.assertNotEqual(first.said, second.said)
        lines = skeleton()
        q.queue_add(lines, "call", "Review old release", "w", now - timedelta(days=3))
        q.queue_add(lines, "do", "Old task", "w", now - timedelta(days=7))
        q.queue_add(lines, "call", "Review Ana PR", "w", now)
        p.worker(lines, "ana-docs", state="queued", waits="pilot proof")
        ana = held("Ana", said=now - timedelta(days=2))
        ranked = q.queued(lines, ana, now)
        self.assertEqual([item.name for item in ranked], ["Old task", "Review old release", "Review Ana PR"])
        self.assertIn("first here: 2 Old task (waited a day under it), 1 Review old release (waited a day under it), "
                      "3 Review Ana PR; units ana-docs (waits on pilot proof)",
                      q.priority_note(ranked, ana, p._queued_units(lines), lambda: ""))

    def test_it_ends_at_its_time_and_refuses_what_it_cant_hold(self):
        self.run_in(self.heard, "priority", "set", "Ana first", "--match", "Ana", "--until", "2999-01-01")
        self.assertIn("until 2999-01-01 00:00", self.run_in(self.other, "priority", "show").stdout)
        path = self.root / "priority.md"
        path.write_text(path.read_text().replace("until 2999-01-01", "until 2020-01-01"))
        self.assertEqual(self.order(), ["1", "2", "3"], "an expired priority orders nothing")
        for args, error in [(["--match", "Ana", "--until", "2020-01-01"], "already past"),
                            (["--match", "Ana, Ben"], "without a comma"),
                            (["--match", "Ana", "--until", "friday"], "--until takes")]:
            self.assertIn(error, self.run_in(self.heard, "priority", "set", "Ana first", *args, code=1).stderr)
        self.run_in(self.heard, "priority", "set", "Ana first", code=2)
        path.write_text("# Priority\n\n- garbled\n")
        shown = self.run_in(self.other, "queue", "show")
        self.assertEqual((self.order(), "no one priority line" in shown.stderr), (["1", "2", "3"], True))

    def test_a_file_it_cant_read_warns_and_the_queue_goes_on(self):
        good = '- 2026-11-28 01:00:00.000000 · audit · until {until} · match: Ana · "Ana first"\n'
        path = self.root / "priority.md"
        for name, write in [("an impossible until", lambda: path.write_text(good.format(until="2026-13-45 99:99"))),
                            ("an impossible said", lambda: path.write_text(
                                good.replace("2026-11-28 01:00", "2026-02-30 01:00").format(until="2999-01-01 00:00"))),
                            ("an empty term", lambda: path.write_text(
                                good.replace("match: Ana", "match: Ana,").format(until="2999-01-01 00:00"))),
                            ("invalid UTF-8", lambda: path.write_bytes(b"- \xff\xfe\n")),
                            ("a directory", path.mkdir)]:
            with self.subTest(name):
                write()
                shown = self.run_in(self.other, "queue", "show")
                self.assertEqual(self.order(), ["1", "2", "3"])
                self.assertIn(str(path), shown.stderr)
                path.rmdir() if path.is_dir() else path.unlink()


LISTENING = PROJECT[PROJECT.index("## Listening"):]
NEXT = ["--goal", "Fix what the audit found.", "--proof", "each finding merged"]


class Phase(Fixture, unittest.TestCase):
    def files(self):
        return sorted(p.name for p in self.dir.rglob("*") if p.is_file())

    def test_a_phase_archives_the_file_and_resets_only_the_phase(self):
        result = self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertEqual(result.stdout, f"{self.dir}/phases/01-audit.md\n{self.dir}/project.md\n")
        self.assertEqual((self.dir / "phases/01-audit.md").read_bytes(), PROJECT.encode())
        self.assertEqual(self.text(), PROJECT[:PROJECT.index("## Goal")] + f"""## Goal

Fix what the audit found.
Proof: each finding merged
Follow-ups: none

## Phases

- {TODAY} · 01-audit: five reports · phases/01-audit.md

## Decisions

## Workers

| Worker | Proof | Thread | Branch or PR | State | Waits on | Last side effect |
|---|---|---|---|---|---|---|
| review-quality | — | <t3-thread://v2/e/q> · task t2 | — | running (slot 1) | — | launched |

Proofs:
- review: a ranked report.

## Learnings

""" + LISTENING)

    def test_a_parked_project_starts_again_and_numbers_the_next_archive(self):
        self.project("start", *NEXT, code=1)  # its phase is running
        self.project("phase", "audit", "--result", "five reports", "--park", "until the user asks")
        parked = self.text()
        self.assertIn(f"## Goal\n\nParked {TODAY}: until the user asks\nFollow-ups: none\n\n## Phases\n", parked)
        self.assertEqual(self.project("phase", "fixes", "--result", "r", *NEXT, code=1).stderr,
                         "the project is parked: start its next phase with start\n")
        self.assertEqual((self.text(), self.files()), (parked, ["01-audit.md", "project.md"]))
        self.project("start", *NEXT)
        self.assertIn("## Goal\n\nFix what the audit found.\nProof: each finding merged\nFollow-ups: none\n\n",
                      self.text())
        started = self.text().encode()
        self.project("phase", "fixes", "--result", "all merged", "--park", "done for now")
        self.assertEqual((self.dir / "phases/02-fixes.md").read_bytes(), started)
        self.assertIn(f"## Phases\n\n- {TODAY} · 01-audit: five reports · phases/01-audit.md\n"
                      f"- {TODAY} · 02-fixes: all merged · phases/02-fixes.md\n\n## Decisions", self.text())

    def test_a_retry_after_a_failed_write_reuses_its_archive(self):
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        (self.dir / "project.md").write_text(PROJECT)  # as if the project.md write had failed
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertEqual(self.files(), ["01-audit.md", "project.md"])
        self.assertIn("· 01-audit: five reports · phases/01-audit.md\n\n## Decisions", self.text())

    def test_a_repeated_phase_end_is_refused_without_a_second_archive(self):
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        ended = self.text()
        self.assertEqual(self.project("phase", "audit", "--result", "five reports", *NEXT, code=1).stderr,
                         "phase 'audit' already ended with this goal and proof, and nothing is recorded since: the project is in its next phase; to end a new phase like it, give it another slug\n")
        self.assertEqual((self.text(), self.files()), (ended, ["01-audit.md", "project.md"]))

    def test_a_next_phase_with_the_same_slug_and_goal_still_ends(self):
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertEqual(self.project("phase", "audit", "--result", "r", "--goal", NEXT[1], "--proof", "another proof").returncode, 0)
        self.project("phase", "audit", "--result", "r", "--goal", NEXT[1], "--proof", "another proof", code=1)
        (self.dir / "project.md").write_text(self.text().replace("## Decisions\n", "## Decisions\n\n- picked the retry fix\n"))
        self.assertEqual(self.project("phase", "audit", "--result", "r", "--goal", NEXT[1], "--proof", "another proof").returncode, 0)
        self.assertEqual(self.files(), ["01-audit.md", "02-audit.md", "03-audit.md", "project.md"])

    def test_follow_ups_unknown_sections_and_unreadable_rows_carry(self):
        real = (PROJECT.replace("Follow-ups: none\n", "Follow-ups:\n- lockfile risk\n  wraps here\n\n- stray rows\n"
                                "* starred\n1. numbered\nunindented tail\n\n"
                                "### Milestones done\n\n- G1–G6\n")
                .replace("| done | — | report written |", "| done | report written |")
                .replace("## Learnings", "## Queue (cards for the user)\n\n- c1\n\n## Learnings"))
        (self.dir / "project.md").write_text(real)
        ended = self.project("phase", "audit", "--result", "five reports", "--park", "p")
        self.assertIn("kept 1 Workers rows whose cells don't match the header, so their State is unread:"
                      " review (pilot).", ended.stderr)
        self.assertIn(f"## Goal\n\nParked {TODAY}: p\nFollow-ups:\n- lockfile risk\n  wraps here\n\n- stray rows\n"
                      "* starred\n1. numbered\nunindented tail\n\n"
                      "## Phases\n", self.text())
        self.assertIn("| review (pilot) | a ranked report | <t3-thread://v2/e/r> · task t1 | — | done | report written |\n", self.text())
        self.assertIn("## Queue (cards for the user)\n\n- c1\n\n## Learnings\n\n## Listening", self.text())

    def test_a_delivery_line_carries_through_park_and_start(self):
        delivery = "Delivery: one-pr · integration feat/x from main@abc1234 · integrator integrate"
        (self.dir / "project.md").write_text(PROJECT.replace("Proof: five reports.\n", f"Proof: five reports.\n{delivery}\n"))
        self.project("phase", "audit", "--result", "five reports", "--park", "until the PR merges")
        self.assertIn(f"## Goal\n\nParked {TODAY}: until the PR merges\n{delivery}\nFollow-ups: none\n\n", self.text())
        self.project("start", *NEXT)
        self.assertIn(f"## Goal\n\nFix what the audit found.\nProof: each finding merged\n{delivery}\nFollow-ups: none\n\n",
                      self.text())

    def test_a_proof_inside_follow_ups_leaves_a_parked_project_parked(self):
        (self.dir / "project.md").write_text(PROJECT.replace("Follow-ups: none\n", "Follow-ups:\n- report\nProof: report received\n"))
        self.project("phase", "audit", "--result", "five reports", "--park", "later")
        self.project("phase", "again", "--result", "r", "--park", "later", code=1)
        self.project("start", *NEXT)

    def test_a_running_goal_that_starts_with_parked_is_running(self):
        self.project("phase", "audit", "--result", "five reports", "--goal", "Parked work is ready.", "--proof", "p")
        self.project("start", *NEXT, code=1)
        self.project("phase", "review", "--result", "r", "--park", "later")

    def test_an_archive_is_no_wider_than_its_source(self):
        (self.dir / "project.md").chmod(0o600)
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertEqual((self.dir / "phases/01-audit.md").stat().st_mode & 0o777, 0o600)

    def test_a_reused_archive_narrows_to_its_source(self):
        (self.dir / "phases").mkdir()
        (self.dir / "phases/01-audit.md").write_text(PROJECT)
        (self.dir / "phases/01-audit.md").chmod(0o644)
        (self.dir / "project.md").chmod(0o600)
        self.project("phase", "audit", "--result", "five reports", *NEXT)
        self.assertEqual((self.dir / "phases/01-audit.md").stat().st_mode & 0o777, 0o600)

    def test_a_refused_phase_leaves_every_file_untouched(self):
        for args, code in [(["Bad_Slug", "--result", "r", *NEXT], 1),
                           (["audit", "--result", "two\nlines", *NEXT], 1),
                           (["audit", "--result", "ok\r## Listening", *NEXT], 1),
                           (["audit", "--result", "r", "--goal", "g", "--proof", "a\nb"], 1),
                           (["audit", "--result", "r", "--park", "p", "--goal", "g"], 2),
                           (["audit", "--result", "r", "--goal", "g"], 2),
                           (["audit", "--result", "r", "--proof", "p", "--park", "x"], 2)]:
            with self.subTest(args=args):
                self.project("phase", *args, code=code)
                self.assertEqual((self.text(), self.files()), (PROJECT, ["project.md"]))


STATUS = """# ◆ export

Coordinator: <t3-thread://v2/env/lead> · Checkout: {checkout} (on `main`)

## Goal

Ship the export.
Proof: #12 merged.
Follow-ups: none

## Phases

- 2026-11-01 · 01-spike: spike done · phases/01-spike.md

## Queue

Next id: 2

| # | Kind | Name | From | Since |
|---|---|---|---|---|
| 1 | call | pick the export format | coordinator | 2026-11-20 09:00 |

## Decisions

- 2026-11-20 · coordinator: CSV first.

## Workers

| Worker | Proof | Thread | Branch or PR | State | Waits on | Last side effect | Issue |
|---|---|---|---|---|---|---|---|
| build | #12 merged | <t3-thread://v2/env/w1> · task t1 | `export` · #12 | running | — | pushed abc | [DEV-1](https://linear.app/a/issue/DEV-1) |
| probe | report | [probe](t3-thread://v2/env/w2) · task t2 | #13 | done | — | report | — |
| remote | report | <t3-thread://v2/other/w3> · task t3 | other#5 | waiting | the user's go | launched |  |
| odd | broken | row |

## Learnings

## Listening

- Heartbeat: tick
- Startup: none
- Watches: #12 (build)
"""


class Status(unittest.TestCase):
    """status against the tick's fake `t3` and `gh` on PATH, which log every call they get."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name)
        self.fake, self.dir, self.tmp = self.root / "fake", self.root / "coordinator" / "export", self.root / "tmp"
        (self.fake / "bin").mkdir(parents=True)
        self.tmp.mkdir()
        (self.fake / "userdata").mkdir()
        (self.fake / "userdata" / "environment-id").write_text("env\n")
        self.dir.mkdir(parents=True)
        for name, body in [("t3", FAKE_T3), ("gh", FAKE_GH)]:
            (self.fake / "bin" / name).write_text(body)
            (self.fake / "bin" / name).chmod(0o755)
        self.checkout = self.root / "app"
        self.git_repo(self.checkout, "acme/app")
        self.threads = {"lead": thread("completed", 40),  # T3 links build's #12, which its cell can't place
                        "w1": thread(title="◇ export · build", pullRequests=[{"repository": "acme/app", "number": 12}]),
                        "w2": thread("completed", title="◇ export · probe", pullRequests=[{"repository": "acme/app", "number": 13}]), "w3": thread()}
        self.prs = {"acme/app#12": {"title": "Add the export", "state": "OPEN", "isDraft": True},
                    "acme/app#13": {"title": "Spike the format", "state": "MERGED", "isDraft": False},
                    "acme/other#5": {"title": "Fix the parser", "state": "OPEN", "isDraft": False}}
        self.checks = {"acme/app#12": [0, [{"bucket": "pass"}, {"bucket": "pending"}, {"bucket": "pending"}]],
                       "acme/app#13": [0, []]}
        self.write()

    def git_repo(self, path, origin):
        subprocess.run(["git", "init", "-q", str(path)], check=True)
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", f"git@github.com:{origin}.git"], check=True)

    def write(self, text=STATUS, **replace):
        text = text.format(checkout=self.checkout)
        for old, new in replace.items():
            text = text.replace(old, new)
        (self.dir / "project.md").write_text(text)

    def run_project(self, *args):
        for name, value in [("threads", self.threads), ("prs", self.prs), ("checks", self.checks)]:
            (self.fake / f"{name}.json").write_text(json.dumps(value))
        env = {**os.environ, "FAKE": str(self.fake), "T3CODE_HOME": str(self.fake), "TMPDIR": str(self.tmp),
               "PATH": f"{self.fake / 'bin'}:{os.environ['PATH']}"}
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.dir), *args], capture_output=True, text=True,
                                env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def calls(self, tool):
        path = self.fake / f"{tool}-calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def status(self, *args):
        return json.loads(self.run_project("status", *args))

    def units(self, data):
        return {unit["worker"]: unit for group in data["groups"] for unit in group["units"]}

    def test_status_reads_each_unit_with_its_links_and_live_state_and_writes_nothing(self):
        before = (self.dir / "project.md").read_text()
        data = self.status()
        self.assertEqual({key: data[key] for key in ("project", "goal", "queue", "queue_unread", "decisions", "phases")}, {
            "project": "export", "goal": "Ship the export.", "queue_unread": None,
            "queue": [{"id": 1, "kind": "call", "name": "pick the export format", "source": "coordinator",
                       "since": "2026-11-20 09:00", "batch": ""}],
            "decisions": ["- 2026-11-20 · coordinator: CSV first."],
            "phases": ["- 2026-11-01 · 01-spike: spike done · phases/01-spike.md"]})
        self.assertEqual([(group["state"], [unit["worker"] for unit in group["units"]]) for group in data["groups"]],
                         [("waiting", ["remote"]), ("running", ["build"]), ("done", ["probe"])])
        self.assertEqual(data["unread_rows"], ["odd"])
        self.assertEqual(self.units(data), {
            "remote": {"worker": "remote", "thread": "t3-thread://v2/other/w3", "state": "waiting",
                       "thread_status": "unread", "issue": None, "waits_on": "the user's go",
                       "prs": [{"ref": "acme/other#5", "name": "acme/other#5", "url": "https://github.com/acme/other/pull/5",
                                "read": True, "title": "Fix the parser", "state": "OPEN", "draft": False, "checks": {}}]},
            "build": {"worker": "build", "thread": "t3-thread://v2/env/w1", "state": "running", "thread_status": "running",
                      "thread_title": "◇ export · build",
                      "issue": "[DEV-1](https://linear.app/a/issue/DEV-1)", "waits_on": None,
                      "prs": [{"ref": "acme/app#12", "name": "#12", "url": "https://github.com/acme/app/pull/12",
                               "read": True, "title": "Add the export", "state": "OPEN", "draft": True,
                               "checks": {"pass": 1, "pending": 2}}]},
            "probe": {"worker": "probe", "thread": "t3-thread://v2/env/w2", "state": "done", "issue": None,
                      "waits_on": None, "thread_title": "◇ export · probe",  # a done row's thread: its title, no status
                      "prs": [{"ref": "acme/app#13", "name": "#13", "url": "https://github.com/acme/app/pull/13",
                               "read": True, "title": "Spike the format", "state": "MERGED",
                               "draft": False}]}})  # a done row's PR: read, but not its checks
        self.assertEqual((self.dir / "project.md").read_text(), before)
        self.assertEqual(sorted(path.name for path in self.dir.iterdir()), ["project.md"])

    @staticmethod
    def lean(data):
        """data as the page holds it: no PR ref, no empty Issue or Waits on."""
        groups = [{**group, "units": [{**{key: value for key, value in unit.items() if value is not None},
                                       "prs": [{key: value for key, value in pr.items() if key != "ref"}
                                               for pr in unit["prs"]]} for unit in group["units"]]}
                  for group in data["groups"]]
        return {**data, "groups": groups, "decisions_earlier": 0}

    def page_data(self, page):
        """The data a printed page draws, as the browser reads its hidden element's text."""
        opener = '<div id="status-data" hidden>'
        self.assertEqual(page.count(opener), 1)
        return json.loads(html.unescape(page.split(opener)[1].split("</div>")[0]))

    def test_html_prints_the_page_with_the_data_json_prints_reading_live_state_once(self):
        alone = self.status()
        calls = (len(self.calls("t3")), len(self.calls("gh")))
        self.assertEqual(calls, (2, 5))  # w1 and w2's threads; 3 PR views, and checks for the 2 on rows not done
        for tool in ("t3", "gh"):
            (self.fake / f"{tool}-calls.jsonl").unlink()
        page = self.run_project("status", "--html")
        self.assertEqual((len(self.calls("t3")), len(self.calls("gh"))), calls)
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertEqual(self.page_data(page), self.lean(alone))
        self.assertIn("function draw(data, root", page)
        self.assertNotRegex(page, r"<!--|\n\s|\n//")  # no comments, indents, or comment lines
        self.assertEqual(sorted(path.name for path in self.dir.iterdir()), ["project.md"])

    def test_a_page_over_budget_sheds_finished_prs_then_finished_units_then_decisions(self):
        data = self.status()
        full = len(p.status_html(data))
        with unittest.mock.patch.object(p, "PAGE_BUDGET", full - 1):
            first = self.page_data(p.status_html(data))
        probe = self.units(first)["probe"]
        self.assertEqual((probe["prs"], probe["prs_left_out"]), ([], 1))
        self.assertEqual(len(self.units(first)["build"]["prs"]), 1)
        stderr = io.StringIO()
        self.units(data)["remote"]["waits_on"] = "a long wait " * 20
        with unittest.mock.patch.object(p, "PAGE_BUDGET", 100), contextlib.redirect_stderr(stderr):
            last = self.page_data(p.status_html(data))
        self.assertEqual([(group["state"], len(group["units"]), group.get("left_out")) for group in last["groups"]],
                         [("waiting", 1, None), ("running", 1, None), ("done", 0, 1)])
        self.assertEqual((last["decisions"], last["decisions_earlier"]), ([], 1))
        self.assertEqual(self.units(last)["build"]["prs_left_out"], 1)  # then open cards' PRs
        waits = self.units(last)["remote"]["waits_on"]
        self.assertEqual((len(waits) <= p.PAGE_CELL, waits[-1]), (True, "…"))  # then long cells
        self.assertIn("over 100", stderr.getvalue())

    def test_a_decision_with_continuation_lines_stays_one_entry(self):
        lines = "".join(f"- 2026-11-{day:02} · coordinator: call {day}.\n" for day in range(1, 12))
        lines += "  its first detail\n  its second detail\n"
        self.write(**{"- 2026-11-20 · coordinator: CSV first.\n": lines})
        data = self.page_data(self.run_project("status", "--html", "--no-live"))
        self.assertEqual((data["decisions_earlier"], len(data["decisions"])), (1, 10))
        self.assertEqual(data["decisions"][-1],
                         "- 2026-11-11 · coordinator: call 11.\n  its first detail\n  its second detail")

    def test_the_page_shows_only_the_newest_decisions(self):
        lines = "".join(f"- 2026-11-{day:02} · coordinator: call {day}.\n" for day in range(1, 15))
        self.write(**{"- 2026-11-20 · coordinator: CSV first.\n": lines})
        data = self.page_data(self.run_project("status", "--html", "--no-live"))
        self.assertEqual((data["decisions_earlier"], len(data["decisions"])), (4, 10))
        self.assertEqual(data["decisions"][-1], "- 2026-11-14 · coordinator: call 14.")

    def test_the_queue_comes_in_queue_shows_order_under_a_priority(self):
        self.run_project("queue", "add", *CARD, "call", "approve the urgent export PR")
        self.run_project("priority", "set", "urgent first", "--match", "urgent")
        shown = self.run_project("queue", "show")
        names = [item["name"] for item in self.status("--no-live")["queue"]]
        self.assertEqual(names, ["approve the urgent export PR", "pick the export format"])
        self.assertIn(f"need you · {names[0]} · coordinator", shown)

    def test_a_pr_on_two_rows_is_read_once(self):
        self.write(**{"| other#5 |": "| #12 |"})
        units = self.units(self.status())
        self.assertEqual(units["remote"]["prs"], units["build"]["prs"])
        self.assertEqual(sorted((call["key"], call["command"]) for call in self.calls("gh")),
                         [("acme/app#12", "checks"), ("acme/app#12", "view"),
                          ("acme/app#13", "view")])  # the done row's #13: its view only

    def test_a_thread_on_another_machine_is_never_read(self):
        self.status()
        self.assertEqual(sorted(call[2] for call in self.calls("t3")), ["w1", "w2"])

    def test_a_failed_pr_or_checks_read_is_marked_unread(self):
        self.checks["acme/app#12"] = [1, "HTTP 502"]
        del self.prs["acme/other#5"]
        units = self.units(self.status())
        self.assertIsNone(units["build"]["prs"][0]["checks"])
        self.assertEqual(units["remote"]["prs"], [{"ref": "acme/other#5", "name": "acme/other#5",
                                                   "url": "https://github.com/acme/other/pull/5", "read": False}])

    def test_t3s_link_replaces_a_same_number_ref_whose_owner_was_guessed(self):
        self.write(**{"`export` · #12": "`export` · other2#12"})  # read as acme/other2#12, a guess
        self.assertEqual([pr["ref"] for pr in self.units(self.status())["build"]["prs"]], ["acme/app#12"])

    def test_a_thread_link_replaces_a_bare_origin_guess_but_keeps_an_explicit_origin(self):
        self.threads["w1"]["pullRequests"] = [{"repository": "acme/foreign", "number": 12}]
        for cell, expected in [("#12", ["acme/foreign#12"]),
                               ("acme/app#12", ["acme/app#12", "acme/foreign#12"])]:
            with self.subTest(cell=cell):
                self.write(**{"| other#5 |": "| — |", "`export` · #12": cell})
                self.assertEqual([pr["ref"] for pr in self.units(self.status())["build"]["prs"]], expected)
                if cell == "#12":
                    self.assertNotIn("acme/app#12", {call["key"] for call in self.calls("gh")})

    def test_explicit_dot_repository_url_survives_a_same_number_thread_link(self):
        self.write(**{"`export` · #12": "https://github.com/acme/.github/pull/12"})
        refs = [pr["ref"] for pr in self.units(self.status())["build"]["prs"]]
        self.assertEqual(refs, ["acme/.github#12", "acme/app#12"])

    def test_foreign_thread_link_leaves_other_workers_bare_numbers_unresolved(self):
        self.threads["w1"]["pullRequests"] = [{"repository": "other/repo", "number": 12}]
        self.write(**{"| other#5 |": "| #7 |"})
        self.assertEqual(self.units(self.status())["remote"]["prs"], [{"ref": "?#7", "name": "#7", "url": None}])
        self.assertNotIn("acme/app#7", {call["key"] for call in self.calls("gh")})

    def test_thread_repository_names_apply_to_short_refs_across_workers(self):
        self.threads["w1"]["pullRequests"] = [{"repository": "other/app", "number": 12}]
        self.write(**{"`export` · #12": "app#12", "| other#5 |": "| app#5 · app #6 |"})
        units = self.units(self.status())
        self.assertEqual([pr["ref"] for pr in units["build"]["prs"]], ["other/app#12"])
        self.assertEqual([pr["ref"] for pr in units["remote"]["prs"]], ["?/app#5", "?/app#6"])
        self.assertNotIn("acme/app#12", {call["key"] for call in self.calls("gh")})

    def test_a_known_link_also_clears_an_ambiguous_ref_from_the_same_row(self):
        self.write(**{"`export` · #12": "other2#12 · acme/app#12"})
        refs = [pr["ref"] for pr in self.units(self.status())["build"]["prs"]]
        self.assertEqual(refs, ["acme/app#12"])
        self.assertNotIn("acme/other2#12", {call["key"] for call in self.calls("gh")})

    def test_two_prs_t3_links_with_one_number_both_stay(self):
        self.threads["w1"]["pullRequests"] = [{"repository": "acme/x", "number": 12}, {"repository": "acme/y", "number": 12}]
        self.prs.update({ref: {"title": "Twin", "state": "OPEN", "isDraft": False} for ref in ("acme/x#12", "acme/y#12")})
        self.assertEqual([pr["ref"] for pr in self.units(self.status())["build"]["prs"]], ["acme/x#12", "acme/y#12"])

    def test_a_pr_whose_repo_is_unknown_is_unresolved_with_no_gh_call_unless_t3_links_it(self):
        subprocess.run(["git", "-C", str(self.checkout), "remote", "remove", "origin"], check=True)
        self.write(**{"| other#5 |": "| acme/other#5 |"})
        self.assertEqual(self.units(self.status("--no-live"))["build"]["prs"], [{"ref": "?#12", "name": "#12", "url": None}])
        self.assertEqual([pr["ref"] for pr in self.units(self.status())["build"]["prs"]], ["acme/app#12"])  # T3's link
        self.assertNotIn("?#12", {call["key"] for call in self.calls("gh")})

    def test_a_repo_named_ref_resolves_by_its_name_and_a_bare_ref_in_a_many_repo_project_is_unknown(self):
        self.write(**{"| other#5 |": "| acme/other#5 · other #6 · #7 |"})
        refs = [pr["ref"] for pr in self.units(self.status("--no-live"))["remote"]["prs"]]
        self.assertEqual(refs, ["?#7", "acme/other#5", "acme/other#6"])  # #7 could be acme/app or acme/other
        self.write(**{"| other#5 |": "| app #5 · #6 |"})  # a project that names only its checkout's repo
        refs = [pr["ref"] for pr in self.units(self.status("--no-live"))["remote"]["prs"]]
        self.assertEqual(refs, ["acme/app#5", "acme/app#6"])
        for cell, named, expected in [
                ("| other #6 · #7 |", "https://github.com/acme/other, a link", ["?#7", "acme/other#6"]),
                ("| other #6 · #7 |", "https://github.com/acme/other.", ["?#7", "acme/other#6"]),
                ("| app #3 · #4 · other/app#2 |", "CSV first.", ["?#4", "?/app#3", "other/app#2"]),  # two repos named app
                ("| skills#5 |", "other-org/skills#1", ["?/skills#5"]),  # named only under another owner
                ("| skills#5 · #6 |", "other-org/skills#1", ["?#6", "?/skills#5"]),  # still many-repo
                ("| #6 |", "upstream lovell/sharp#4644", ["acme/app#6"]),  # a repo named outside the PR cells
                ("| other#6 · skills#9 |", "CSV first.", ["acme/other#6", "acme/skills#9"]),
                ("| other#6 · #7 |", "CSV first.", ["?#7", "acme/other#6"]),  # a repo#N cell makes it many-repo
                ("| #4 · https://github.com/ACME/app/pull/4 |", "CSV first.", ["acme/app#4"]),  # one PR, any case
                ("| app #3 · #4 |", "https://github.com/Acme/App", ["acme/app#3", "acme/app#4"]),  # one repo
                ("| app #12–#14 |", "CSV first.", ["acme/app#12", "acme/app#13", "acme/app#14"]),
                ("| acme/other#6 · #7 |", "CSV first.", ["acme/other#6", "acme/other#7"]),  # a run keeps its repo
                ("| acme/other#6–#7 · #9 |", "CSV first.", ["acme/other#6", "acme/other#7", "acme/other#9"]),
                ("| acme/other#12 - 15 · #64 |", "CSV first.", ["?#64", "acme/other#12"])]:  # `#12 - 15` opens no run
            self.write(**{"| other#5 |": cell, "CSV first.": named})
            refs = [pr["ref"] for pr in self.units(self.status("--no-live"))["remote"]["prs"]]
            self.assertEqual(refs, expected, (cell, named))

    def test_every_pr_in_a_named_range_keeps_its_repo(self):
        for cell, named, expected in [
            ("other#20–#22", "https://github.com/acme/other", ["acme/other#20", "acme/other#21", "acme/other#22"]),
            ("other#20–#22", "https://github.com/elsewhere/other", ["?/other#20", "?/other#21", "?/other#22"]),
            ("r/s#20–22", "CSV first.", ["r/s#20", "r/s#21", "r/s#22"]),
            ("other#20–#22", "CSV first.", ["acme/other#20", "acme/other#21", "acme/other#22"]),
            ("[other#6](https://github.com/acme/app/pull/7)", "https://github.com/elsewhere/other", ["acme/app#7"]),
        ]:
            with self.subTest(cell=cell, named=named):
                self.write(**{"| other#5 |": f"| {cell} |", "CSV first.": named})
                self.assertEqual([pr["ref"] for pr in self.units(self.status("--no-live"))["remote"]["prs"]], expected)

    def test_a_checkout_path_with_parentheses_keeps_them_and_a_note_after_it_is_dropped(self):
        demo = self.root / "app (demo)"
        subprocess.run(["git", "init", "-q", str(demo)], check=True)
        subprocess.run(["git", "-C", str(demo), "remote", "add", "origin", "git@github.com:other/real.git"], check=True)
        self.write(**{f"Checkout: {self.checkout} (on `main`)": f"Checkout: {demo}"})
        self.assertEqual(self.units(self.status("--no-live"))["remote"]["prs"][0]["ref"], "other/other#5")
        self.write()  # the fixture's `<checkout> (on `main`)`: the note goes, the sibling app's origin stays
        self.assertEqual(self.units(self.status("--no-live"))["remote"]["prs"][0]["ref"], "acme/other#5")

    def test_a_markdown_link_to_a_pr_names_only_its_urls_pr(self):
        self.write(**{"| other#5 |": "| [#5, Their change](https://github.com/acme/other/pull/5) |"})
        self.status()
        self.assertNotIn("acme/app#5", {call["key"] for call in self.calls("gh")})
        self.assertIn("acme/other#5", {call["key"] for call in self.calls("gh")})

    def test_a_link_label_with_brackets_or_code_still_names_only_its_urls_pr(self):
        for label in (r"#7, Fix \[CI\] failure", "#7, Fix [CI] failure"):
            refs: set[str] = set()
            q._pr_refs(f"[{label}](https://github.com/other/repo/pull/7)", "acme/app", refs)
            self.assertEqual(refs, {"other/repo#7"}, label)
        for label in ("#7, Support [API [v2]]", r"#7, Fix [escape \] in key]", "#7, Handle `[`",
                      "#7, Keep `` ` `` and `]`"):
            refs = set()
            q._pr_refs(f"[{label}](https://github.com/other/repo/pull/7) and #8", "acme/app", refs)
            self.assertEqual(refs, {"other/repo#7", "acme/app#8"}, label)
        for url in ("<https://github.com/other/repo/pull/7>", "http://github.com/other/repo/pull/7"):
            refs = set()
            q._pr_refs(f"[#7, Fix it]({url})", "acme/app", refs)
            self.assertEqual(refs, {"other/repo#7"}, url)

    def test_a_project_without_a_queue_or_an_issue_column_reads_and_ticks_the_same(self):
        old = STATUS.split("## Queue")[0] + "## Decisions" + STATUS.split("## Decisions")[1]
        old = old.replace(" | Issue |\n|---|---|---|---|---|---|---|---|", " |\n|---|---|---|---|---|---|---|") \
            .replace(" | [DEV-1](https://linear.app/a/issue/DEV-1) |", " |").replace(" | report | — |", " | report |") \
            .replace(" | launched |  |", " | launched |")
        ticked = self.run_project("tick")
        self.write(old)
        data = self.status()
        self.assertEqual((data["queue"], data["queue_unread"]), (None, None))
        self.assertEqual(self.units(data)["build"]["prs"][0]["checks"], {"pass": 1, "pending": 2})
        self.assertIsNone(self.units(data)["build"]["issue"])
        self.assertEqual(data["unread_rows"], ["odd"])
        self.assertEqual(self.run_project("tick"), ticked)

    def test_no_live_reads_neither_t3_nor_gh_and_leaves_each_live_field_out(self):
        data = self.status("--no-live")
        self.assertEqual((self.calls("t3"), self.calls("gh")), ([], []))
        self.assertEqual(self.units(data)["build"], {
            "worker": "build", "thread": "t3-thread://v2/env/w1", "state": "running", "issue":
            "[DEV-1](https://linear.app/a/issue/DEV-1)", "waits_on": None,
            "prs": [{"ref": "?#12", "name": "#12", "url": None}]})  # a bare #N beside other#5: T3's link places it live

    def test_a_project_with_no_workers_decisions_or_phases_reads_empty(self):
        self.write("# ◆ bare\n\nCoordinator: <t3-thread://v2/env/lead> · Checkout: {checkout}\n\n## Goal\n\nShip.\n")
        self.assertEqual(self.status(), {"project": "bare", "goal": "Ship.", "queue": None, "queue_unread": None,
                                         "groups": [], "unread_rows": [], "decisions": [], "phases": []})

    def test_html_bakes_the_data_into_one_element_that_round_trips_and_no_text_escapes_it(self):
        hostile = "</div></script><script>alert(1)</script> <!-- <script> x \\u003c/div> \\ \x01"
        self.write(**{"the user's go": hostile, "CSV first.": "<img src=x onerror=alert(1)>"})
        self.prs["acme/app#12"]["title"] = "</script><b>x</b>"
        data = self.status()
        page = self.run_project("status", "--html")
        pasted = re.sub(r"\\u([0-9a-fA-F]{4})", lambda match: chr(int(match.group(1), 16)), page)  # html_render's `html`
        self.assertEqual(pasted, page)  # no \uXXXX left for the copy to turn back
        self.assertEqual(self.page_data(page), self.lean(data))
        before, rest = page.split('<div id="status-data" hidden>')
        text, after = rest.split("</div>", 1)
        self.assertNotRegex(text, r"[<>\\]")  # the data can't open or close a tag, nor hold an escape
        self.assertNotRegex(before + after, r"(?i)alert\(1\)|<b>|<img|<(script|link)[^>]+src=|innerHTML")
        self.assertIn("function draw(data, root", page)

if __name__ == "__main__":
    unittest.main()
