"""The command line: names, usage errors, manifest errors, list and current, status, and the script itself."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from fixture import TOOL, ToolCase

COMMANDS = ("list", "current", "status", "check", "packages", "include", "apply", "start", "stop", "rollback", "new",
            "build", "pick")


class FirstRunTests(ToolCase):
    """A machine with no ~/.config/themes yet."""

    def setUp(self):
        super().setUp()
        self.fresh = self.root / "fresh-home"
        self.fresh.mkdir()

    def made(self):
        return (self.fresh / ".config/themes").is_dir()

    def test_the_first_command_makes_the_themes_directory_and_says_so(self):
        for args, status in ((("list",), 0), (("check", "lcars"), 1), (("current",), 0), (("apply", "lcars"), 1),
                             (("packages", "lcars"), 1)):
            with self.subTest(args=args):
                result = self.ctl(*args, expect=status, HOME=str(self.fresh))
                self.assertIn("made ~/.config/themes/; put a theme set in it", result.stderr)
                self.assertTrue(self.made())
                self.assertEqual(os.listdir(self.fresh / ".config/themes"), [])
                (self.fresh / ".config/themes").rmdir()
        self.ctl("list", HOME=str(self.fresh))
        again = self.ctl("list", HOME=str(self.fresh))
        self.assertNotIn("made", again.stderr)
        self.assertIn("no themes in ~/.config/themes/ yet", again.stderr)
        self.assertEqual(again.stdout, "")

    def test_a_dry_run_and_a_look_at_the_help_make_nothing(self):
        for args, status in ((("apply", "lcars", "--dry-run"), 1), (("rollback", "--dry-run"), 0),
                             (("include", "lcars", "--dry-run"), 1), (("--version",), 0), (("--help",), 0)):
            with self.subTest(args=args):
                self.ctl(*args, expect=status, HOME=str(self.fresh))
                self.assertEqual(list(self.fresh.iterdir()), [])

    def test_a_home_that_cannot_take_the_directory_does_not_fail_the_command(self):
        config = self.fresh / ".config"
        config.mkdir(mode=0o555)
        self.addCleanup(config.chmod, 0o755)
        result = self.ctl("current", HOME=str(self.fresh))
        self.assertEqual((result.stdout, result.stderr), ("none\n", ""))
        self.assertFalse(self.made())
        (self.fresh / "elsewhere").mkdir()
        os.symlink(self.fresh / "nowhere", self.fresh / "elsewhere/themes")      # a link that points at nothing
        self.assertEqual(self.ctl("current", HOME=str(self.fresh)).stdout, "none\n")

    def test_a_themes_directory_that_is_there_is_left_as_it_is(self):
        before = self.whole_state()
        result = self.ctl("list")
        self.assertNotIn("made", result.stderr)
        self.ctl("check", "alpha")
        self.assertEqual(self.whole_state(), before)


class NameTests(ToolCase):
    def test_help_names_the_tool_and_every_command(self):
        out = self.ctl("--help").stdout
        self.assertTrue(out.startswith("usage: sway-themectl "))
        for command in COMMANDS:
            self.assertIn(command, out)

    def test_version_prints_the_name_and_a_three_part_number(self):
        self.assertRegex(self.ctl("--version").stdout, r"^sway-themectl \d+\.\d+\.\d+\n$")

    def test_errors_are_prefixed_with_the_tool_name(self):
        self.assertTrue(self.ctl("apply", "nope", expect=1).stderr.startswith("sway-themectl: error: "))

    def test_state_lives_under_its_own_name(self):
        self.ctl("apply", "alpha")
        self.assertEqual(sorted(os.listdir(self.home / ".local/state")), ["sway-themectl"])
        self.assertTrue({"journal.log", "ledger.json", "lock", "process-logs"} <= set(os.listdir(self.state)))

    def test_xdg_directories_do_not_move_anything(self):
        xdg_config, xdg_state = self.root / "xdg-config", self.root / "xdg-state"
        self.write(self.overlay / "tokens.json", '{"color": {"foreground": "#010203"}}')
        self.ctl("apply", "alpha", XDG_CONFIG_HOME=str(xdg_config), XDG_STATE_HOME=str(xdg_state))
        self.assertTrue((self.state / "ledger.json").is_file())
        self.assertIn("fg=#010203", (self.themes / "active/generated/colors.conf").read_text())
        self.assertFalse(xdg_config.exists() or xdg_state.exists())

    def test_removed_commands_are_usage_errors(self):
        for command in ("effects", "backup"):
            self.ctl(command, expect=2)


class UsageTests(ToolCase):
    def test_usage_errors_exit_2(self):
        self.ctl(expect=2)
        self.ctl("apply", "alpha", "--only", "bogus", expect=2)
        self.ctl("apply", "alpha", "--yes", expect=2)
        self.ctl("frobnicate", expect=2)

    def test_unknown_theme_and_bad_manifest_exit_1(self):
        manifest = self.themes / "demo/alpha/theme.toml"
        self.assertIn("not found", self.ctl("apply", "nope", expect=1).stderr)
        manifest.write_text('schema = 2\nname = "alpha"\n')
        self.assertIn("schema", self.ctl("apply", "alpha", expect=1).stderr)
        manifest.write_text('schema = 1\nname = "alpha"\ntypo = 1\n')
        self.assertIn("unknown key", self.ctl("apply", "alpha", expect=1).stderr)
        manifest.write_text('schema = 1\nname = "other"\n')
        self.assertIn("does not match directory", self.ctl("apply", "alpha", expect=1).stderr)

    def test_destinations_outside_home_are_rejected(self):
        manifest = self.themes / "demo/alpha/theme.toml"
        manifest.write_text(manifest.read_text().replace("~/.config/ctl-app/app.conf", "/etc/evil"))
        self.assertIn("outside $HOME", self.ctl("apply", "alpha", expect=1).stderr)

    def test_an_active_path_that_is_not_a_symlink_is_an_error(self):
        (self.themes / "active").mkdir()
        self.assertIn("is not a symlink", self.ctl("apply", "alpha", expect=1).stderr)


class ListAndStatusTests(ToolCase):
    def test_list_and_current(self):
        self.assertEqual(self.ctl("current").stdout.strip(), "none")
        self.ctl("apply", "beta")
        self.assertEqual(self.ctl("list").stdout.splitlines(), ["  demo/alpha", "* demo/beta"])
        self.assertEqual(self.ctl("current").stdout.strip(), "demo/beta")

    def test_status_reports_processes_and_drift(self):
        self.ctl("apply", "alpha")
        out = self.ctl("status").stdout
        self.assertIn("active: demo/alpha", out)
        self.assertIn("process dummy-a: alive", out)
        self.assertIn("ledger drift: none", out)
        self.ctl("stop")
        self.assertIn("process dummy-a: NOT running", self.ctl("status").stdout)

    def test_status_names_the_parent_of_an_extending_theme(self):
        self.make_child()
        self.ctl("apply", "child")
        self.assertIn("active: demo/child (extends alpha)", self.ctl("status").stdout)


class ScriptTests(ToolCase):
    def test_the_script_is_executable_and_runs_the_systems_python_in_isolated_mode(self):
        self.assertTrue(os.access(TOOL, os.X_OK))
        self.assertEqual(TOOL.read_text().splitlines()[0], "#!/usr/bin/python3 -I")

    @unittest.skipUnless(Path("/usr/bin/python3").is_file(), "no /usr/bin/python3 here")
    def test_neither_a_projects_python_nor_its_modules_reach_it(self):
        python_dir = self.root / "python"
        self.write(python_dir / "python3", "#!/bin/sh\necho 'the wrong Python' >&2\nexit 1\n")
        (python_dir / "python3").chmod(0o755)
        env = self.env(PATH=f"{python_dir}:{self.env()['PATH']}", PYTHONPATH=str(self.root / "planted"))
        self.write(self.root / "planted/json.py", "raise SystemExit('the planted module was imported')\n")
        result = subprocess.run([str(TOOL), "list"], capture_output=True, text=True, env=env,
                                stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["  demo/alpha", "  demo/beta"])


if __name__ == "__main__":
    unittest.main()
