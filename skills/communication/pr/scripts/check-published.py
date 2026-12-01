"""Check expected captures in a GitHub pull request's rendered Evidence section."""

import argparse
from collections import defaultdict
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import re
import subprocess
from urllib.parse import urlsplit


def media_type(url):
    """Probe the signed CDN URL without following redirects or logging its query."""
    conn = HTTPSConnection(url.netloc, timeout=10)
    try:
        conn.request("HEAD", url.path + ("?" + url.query if url.query else ""))
        response = conn.getresponse()
        if response.status == 200:
            return response.headers.get_content_type()
    except (OSError, HTTPException, ValueError):
        pass
    finally:
        conn.close()
    return ""


class Evidence(HTMLParser):
    def __init__(self):
        super().__init__()
        self.heading = None
        self.title = ""
        self.active = False
        self.video_label = ""
        self.in_video = False
        self.media = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"h1", "h2", "h3"}:
            self.heading = tag
            self.title = ""
        elif self.active:
            if tag == "img":
                self.media["image", attrs.get("alt", "")].append(attrs.get("src", ""))
            if tag == "video":
                self.in_video = True
            if (tag == "video" or (tag == "source" and self.in_video)) and attrs.get("src"):
                self.media["video", self.video_label].append(attrs["src"])

    def handle_data(self, data):
        if self.heading:
            self.title += data

    def handle_endtag(self, tag):
        if tag == self.heading:
            if tag in {"h1", "h2"}:
                self.active = tag == "h2" and self.title.strip() == "Evidence"
                self.video_label = ""
            else:
                self.video_label = self.title.strip()
            self.heading = None
        elif tag == "video":
            self.in_video = False


def problems(html, expected, probe=media_type):
    evidence = Evidence()
    evidence.feed(html)
    seen = set()
    for kind, label in expected:
        urls = evidence.media[kind, label]
        name = f"{kind} '{label}'"
        if len(urls) != 1:
            yield f"{name}: found {len(urls)} matches in Evidence, expected one"
            continue
        url = urlsplit(urls[0])
        if url.scheme != "https" or url.netloc not in {
            "private-user-images.githubusercontent.com", "user-images.githubusercontent.com",
        }:
            yield f"{name}: source is not a hosted attachment"
            continue
        asset = (url.netloc, url.path)
        if not probe(url).startswith(kind + "/"):
            yield f"{name}: could not confirm a loadable {kind} source"
        elif asset in seen:
            yield f"{name}: repeats another expected capture"
        seen.add(asset)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", metavar="OWNER/REPO/NUMBER")
    for kind in ("image", "video"):
        parser.add_argument("--" + kind, action="append", default=[])
    args = parser.parse_args()
    expected = [(kind, label) for kind in ("image", "video") for label in getattr(args, kind)]
    if not expected or not re.fullmatch(r"[\w.-]+/[\w.-]+/[1-9]\d*", args.pr):
        parser.error("supply OWNER/REPO/NUMBER and the expected --image or --video labels")
    repo, number = args.pr.rsplit("/", 1)
    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/pulls/{number}", "-H",
         "Accept: application/vnd.github.html+json", "-q", ".body_html"],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise SystemExit(f"Could not read rendered Evidence (gh api exit {result.returncode}).")
    missing = list(problems(result.stdout, expected))
    if missing:
        raise SystemExit("\n".join(missing))
    print(f"Found all {len(expected)} expected captures in rendered Evidence.")


if __name__ == "__main__":
    main()
