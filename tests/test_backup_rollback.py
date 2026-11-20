"""What an apply keeps of the user's files, and how rollback takes the tool off again."""

import json
import os
import shlex
import shutil
import signal
import unittest

from fixture import INTERFACE, SET, ToolCase, tree_state

ORIGINAL_SETTINGS = "[Settings]\ngtk-theme-name=MyOwn\n"
LINK_BLOCK = '[[link]]\nsrc = "link"\ndest = "~/.config/ctl-link"\n'
GTK_COPY_BLOCK = '[[copy]]\nsrc = "gtk-3.0/settings.ini"\ndest = "~/.config/gtk-3.0/settings.ini"\n'


class BackupCase(ToolCase):
    def bak(self, rel):
        return self.home / f"{rel}.bak"

    def variant(self, name, old, new):
        """A root theme like alpha, with one block of its manifest replaced."""
        manifest = self.make_theme(name) / "theme.toml"
        manifest.write_text(manifest.read_text().replace(old, new))


class BackupTests(BackupCase):
    def test_an_original_file_is_saved_once_as_bak(self):
        result = self.ctl("apply", "alpha")
        self.assertIn("save ~/.config/gtk-3.0/settings.ini as ~/.config/gtk-3.0/settings.ini.bak", result.stdout)
        self.assertEqual(self.bak(".config/gtk-3.0/settings.ini").read_text(), ORIGINAL_SETTINGS)
        self.ctl("apply", "beta")
        self.ctl("apply", "alpha")
        self.assertEqual(self.bak(".config/gtk-3.0/settings.ini").read_text(), ORIGINAL_SETTINGS)
        self.assertFalse(os.path.lexists(self.home / ".config/gtk-3.0/settings.ini.bak.bak"))

    def test_an_original_directory_and_an_original_symlink_are_saved_by_renaming(self):
        self.write(self.home / ".config/ctl-link/mine.txt", "mine\n")
        (self.home / ".config/ctl-app").mkdir(parents=True)
        (self.home / ".config/ctl-app/app.conf").symlink_to("/my/own/app.conf")
        self.ctl("apply", "alpha")
        self.assertEqual(self.bak(".config/ctl-link").joinpath("mine.txt").read_text(), "mine\n")
        self.assertEqual(os.readlink(self.bak(".config/ctl-app/app.conf")), "/my/own/app.conf")
        self.assertTrue((self.home / ".config/ctl-link").is_symlink())
        self.assertEqual(self.app_conf(), "tag=alpha\n")

    def test_an_existing_bak_is_never_overwritten_and_the_original_takes_the_next_free_name(self):
        self.write(self.bak(".config/gtk-3.0/settings.ini"), "older\n")
        result = self.ctl("apply", "alpha")
        self.assertIn("save ~/.config/gtk-3.0/settings.ini as ~/.config/gtk-3.0/settings.ini.bak.bak", result.stdout)
        self.assertEqual(self.bak(".config/gtk-3.0/settings.ini").read_text(), "older\n")
        self.assertEqual(self.bak(".config/gtk-3.0/settings.ini.bak").read_text(), ORIGINAL_SETTINGS)
        self.assertEqual(self.settings_ini().read_text(), "[Settings]\ngtk-theme-name=alpha\n")
        self.assertEqual(self.ledger()["originals"]["~/.config/gtk-3.0/settings.ini"],
                         "~/.config/gtk-3.0/settings.ini.bak.bak")

    def test_a_directory_whose_bak_is_taken_is_kept_under_the_next_free_name(self):
        self.write(self.home / ".config/ctl-link/mine.txt", "mine\n")
        self.write(self.bak(".config/ctl-link"), "taken\n")
        self.write(self.bak(".config/ctl-link.bak"), "taken too\n")
        result = self.ctl("apply", "alpha")
        self.assertIn("save ~/.config/ctl-link as ~/.config/ctl-link.bak.bak.bak", result.stdout)
        self.assertTrue((self.home / ".config/ctl-link").is_symlink())
        self.assertEqual(self.bak(".config/ctl-link").read_text(), "taken\n")
        self.assertEqual(self.bak(".config/ctl-link.bak").read_text(), "taken too\n")
        self.assertEqual((self.home / ".config/ctl-link.bak.bak.bak/mine.txt").read_text(), "mine\n")
        self.assertEqual(self.ledger()["originals"]["~/.config/ctl-link"], "~/.config/ctl-link.bak.bak.bak")

    def test_a_file_the_tool_wrote_gets_no_backup(self):
        self.ctl("apply", "alpha")
        self.ctl("apply", "beta")
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-app/app.conf")))
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-link")))
        self.assertEqual(self.bak(".config/gtk-3.0/settings.ini").read_text(), ORIGINAL_SETTINGS)

    def test_a_link_the_tool_made_is_replaced_by_a_copy_without_a_backup(self):
        self.variant("gamma", LINK_BLOCK, '[[copy]]\nsrc = "files/app.conf"\ndest = "~/.config/ctl-link"\n')
        self.ctl("apply", "alpha")
        self.ctl("apply", "gamma")
        link = self.home / ".config/ctl-link"
        self.assertFalse(link.is_symlink())
        self.assertEqual(link.read_text(), "tag=gamma\n")
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-link")))
        self.assertEqual(self.ledger()["originals"]["~/.config/ctl-link"], "absent")

    def test_a_changed_copy_is_replaced_with_a_notice_and_nothing_is_saved(self):
        self.ctl("apply", "alpha")
        (self.home / ".config/ctl-app/app.conf").write_text("edited by hand\n")
        self.assertIn("~/.config/ctl-app/app.conf", self.ctl("status").stdout.split("ledger drift:")[1])
        result = self.ctl("apply", "beta")
        self.assertIn("~/.config/ctl-app/app.conf changed since sway-themectl wrote it; replacing it", result.stderr)
        self.assertEqual(self.app_conf(), "tag=beta\n")
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-app/app.conf")))

    def test_a_directory_that_took_the_place_of_what_the_tool_wrote_is_kept_and_a_symlink_is_replaced(self):
        self.ctl("apply", "alpha")
        link, app = self.home / ".config/ctl-link", self.home / ".config/ctl-app/app.conf"
        link.unlink()
        self.write(link / "inside.txt", "a directory where the link was\n")
        app.unlink()
        app.symlink_to("/a/link/where/the/copy/was")
        result = self.ctl("apply", "alpha")
        self.assertIn("a directory has taken the place of ~/.config/ctl-link, which sway-themectl wrote; "
                      "keeping it as ~/.config/ctl-link.bak", result.stderr)
        self.assertIn("~/.config/ctl-app/app.conf changed since sway-themectl wrote it; replacing it", result.stderr)
        self.assertNotIn("save ", result.stdout)
        self.assertEqual(os.readlink(link), str(self.themes / SET / "alpha/link"))
        self.assertFalse(app.is_symlink())
        self.assertEqual(self.app_conf(), "tag=alpha\n")
        self.assertEqual(self.bak(".config/ctl-link").joinpath("inside.txt").read_text(),
                         "a directory where the link was\n")
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-app/app.conf")))
        # It is the user's later work, not the original, so the ledger's record does not change
        # and rollback leaves it where it was put.
        self.assertEqual(self.ledger()["originals"]["~/.config/ctl-link"], "absent")
        self.ctl("rollback", "--yes")
        self.assertEqual(self.bak(".config/ctl-link").joinpath("inside.txt").read_text(),
                         "a directory where the link was\n")
        self.assertFalse(os.path.lexists(link))

    def test_a_directory_in_the_tools_place_is_never_deleted_even_when_backup_names_are_taken(self):
        self.ctl("apply", "alpha")
        link = self.home / ".config/ctl-link"
        link.unlink()
        self.write(link / "inside.txt", "mine\n")
        self.write(self.bak(".config/ctl-link"), "taken\n")
        self.ctl("apply", "alpha")
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.bak(".config/ctl-link").read_text(), "taken\n")
        self.assertEqual((self.home / ".config/ctl-link.bak.bak/inside.txt").read_text(), "mine\n")

    def test_a_file_saved_over_a_link_the_tool_made_is_replaced_without_a_backup(self):
        self.ctl("apply", "alpha")
        link = self.home / ".config/ctl-link"
        link.unlink()
        link.write_text("a file where the link was\n")
        result = self.ctl("apply", "alpha")
        self.assertIn("~/.config/ctl-link changed since sway-themectl wrote it; replacing it\n", result.stderr)
        self.assertTrue(link.is_symlink())
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-link")))

    def test_dropping_a_link_puts_the_original_back(self):
        self.write(self.home / ".config/ctl-link/mine.txt", "mine\n")
        self.variant("nolink", LINK_BLOCK, "")
        self.ctl("apply", "alpha")
        result = self.ctl("apply", "nolink")
        self.assertIn("remove stale link ~/.config/ctl-link\n", result.stdout)
        self.assertIn("put back ~/.config/ctl-link from ~/.config/ctl-link.bak", result.stdout)
        self.assertEqual((self.home / ".config/ctl-link/mine.txt").read_text(), "mine\n")
        self.assertFalse(os.path.lexists(self.bak(".config/ctl-link")))
        self.assertNotIn("~/.config/ctl-link", {**self.ledger()["links"], **self.ledger()["originals"]})
        # The original is the user's again: a change made now is kept when the link comes back.
        (self.home / ".config/ctl-link/mine.txt").write_text("changed while no theme linked it\n")
        self.ctl("apply", "alpha")
        self.assertEqual(self.bak(".config/ctl-link").joinpath("mine.txt").read_text(),
                         "changed while no theme linked it\n")
        self.assertEqual(self.ledger()["originals"]["~/.config/ctl-link"], "~/.config/ctl-link.bak")

    def test_the_ledger_records_each_original_once_and_never_updates_it(self):
        self.ctl("apply", "alpha")
        first = self.ledger()["originals"]
        self.assertEqual(first, {"~/.config/ctl-app/app.conf": "absent", "~/.config/ctl-link": "absent",
                                 "~/.config/gtk-3.0/settings.ini": "~/.config/gtk-3.0/settings.ini.bak"})
        self.ctl("apply", "beta")
        self.ctl("apply", "alpha")
        self.assertEqual(self.ledger()["originals"], first)

    def test_old_gsettings_values_are_recorded_once(self):
        self.ctl("apply", "alpha")
        self.ctl("apply", "beta")
        self.assertEqual(self.ledger()["gsettings"][INTERFACE],
                         {"gtk-theme": "'Adwaita'", "cursor-size": "24", "font-name": "'factory'"})
        self.assertEqual(self.gsetting("gtk-theme"), "'beta-Dark'")

    def test_dry_run_reports_backups_without_making_them(self):
        before = self.whole_state()
        result = self.ctl("apply", "alpha", "--dry-run")
        self.assertIn("[dry-run] save ~/.config/gtk-3.0/settings.ini as", result.stdout)
        self.assertEqual(self.whole_state(), before)


