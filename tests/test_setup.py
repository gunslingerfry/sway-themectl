"""setup (and include, its old name), the theme's sway file it writes and reads back, and uninstall."""

import hashlib
import json
import os
import textwrap
import unittest

from fixture import LAUNCHER_OFF, LAUNCHER_ON, NOTIFY, NOTIFY_OFF, SET, TOOL, SwayFileCase

FILE = "~/.config/sway/config.d/zz-sway-themectl.conf"
OLD = "~/.config/sway/config.d/sway-themectl.conf"
LOOK = ("include ~/.config/themes/active/sway/vars.conf\n"
        "include ~/.config/themes/active/sway/theme.conf\n")


class FileTextTests(SwayFileCase):
    def test_the_file_holds_the_header_the_look_the_start_line_the_bars_and_the_offers_in_order(self):
        self.gamma(fx=True)
        self.bars("bar-0", "bar-1")
        service = self.sysroot / "usr/share/dbus-1/services/org.freedesktop.Notifications.service"
        self.write(service, "[D-BUS Service]\nName=org.freedesktop.Notifications\nExec=/usr/bin/mako\n"
                            "SystemdService=mako.service\n")
        self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox", STUB_SWAY_VERSION="swayfx version 0.4")
        header = self.text().splitlines()[:4]
        self.assertTrue(all(line.startswith("# ") for line in header), header)
        self.assertIn("removing the # from its lines", "\n".join(header))
        self.assertTrue(header[-1].endswith("sway-themectl setup --remove"))
        self.assertEqual(self.body(), LOOK + "include ~/.config/themes/active/sway/fx.conf\n" + f"exec {TOOL} start\n"
                         "\n# sway's own bars, hidden while the theme draws its own:\n"
                         "bar bar-0 mode invisible\nbar bar-1 mode invisible\n\n" + LAUNCHER_OFF + "\n" + NOTIFY_OFF
                         + "# Here, /usr/share/dbus-1/services/org.freedesktop.Notifications.service also claims the "
                           "name; it runs: /usr/bin/mako\n"
                           "# To keep it from taking the name, run: systemctl --user mask --now mako.service\n")

    def test_a_theme_with_only_sway_files_gets_the_look_and_the_start_line(self):
        self.ctl("setup", "alpha", "--no-apply", SWAYSOCK="sandbox")
        self.assertEqual(self.body(), LOOK + f"exec {TOOL} start\n")
        self.assertNotIn("get_bar_config", self.stub_log.read_text())
        self.assertNotIn("sway|--version", self.stub_calls())

    def test_the_swayfx_file_is_included_only_under_swayfx(self):
        self.gamma(fx=True, offers="", frame="")
        self.ctl("setup", "gamma", "--no-apply")
        self.assertNotIn("fx.conf", self.text())
        self.assertIn("sway|--version", self.stub_calls())
        self.ctl("setup", "gamma", "--no-apply", STUB_SWAY_VERSION="swayfx version 0.4.1")
        self.assertIn("include ~/.config/themes/active/sway/fx.conf\nexec ", self.text())

    def test_sways_own_bars_are_hidden_only_for_a_theme_that_draws_one_and_only_with_sway_running(self):
        self.gamma(offers="")
        self.bars("bar-0", "my bar")
        self.ctl("setup", "gamma", "--no-apply")
        self.assertNotIn("bar ", self.body())
        self.assertNotIn("get_bar_config", self.stub_log.read_text())
        result = self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox")
        self.assertIn("\nbar bar-0 mode invisible\n", self.text())
        self.assertIn("hide sway's own bar bar-0", result.stdout)
        self.assertIn("sway's bar 'my bar' is not hidden", result.stderr)
        self.bars()
        self.ctl("setup", "gamma", "--no-apply")       # no sway to ask: the lines stay as they were
        self.assertIn("\nbar bar-0 mode invisible\n", self.text())
        self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox")
        self.assertNotIn("bar bar-0", self.text())
        self.gamma(offers="", frame="")
        self.bars("bar-0")
        self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox")
        self.assertNotIn("bar bar-0", self.text())

    def test_bus_findings_name_each_service_file_and_the_mask_line_unless_the_unit_is_masked(self):
        self.gamma()
        name = "org.freedesktop.Notifications"
        self.write(self.sysroot / f"usr/local/share/dbus-1/services/{name}.service",
                   f"[D-BUS Service]\nName={name}\nExec=/usr/local/bin/dunst\nSystemdService=dunst.service\n")
        self.write(self.home / f".local/share/dbus-1/services/{name}.service", f"[D-BUS Service]\nName={name}\nExec=fnott\n")
        self.write(self.sysroot / "usr/share/dbus-1/services/org.example.Other.service",
                   "[D-BUS Service]\nName=org.example.Other\nExec=/usr/bin/other\nSystemdService=other.service\n")
        self.write(self.stub_data / "systemctl-dunst.service", "masked\n")
        self.ctl("setup", "gamma", "--no-apply")
        self.assertTrue(self.body().endswith(
            NOTIFY_OFF + f"# Here, /usr/local/share/dbus-1/services/{name}.service also claims the name; it runs: "
            "/usr/local/bin/dunst\n"
            f"# Here, ~/.local/share/dbus-1/services/{name}.service also claims the name; it runs: fnott\n"), self.body())
        self.assertIn("systemctl|--user|is-enabled|dunst.service", self.stub_calls())
        (self.stub_data / "systemctl-dunst.service").write_text("enabled\n")
        self.ctl("setup", "gamma", "--no-apply")
        self.assertIn("/usr/local/bin/dunst\n# To keep it from taking the name, run: systemctl --user mask --now "
                      "dunst.service\n", self.text())
        (self.stubs / "systemctl").unlink()          # without systemctl, nothing says the unit is masked
        self.ctl("setup", "gamma", "--no-apply")
        self.assertIn("mask --now dunst.service", self.text())

    def test_a_child_inherits_the_frame_key_by_key_and_the_offers_by_name(self):
        self.gamma()
        self.make_child(parent="gamma", toml=textwrap.dedent('''
            [frame]
            surfaces = ["child-*"]
            [[offer]]
            name = "launcher"
            about = "The child's launcher."
            sway = ["bindsym --no-warn $mod+space exec child-launch"]
            [[offer]]
            name = "extra"
            about = "Something more."
            sway = ["gaps inner 4"]
        '''))
        self.bars("bar-0")
        self.ctl("setup", "child", "--no-apply", SWAYSOCK="sandbox")
        body = self.body()
        self.assertIn("bar bar-0 mode invisible", body)     # frame.bar from gamma
        self.assertIn("# --- launcher: The child's launcher.\n#bindsym --no-warn $mod+space exec child-launch\n\n"
                      "# --- notifications:", body)
        self.assertTrue(body.endswith("# --- extra: Something more.\n#gaps inner 4\n"), body)


