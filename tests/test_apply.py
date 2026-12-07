"""apply: the ordered steps, preflight, the lock, the journal, dry runs, and recovery from a failed apply."""

import os
import signal
import subprocess
import textwrap
import time
import unittest

from fixture import INTERFACE, SET, ToolCase, tree_state


class ApplyTests(ToolCase):
    def test_a_plain_file_names_the_active_theme_and_is_written_again_at_each_switch(self):
        current = self.state / "current"
        self.ctl("apply", "alpha", "--dry-run")
        self.assertFalse(current.exists())
        self.ctl("apply", "alpha")
        self.assertEqual(current.read_text(), "demo/alpha\n")
        first = current.stat().st_ino
        self.ctl("apply", "alpha")                                     # the same theme: written again all the same
        self.assertNotEqual(current.stat().st_ino, first)
        self.ctl("apply", "beta")
        self.assertEqual(current.read_text(), "demo/beta\n")
        self.assertEqual(self.ctl("current").stdout, "demo/beta\n")
        self.ctl("apply", "alpha", "--only", "copy")                   # active stays, and so does the file
        self.assertEqual(current.read_text(), "demo/beta\n")
        self.ctl("rollback", "--yes")
        self.assertFalse(current.exists())

    def test_a_failed_apply_puts_the_old_name_back_in_the_plain_file(self):
        self.ctl("apply", "alpha")
        self.ctl("apply", "beta", expect=1, STUB_EXIT_GSETTINGS="1")
        self.assertEqual(self.active(), "demo/alpha")
        self.assertEqual((self.state / "current").read_text(), "demo/alpha\n")

    def test_round_trip_restores_every_managed_file(self):
        self.ctl("apply", "alpha")
        after_first_alpha = self.config_state()
        ledger_first = (self.state / "ledger.json").read_text()
        self.assertEqual(self.app_conf(), "tag=alpha\n")
        self.assertEqual(self.active(), "demo/alpha")

        self.ctl("apply", "beta")
        self.assertEqual(self.app_conf(), "tag=beta\n")
        self.assertEqual(self.active(), "demo/beta")
        self.assertNotEqual(self.config_state(), after_first_alpha)

        self.ctl("apply", "alpha")
        self.assertEqual(self.config_state(), after_first_alpha)
        self.assertEqual((self.state / "ledger.json").read_text(), ledger_first)

    def test_processes_follow_the_manifest_and_shared_ones_survive(self):
        self.ctl("apply", "alpha")
        shared = self.pids("s")
        self.assertEqual((len(self.pids("a")), len(shared)), (1, 1))
        self.ctl("apply", "beta")
        self.assertEqual(self.pids("a"), set())
        self.assertEqual(len(self.pids("b")), 1)
        self.assertEqual(self.pids("s"), shared)

    def test_same_named_process_with_a_different_command_is_restarted(self):
        self.ctl("apply", "alpha")
        shared = self.pids("s")
        manifest = self.make_theme("gamma", processes=("s",)) / "theme.toml"
        manifest.write_text(manifest.read_text().replace('"300"', '"301"'))
        self.ctl("apply", "gamma")
        restarted = self.pids("s")
        self.assertEqual(len(restarted), 1)
        self.assertNotEqual(restarted, shared)

    def test_gsettings_values_are_gvariant_literals(self):
        self.ctl("apply", "alpha")
        calls = self.stub_calls()
        self.assertIn(f"gsettings|set|{INTERFACE}|gtk-theme|'alpha-Dark'", calls)
        self.assertIn(f"gsettings|set|{INTERFACE}|cursor-size|28", calls)
        self.assertIn(f"gsettings|set|{INTERFACE}|font-name|'Sans 10'", calls)

    def test_journal_records_steps(self):
        self.ctl("apply", "alpha")
        journal = (self.state / "journal.log").read_text()
        for event in ("apply.begin", "backup", "link", "copy", "flip", "process.start", "gsettings", "apply.done"):
            self.assertIn(f" {event} ", journal)
        self.assertRegex(journal.splitlines()[0], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00 ")

    def test_preflight_runs_sway_check_against_a_temporary_tree(self):
        self.ctl("apply", "alpha")
        check = next(line for line in self.stub_calls() if line.startswith("sway-check|"))
        self.assertIn("sway-themectl-preflight-", check)
        self.assertIn(f"|active={self.themes}/demo/alpha|vars=set $theme_tag alpha", check)
        self.assertIn("sway|-C|-c", "\n".join(self.stub_calls()))

    def test_sway_check_is_skipped_with_a_warning_without_a_sway_config(self):
        (self.home / ".config/sway/config").unlink()
        result = self.ctl("apply", "alpha")
        self.assertIn("sway -C check skipped", result.stderr)
        self.assertFalse([line for line in self.stub_calls() if line.startswith("sway|")])

    def test_sway_check_is_skipped_with_a_warning_without_sway(self):
        (self.stubs / "sway").unlink()
        result = self.ctl("apply", "alpha")
        self.assertIn("sway not found on PATH; sway -C check skipped", result.stderr)
        self.assertEqual(self.active(), "demo/alpha")

    def test_without_gsettings_the_gsettings_step_is_skipped(self):
        (self.stubs / "gsettings").unlink()
        result = self.ctl("apply", "alpha")
        self.assertIn("skip gsettings: needs gsettings", result.stdout)
        self.assertEqual(self.active(), "demo/alpha")
        self.assertEqual(len(self.pids("a")), 1)
        self.assertEqual(self.ledger()["gsettings"], {})
        self.assertIn("  gsettings (needs gsettings)\n", self.ctl("status").stdout)

    def test_warns_when_the_sway_config_never_reads_the_active_theme(self):
        quiet = self.ctl("apply", "alpha")
        self.assertNotIn("sway will not follow", quiet.stderr)
        (self.home / ".config/sway/config").write_text("# nothing themed here\n")
        self.assertIn("sway will not follow the theme", self.ctl("apply", "beta").stderr)

    def test_sway_reload_only_with_socket_and_without_no_reload(self):
        self.ctl("apply", "alpha")
        self.assertNotIn("swaymsg|reload", self.stub_calls())
        self.ctl("apply", "beta", "--no-reload", SWAYSOCK="/nonexistent")
        self.assertNotIn("swaymsg|reload", self.stub_calls())
        self.ctl("apply", "alpha", SWAYSOCK="/nonexistent")
        self.assertIn("swaymsg|reload", self.stub_calls())

    def test_only_limits_the_steps(self):
        self.ctl("apply", "alpha", "--only", "copy")
        self.assertEqual(self.app_conf(), "tag=alpha\n")
        self.assertFalse(os.path.lexists(self.home / ".config/ctl-link"))
        self.assertFalse(os.path.lexists(self.themes / "active"))
        self.assertEqual(self.pids("a"), set())

    def test_lock_refuses_a_second_run(self):
        self.hold_lock()
        result = self.ctl("apply", "alpha", expect=1)
        self.assertIn("another sway-themectl is running", result.stderr)
        self.assertFalse(os.path.lexists(self.themes / "active"))


class DryRunTests(ToolCase):
    def test_dry_run_writes_nothing(self):
        before = tree_state(self.root, skip=("stub.log",))
        result = self.ctl("apply", "alpha", "--dry-run", "--system")
        self.assertEqual(tree_state(self.root, skip=("stub.log",)), before)
        self.assertIn("[dry-run]", result.stdout)
        self.assertFalse((self.home / ".local/state").exists())
        self.assertEqual(self.pids("a"), set())

    def test_dry_run_of_a_never_built_theme_plans_its_generated_sources(self):
        self.append_toml("alpha", '''
            [[copy]]
            src = "generated/colors.conf"
            dest = "~/.config/ctl-app/colors.conf"
        ''')
        result = self.ctl("apply", "alpha", "--dry-run")
        self.assertIn("copy generated/colors.conf -> ~/.config/ctl-app/colors.conf", result.stdout)
        self.assertFalse((self.themes / SET / "alpha/generated").exists())

    def test_a_dry_run_that_sway_rejects_for_a_never_built_theme_says_to_build_first(self):
        result = self.ctl("apply", "alpha", "--dry-run", expect=1, STUB_EXIT_SWAY="1")
        self.assertIn("sway rejected", result.stderr)
        self.assertIn("Run this first: sway-themectl build demo/alpha", result.stderr)

    def test_a_dry_run_that_sway_rejects_for_a_built_theme_gives_no_such_advice(self):
        self.ctl("build", "alpha")
        result = self.ctl("apply", "alpha", "--dry-run", expect=1, STUB_EXIT_SWAY="1")
        self.assertIn("sway rejected", result.stderr)
        self.assertNotIn("Run this first", result.stderr)


class RecoveryTests(ToolCase):
    def test_a_copy_that_cannot_be_made_fails_preflight_before_any_change(self):
        self.ctl("apply", "alpha")
        for body, message in (('src = "link"\ndest = "~/.config/dircopy"', "copy source 'link' is not a file"),
                              ('src = "files/app.conf"\ndest = "~/.config/gtk-3.0/settings.ini/app.conf"',
                               "~/.config/gtk-3.0/settings.ini is not a directory")):
            self.make_theme("beta", processes=("b", "s"), extra_toml=f"\n[[copy]]\n{body}\n")
            before = self.config_state()
            result = self.ctl("apply", "beta", expect=1)
            self.assertIn(message, result.stderr)
            self.assertEqual(self.config_state(), before)
            self.assertEqual(self.active(), "demo/alpha")

    def test_failing_sway_check_leaves_active_untouched(self):
        self.ctl("apply", "beta")
        before = self.config_state()
        result = self.ctl("apply", "alpha", expect=1, STUB_EXIT_SWAY="1")
        self.assertIn("sway rejected", result.stderr)
        self.assertNotIn("Run this first", result.stderr)
        self.assertEqual(self.active(), "demo/beta")
        self.assertEqual(self.config_state(), before)
        self.assertEqual(self.pids("a"), set())

    def test_sway_errors_in_included_files_fail_even_with_exit_zero(self):
        self.ctl("apply", "beta")
        result = self.ctl("apply", "alpha", expect=1, STUB_SWAY_OUTPUT="[ERROR] [sway/config.c:850] boom")
        self.assertIn("boom", result.stderr)
        self.assertEqual(self.active(), "demo/beta")

    def test_failed_reload_flips_back_and_keeps_old_processes(self):
        self.ctl("apply", "beta")
        result = self.ctl("apply", "alpha", expect=1, SWAYSOCK="/nonexistent", STUB_EXIT_SWAYMSG="1")
        self.assertIn("flipping back to demo/beta", result.stderr)
        self.assertEqual(self.active(), "demo/beta")
        self.assertEqual(len(self.pids("b")), 1)
        self.assertEqual(self.pids("a"), set())

    def test_failed_process_start_restores_the_old_theme_and_processes(self):
        self.ctl("apply", "alpha")
        self.make_theme("broken", extra_toml=textwrap.dedent('''
            [[process]]
            name = "dummy-missing"
            start = ["/nonexistent/binary"]
            stop = ["true"]
            alive = ["false"]
        '''))
        result = self.ctl("apply", "broken", expect=1)
        self.assertIn("cannot start dummy-missing", result.stderr)
        self.assertIn("run 'sway-themectl apply demo/alpha' to rewrite them", result.stderr)
        self.assertEqual(self.active(), "demo/alpha")
        self.assertEqual(len(self.pids("a")), 1)

    def test_failed_apply_keeps_what_the_ledger_learned(self):
        self.ctl("apply", "beta", expect=1, SWAYSOCK="/nonexistent", STUB_EXIT_SWAYMSG="1")
        self.assertEqual(self.ledger()["originals"]["~/.config/gtk-3.0/settings.ini"], "~/.config/gtk-3.0/settings.ini.bak")

    def test_keyboard_interrupt_after_the_flip_flips_back(self):
        self.ctl("apply", "beta")
        self.make_theme("slow", extra_toml=self.process_toml("dummy-slow", self.comm("a"), 'alive = ["false"]\n'))
        journal = self.state / "journal.log"
        child = subprocess.Popen(self.argv("apply", "slow"), env=self.env(), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 30
        while "process.start name=dummy-slow" not in journal.read_text():
            self.assertLess(time.monotonic(), deadline, "apply never reached the process step")
            self.assertIsNone(child.poll(), "apply exited before the process step")
            time.sleep(0.05)
        self.assertEqual(self.active(), "demo/slow")
        child.send_signal(signal.SIGINT)
        _, stderr = child.communicate(timeout=60)
        self.assertEqual(child.returncode, 130, stderr)
        self.assertIn("flipping back to demo/beta", stderr)
        self.assertEqual(self.active(), "demo/beta")
        self.assertEqual(len(self.pids("b")), 1)


class LinkTests(ToolCase):
    def without_link(self, name):
        manifest = self.make_theme(name) / "theme.toml"
        manifest.write_text(manifest.read_text().replace('[[link]]\nsrc = "link"\ndest = "~/.config/ctl-link"\n', ""))

    def test_link_points_into_the_theme(self):
        self.ctl("apply", "alpha")
        self.assertEqual(os.readlink(self.home / ".config/ctl-link"), str(self.themes / SET / "alpha/link"))

    def test_stale_links_of_the_outgoing_theme_are_removed(self):
        self.ctl("apply", "alpha")
        self.without_link("nolink")
        self.ctl("apply", "nolink")
        self.assertFalse(os.path.lexists(self.home / ".config/ctl-link"))
        self.assertNotIn("~/.config/ctl-link", self.ledger()["links"])
        self.assertNotIn("~/.config/ctl-link", self.ledger()["originals"])

    def test_a_stale_link_someone_retargeted_is_left_alone(self):
        self.ctl("apply", "alpha")
        link = self.home / ".config/ctl-link"
        link.unlink()
        link.symlink_to("/somewhere/else")
        self.without_link("nolink")
        result = self.ctl("apply", "nolink")
        self.assertIn("leave ~/.config/ctl-link in place", result.stdout)
        self.assertEqual(os.readlink(link), "/somewhere/else")


if __name__ == "__main__":
    unittest.main()
