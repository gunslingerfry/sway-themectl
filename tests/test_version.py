"""The version: never lower than the newest release tag, so that a release cannot forget to raise it."""

import re
import shutil
import subprocess
import sys
import unittest

from fixture import REPO, TOOL


def numbers(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def padded(*versions: tuple[int, ...]) -> list[tuple[int, ...]]:
    """The versions with zeros added to the same length, so that 1.0 and 1.0.0 compare equal."""
    width = max(len(version) for version in versions)
    return [version + (0,) * (width - len(version)) for version in versions]


class VersionTests(unittest.TestCase):
    def git(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=False)

    def test_the_version_is_not_lower_than_the_newest_release_tag(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        top = self.git("rev-parse", "--show-toplevel")
        if top.returncode != 0 or top.stdout.strip() != str(REPO):
            self.skipTest("not run from a git checkout of the repository")
        tags = [found.group(1) for tag in self.git("tag", "--list", "v*").stdout.split()
                if (found := re.fullmatch(r"v(\d+(?:\.\d+)*)", tag))]
        if not tags:
            self.skipTest("no v* tag")
        newest = max(tags, key=lambda tag: padded(numbers(tag), (0,) * 8)[0])
        out = subprocess.run([sys.executable, "-I", str(TOOL), "--version"], capture_output=True, text=True, check=True)
        version = out.stdout.split()[-1]
        mine, released = padded(numbers(version), numbers(newest))
        self.assertGreaterEqual(mine, released, f"VERSION {version} in bin/sway-themectl is lower than the tag "
                                                f"v{newest}; raise it in the commit that is tagged")


if __name__ == "__main__":
    unittest.main()