class RollbackTests(BackupCase):
    def setUp(self):
        super().setUp()
        self.write(self.home / ".config/ctl-link/mine.txt", "my own directory\n")
        self.before = self.home_state()

    def test_rollback_restores_exactly_what_was_there(self):
        self.make_child()
        self.write(self.overlay / "tokens.json", json.dumps({"color": {"foreground": "#010203"}}))
        self.write(self.overlay / "alpha/sway/theme.conf", "# my own alpha\n")
        self.before = self.home_state()
        gsettings_before = tree_state(self.gsettings_db)
        self.ctl("apply", "alpha")
        self.ctl("apply", "child")
        self.ctl("apply", "beta")
        self.assertNotEqual(self.home_state(), self.before)
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)
        # Each key is set back to the value it had; one that had none is set to what `get` reported.
        self.assertEqual(tree_state(self.gsettings_db),
                         {**gsettings_before, f"{INTERFACE}/font-name": ("file", b"'factory'\n")})
        self.assertFalse(os.path.lexists(self.themes / "active"))
        self.assertFalse(os.path.lexists(self.state / "view"))
        self.assertFalse(os.path.lexists(self.state / "ledger.json"))

    def test_rollback_restores_an_original_symlink_and_a_directory_at_a_copy_destination(self):
        (self.home / ".config/ctl-app").mkdir(parents=True)
        (self.home / ".config/ctl-app/app.conf").symlink_to("/my/own/app.conf")
        self.settings_ini().unlink()
        self.write(self.settings_ini() / "inside.txt", "a directory where a file goes\n")
        self.before = self.home_state()
        self.ctl("apply", "alpha")
        self.assertEqual(self.settings_ini().read_text(), "[Settings]\ngtk-theme-name=alpha\n")
        self.assertTrue((self.home / ".config/gtk-3.0/settings.ini.bak/inside.txt").is_file())
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)

    def test_rollback_restores_the_original_and_leaves_alone_a_bak_that_was_already_there(self):
        self.write(self.home / ".config/gtk-3.0/settings.ini.bak", "older\n")
        self.before = self.home_state()
        self.ctl("apply", "alpha")
        result = self.ctl("rollback", "--yes")
        self.assertIn("put back ~/.config/gtk-3.0/settings.ini from ~/.config/gtk-3.0/settings.ini.bak.bak",
                      result.stdout)
        # The original is back, and the older .bak is where it was, untouched.
        self.assertEqual(self.home_state(), self.before)

    def test_rollback_refuses_while_another_run_holds_the_lock(self):
        self.ctl("apply", "alpha")
        self.hold_lock()
        before = self.whole_state()
        self.assertIn("another sway-themectl is running", self.ctl("rollback", "--yes", expect=1).stderr)
        self.assertEqual(self.whole_state(), before)

    def test_rollback_stops_the_processes_and_starts_nothing(self):
        self.ctl("apply", "alpha")
        self.assertEqual(len(self.pids("a")), 1)
        self.stub_log.write_text("")
        result = self.ctl("rollback", "--yes")
        self.assertIn("stopped dummy-a", result.stdout)
        self.assertEqual((self.pids("a"), self.pids("s")), (set(), set()))
        self.assertNotIn("started", result.stdout)

    def test_rollback_removes_only_what_the_tool_wrote(self):
        self.ctl("apply", "alpha")
        (self.home / ".config/ctl-app/app.conf").write_text("edited by hand\n")
        link = self.home / ".config/ctl-link"
        link.unlink()
        link.symlink_to("/my/new/target")
        result = self.ctl("rollback", "--yes")
        self.assertIn("leave ~/.config/ctl-app/app.conf in place: it changed since sway-themectl wrote it", result.stdout)
        self.assertIn("leave ~/.config/ctl-link in place: it no longer points where", result.stdout)
        self.assertIn("leave ~/.config/ctl-link.bak in place: ~/.config/ctl-link is in the way", result.stdout)
        self.assertEqual(self.app_conf(), "edited by hand\n")
        self.assertEqual(os.readlink(link), "/my/new/target")
        self.assertEqual((self.home / ".config/ctl-link.bak/mine.txt").read_text(), "my own directory\n")
        self.assertEqual(self.settings_ini().read_text(), ORIGINAL_SETTINGS)

    def test_rollback_after_a_later_theme_dropped_a_link(self):
        self.variant("nolink", LINK_BLOCK, "")
        self.before = self.home_state()
        self.ctl("apply", "alpha")
        self.ctl("apply", "nolink")
        self.assertEqual((self.home / ".config/ctl-link/mine.txt").read_text(), "my own directory\n")
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)

    def test_rollback_puts_back_what_a_later_apply_saved_where_the_tool_first_found_nothing(self):
        shutil.rmtree(self.home / ".config/ctl-link")
        self.variant("nolink", LINK_BLOCK, "")
        expected = {**self.home_state(), ".config/ctl-link": ("file", b"made while no theme linked it\n")}
        self.ctl("apply", "alpha")
        self.ctl("apply", "nolink")
        self.write(self.home / ".config/ctl-link", "made while no theme linked it\n")
        self.assertIn("save ~/.config/ctl-link as ~/.config/ctl-link.bak", self.ctl("apply", "alpha").stdout)
        result = self.ctl("rollback", "--yes")
        self.assertIn("put back ~/.config/ctl-link from ~/.config/ctl-link.bak", result.stdout)
        self.assertEqual(self.home_state(), expected)

    def test_rollback_after_a_link_to_a_directory_became_links_inside_it(self):
        self.variant("inner", LINK_BLOCK,
                     '[[link]]\nsrc = "link/payload.txt"\ndest = "~/.config/ctl-link/payload.txt"\n')
        self.before = self.home_state()
        self.ctl("apply", "alpha")
        self.ctl("apply", "inner")
        self.assertTrue((self.home / ".config/ctl-link/payload.txt").is_symlink())
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)

    def test_rollback_removes_a_directory_it_made_before_it_puts_an_original_back(self):
        self.variant("nested", GTK_COPY_BLOCK,
                     '[[link]]\nsrc = "link/payload.txt"\ndest = "~/.config/gtk-3.0/settings.ini/payload.txt"\n')
        self.before = self.home_state()
        self.ctl("apply", "alpha")
        self.settings_ini().unlink()
        self.ctl("apply", "nested")
        self.assertIn("~/.config/gtk-3.0/settings.ini", self.ledger()["made_dirs"])
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)

    def test_a_run_killed_part_way_leaves_a_ledger_that_rollback_can_use(self):
        # The gsettings stand-in kills the tool with SIGTERM after its first `set`: no cleanup code runs.
        self.ctl("apply", "alpha", expect=-signal.SIGTERM, STUB_KILL_TOOL="1")
        ledger = self.ledger()
        self.assertEqual(sorted(ledger["links"]), ["~/.config/ctl-link"])
        self.assertEqual(sorted(ledger["copies"]), ["~/.config/ctl-app/app.conf", "~/.config/gtk-3.0/settings.ini"])
        self.assertEqual(ledger["originals"]["~/.config/ctl-link"], "~/.config/ctl-link.bak")
        self.assertEqual(ledger["gsettings"], {INTERFACE: {"gtk-theme": "'Adwaita'"}})
        result = self.ctl("apply", "alpha")
        self.assertNotIn("save ", result.stdout)
        self.assertNotIn("changed since", result.stderr)
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)
        self.assertEqual(self.gsetting("gtk-theme"), "'Adwaita'")

    def test_rollback_dry_run_writes_nothing(self):
        self.ctl("apply", "alpha")
        (self.home / ".config/ctl-app/app.conf").write_text("edited by hand\n")
        before = self.whole_state()
        result = self.ctl("rollback", "--dry-run")
        self.assertEqual(self.whole_state(), before)
        self.assertIn("[dry-run] remove link ~/.config/ctl-link", result.stdout)
        self.assertIn("[dry-run] put back ~/.config/ctl-link from ~/.config/ctl-link.bak", result.stdout)
        self.assertIn("[dry-run] put back ~/.config/gtk-3.0/settings.ini from", result.stdout)
        self.assertIn("[dry-run] leave ~/.config/ctl-app/app.conf in place", result.stdout)
        self.assertIn(f"[dry-run] gsettings set {INTERFACE} gtk-theme 'Adwaita'", result.stdout)
        self.assertEqual(len(self.pids("a")), 1)

    def test_rollback_needs_confirmation(self):
        self.ctl("apply", "alpha")
        before = self.whole_state()
        result = self.ctl("rollback", expect=1)
        self.assertIn("rerun with --yes", result.stderr)
        self.assertEqual(self.whole_state(), before)

    def test_rollback_reports_a_missing_bak_and_keeps_going(self):
        self.ctl("apply", "alpha")
        (self.home / ".config/gtk-3.0/settings.ini.bak").unlink()
        result = self.ctl("rollback", "--yes")
        self.assertIn("no ~/.config/gtk-3.0/settings.ini.bak to put back", result.stdout)
        self.assertFalse(os.path.lexists(self.settings_ini()))
        self.assertEqual((self.home / ".config/ctl-link/mine.txt").read_text(), "my own directory\n")

    def test_rollback_prints_a_command_for_a_setting_it_cannot_restore(self):
        self.ctl("apply", "alpha")
        result = self.ctl("rollback", "--yes", STUB_EXIT_GSETTINGS="1")
        self.assertIn(f"run by hand: gsettings set {INTERFACE} gtk-theme {shlex.quote(chr(39) + 'Adwaita' + chr(39))}",
                      result.stderr)

    def test_rollback_prints_the_login_screen_undo_only_when_it_was_applied(self):
        self.ctl("apply", "alpha", "--system")
        plain = self.ctl("rollback", "--dry-run")
        self.assertNotIn("sudo", plain.stdout)
        self.write(self.sysroot / "etc/sddm.conf.d/zz-sway-themectl.conf", "[Theme]\nCurrent=alpha\n")
        self.write(self.sysroot / "usr/share/sddm/themes/alpha/Main.qml", "// alpha\n")
        result = self.ctl("rollback", "--yes")
        self.assertIn("  sudo rm -f /etc/sddm.conf.d/zz-sway-themectl.conf", result.stdout)
        self.assertIn("  sudo rm -r /usr/share/sddm/themes/alpha", result.stdout)
        self.assertFalse([call for call in self.stub_calls() if call.startswith("sudo")])

    def test_rollback_keeps_a_login_screen_theme_that_was_there_before(self):
        self.write(self.sysroot / "usr/share/sddm/themes/alpha/Main.qml", "// the system's own\n")
        self.ctl("apply", "alpha", "--system")
        self.assertNotIn("sudo rm -r", self.ctl("rollback", "--yes").stdout)

    def test_rollback_reminds_about_the_sway_include_lines(self):
        self.ctl("apply", "alpha")
        result = self.ctl("rollback", "--yes")
        self.assertIn("sway configuration may still include files under ~/.config/themes/active/", result.stdout)

    def test_rollback_with_nothing_applied(self):
        result = self.ctl("rollback")
        self.assertIn("nothing to roll back", result.stdout)
        self.assertEqual(self.home_state(), self.before)

    def test_apply_after_rollback_starts_fresh(self):
        self.ctl("apply", "alpha")
        self.ctl("rollback", "--yes")
        self.ctl("apply", "beta")
        self.assertEqual((self.home / ".config/ctl-link.bak/mine.txt").read_text(), "my own directory\n")
        self.assertEqual(self.ledger()["gsettings"][INTERFACE]["gtk-theme"], "'Adwaita'")
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), self.before)
        self.assertEqual(self.themes.joinpath(SET).is_dir(), True)


if __name__ == "__main__":
    unittest.main()
