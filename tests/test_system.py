"""The login screen (sddm) step: printed, never run, and only when the effective theme differs."""

import json
import os
import shutil
import unittest

from fixture import ToolCase


class SystemCase(ToolCase):
    def install_login_screen(self, theme):
        """What running the printed copy command by hand does."""
        shutil.copytree(self.home / ".config/themes/active/sddm" / theme, self.sysroot / "usr/share/sddm/themes" / theme, dirs_exist_ok=True)

    def system_line(self):
        return next(line for line in self.ctl("status").stdout.splitlines() if line.startswith("system:"))


class SystemStepTests(SystemCase):
    def test_system_step_prints_commands_and_never_runs_them(self):
        plain = self.ctl("apply", "alpha")
        self.assertNotIn("sudo tee", plain.stdout)
        self.assertIn("rerun with --system", plain.stdout)
        printed = self.ctl("apply", "beta", "--system")
        self.assertIn("sudo tee /etc/sddm.conf.d/zz-sway-themectl.conf", printed.stdout)
        alpha = self.ctl("apply", "alpha", "--system")
        self.assertIn(f"sudo cp -rTL {self.themes}/demo/alpha/sddm/alpha /usr/share/sddm/themes/alpha", alpha.stdout)
        self.assertFalse([call for call in self.stub_calls() if call.startswith("sudo")])

    def test_the_copy_command_of_an_extending_theme_dereferences_its_view(self):
        self.make_child()
        printed = self.ctl("apply", "child", "--system")
        self.assertIn(f"sudo cp -rTL {self.state}/view/demo/child/sddm/alpha", printed.stdout)

    def test_no_copy_command_over_a_login_screen_theme_the_system_already_has(self):
        self.write(self.sysroot / "usr/share/sddm/themes/alpha/Main.qml", "// the system's own\n")
        result = self.ctl("apply", "alpha", "--system")
        self.assertNotIn("sudo cp", result.stdout)
        self.assertIn("/usr/share/sddm/themes/alpha was there before sway-themectl, so no command copies", result.stderr)
        self.assertIn("sudo tee /etc/sddm.conf.d/zz-sway-themectl.conf", result.stdout)

    def test_the_copy_command_is_printed_again_only_when_the_copy_is_out_of_date(self):
        self.ctl("apply", "alpha", "--system")
        self.install_login_screen("alpha")
        self.write(self.sysroot / "usr/share/sddm/themes/alpha/extra", "cp leaves it\n")
        self.assertNotIn("sudo cp", self.ctl("apply", "alpha", "--system").stdout)
        self.write(self.sysroot / "usr/share/sddm/themes/alpha/Main.qml", "// an older one\n")
        result = self.ctl("apply", "alpha", "--system")
        self.assertIn("sudo cp -rTL", result.stdout)
        self.assertNotIn("was there before", result.stderr)

    def test_a_switch_to_a_variant_says_that_the_login_screen_is_still_the_last_one(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/Palette.qml", "// child\n")
        self.ctl("apply", "alpha", "--system")
        self.install_login_screen("alpha")
        self.write(self.sysroot / "etc/sddm.conf.d/zz-sway-themectl.conf", "[Theme]\nCurrent=alpha\n")
        self.assertIn("in sync", self.system_line())
        self.assertIn("rerun with --system", self.ctl("apply", "child").stdout)
        self.assertIn("/usr/share/sddm/themes/alpha is not this theme's current one", self.system_line())
        self.assertIn("sudo cp -rTL", self.ctl("apply", "child", "--system", "--only", "system").stdout)
        self.install_login_screen("alpha")
        self.assertIn("in sync", self.system_line())
        self.assertNotIn("rerun with --system", self.ctl("apply", "child").stdout)

    def test_a_switch_names_the_files_the_last_variant_left_over_and_no_others(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/fonts/Own face.ttf", "font\n")
        installed = self.sysroot / "usr/share/sddm/themes/alpha"
        self.ctl("apply", "child", "--system")
        self.install_login_screen("alpha")
        self.write(self.sysroot / "etc/sddm.conf.d/zz-sway-themectl.conf", "[Theme]\nCurrent=alpha\n")
        self.write(installed / "theme.conf.user", "# the user's own, which sddm reads\n")
        self.assertIn("in sync", self.system_line())
        self.assertIn("rerun with --system", self.ctl("apply", "alpha").stdout)
        self.assertIn("/usr/share/sddm/themes/alpha has files of an earlier copy that this theme does not ship", self.system_line())
        remove = "  sudo rm -f '/usr/share/sddm/themes/alpha/fonts/Own face.ttf'\n"
        for _ in range(2):          # printed again until it is run
            result = self.ctl("apply", "alpha", "--system", "--only", "system").stdout
            self.assertIn(remove, result)
            self.assertNotIn("sudo cp", result)
        (installed / "fonts/Own face.ttf").unlink()
        self.assertIn("in sync", self.system_line())
        self.assertIn("no system steps pending", self.ctl("apply", "alpha", "--system").stdout)
        self.assertNotIn("sddm/themes/alpha/fonts", self.ctl("apply", "child", "--system").stdout)

    def test_leftovers_are_removed_before_the_copy(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/extra", "a file\n")
        self.ctl("apply", "child", "--system")
        self.install_login_screen("alpha")
        self.write(self.themes / "demo/alpha/sddm/alpha/extra/more", "a directory of that name\n")
        printed = self.ctl("apply", "alpha", "--system").stdout
        self.assertLess(printed.index("sudo rm -f /usr/share/sddm/themes/alpha/extra\n"), printed.index("sudo cp -rTL"))

    def test_a_file_of_the_users_own_with_a_leftovers_name_is_not_named(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/background.jpg", "child's\n")
        own = self.sysroot / "usr/share/sddm/themes/alpha/background.jpg"
        self.ctl("apply", "alpha", "--system")
        self.install_login_screen("alpha")
        self.write(own, "the user's\n")
        self.ctl("apply", "child", "--system")          # printed, and not run
        self.assertNotIn("sudo rm", self.ctl("apply", "alpha", "--system").stdout)
        self.ctl("apply", "child", "--system")
        self.install_login_screen("alpha")
        self.assertIn("sudo rm -f /usr/share/sddm/themes/alpha/background.jpg", self.ctl("apply", "alpha", "--system").stdout)
        own.unlink()
        self.write(own, "the user's\n")                  # after the command was run
        self.assertNotIn("sudo rm", self.ctl("apply", "alpha", "--system").stdout)

    def test_a_copy_repeated_by_hand_and_a_file_the_theme_dropped(self):
        self.make_child()
        shipped = self.themes / "demo/child/sddm/alpha"
        self.write(shipped / "Own.qml", "// child\n")
        self.ctl("apply", "child", "--system")
        self.write(shipped / "New.qml", "// child, later\n")
        self.ctl("apply", "child")
        self.install_login_screen("alpha")               # the same command as before, from the shell's history
        (shipped / "Own.qml").unlink()                   # the view still has a link to it
        result = self.ctl("apply", "child", "--system")
        self.assertIn("sudo rm -f /usr/share/sddm/themes/alpha/Own.qml\n", result.stdout)
        self.assertIn("sudo rm -f /usr/share/sddm/themes/alpha/New.qml /usr/share/sddm/themes/alpha/Own.qml\n",
                      self.ctl("apply", "alpha", "--system").stdout)

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_copy_that_cannot_be_read_is_no_error(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/fonts/Own.ttf", "font\n")
        self.ctl("apply", "child", "--system")
        self.install_login_screen("alpha")
        fonts = self.sysroot / "usr/share/sddm/themes/alpha/fonts"
        fonts.chmod(0)
        self.addCleanup(fonts.chmod, 0o755)
        self.assertNotIn("sudo rm", self.ctl("apply", "alpha", "--system").stdout)
        self.assertIn("system:", self.system_line())

    def test_a_copy_made_before_the_tool_kept_a_list_is_recorded_at_the_switch(self):
        self.make_child()
        self.write(self.themes / "demo/child/sddm/alpha/Own.qml", "// child\n")
        self.ctl("apply", "child", "--system")
        self.install_login_screen("alpha")
        self.write(self.sysroot / "etc/sddm.conf.d/zz-sway-themectl.conf", "[Theme]\nCurrent=alpha\n")
        ledger = self.state / "ledger.json"
        data = json.loads(ledger.read_text())
        del data["sddm_files"]
        ledger.write_text(json.dumps(data))
        self.assertIn("sudo rm -f /usr/share/sddm/themes/alpha/Own.qml", self.ctl("apply", "alpha", "--system").stdout)

    def test_a_dry_run_records_no_files(self):
        self.ctl("apply", "alpha")
        before = (self.state / "ledger.json").read_text()
        self.assertIn("sudo cp -rTL", self.ctl("apply", "alpha", "--system", "--dry-run").stdout)
        self.assertEqual((self.state / "ledger.json").read_text(), before)

    def test_status_reports_pending_and_in_sync(self):
        self.ctl("apply", "alpha")
        self.assertIn("PENDING sddm_theme 'alpha'", self.ctl("status").stdout)
        self.write(self.sysroot / "etc/sddm.conf.d/zz-sway-themectl.conf", "[Theme]\nCurrent=alpha\n")
        self.assertIn("/usr/share/sddm/themes/alpha is missing", self.system_line())
        self.ctl("apply", "alpha", "--system")
        self.install_login_screen("alpha")
        self.assertIn("in sync", self.system_line())


class EffectiveThemeTests(SystemCase):
    def write_conf(self, rel, body):
        self.write(self.sysroot / "etc" / rel, body)

    def apply_with_its_login_screen(self):
        self.ctl("apply", "alpha", "--system")
        self.install_login_screen("alpha")

    def test_the_last_dropin_in_sorted_order_wins(self):
        self.apply_with_its_login_screen()
        self.write_conf("sddm.conf.d/20-b.conf", "[Theme]\nCurrent=alpha\n")
        self.write_conf("sddm.conf.d/10-a.conf", "[Theme]\nCurrent=other\n")
        self.assertIn("in sync", self.system_line())
        self.write_conf("sddm.conf.d/30-c.conf", "[Theme]\nCurrent=other\n")
        self.assertIn("PENDING sddm_theme 'alpha' (effective: other)", self.system_line())

    def test_dropins_override_the_main_file_and_other_sections_are_ignored(self):
        self.apply_with_its_login_screen()
        self.write_conf("sddm.conf", "[Theme]\nCurrent=alpha\n")
        self.assertIn("in sync", self.system_line())
        self.write_conf("sddm.conf.d/50-x.conf", "[General]\nCurrent=zzz\n")
        self.assertIn("in sync", self.system_line())
        self.write_conf("sddm.conf.d/60-y.conf", "[Theme]\nCurrent = other\n")
        self.assertIn("effective: other", self.system_line())

    def test_the_main_file_is_read_before_the_dropins(self):
        self.apply_with_its_login_screen()
        self.write_conf("sddm.conf", "[Theme]\nCurrent=other\n")
        self.write_conf("sddm.conf.d/10-a.conf", "[Theme]\nCurrent=alpha\n")
        self.assertIn("in sync", self.system_line())

    def test_no_pending_step_when_the_effective_theme_already_matches(self):
        self.write_conf("sddm.conf.d/10-vendor.conf", "[Theme]\nCurrent=beta\n")
        plain = self.ctl("apply", "beta")
        self.assertNotIn("system steps pending", plain.stdout)
        printed = self.ctl("apply", "beta", "--system")
        self.assertNotIn("sudo tee", printed.stdout)
        self.assertIn("no system steps pending", printed.stdout)

    def test_a_theme_that_ships_files_prints_only_the_copy_when_the_effective_theme_matches(self):
        self.write_conf("sddm.conf.d/10-vendor.conf", "[Theme]\nCurrent=alpha\n")
        printed = self.ctl("apply", "alpha", "--system")
        self.assertIn("sudo cp -rTL", printed.stdout)
        self.assertNotIn("sudo tee", printed.stdout)

    def test_a_differing_effective_theme_still_prints_the_dropin_command(self):
        self.write_conf("sddm.conf.d/10-vendor.conf", "[Theme]\nCurrent=vendor\n")
        self.assertIn("system steps pending", self.ctl("apply", "beta").stdout)
        self.assertIn("sudo tee /etc/sddm.conf.d/zz-sway-themectl.conf", self.ctl("apply", "beta", "--system").stdout)


if __name__ == "__main__":
    unittest.main()