class SetupFlagTests(SwayFileCase):
    def setUp(self):
        super().setUp()
        self.gamma()

    def test_without_a_terminal_nothing_is_asked_and_every_offer_starts_off(self):
        result = self.ctl("setup", "gamma", "--no-apply")
        self.assertNotIn("Turn it on?", result.stdout)
        self.assertIn(f"write {FILE}", result.stdout)
        self.assertIn("offer launcher: off\n", result.stdout)
        self.assertIn("offer notifications: off\n", result.stdout)
        self.assertIn(LAUNCHER_OFF, self.text())
        self.assertEqual(self.saved(), {})

    def test_on_a_terminal_each_offer_that_is_off_is_asked_about(self):
        result = self.ctl_tty("setup", "gamma", "--no-apply", answers="y\n\n")
        self.assertIn("launcher: Open the theme's launcher with a key. Turn it on? [y/N] ", result.stdout)
        self.assertIn("notifications: Use the theme's notification service. Turn it on? [y/N] ", result.stdout)
        self.assertIn(LAUNCHER_ON, self.text())
        self.assertIn(NOTIFY_OFF, self.text())
        self.assertEqual(self.saved(), {"launcher": ["bindsym --no-warn $mod+d exec launch"]})
        result = self.ctl_tty("setup", "gamma", "--no-apply", answers="yes\n")   # only the one still off is asked
        self.assertNotIn("launcher: Open", result.stdout)
        self.assertIn("\nset $sway_themectl_notifications on\n", self.text())
        result = self.ctl_tty("setup", "gamma", "--no-apply", "--no-questions", "--off", "launcher", answers="y\n")
        self.assertNotIn("Turn it on?", result.stdout)
        self.assertIn(LAUNCHER_OFF, self.text())

    def test_yes_turns_every_offer_on_and_on_and_off_set_one_each(self):
        self.ctl("setup", "gamma", "--no-apply", "--yes")
        self.assertIn(LAUNCHER_ON, self.text())
        self.assertIn("\nset $sway_themectl_notifications on\n", self.text())
        self.ctl("setup", "gamma", "--no-apply", "--off", "notifications")
        self.assertIn(LAUNCHER_ON, self.text())
        self.assertIn(NOTIFY_OFF, self.text())
        self.ctl("setup", "gamma", "--no-apply", "--yes", "--off", "launcher")
        self.assertIn(LAUNCHER_OFF, self.text())
        self.assertIn("\nset $sway_themectl_notifications on\n", self.text())
        result = self.ctl_tty("setup", "gamma", "--no-apply", "--on", "launcher", "--off", "notifications", answers="y\n")
        self.assertNotIn("Turn it on?", result.stdout)
        self.assertIn(LAUNCHER_ON, self.text())
        self.assertIn(NOTIFY_OFF, self.text())

    def test_a_name_the_theme_does_not_offer_is_an_error(self):
        result = self.ctl("setup", "gamma", "--on", "nope", "--off", "other", expect=1)
        self.assertIn("does not offer nope, other; it offers: launcher, notifications", result.stderr)
        self.assertIn("both --on and --off name launcher",
                      self.ctl("setup", "gamma", "--on", "launcher", "--off", "launcher", expect=1).stderr)
        self.assertIn("it offers nothing", self.ctl("setup", "alpha", "--on", "launcher", expect=1).stderr)
        self.assertFalse(self.target.exists())

    def test_setup_applies_the_theme_unless_told_not_to(self):
        self.ctl("setup", "gamma", "--no-apply")
        self.assertFalse(os.path.lexists(self.themes / "active"))
        result = self.ctl("setup", "gamma")
        self.assertIn("already in place", result.stdout)
        self.assertEqual(self.active(), "demo/gamma")
        self.assertIn("include ~/.config/themes/active/sway/vars.conf", self.text())
        self.assertIn("demo/gamma", self.ctl("include", "--no-apply", "--on", "launcher").stdout)  # the active theme

    def test_a_dry_run_writes_nothing_and_shows_the_file(self):
        before = self.whole_state()
        result = self.ctl("setup", "gamma", "--dry-run", "--on", "launcher")
        self.assertEqual(self.whole_state(), before)
        self.assertIn(f"[dry-run] write {FILE}\n", result.stdout)
        self.assertIn(LAUNCHER_ON, result.stdout)
        self.assertIn("[dry-run] offer launcher: on\n", result.stdout)
        self.assertIn("would point active -> demo/gamma", result.stdout)     # the apply's dry run

    def test_include_writes_the_file_only_as_it_did_before_setup_existed(self):
        result = self.ctl_tty("include", "gamma", "--on", "launcher", answers="y\ny\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("[y/N]", result.stdout)                             # nothing asked, even on a terminal
        self.assertIn(LAUNCHER_ON, self.text())
        self.assertIn("#set $sway_themectl_notifications on", self.text())  # so the other offer stays off
        self.assertFalse(os.path.lexists(self.themes / "active"))            # and nothing applied
        self.ctl("include", "--remove")
        self.assertFalse(self.target.exists())


class KeepingTests(SwayFileCase):
    def test_a_rewrite_keeps_an_on_offers_edited_line_and_writes_an_off_one_fresh(self):
        theme = self.gamma()
        self.ctl("setup", "gamma", "--no-apply", "--on", "launcher")
        self.target.write_text(self.text().replace("bindsym --no-warn $mod+d exec launch",
                                                   "bindsym --no-warn $mod+space exec launch"))
        manifest = theme / "theme.toml"
        manifest.write_text(manifest.read_text().replace("Remove whatever starts", "Stop whatever starts")
                            .replace("$mod+d", "$mod+Return"))
        self.ctl("setup", "gamma", "--no-apply")
        self.assertIn("\nbindsym --no-warn $mod+space exec launch\n", self.text())
        self.assertIn("# Stop whatever starts your own notification daemon first.\n#set ", self.text())
        self.assertEqual(self.saved(), {"launcher": ["bindsym --no-warn $mod+space exec launch"]})

    def test_an_offer_the_next_theme_lacks_comes_back_with_a_theme_that_has_it(self):
        self.gamma()
        self.gamma("delta", offers=NOTIFY)
        self.ctl("setup", "gamma", "--on", "launcher")
        self.target.write_text(self.text().replace("$mod+d", "$mod+space"))
        result = self.ctl("apply", "delta")
        self.assertIn(f"rewrite {FILE} for demo/delta", result.stdout)
        self.assertNotIn("launcher", self.text())
        self.assertEqual(self.saved(), {"launcher": ["bindsym --no-warn $mod+space exec launch"]})
        self.ctl("apply", "gamma")
        self.assertIn("\nbindsym --no-warn $mod+space exec launch\n", self.text())
        self.ctl("setup", "delta", "--no-apply")
        self.ctl("setup", "gamma", "--no-apply", "--off", "launcher")
        self.assertEqual(self.saved(), {})

    def test_a_line_of_the_persons_outside_the_offers_stops_the_rewrite_until_forced(self):
        self.gamma()
        self.ctl("setup", "gamma", "--on", "launcher")
        text = self.text()
        self.target.write_text(text.replace(f"exec {TOOL} start\n", f"exec {TOOL} start\nbindsym $mod+x exec mine\n"))
        result = self.ctl("setup", "gamma", expect=1)
        self.assertIn(f"{FILE} is not as sway-themectl wrote it", result.stderr)
        self.assertIn("\n  bindsym $mod+x exec mine\n", result.stderr)
        result = self.ctl("apply", "alpha")
        self.assertIn(f"{FILE} is not rewritten for demo/alpha", result.stderr)
        self.assertIn("bindsym $mod+x exec mine", self.text())
        self.ctl("setup", "gamma", "--force", "--no-apply")
        self.assertEqual(self.text(), text)


    def test_a_line_shaped_like_the_tools_own_but_not_its_own_is_the_persons(self):
        self.gamma()
        self.bars("bar-0")
        self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox")
        text = self.text()
        for mine in ("exec mything start", "bar mine mode invisible"):
            with self.subTest(mine=mine):
                self.target.write_text(text.replace(f"exec {TOOL} start\n", f"{mine}\nexec {TOOL} start\n"))
                result = self.ctl("setup", "gamma", "--no-apply", expect=1, SWAYSOCK="sandbox")
                self.assertIn(f"\n  {mine}\n", result.stderr)
                self.assertIn(mine, self.text())
        self.target.write_text(text)
        self.assertEqual(self.ctl("setup", "gamma", "--no-apply", SWAYSOCK="sandbox").returncode, 0)
        self.assertEqual(self.text(), text)                                  # its own bar line, under its title, is its own


class OldFileTests(SwayFileCase):
    OLD_TEXT = "# Written by `sway-themectl include`.\n" + LOOK + "exec sway-themectl start\n"

    def old_file(self):
        """The file `include` wrote before 0.3.0, recorded in the ledger as the tool's."""
        self.old.write_text(self.OLD_TEXT)
        self.state.mkdir(parents=True)
        (self.state / "ledger.json").write_text(json.dumps({
            "copies": {OLD: hashlib.sha256(self.OLD_TEXT.encode()).hexdigest()}, "originals": {OLD: "absent"}}))

    def test_the_old_file_is_removed_when_the_new_one_is_written(self):
        self.old_file()
        result = self.ctl("setup", "alpha", "--no-apply")
        self.assertIn(f"remove {OLD}: {FILE} takes its place", result.stdout)
        self.assertFalse(self.old.exists())
        self.assertTrue(self.target.exists())
        self.assertNotIn(OLD, self.ledger()["copies"])

    def test_a_changed_old_file_is_left_and_the_new_one_written_only_with_force(self):
        self.old_file()
        self.old.write_text(self.OLD_TEXT + "# mine\n")
        result = self.ctl("setup", "alpha", "--no-apply", expect=1)
        self.assertIn(f"{OLD}, which an older sway-themectl wrote, has changed since", result.stderr)
        self.assertFalse(self.target.exists())
        result = self.ctl("setup", "alpha", "--no-apply", "--force")
        self.assertIn(f"{OLD} has changed since sway-themectl wrote it; it is left in place", result.stderr)
        self.assertTrue(self.target.exists())
        self.assertTrue(self.old.read_text().endswith("# mine\n"))
        # Once the new file is there, the old one no longer stands in the way of changing an offer.
        result = self.ctl("setup", "alpha", "--no-apply")
        self.assertIn(f"{OLD} has changed since sway-themectl wrote it; it is left in place", result.stderr)

    def test_apply_still_keeps_an_old_file_up_to_date(self):
        self.old_file()
        self.ctl("apply", "alpha")
        self.assertIn(f"exec {TOOL} start", self.old.read_text())
        self.assertFalse(self.target.exists())

    def test_apply_keeps_an_old_files_include_lines_while_the_theme_has_those_files(self):
        self.old_file()
        manifest = self.themes / SET / "alpha/theme.toml"      # the set renamed its [sway] files and kept the old names
        manifest.write_text(manifest.read_text().replace('"sway/vars.conf"', '"sway/names.conf"')
                            .replace('"sway/theme.conf"', '"sway/look.conf"'))
        for name in ("names", "look"):
            self.write(self.themes / SET / f"alpha/sway/{name}.conf", "# new\n")
        self.ctl("apply", "alpha")
        self.assertIn(LOOK, self.old.read_text())
        self.assertIn(f"exec {TOOL} start", self.old.read_text())
        (self.themes / SET / "alpha/sway/theme.conf").unlink()   # and no longer keeps one of them
        self.ctl("apply", "alpha")
        self.assertNotIn("sway/theme.conf", self.old.read_text())
        self.assertIn("include ~/.config/themes/active/sway/names.conf\ninclude ~/.config/themes/active/sway/look.conf\n",
                      self.old.read_text())

    def test_remove_takes_off_an_old_file_too(self):
        self.old_file()
        self.assertIn(f"remove {OLD}", self.ctl("setup", "--remove").stdout)
        self.assertFalse(self.old.exists())


class RemoveTests(SwayFileCase):
    def test_remove_rollback_and_uninstall_take_off_a_file_with_offers_turned_on(self):
        self.gamma()
        self.ctl("setup", "gamma", "--on", "launcher")
        self.assertTrue((self.state / "offers.json").exists())
        self.ctl("setup", "--remove")
        self.assertFalse(self.target.exists())
        self.assertFalse((self.state / "offers.json").exists())
        self.ctl("setup", "gamma", "--on", "launcher")
        self.ctl("rollback", "--yes")
        self.assertFalse(self.target.exists())
        self.assertFalse((self.state / "offers.json").exists())

    def test_uninstall_rolls_back_then_removes_the_file(self):
        self.gamma()
        before = self.home_state()
        self.ctl("setup", "gamma", "--on", "launcher")
        dry = self.ctl("uninstall", "--dry-run")
        self.assertEqual(dry.stdout.count(f"remove {FILE}"), 1)
        self.assertTrue(self.target.exists())
        result = self.ctl("uninstall", "--yes")
        self.assertIn(f"remove {FILE}", result.stdout)
        self.assertNotIn("no ~/", result.stdout)
        self.assertFalse(os.path.lexists(self.themes / "active"))
        self.assertEqual(self.home_state(), {**before})
        self.assertIn("nothing to roll back", self.ctl("uninstall", "--yes").stdout)

    def test_uninstall_leaves_a_file_with_lines_of_the_persons_and_says_so(self):
        self.ctl("setup", "alpha")
        self.target.write_text(self.text() + "bindsym $mod+x exec mine\n")
        result = self.ctl("uninstall", "--yes", expect=1)
        self.assertIn(f"leave {FILE} in place: it holds lines sway-themectl does not write", result.stdout)
        self.assertIn(f"{FILE} is not as sway-themectl wrote it; it is left alone", result.stderr)
        self.assertTrue(self.text().endswith("bindsym $mod+x exec mine\n"))


if __name__ == "__main__":
    unittest.main()
