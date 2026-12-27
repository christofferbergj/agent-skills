"""instances.py against fake T3 caches and a fake personal configuration. The rule under test: a
task takes the first account in the user's order that T3 doesn't read as out of usage.
Run: python3 -m unittest discover -s skills/agents/swarm/scripts/tests"""
from __future__ import annotations
import json, os, pathlib, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "instances.py"
NOW = datetime.now(timezone.utc)
DRIVERS = {"codex": "codex", "team": "claudeAgent", "work": "claudeAgent", "own": "claudeAgent",
           "gemini": "antigravity"}
ORDER = ["work", "own", "team"]  # the user's order: work and own fall back to each other, then team
LISTING = {"team": "claudeAgent", "own": "claudeAgent", "work": "claudeAgent"}  # T3's Claude listing, not the user's order


def models(claude: str = "claude-opus-5-6", **chosen: str) -> tuple:
    """--model values: every Claude instance on `claude` and Codex on gpt-6.3-astra, unless chosen."""
    picked = {i: claude for i, d in DRIVERS.items() if d == "claudeAgent"} | {"codex": "gpt-6.3-astra"} | chosen
    return tuple(f"{i}={m}" for i, m in picked.items())


def stamp(delta: timedelta) -> str:
    return (NOW + delta).isoformat().replace("+00:00", "Z")


def window(ident: str, used: int, resets: timedelta | None = timedelta(hours=10)) -> dict:
    found = {"id": ident, "label": ident, "usedPercent": used}
    if resets is not None:
        found["resetsAt"] = stamp(resets)
    return found


