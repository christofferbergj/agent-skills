import json, os, pathlib, re, subprocess, sys, tempfile, time, unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
INBOX, PROJECT = HERE / "inbox.py", HERE / "project.py"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_tick import FAKE_T3, thread  # noqa: E402


class Inbox(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name) / "coordinator"
        self.fake = pathlib.Path(temporary.name) / "fake"
        (self.fake / "bin").mkdir(parents=True)
        (self.fake / "userdata").mkdir()
        (self.fake / "userdata" / "environment-id").write_text("env\n")
        (self.fake / "bin" / "t3").write_text(FAKE_T3)
        (self.fake / "bin" / "t3").chmod(0o755)
        self.threads = {"main": thread("completed", 1)}
        self.env = {**os.environ, "FAKE": str(self.fake), "T3CODE_HOME": str(self.fake),
                    "PATH": f"{self.fake / 'bin'}:{os.environ['PATH']}"}

    def project(self, name, *args, env="env", code=0, stdin=None):
        folder = self.root / name
        if not (folder / "project.md").exists():
            subprocess.run([sys.executable, str(PROJECT), str(folder), "init", "--project", name,
                            "--coordinator", f"<t3-thread://v2/{env}/lead-{name}>", "--checkout", "/tmp",
                            "--goal", "g", "--proof", "p"], check=True, capture_output=True)
        result = subprocess.run([sys.executable, str(PROJECT), str(folder), *args], capture_output=True, text=True,
                                input=stdin, env=self.env)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def ask(self, name, kind, title, card=None, since=None, env="env", **options):
        args = [f"--{key}={value}" for key, value in options.items()]
        out = self.project(name, "queue", "add", kind, title, "--from", f"w-{name}", "--card", card or title, *args,
                           env=env)
        ident = re.match(r"queued (\d+):", out)[1]
        if since:
            path = self.root / name / "project.md"
            path.write_text(re.sub(rf"(\| {ident} \| {kind} \| .*? \| )\d{{4}}-\d\d-\d\d \d\d:\d\d", rf"\g<1>{since}",
                                   path.read_text()))
        return re.search(r"fingerprint ([0-9a-f]{12})", out)[1]

    def inbox(self, *args, code=0, send_code=0):
        (self.fake / "threads.json").write_text(json.dumps(self.threads))
        result = subprocess.run([sys.executable, str(INBOX), str(self.root), *args], capture_output=True, text=True,
                                env={**self.env, "SEND_CODE": str(send_code)})
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def show(self):
        return json.loads(self.inbox("show", "--json").stdout)

    def sent(self):
        path = self.fake / "sent.jsonl"
        messages = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        path.unlink(missing_ok=True)
        return messages

    def woken(self):
        messages = self.sent()
        self.assertLessEqual(len(messages), 1, messages)
        self.assertTrue(all(message["to"] == "main" for message in messages))
        return messages[0]["message"] if messages else None

    def test_show_orders_every_projects_asks_as_their_coordinators_would(self):
        self.ask("alpha", "call", "keep the v1 export", since="2026-12-01 09:00")
        self.ask("alpha", "do", "pull the dotfiles", since="2026-11-30 09:00")
        self.ask("beta", "call", "drop the beta flag", since="2026-11-29 09:00")
        self.ask("beta", "stuck", "review-quality stalled", since="2026-12-02 09:00")
        self.assertEqual([ask["key"] for ask in self.show()["asks"]],
                         ["beta#2", "beta#1", "alpha#1", "alpha#2"], "stuck runs, calls, then Do items, oldest first")
        self.project("alpha", "priority", "set", "the export first", "--match", "export")
        self.assertEqual([ask["key"] for ask in self.show()["asks"]], ["alpha#1", "beta#2", "beta#1", "alpha#2"])
        path = self.root / "priority.md"
        path.write_text(re.sub(r"^- \S+ \S+ · (\S+) · until \S+ \S+ ·", r"- 2026-01-01 09:00 · \1 · until 2999-01-01 00:00 ·",
                               path.read_text(), flags=re.M))
        self.assertEqual([ask["key"] for ask in self.show()["asks"]], ["alpha#2", "alpha#1", "beta#2", "beta#1"],
                         "what waited a day under it goes first, oldest first")
        own = [line.split()[0] for line in self.project("alpha", "queue", "show").splitlines() if line.startswith("  ")]
        self.assertEqual(own, ["2", "1"], "as alpha's own queue has it")

    def test_each_ask_carries_its_card_fingerprint_and_coordinator(self):
        fingerprint = self.ask("alpha", "call", "keep the v1 export", card="**Keep it?**\n\na. Yes\nb. No",
                               batch="post")
        [ask] = self.show()["asks"]
        self.assertEqual({key: value for key, value in ask.items() if key != "since"}, {
            "key": "alpha#1", "project": "alpha", "id": 1, "kind": "call", "name": "keep the v1 export",
            "source": "w-alpha", "batch": "post", "card": "**Keep it?**\n\na. Yes\nb. No", "fingerprint": fingerprint,
            "coordinator": "lead-alpha", "coordinatorLink": "t3-thread://v2/env/lead-alpha", "sent": None})
        self.assertRegex(ask["since"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_an_ask_queued_before_cards_shows_no_card(self):
        self.ask("alpha", "call", "keep the v1 export")
        (self.root / "alpha" / "cards" / "1.md").unlink()
        [ask] = self.show()["asks"]
        self.assertIsNone(ask["card"])
        self.project("alpha", "queue", "done", "1", "--answer", "a", "--if", ask["fingerprint"])

    def test_next_names_the_asks_the_top_ones_coordinator_puts_on_its_card(self):
        self.assertEqual(self.show()["next"], [])
        self.ask("alpha", "call", "post the release note", batch="post", since="2026-12-01 09:00")
        self.ask("alpha", "call", "keep the v1 export", since="2026-12-01 10:00")
        self.ask("alpha", "call", "post the changelog", batch="post", since="2026-12-01 11:00")
        self.ask("beta", "call", "drop the beta flag", since="2026-12-02 09:00")
        self.assertEqual(self.show()["next"], ["alpha#1", "alpha#3"], "the top ask and the rest of its batch")
        for ident in (1, 3):
            self.project("alpha", "queue", "done", str(ident), "--answer", "yes · the user: 'a'")
        stack = [self.ask("gamma", "call", f"merge layer {n}", batch="merge:export", since="2026-11-30 09:00")
                 for n in range(1, 6)]
        self.assertEqual(self.show()["next"], [f"gamma#{n}" for n in range(1, 6)], "a stack goes whole, past four")
        for n, fingerprint in enumerate(stack, start=1):
            self.inbox("sent", f"gamma#{n}", fingerprint)
        self.assertEqual(self.show()["next"], ["alpha#2"], "an ask whose answer went is left out")

    def test_a_project_whose_coordinator_is_on_another_machine_is_left_to_its_main(self):
        self.ask("alpha", "call", "keep the v1 export")
        self.ask("remote", "call", "ship the Mac build", env="mac")
        self.assertEqual([ask["key"] for ask in self.show()["asks"]], ["alpha#1"])

    def test_a_folder_it_cant_read_is_named_and_the_rest_still_show(self):
        self.ask("alpha", "call", "keep the v1 export")
        self.ask("broken", "call", "ship it")
        path = self.root / "broken" / "project.md"
        path.write_text(path.read_text().replace("| # | Kind |", "| Kind | # |"))
        shown = self.show()
        self.assertEqual([ask["key"] for ask in shown["asks"]], ["alpha#1"])
        self.assertEqual([entry["project"] for entry in shown["unread"]], ["broken"])
        self.assertIn("header", shown["unread"][0]["reason"])

    def test_plain_show_lists_each_ask_with_its_age_and_whether_its_answer_went(self):
        self.assertEqual(self.inbox("show").stdout, "Nothing needs you.\n")
        old = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 3 * 3600 - 60))
        fingerprint = self.ask("alpha", "call", "keep the v1 export", since=old)
        self.ask("beta", "do", "pull the dotfiles")
        self.inbox("sent", "alpha#1", fingerprint)
        self.assertEqual(self.inbox("show").stdout, "2 need you\n- alpha · call · 3 h · keep the v1 export · answer sent\n"
                                                    "- beta · do · 0 min · pull the dotfiles\n")

    def test_without_a_registered_main_tick_sends_nothing(self):
        self.ask("alpha", "call", "keep the v1 export")
        result = self.inbox("tick", "--send")
        self.assertEqual((result.stdout, result.stderr, self.sent()), ("", "", []))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["alpha"])

    def test_register_twice_changes_nothing(self):
        self.inbox("register", "main")
        path = self.root / "main.json"
        before = (path.read_text(), path.stat().st_mtime_ns)
        self.inbox("register", "main")
        self.assertEqual((path.read_text(), path.stat().st_mtime_ns), before)
        self.assertEqual(json.loads(before[0]), {"thread": "main"})

    def test_a_new_ask_wakes_main_once(self):
        self.inbox("register", "main")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "nothing open, nothing sent")
        self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.assertEqual(self.woken(), '<needs-you count="1">\n- alpha · call · 0 min · keep the v1 export\n'
                                       f"</needs-you>\nRead the inbox with {INBOX} {self.root} show --json and "
                                       "handle it with /main-session.")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())

    def test_a_revised_card_wakes_main_again_listing_every_open_ask(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.ask("beta", "call", "drop the beta flag")
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="2">', self.woken())
        self.project("beta", "queue", "card", "1", "Drop the beta flag now that #12 merged?")
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="2">\n- alpha · call · 0 min · keep the v1 export\n'
                      "- beta · call · 0 min · drop the beta flag\n", self.woken())

    def test_a_sent_answer_leaves_the_open_set(self):
        self.inbox("register", "main")
        fingerprint = self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.woken()
        self.inbox("sent", "alpha#1", fingerprint)
        self.inbox("sent", "alpha#1", fingerprint)
        [ask] = self.show()["asks"]
        self.assertRegex(ask["sent"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
        self.ask("beta", "call", "drop the beta flag")
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="1">\n- beta · call', self.woken(), "the answered ask isn't listed")
        self.project("alpha", "queue", "card", "1", "Keep the v1 export for two releases?")
        self.inbox("tick", "--send")
        self.assertIn("- alpha · call · 0 min · keep the v1 export", self.woken(),
                      "an answer to an older card leaves the revised one open")

    def test_closing_an_ask_wakes_nothing(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.ask("alpha", "call", "drop the beta flag")
        self.inbox("tick", "--send")
        self.woken()
        self.project("alpha", "queue", "done", "1", "--answer", "yes · the user: 'a'")
        self.inbox("tick", "--send")
        self.project("alpha", "queue", "done", "2", "--answer", "yes · the user: 'a'")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())

    def test_a_failed_main_run_with_open_asks_wakes_it_once_per_run(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.woken()
        self.threads["main"] = thread("failed", 2)
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="1">', self.woken(), "the question the failed run lost")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())
        self.threads["main"] = thread("interrupted", 3)
        self.inbox("tick", "--send")
        self.assertIsNotNone(self.woken())
        self.project("alpha", "queue", "done", "1", "--answer", "yes · the user: 'a'")
        self.threads["main"] = thread("cancelled", 4)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "nothing open, nothing lost")

    def test_a_turn_under_way_is_left_to_end_before_main_is_woken(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.threads["main"] = thread("running", 2)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())
        self.threads["main"] = thread("completed", 2)
        self.inbox("tick", "--send")
        self.assertIsNotNone(self.woken())

    def test_asks_that_open_while_main_holds_a_question_wake_nothing_once_the_user_defers(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.woken()
        self.threads["main"] = thread("waiting", 2, asked=1)
        self.ask("beta", "call", "drop the beta flag")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "Main reads the inbox again when the user answers its question")
        self.threads["main"] = thread("completed", 2)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "the user deferred both asks, so they don't come back")
        self.ask("gamma", "do", "pull the dotfiles")
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="3">', self.woken(), "a new ask wakes Main with every open ask")

    def test_a_failed_send_writes_no_state_so_the_next_tick_retries(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.assertIn("t3 thread send", self.inbox("tick", "--send", code=1, send_code=1).stderr)
        self.assertFalse((self.root / "main-wake.json").exists())
        self.sent()
        self.inbox("tick", "--send")
        self.assertIsNotNone(self.woken())

    def test_an_unreadable_main_thread_is_logged_and_writes_no_state(self):
        self.inbox("register", "gone")
        self.ask("alpha", "call", "keep the v1 export")
        result = self.inbox("tick", "--send")
        self.assertRegex(result.stderr, r"\d\dZ .*gone")
        self.assertEqual((self.sent(), (self.root / "main-wake.json").exists()), ([], False))

    def test_a_new_main_thread_is_woken_for_every_open_ask(self):
        self.threads["other"] = thread("completed", 1)
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.woken()
        self.inbox("register", "other")
        self.inbox("tick", "--send")
        self.assertEqual([message["to"] for message in self.sent()], ["other"])

    def test_a_dry_tick_prints_the_wake_without_sending_or_saving(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        (self.root / ".tick").touch()
        self.assertTrue(self.inbox("tick").stdout.startswith('<needs-you count="1">\n- alpha · call'))
        self.assertEqual((self.sent(), (self.root / "main-wake.json").exists()), ([], False))

    def test_a_dry_tick_warns_while_the_timer_is_stale(self):
        warning = "the tick timer hasn't run in 20 minutes"
        self.assertIn(warning, self.inbox("tick").stdout)
        self.root.mkdir()
        (self.root / ".tick").touch()
        self.assertNotIn(warning, self.inbox("tick").stdout)
        os.utime(self.root / ".tick", (time.time() - 1300,) * 2)
        self.assertIn(warning, self.inbox("tick").stdout)
        self.assertNotIn(warning, self.inbox("tick", "--send").stdout)

    def test_with_nothing_open_main_is_not_read(self):
        self.inbox("register", "gone")
        fingerprint = self.ask("alpha", "call", "keep the v1 export")
        self.inbox("sent", "alpha#1", fingerprint)
        result = self.inbox("tick", "--send")
        self.assertEqual((result.stderr, (self.fake / "t3-calls.jsonl").exists()), ("", False))

    def test_tick_sh_wakes_main_after_the_projects_and_stamps_its_run(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        (self.fake / "threads.json").write_text(json.dumps(self.threads))
        subprocess.run([str(HERE / "tick.sh"), str(self.root)], env=self.env, check=True)
        self.assertIsNotNone(self.woken())
        self.assertLess(time.time() - (self.root / ".tick").stat().st_mtime, 60)


if __name__ == "__main__":
    unittest.main()
