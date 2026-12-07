"""[[aside]]: what a theme needs out of the way is renamed on apply and put back on rollback."""

import os

from fixture import ToolCase

ASIDE = '''
    [[aside]]
    path = "~/.config/shellthing/shell.conf"
    note = "the shell reads only this file while it exists"
'''


class AsideTests(ToolCase):
    def setUp(self):
        super().setUp()
        self.append_toml("alpha", ASIDE)
        self.inway = self.home / ".config/shellthing/shell.conf"
        self.backup = self.inway.with_name("shell.conf.bak")

    def test_apply_renames_what_is_in_the_way_and_rollback_puts_it_back(self):
        self.write(self.inway, "mine\n")
        before = self.config_state()
        result = self.ctl("apply", "alpha")
        self.assertIn("move ~/.config/shellthing/shell.conf aside: the shell reads only this file while it exists", result.stdout)
        self.assertIn("save ~/.config/shellthing/shell.conf as ~/.config/shellthing/shell.conf.bak", result.stdout)
        self.assertFalse(self.inway.exists())
        self.assertEqual(self.backup.read_text(), "mine\n")
        self.assertEqual(self.ledger()["asides"], ["~/.config/shellthing/shell.conf"])
        self.ctl("apply", "alpha")                                     # a second apply finds nothing to move
        self.assertEqual(sorted(os.listdir(self.inway.parent)), ["shell.conf.bak"])
        self.assertIn("put back ~/.config/shellthing/shell.conf", self.ctl("rollback", "--yes").stdout)
        self.assertEqual(self.config_state(), before)

    def test_nothing_in_the_way_leaves_no_trace(self):
        self.ctl("apply", "alpha")
        self.assertEqual(self.ledger()["asides"], [])
        self.assertNotIn("~/.config/shellthing/shell.conf", self.ledger()["originals"])
        self.assertFalse(self.inway.parent.exists())

    def test_check_and_status_say_whether_it_is_in_the_way(self):
        self.assertIn("aside     ~/.config/shellthing/shell.conf  clear  the shell reads only this file",
                      self.ctl("check", "alpha").stdout)
        self.write(self.inway, "mine\n")
        self.write(self.backup, "an older backup\n")
        line = ("aside     ~/.config/shellthing/shell.conf  in the way  apply renames it to "
                "~/.config/shellthing/shell.conf.bak.bak, and rollback puts it back; the shell reads only this file")
        self.assertIn(line, self.ctl("check", "alpha").stdout)
        self.ctl("apply", "alpha")
        self.assertEqual(self.backup.read_text(), "an older backup\n")                 # never overwritten
        self.assertEqual(self.backup.with_name("shell.conf.bak.bak").read_text(), "mine\n")
        self.assertIn("aside     ~/.config/shellthing/shell.conf  clear", self.ctl("status").stdout)

    def test_a_dry_run_moves_nothing(self):
        self.write(self.inway, "mine\n")
        before = self.config_state()
        self.assertIn("[dry-run] move ~/.config/shellthing/shell.conf aside", self.ctl("apply", "alpha", "--dry-run").stdout)
        self.assertEqual(self.config_state(), before)

    def test_a_theme_that_does_not_ask_for_it_gets_it_back(self):
        self.write(self.inway, "mine\n")
        self.ctl("apply", "alpha")
        result = self.ctl("apply", "beta")
        self.assertIn("put back ~/.config/shellthing/shell.conf from ~/.config/shellthing/shell.conf.bak", result.stdout)
        self.assertEqual(self.inway.read_text(), "mine\n")
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.ledger()["asides"], [])
        self.assertNotIn("~/.config/shellthing/shell.conf", self.ledger()["originals"])

    def test_what_took_its_place_meanwhile_is_left_and_the_backup_waits(self):
        self.write(self.inway, "mine\n")
        self.ctl("apply", "alpha")
        self.write(self.inway, "newer\n")
        self.ctl("apply", "alpha")                                     # moved aside again, to the next free name
        self.assertEqual(self.backup.with_name("shell.conf.bak.bak").read_text(), "newer\n")
        self.write(self.inway, "newest\n")
        self.assertIn("leave ~/.config/shellthing/shell.conf.bak where it is", self.ctl("apply", "beta").stdout)
        self.assertEqual((self.inway.read_text(), self.backup.read_text()), ("newest\n", "mine\n"))

    def test_a_directory_can_be_moved_aside(self):
        self.append_toml("beta", '\n[[aside]]\npath = "~/.config/olddir"\n')
        self.write(self.home / ".config/olddir/inner/file", "x\n")
        self.ctl("apply", "beta")
        self.assertEqual((self.home / ".config/olddir.bak/inner/file").read_text(), "x\n")
        self.ctl("rollback", "--yes")
        self.assertEqual((self.home / ".config/olddir/inner/file").read_text(), "x\n")

    def test_a_path_that_touches_a_destination_is_refused_before_any_change(self):
        for path in ("~/.config/ctl-app/app.conf", "~/.config/ctl-app", "~/.config/ctl-link/inner"):
            with self.subTest(path=path):
                self.make_theme("gamma", extra_toml=f'\n[[aside]]\npath = "{path}"\n')
                before = self.config_state()
                self.assertIn("which is, holds, or lies inside its destination", self.ctl("apply", "gamma", expect=1).stderr)
                self.assertEqual(self.config_state(), before)

    def test_a_link_of_the_theme_before_is_taken_off_before_its_place_is_cleared(self):
        mine = self.write(self.home / ".config/ctl-link", "mine\n")
        self.ctl("apply", "alpha")                                     # links there, and saves mine as ctl-link.bak
        self.make_theme("gamma", extra_toml='\n[[aside]]\npath = "~/.config/ctl-link"\n')
        manifest = self.themes / "demo/gamma/theme.toml"
        manifest.write_text(manifest.read_text().replace('[[link]]\nsrc = "link"\ndest = "~/.config/ctl-link"\n', ""))
        self.ctl("apply", "gamma")
        self.assertFalse(mine.exists() or mine.is_symlink())
        self.assertEqual(sorted(name for name in os.listdir(self.home / ".config") if name.startswith("ctl-link")), ["ctl-link.bak"])
        self.assertEqual(mine.with_name("ctl-link.bak").read_text(), "mine\n")
        self.ctl("rollback", "--yes")
        self.assertEqual(mine.read_text(), "mine\n")

    def test_a_path_outside_home_or_an_unknown_key_is_refused(self):
        for bad in ('path = "/etc/thing"', 'path = "relative/thing"', 'path = "~/x"\nneeds = "sway"', 'note = "no path"'):
            with self.subTest(bad=bad):
                self.make_theme("gamma", extra_toml=f"\n[[aside]]\n{bad}\n")
                self.assertIn("gamma/theme.toml", self.ctl("check", "gamma", expect=1).stderr)