class Picker(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.home.name)
        self.caches = root / "t3" / "caches"
        self.caches.mkdir(parents=True)
        self.config = root / "config.json"
        self.config.write_text(json.dumps({"instanceOrder": ORDER}))
        for instance in DRIVERS:
            self.reading(instance, [window("seven_day", 40)])

    def tearDown(self):
        self.home.cleanup()

    def reading(self, instance, windows, *, age=timedelta(minutes=2)):
        usage = {"checkedAt": stamp(-age), "windows": windows}
        (self.caches / f"{instance}.json").write_text(json.dumps({"usageLimits": usage}))

    def out(self, *instances, resets=timedelta(hours=16)):
        for instance in instances:
            self.reading(instance, [window("seven_day", 100, resets)])

    def run_picker(self, *args, home="work", listed=DRIVERS, model=models(), t3_home=None):
        env = {**os.environ, "T3CODE_HOME": t3_home or str(self.caches.parent), "PSTACK_CONFIG": str(self.config)}
        command = [sys.executable, str(SCRIPT), *(["--home", home] if home else []),
                   "--listed", *(f"{i}={d}" for i, d in listed.items())]
        for value in model:
            command += ["--model", value]
        done = subprocess.run([*command, *args], capture_output=True, text=True, env=env)
        return done.returncode, json.loads(done.stdout) if done.returncode == 0 else done.stderr

    def states(self, result):
        return {row["instance"]: row["state"] for row in result["order"]}

    def test_a_free_home_runs_the_task(self):
        code, result = self.run_picker()
        self.assertEqual((code, result["pick"]), (0, "work"))

    def test_work_out_falls_back_to_own(self):
        self.out("work")
        _, result = self.run_picker()
        self.assertEqual(result["pick"], "own")
        self.assertEqual(result["order"][0]["until"], stamp(timedelta(hours=16)).replace("Z", "+00:00"))

    def test_own_out_falls_back_to_work_before_team(self):
        self.out("own")
        _, result = self.run_picker(home="own")
        self.assertEqual([row["instance"] for row in result["order"]][:3], ["own", "work", "team"])
        self.assertEqual(result["pick"], "work")

    def test_team_is_the_last_claude_account(self):
        self.out("work", "own")
        self.assertEqual(self.run_picker()[1]["pick"], "team")

    def test_codex_follows_every_claude_account_and_another_vendor_never_runs(self):
        self.out("work", "own", "team")
        _, result = self.run_picker()
        self.assertEqual(result["pick"], "codex")
        self.assertNotIn("gemini", self.states(result))

    def test_every_account_out_waits_for_the_earliest_reset(self):
        self.out("work", "own", resets=timedelta(hours=20))
        self.out("team", resets=timedelta(hours=5))
        self.out("codex", resets=timedelta(hours=9))
        _, result = self.run_picker()
        self.assertIsNone(result["pick"])
        self.assertEqual(result["nextReset"], stamp(timedelta(hours=5)).replace("Z", "+00:00"))

    def test_the_earliest_reset_is_compared_as_a_time_not_text(self):
        self.out("work", "own", "team")
        later = (NOW + timedelta(hours=1)).astimezone(timezone(timedelta(hours=5))).isoformat()
        self.reading("codex", [{"id": "primary", "usedPercent": 100, "resetsAt": later}])
        self.out("team", resets=timedelta(hours=2))
        _, result = self.run_picker()
        self.assertEqual(datetime.fromisoformat(result["nextReset"]), NOW + timedelta(hours=1))
        self.assertTrue(result["nextReset"].endswith("+00:00"), result["nextReset"])

    def assert_rechecks_within_the_hour(self, result):
        wake = datetime.fromisoformat(result["nextReset"]) - NOW
        self.assertTrue(timedelta(minutes=55) < wake <= timedelta(hours=1, minutes=1), wake)

    def test_an_undated_exhaustion_rechecks_within_the_hour(self):
        self.out("work", "own", "team", "codex", resets=None)
        self.assert_rechecks_within_the_hour(self.run_picker()[1])

    def test_a_held_account_rechecks_within_the_hour_before_a_later_reset(self):
        self.out("work", "own", "team", "codex", resets=timedelta(hours=5))
        self.reading("own", [window("seven_day", 99, timedelta(hours=10))], age=timedelta(minutes=3))
        _, result = self.run_picker("--held", f"own={stamp(-timedelta(minutes=1))}")
        self.assertIsNone(result["pick"])
        self.assert_rechecks_within_the_hour(result)

    def test_a_scoped_window_limits_only_its_model(self):
        self.reading("work", [window("seven_day", 50), window("seven_day_fable", 100), window("seven_day_opus_5_6", 90)])
        self.assertEqual(self.run_picker(model=models("claude-fable-5-2"))[1]["pick"], "own")
        self.assertEqual(self.run_picker()[1]["pick"], "work")
        self.reading("work", [window("seven_day", 50), window("seven_day_opus_5_6", 100)])
        self.assertEqual(self.run_picker()[1]["pick"], "own")

    def test_each_vendor_is_read_against_its_own_model(self):
        self.out("codex")
        self.reading("work", [window("seven_day", 50), window("seven_day_fable", 100)])
        _, result = self.run_picker(home="codex", model=models("claude-fable-5-2"))
        self.assertEqual(result["pick"], "own")

    def test_an_undated_full_window_leaves_the_reset_unknown(self):
        self.reading("work", [window("five_hour", 100, None), window("seven_day", 100, timedelta(hours=20))])
        _, result = self.run_picker()
        self.assertEqual((self.states(result)["work"], result["order"][0]["until"]), ("out", None))

    def test_a_window_whose_reset_passed_is_free(self):
        self.reading("work", [window("seven_day", 100, -timedelta(minutes=5))])
        self.assertEqual(self.run_picker()[1]["pick"], "work")

    def test_an_old_reading_still_proves_a_dated_exhaustion(self):
        self.reading("work", [window("seven_day", 100, timedelta(hours=20))], age=timedelta(hours=2))
        _, result = self.run_picker()
        self.assertEqual((result["pick"], self.states(result)["work"]), ("own", "out"))

    def test_an_old_reading_with_room_is_unknown_and_still_runs(self):
        self.reading("work", [window("seven_day", 60)], age=timedelta(hours=2))
        _, result = self.run_picker()
        self.assertEqual((result["pick"], self.states(result)["work"]), ("work", "unknown"))

    def test_an_old_undated_exhaustion_is_unknown_and_still_runs(self):
        self.reading("work", [window("seven_day", 100, None)], age=timedelta(hours=2))
        _, result = self.run_picker()
        self.assertEqual((result["pick"], self.states(result)["work"]), ("work", "unknown"))

    def test_a_limit_notice_newer_than_the_reading_holds_the_account(self):
        self.reading("work", [window("seven_day", 99)], age=timedelta(minutes=3))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(minutes=1))}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("own", "held"))

    def test_a_hold_lifts_at_the_soonest_reset_after_the_notice(self):
        self.reading("work", [window("five_hour", 100, -timedelta(minutes=30)), window("seven_day", 50, timedelta(days=3))],
                     age=timedelta(hours=2))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(hours=1, minutes=30))}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("work", "unknown"))

    def test_a_hold_lifts_at_the_soonest_reset_of_any_model(self):
        self.reading("work", [window("seven_day_fable", 100, -timedelta(hours=1)), window("seven_day", 20, timedelta(hours=10))],
                     age=timedelta(hours=4))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(hours=3))}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("work", "unknown"))

    def test_a_dated_hold_wakes_the_timer_at_that_reset(self):
        self.out("own", "team", "codex", resets=timedelta(hours=20))
        self.reading("work", [window("five_hour", 99, timedelta(minutes=30))], age=timedelta(minutes=3))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(minutes=1))}")
        self.assertEqual((result["pick"], result["nextReset"]), (None, stamp(timedelta(minutes=30)).replace("Z", "+00:00")))

    def test_a_reset_before_the_notice_never_lifts_it(self):
        self.reading("work", [window("five_hour", 100, -timedelta(hours=2))], age=timedelta(hours=3))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(hours=1))}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("own", "held"))

    def test_a_notice_older_than_the_longest_window_no_longer_holds(self):
        _, result = self.run_picker("--unread", "--held", f"work={stamp(-timedelta(days=7, minutes=1))}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("work", "unknown"))

    def test_unread_sets_the_readings_aside_and_keeps_the_notices(self):
        self.out("work")
        _, result = self.run_picker("--unread", "--held", f"own={stamp(-timedelta(days=7) + timedelta(minutes=1))}")
        self.assertEqual((result["pick"], self.states(result)["own"]), ("work", "held"))

    def test_a_reading_newer_than_the_notice_replaces_it(self):
        self.reading("work", [window("seven_day", 20)], age=timedelta(minutes=1))
        _, result = self.run_picker("--held", f"work={stamp(-timedelta(hours=6))}")
        self.assertEqual(result["pick"], "work")

    def test_an_account_without_a_reading_keeps_its_place(self):
        self.out("work")
        (self.caches / "own.json").unlink()
        _, result = self.run_picker()
        self.assertEqual((result["pick"], self.states(result)["own"]), ("own", "unknown"))

    def test_a_t3_home_of_an_unknown_user_has_no_readings(self):
        self.out("work")
        code, result = self.run_picker(t3_home="~no-such-user/t3")
        self.assertEqual((code, result["pick"]), (0, "work"))

    def test_a_reading_counts_only_its_usable_windows(self):
        cases = ((1, "unknown"), ([1], "unknown"), ([{"id": "seven_day"}], "unknown"),
                 ([0, window("seven_day", 100)], "out"))
        for windows, expected in cases:
            with self.subTest(windows=windows):
                self.reading("work", windows, age=timedelta(0))
                code, result = self.run_picker()
                self.assertEqual(code, 0, result)
                self.assertEqual(self.states(result)["work"], expected)

    def test_the_newest_notice_holds_whatever_order_notices_come_in(self):
        self.reading("work", [window("seven_day", 30)], age=timedelta(minutes=2))
        newer, older = stamp(-timedelta(minutes=1)), stamp(-timedelta(minutes=3))
        _, result = self.run_picker("--held", f"work={newer}", "--held", f"work={older}")
        self.assertEqual((result["pick"], self.states(result)["work"]), ("own", "held"))

    def test_one_flag_takes_several_values_like_listed(self):
        self.reading("work", [window("seven_day", 30)], age=timedelta(minutes=2))
        self.reading("own", [window("seven_day", 30)], age=timedelta(minutes=2))
        now = stamp(-timedelta(minutes=1))
        code, result = self.run_picker("--model", *models(), "--held", f"work={now}", f"own={now}", model=())
        self.assertEqual(code, 0, result)
        self.assertEqual((self.states(result)["work"], self.states(result)["own"]), ("held", "held"))

    def test_a_standing_rules_order_replaces_the_configured_one(self):
        self.out("work")
        self.assertEqual(self.run_picker("--order", "team", "own")[1]["pick"], "team")

    def test_an_unlisted_instance_never_runs(self):
        self.out("work")
        listed = {i: d for i, d in DRIVERS.items() if i != "own"}
        self.assertEqual(self.run_picker(listed=listed)[1]["pick"], "team")

    def test_without_a_configuration_the_order_keeps_the_listed_order(self):
        self.config.unlink()
        self.out("own")
        code, result = self.run_picker(home="own")
        self.assertEqual((code, [row["instance"] for row in result["order"]][:3]), (0, ["own", "team", "work"]))

    def test_an_account_is_out_until_its_last_full_window_resets(self):
        self.reading("work", [window("five_hour", 100, timedelta(hours=2)), window("seven_day", 100, timedelta(hours=30))])
        _, result = self.run_picker()
        self.assertEqual(result["order"][0]["until"], stamp(timedelta(hours=30)).replace("Z", "+00:00"))
        self.assertNotIn("nextReset", result)

    def test_an_unavailable_reading_is_unknown(self):
        self.out("work")
        for windows in ([], [window("seven_day", 20, timedelta(minutes=-30))]):  # T3 keeps old windows
            with self.subTest(windows=windows):
                (self.caches / "own.json").write_text(json.dumps({"usageLimits": {
                    "checkedAt": stamp(timedelta(0)), "windows": windows, "unavailable": {"reason": "probeFailed"}}}))
                _, result = self.run_picker("--held", f"own={stamp(-timedelta(hours=1))}")
                self.assertEqual((result["pick"], self.states(result)["own"]), ("team", "held"))

    def test_an_unavailable_reading_still_proves_a_dated_exhaustion(self):
        (self.caches / "work.json").write_text(json.dumps({"usageLimits": {
            "checkedAt": stamp(-timedelta(hours=3)), "unavailable": {"reason": "probeFailed"},
            "windows": [window("seven_day", 100, timedelta(hours=5)), window("five_hour", 20)]}}))
        _, result = self.run_picker()
        self.assertEqual((result["pick"], self.states(result)["work"]), ("own", "out"))

    def test_a_broken_configuration_is_a_usage_error(self):
        for configuration in ({"instanceOrder": "own"}, ORDER):
            with self.subTest(configuration=configuration):
                self.config.write_text(json.dumps(configuration))
                code, error = self.run_picker()
                self.assertEqual(code, 2)
                self.assertIn(str(self.config), error)

    def test_a_notice_time_without_a_date_is_a_usage_error(self):
        code, error = self.run_picker("--held", "work=3pm")
        self.assertEqual(code, 2)
        self.assertIn("--held", error)

    def test_each_instance_is_read_against_its_own_model(self):
        self.out("work")
        self.reading("own", [window("seven_day", 50), window("seven_day_fable", 100)])
        self.assertEqual(self.run_picker(model=models(own="claude-fable-5-2"))[1]["pick"], "team")
        self.assertEqual(self.run_picker()[1]["pick"], "own")

    def test_a_model_without_its_instance_is_a_usage_error(self):
        code, error = self.run_picker(model=("claude-opus-5-6",))
        self.assertEqual(code, 2)
        self.assertIn("ID=VALUE", error)

    def test_an_instance_in_the_order_without_a_model_is_a_usage_error(self):
        code, error = self.run_picker(model=tuple(m for m in models() if not m.startswith("codex=")))
        self.assertEqual(code, 2)
        self.assertIn("codex", error)

    def test_without_a_home_the_first_free_account_in_the_users_order_runs(self):
        _, result = self.run_picker(home=None, listed=LISTING)
        self.assertEqual((result["pick"], [row["instance"] for row in result["order"]]), ("work", ["work", "own", "team"]))
        self.out("work")
        self.assertEqual(self.run_picker(home=None, listed=LISTING)[1]["pick"], "own")

    def test_without_a_home_an_order_entry_that_isnt_listed_is_skipped(self):
        listed = {i: d for i, d in LISTING.items() if i != "work"}
        _, result = self.run_picker(home=None, listed=listed)
        self.assertEqual((result["pick"], [row["instance"] for row in result["order"]]), ("own", ["own", "team"]))

    def test_without_a_home_or_a_configured_order_the_listing_decides(self):
        self.config.unlink()
        self.assertEqual(self.run_picker(home=None, listed=LISTING)[1]["pick"], "team")
        self.out("team")
        self.assertEqual(self.run_picker(home=None, listed=LISTING)[1]["pick"], "own")

    def test_without_a_home_accounts_a_partial_order_leaves_out_follow_it_in_listing_order(self):
        self.out("own")
        _, result = self.run_picker("--order", "own", home=None, listed=LISTING)
        self.assertEqual((result["pick"], [row["instance"] for row in result["order"]]), ("team", ["own", "team", "work"]))

    def test_a_home_no_longer_listed_is_a_usage_error(self):
        code, error = self.run_picker(home="retired")
        self.assertEqual(code, 2)
        self.assertIn("retired", error)


if __name__ == "__main__":
    unittest.main()
