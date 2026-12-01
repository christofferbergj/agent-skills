import os
import runpy
from unittest.mock import patch
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("check-published.py")
checker = runpy.run_path(str(SCRIPT))
host = "https://private-user-images.githubusercontent.com/"


def problems(html, expected):
    def probe(url):
        return "video/mp4" if url.path.endswith(".mp4") else "image/png"
    return checker["problems"](html, expected, probe)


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
                f'<video><source src="{host}b.mp4"></video>')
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
                """printf '%s' '<h2>Evidence</h2><img alt="After" src="https://private-user-images.githubusercontent.com/after.png">'\n"""
            )
            gh.chmod(0o755)
            with patch.dict(os.environ, PATH=directory), patch.object(sys, "argv", [
                str(SCRIPT), "team/app/42", "--image", "After",
            ]), patch("http.client.HTTPSConnection.getresponse") as response, patch(
                "http.client.HTTPSConnection.request"
            ):
                response.return_value.status = 200
                response.return_value.headers.get_content_type.return_value = "image/png"
                checker["main"]()
                sys.argv.extend(["--image", "Before"])
                with self.assertRaisesRegex(SystemExit, "Before"):
                    checker["main"]()

    def test_missing_attachment_and_movie_embedded_as_still(self):
        html = (f'<h2>Evidence</h2><img alt="Missing" src="https://github.com/user-attachments/assets/stale">'
                f'<img alt="After" src="{host}movie.mp4">')
        self.assertEqual(len(list(problems(html, [("image", "Missing"), ("image", "After")]))), 2)
