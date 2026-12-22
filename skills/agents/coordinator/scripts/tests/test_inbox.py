"""inbox.py and tick.sh against coordinator projects made with project.py and a fake `t3` on
PATH. The rule under test: ◉ Main sees every open ask in its coordinator's order, and the tick
wakes it once for each ask it hasn't seen, never while its turn runs, and never for an ask the
user put off until its card changes. A queue change names Main's thread and the items it changed
while Main holds a question.
Run: python3 -m unittest discover -s skills/agents/coordinator/scripts/tests"""
import json, os, pathlib, re, subprocess, sys, tempfile, time, unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
INBOX, PROJECT = HERE / "inbox.py", HERE / "project.py"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_tick import fake_t3, sent_messages, thread  # noqa: E402


def ago(minutes):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - minutes * 60))


class Inbox(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = pathlib.Path(temporary.name).resolve()  # macOS keeps it behind a symlink; inbox.py prints real paths
        self.root = folder / "coordinator"
        self.fake = folder / "fake"
        self.env = fake_t3(self.fake)
        self.threads = {"main": thread("completed", 1)}

    def project(self, name, *args, env="env", code=0, stdin=None):
        folder = self.root / name
        if not (folder / "project.md").exists():
            subprocess.run([sys.executable, str(PROJECT), str(folder), "init", "--project", name,
                            "--coordinator", f"<t3-thread://v2/{env}/lead-{name}>", "--checkout", "/tmp",
                            "--goal", "g", "--proof", "p"], check=True, capture_output=True)
        (self.fake / "threads.json").write_text(json.dumps(self.threads))  # a queue command reads ◉ Main's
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
        return sent_messages(self.fake)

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
            "coordinator": "lead-alpha", "coordinatorLink": "t3-thread://v2/env/lead-alpha", "sent": None, "deferred": None})
        self.assertRegex(ask["since"], r"^\d{4}-\d\d-\d\d \d\d:\d\d$")

    def test_an_ask_queued_before_cards_shows_no_card(self):
        self.ask("alpha", "call", "keep the v1 export")
        (self.root / "alpha" / "cards" / "1.md").unlink()
        [ask] = self.show()["asks"]
        self.assertIsNone(ask["card"])
        self.project("alpha", "queue", "done", f"1@{ask['fingerprint']}", "--answer", "a")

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

    def test_a_stack_whose_lower_layer_changed_after_its_answer_is_asked_again_whole(self):
        lower, upper = (self.ask("alpha", "call", f"merge layer {n}", batch="merge:export") for n in (1, 2))
        for n, fingerprint in ((1, lower), (2, upper)):
            self.inbox("sent", f"alpha#{n}", fingerprint)
        self.assertEqual(self.show()["next"], [])
        self.project("alpha", "queue", "card", "1", "Merge the revised layer 1?")
        self.project("alpha", "queue", "done", f"1@{lower}", "--answer", "merge both", code=1)
        shown = self.show()
        self.assertEqual(shown["next"], ["alpha#1", "alpha#2"], "the unchanged upper layer comes back with it")
        self.assertEqual([ask["sent"] for ask in shown["asks"]], [None, None])
        self.inbox("sent", "alpha#1", shown["asks"][0]["fingerprint"])
        self.assertEqual(self.show()["next"], [], "the upper layer's earlier answer counts again")

    def test_a_stale_stack_answer_waiting_behind_a_fresh_one_leaves_no_layer_stranded(self):
        lower, upper = (self.ask("alpha", "call", f"merge layer {n}", batch="merge:export") for n in (1, 2))
        self.project("alpha", "queue", "card", "2", "Merge the revised layer 2?")
        revised = self.show()["asks"][1]["fingerprint"]
        self.project("alpha", "queue", "done", f"1@{lower}", f"2@{upper}", "--answer", "merge both", code=1)
        self.project("alpha", "queue", "done", f"1@{lower}", f"2@{revised}", "--answer", "merge both")
        self.assertEqual(self.show()["asks"], [])

    def test_a_lower_layers_pick_on_a_reopened_stack_puts_the_upper_layer_off(self):
        lower, upper = (self.ask("alpha", "call", f"merge layer {n}", batch="merge:export") for n in (1, 2))
        for n, fingerprint in ((1, lower), (2, upper)):
            self.inbox("sent", f"alpha#{n}", fingerprint)
        self.project("alpha", "queue", "card", "1", "Merge the revised layer 1?")
        revised = self.show()["asks"][0]["fingerprint"]
        self.inbox("sent", "alpha#1", revised)
        self.inbox("defer", "alpha#2", upper)
        self.project("alpha", "queue", "done", f"1@{revised}", "--answer", "merge layer 1")
        [ask] = self.show()["asks"]
        self.assertEqual((ask["sent"], bool(ask["deferred"])), (None, True), "what Main did last wins")

    def test_each_outcome_is_logged_once_until_main_does_the_other(self):
        fingerprint = self.ask("alpha", "do", "sign in to the console")
        for outcome in ("defer", "defer", "sent", "sent", "defer"):
            self.inbox(outcome, "alpha#1", fingerprint)
        log = [json.loads(line)["outcome"] for line in (self.root / "main-picks.jsonl").read_text().splitlines()]
        self.assertEqual(log, ["deferred", "sent", "deferred"])
        self.assertTrue(self.show()["asks"][0]["deferred"])

    def test_skip_passes_next_over_asks_whose_send_failed(self):
        self.ask("alpha", "stuck", "ask A")
        self.ask("beta", "call", "ask B")
        self.assertEqual(self.show()["next"], ["alpha#1"])
        skipped = json.loads(self.inbox("show", "--json", "--skip", "alpha#1").stdout)
        self.assertEqual((skipped["next"], len(skipped["asks"])), (["beta#1"], 2), "skipping isn't putting off")
        self.assertEqual(json.loads(self.inbox("show", "--json", "--skip", "alpha#1", "beta#1").stdout)["next"], [])

    def test_a_skipped_version_comes_back_once_its_card_changes(self):
        fingerprint = self.ask("alpha", "do", "publish the preview?")
        self.inbox("defer", "alpha#1", fingerprint)
        def review(*args):
            return json.loads(self.inbox("show", "--json", "--put-off", *args).stdout)["next"]
        self.assertEqual(review(f"--skip=alpha#1@{fingerprint}"), [], "the version the user put off in this review")
        self.project("alpha", "queue", "card", "1", "Publish the corrected preview?")
        self.assertEqual(json.loads(self.inbox("show", "--json", f"--skip=alpha#1@{fingerprint}").stdout)["next"],
                         ["alpha#1"], "a revised card is a new version")

    def test_a_skipped_stack_layer_holds_back_its_stack_and_skips_add_up(self):
        for n in (1, 2):
            self.ask("alpha", "call", f"merge layer {n}", batch="merge:export")
        self.ask("beta", "do", "approve the deploy")
        upper = self.show()["asks"][1]["fingerprint"]
        self.inbox("defer", "alpha#2", upper)
        def skipping(*args):
            return json.loads(self.inbox("show", "--json", *args).stdout)["next"]
        self.assertEqual(skipping("--skip", "alpha#1"), ["beta#1"], "the stack waits whole")
        self.assertEqual(skipping("--skip", "alpha#1", "--skip", "beta#1"), [], "repeated skips add up")

    def test_first_puts_a_handed_asks_card_before_the_queue_order(self):
        for n in range(1, 5):
            self.ask("alpha", "call", f"post note {n}", batch="post", since="2026-12-01 09:00")
        self.ask("beta", "call", "release today?", since="2026-12-02 09:00")
        for n in (1, 2):
            self.ask("gamma", "call", f"merge layer {n}", batch="merge:export", since="2026-12-03 09:00")
        def first(*args):
            return json.loads(self.inbox("show", "--json", *args).stdout)["next"]
        posts = [f"alpha#{n}" for n in range(1, 5)]
        self.assertEqual(first(), posts)
        self.assertEqual(first("--first", "beta#1"), ["beta#1"])
        self.assertEqual(first("--first", "alpha#2"), ["alpha#2", "alpha#1", "alpha#3", "alpha#4"],
                         "a handed ask leads its card, so a call of four questions holds it, and comes once")
        self.assertEqual(first("--first", "gamma#2"), ["gamma#1", "gamma#2"], "a stack goes whole")
        self.assertEqual(first("--first", "beta#1", "--skip", "beta#1"), posts, "a skipped ask isn't asked")
        self.assertEqual(first("--first", "gamma#1", "beta#1"), ["gamma#1", "gamma#2"], "the handed order wins")
        self.assertEqual(first("--first", "gamma#1", "--first", "beta#1"), ["gamma#1", "gamma#2"], "flags add up")
        self.inbox("sent", "beta#1", self.show()["asks"][4]["fingerprint"])
        self.assertEqual(first("--first", "beta#1"), posts, "an answered one still on its queue isn't asked again")
        self.project("beta", "queue", "done", "1", "--answer", "settled in the coordinator's thread")
        self.assertEqual(first("--first", "beta#1", "gamma#1"), ["gamma#1", "gamma#2"],
                         "a settled one passes to the next handed ask")

    def test_first_takes_a_handed_ask_open_or_put_off_whichever_asks_next_reads(self):
        self.ask("alpha", "call", "release today?", since="2026-12-01 09:00")
        self.inbox("defer", "beta#1", self.ask("beta", "do", "publish the preview?", since="2026-12-02 09:00"))
        def first(*args):
            return json.loads(self.inbox("show", "--json", *args).stdout)["next"]
        self.assertEqual(first("--put-off"), ["beta#1"])
        self.assertEqual(first("--put-off", "--first", "alpha#1"), ["alpha#1"], "an open ask the user answered")
        self.assertEqual(first("--first", "beta#1"), ["beta#1"], "a put-off ask handed back")

    def test_put_off_takes_next_from_the_put_off_asks_with_the_same_skips(self):
        for project in ("alpha", "beta", "gamma"):
            self.ask(project, "call", "approve?", since="2026-12-01 09:00")
        self.ask("delta", "call", "still open", since="2026-12-02 09:00")
        for ask in self.show()["asks"][:3]:
            self.inbox("defer", ask["key"], ask["fingerprint"])
        def put_off(*skips):
            return json.loads(self.inbox("show", "--json", "--put-off", *(f"--skip={key}" for key in skips)).stdout)["next"]
        self.assertEqual(self.show()["next"], ["delta#1"])
        self.assertEqual((put_off(), put_off("alpha#1"), put_off("alpha#1", "beta#1")),
                         (["alpha#1"], ["beta#1"], ["gamma#1"]))
        self.assertEqual(put_off("alpha#1", "beta#1", "gamma#1"), [])

    def test_show_names_every_coordinator_read_here_even_with_an_empty_queue(self):
        self.project("alpha", "queue", "show")
        self.assertEqual(self.show()["coordinators"], [{"project": "alpha", "coordinator": "lead-alpha",
                                                        "coordinatorLink": "t3-thread://v2/env/lead-alpha"}])

    def test_request_id_is_fixed_in_length_and_changes_with_any_card(self):
        def ident(*answered):
            return self.inbox("request-id", *answered).stdout.strip()
        stack = ["app#1@0123456789ab", "app#2@ba9876543210"]
        self.assertEqual(ident(*stack), ident(*stack))
        self.assertRegex(ident(*stack), r"^main-answer:[0-9a-f]{32}$")
        self.assertNotEqual(ident(*stack), ident(stack[0], "app#2@ba9876543211"))
        self.assertNotEqual(ident(*stack), ident(stack[0]), "a lower-layers pick is another message")
        self.assertEqual(len(ident(*(f"a long project name#{n}@0123456789ab" for n in range(40)))), 44)
        self.assertIn("isn't an ask's key", self.inbox("request-id", "app#1", code=1).stderr)

    def test_forward_id_is_fixed_in_length_and_new_for_each_thread_item_and_project(self):
        def ident(project, item):
            return self.inbox("forward-id", project, item).stdout.strip()
        item = "turn-item:message:main-1:7"
        self.assertEqual(ident("export tool #2", item), ident("export tool #2", item), "a resend reuses it")
        self.assertRegex(ident("export tool #2", item), r"^main-forward:[0-9a-f]{32}$")
        self.assertNotEqual(ident("export tool #2", item), ident("export tool #2", item + "8"))
        self.assertNotEqual(ident("export tool #2", item), ident("release-notes", item))
        self.assertIn("takes a project and a thread item", self.inbox("forward-id", "", item, code=1).stderr)
        self.assertIn("takes a project and a thread item", self.inbox("forward-id", "release-notes", "", code=1).stderr)

    def test_an_answer_sent_after_the_user_put_an_ask_off_settles_it(self):
        fingerprint = self.ask("alpha", "do", "sign in to the console")
        self.inbox("defer", "alpha#1", fingerprint)
        self.inbox("sent", "alpha#1", fingerprint)
        [ask] = self.show()["asks"]
        self.assertEqual((bool(ask["sent"]), ask["deferred"]), (True, None))

    def test_the_top_ask_is_its_coordinators_first_even_when_their_times_run_backwards(self):
        self.ask("alpha", "call", "first", since="2026-10-25 02:58")
        self.ask("alpha", "call", "second", since="2026-10-25 02:02")
        shown = self.show()
        self.assertEqual(([ask["key"] for ask in shown["asks"]], shown["next"]), (["alpha#1", "alpha#2"], ["alpha#1"]))

    def test_a_project_folder_named_with_spaces_or_a_hash_round_trips_its_keys(self):
        fingerprint = self.ask("alpha", "call", "post the notes")
        (self.root / "alpha").rename(self.root / "Release #2 notes")
        self.assertEqual(self.show()["next"], ["Release #2 notes#1"])
        self.inbox("sent", "Release #2 notes#1", fingerprint)
        self.assertEqual(self.show()["next"], [])

    def test_a_project_with_no_coordinator_link_is_unread_since_no_answer_could_reach_it(self):
        self.ask("alpha", "call", "keep the v1 export")
        path = self.root / "alpha" / "project.md"
        path.write_text(path.read_text().replace("<t3-thread://v2/env/lead-alpha>", "(unknown)"))
        shown = self.show()
        self.assertEqual((shown["asks"], shown["next"], [entry["project"] for entry in shown["unread"]]),
                         ([], [], ["alpha"]))

    def test_a_project_that_cant_be_read_for_a_tick_doesnt_wake_main_again(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.ask("beta", "call", "drop the beta flag")
        self.inbox("tick", "--send")
        self.woken()
        path = self.root / "beta" / "project.md"
        text = path.read_text()
        path.write_text(text.replace("| # | Kind |", "| Kind | # |"))
        self.inbox("tick", "--send")
        path.write_text(text)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())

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
        fingerprint = self.ask("alpha", "call", "keep the v1 export", since=ago(3 * 60 + 1))
        self.ask("beta", "do", "pull the dotfiles", since=ago(3 * 1440 + 1))
        self.inbox("sent", "alpha#1", fingerprint)
        self.assertEqual(self.inbox("show").stdout, "1 needs you\n- alpha · call · 3 h · keep the v1 export · answer sent\n"
                                                    "- beta · do · 3 d · pull the dotfiles\n")

    def test_without_a_registered_main_tick_sends_nothing(self):
        self.ask("alpha", "call", "keep the v1 export")
        result = self.inbox("tick", "--send")
        self.assertEqual((result.stdout, result.stderr, self.sent()), ("", "", []))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["alpha"])

    def test_register_replaces_a_main_json_it_cant_read(self):
        self.root.mkdir()
        (self.root / "main.json").write_text("{cut off")
        self.inbox("register", "main")
        self.assertEqual(json.loads((self.root / "main.json").read_text()), {"thread": "main"})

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
        self.ask("alpha", "call", "keep the v1 export", since=ago(3 * 60 + 1))
        self.inbox("tick", "--send")
        self.assertEqual(self.woken(), '<needs-you count="1">\n- alpha · call · 3 h · keep the v1 export\n'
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
        woken = self.woken()
        self.assertIn('<needs-you count="2">\n- alpha · call · ', woken)
        self.assertRegex(woken, r"keep the v1 export\n- beta · call · .+ · drop the beta flag\n")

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
        self.assertRegex(self.woken(), r"- alpha · call · .+ · keep the v1 export",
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

    def test_a_failed_main_run_with_open_asks_wakes_it_once_and_not_its_retry(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.inbox("tick", "--send")
        self.woken()
        self.threads["main"] = thread("failed", 2)
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="1">', self.woken(), "the question the failed run lost")
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken())
        self.threads["main"] = thread("failed", 3)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "the retry's own run failed too, as on a usage limit")
        self.threads["main"] = thread("interrupted", 5)
        self.inbox("tick", "--send")
        self.assertIsNotNone(self.woken(), "a later run's failure")
        self.project("alpha", "queue", "done", "1", "--answer", "yes · the user: 'a'")
        self.threads["main"] = thread("cancelled", 7)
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

    def test_nothing_goes_out_while_main_holds_a_question(self):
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
        self.assertIn('<needs-you count="2">', self.woken(), "its turn ended without showing or deferring beta")

    def test_a_queue_change_names_mains_thread_and_its_items_while_main_holds_a_question_or_cant_be_read(self):
        def asking(keys):
            return f"◉ Main is asking the user a question in thread main, which may show {keys}"

        def queue(*args):
            return self.project("alpha", "queue", *args).splitlines()

        for title in ("keep the v1 export", "drop the beta flag", "rename the export", "post the notes"):
            self.ask("alpha", "call", title)
        self.threads["main"] = thread("waiting", 2, asked=1)
        self.assertNotIn("◉ Main", self.project("alpha", "queue", "card", "1", "Keep it?"), "no Main is registered")
        self.inbox("register", "main")
        self.threads["main"] = thread("running", 2)
        self.assertNotIn("◉ Main", self.project("alpha", "queue", "card", "1", "Keep it for now?"),
                         "Main asks nothing yet")
        self.threads["main"] = thread("waiting", 2, asked=1)
        self.assertIn(asking("[alpha#1]"), queue("card", "1", "Keep it for two releases?"))
        self.assertNotIn("◉ Main", self.project("alpha", "queue", "card", "1", "Keep it for two releases?"),
                         "a rewrite to the same card changes no version")
        self.assertIn(asking("[alpha#2] [alpha#3]"), queue("batch", "post", "2", "3"))
        self.assertIn(asking("[alpha#1]"), queue("batch", "post", "1", "2"),
                      "only the item the batch moved")
        self.assertIn(asking("[alpha#1] [alpha#2]"), queue("done", "1", "2", "--answer", "yes · the user: 'a'"))
        self.assertNotIn("◉ Main", self.project("alpha", "queue", "add", "call", "tag it", "--card", "Tag it?"))
        del self.threads["main"]
        self.assertIn("◉ Main's thread main can't be read, so it may be asking the user about [alpha#3]",
                      self.project("alpha", "queue", "done", "3", "--answer", "no · the user: 'b'"))
        self.ask("alpha", "call", "pin it")  # 6, beside 4 and 5, one for each main.json it can't use
        for ident, broken in zip("456", ("{", "[" * 1100 + "]" * 1100, json.dumps({"thread": chr(0xD800)}))):
            (self.root / "main.json").write_text(broken)
            self.assertIn(f"done {ident}:", self.project("alpha", "queue", "done", ident, "--answer", "no"),
                          "a check it can't make leaves the committed change's exit code alone")

    def test_a_project_folder_linked_elsewhere_names_its_items_as_the_inbox_does(self):
        self.ask("alpha", "call", "keep the v1 export")
        stored = self.root.parent / "stored-alpha"
        (self.root / "alpha").rename(stored)
        (self.root / "alpha").symlink_to(stored, target_is_directory=True)
        self.inbox("register", "main")
        self.threads["main"] = thread("waiting", 2, asked=1)
        self.assertEqual(self.show()["next"], ["alpha#1"])
        self.assertIn("◉ Main is asking the user a question in thread main, which may show [alpha#1]",
                      self.project("alpha", "queue", "done", "1", "--answer", "yes · the user: 'a'"))

    def test_a_main_json_naming_no_thread_id_registers_no_main(self):
        self.ask("alpha", "call", "keep the v1 export")
        for thread_id in (7, "main\u0000other"):
            (self.root / "main.json").write_text(json.dumps({"thread": thread_id}))
            self.assertIn("no ◉ Main is registered", self.inbox("tick").stdout)
            self.assertNotIn("◉ Main", self.project("alpha", "queue", "card", "1", "Keep it?"))

    def test_asks_the_user_put_off_leave_next_and_wake_nothing_until_their_card_changes(self):
        self.inbox("register", "main")
        first = self.ask("alpha", "do", "approve the deploy in the console")
        self.inbox("tick", "--send")
        self.woken()
        second = self.ask("beta", "call", "drop the beta flag")
        self.inbox("defer", "alpha#1", first)
        self.assertEqual(self.show()["next"], ["beta#1"], "a Do the user said not yet to makes way")
        self.inbox("defer", "beta#1", second)
        self.inbox("defer", "beta#1", second)
        self.threads["main"] = thread("completed", 2)
        self.inbox("tick", "--send")
        self.assertIsNone(self.woken(), "no tick saw the question, and the deferral holds")
        shown = self.show()
        self.assertEqual((shown["next"], [ask["deferred"] is not None for ask in shown["asks"]]), ([], [True, True]))
        self.assertIn("· put off", self.inbox("show").stdout)
        self.project("alpha", "queue", "card", "1", "1. Open the console.\n2. Approve deploy #88.")
        self.inbox("tick", "--send")
        self.assertIn('<needs-you count="1">\n- alpha · do', self.woken(), "a revised card opens it again")

    def test_sent_and_defer_refuse_what_isnt_an_ask_and_keep_their_logs_line_by_line(self):
        fingerprint = self.ask("alpha", "call", "keep the v1 export")
        self.root.joinpath("main-picks.jsonl").write_text('{"key": "alpha#1", "fingerprint": "cut off')
        self.assertIn("isn't an ask's key", self.inbox("defer", "alpha", fingerprint, code=1).stderr)
        self.inbox("defer", "alpha#1", fingerprint)
        self.assertIsNotNone(self.show()["asks"][0]["deferred"], "a line cut off doesn't swallow the next")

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

    def test_a_main_thread_with_no_status_is_unread_and_wakes_nothing(self):
        self.inbox("register", "main")
        self.ask("alpha", "call", "keep the v1 export")
        self.threads["main"] = {}
        self.assertIn("no thread with a status", self.inbox("tick", "--send").stderr)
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
        self.threads["main"] = thread("running", 2)
        self.assertEqual(self.inbox("tick").stdout.splitlines()[:2], [
            "◉ Main's turn is under way or holds a question, so nothing is sent until it ends", '<needs-you count="1">'],
            "Main's own setup reads what the tick would send")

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
