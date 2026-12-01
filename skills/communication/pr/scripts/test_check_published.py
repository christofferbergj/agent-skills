import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check-published.py")
problems = runpy.run_path(str(SCRIPT))["problems"]
host = "https://github.com/user-attachments/assets/"


class PublishedEvidenceTest(unittest.TestCase):
    def test_partial_pairs_and_appended_upload(self):
        html = (f'<h2>Evidence</h2><img alt="Before" src="{host}a">'
                f'<img alt="After" src="{host}b"><img alt="Phone before" src="{host}c">'
                f'<img alt="Phone after" src="./phone.png"><h2>Risk</h2>'
                f'<img alt="Phone after" src="{host}d">')
        expected = [("image", label) for label in ("Before", "After", "Phone before", "Phone after")]
        self.assertEqual(list(problems(html, expected)),
                         ["image 'Phone after': source is not a hosted attachment"])

    def test_new_state_and_labeled_player(self):
        html = (f'<h2>Evidence</h2><img alt="Empty" src="{host}a"><h3>Submit</h3>'
                f'<video><source src="{host}b"></video>')
        self.assertEqual(list(problems(html, [("image", "Empty"), ("video", "Submit")])), [])

    def test_still_frames_do_not_satisfy_an_expected_video(self):
        html = (f'<h2>Evidence</h2><img alt="Toolbar after" src="{host}toolbar">'
                f'<h3>Billing switch after</h3><img alt="Billing switch after" src="{host}still">')
        expected = [("image", "Toolbar after"), ("video", "Billing switch after")]
        self.assertEqual(list(problems(html, expected)),
                         ["video 'Billing switch after': found 0 matches in Evidence, expected one"])

    def test_fallback_is_not_published_proof(self):
        self.assertTrue(list(problems("<h2>Evidence</h2>Not attached: upload refused", [("image", "After")])))

    def test_reads_authenticated_rendered_body_through_gh(self):
        with tempfile.TemporaryDirectory() as directory:
            gh = Path(directory, "gh")
            gh.write_text(
                "#!/bin/sh\n"
                """[ "$*" = "api repos/team/app/pulls/42 -H Accept: application/vnd.github.html+json -q .body_html" ] || exit 2\n"""
                """printf '%s' '<h2>Evidence</h2><img alt="After" src="https://github.com/user-attachments/assets/after">'\n"""
            )
            gh.chmod(0o755)
            command = [sys.executable, SCRIPT, "team/app/42", "--image", "After"]
            env = dict(os.environ, PATH=directory)
            result = subprocess.run(command, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            missing = subprocess.run(command + ["--image", "Before"], env=env, capture_output=True, text=True)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("Before", missing.stderr)
