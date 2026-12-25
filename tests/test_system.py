"""The login screen (sddm) step: printed, never run, and only when the effective theme differs."""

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
