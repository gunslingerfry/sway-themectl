"""[[requires]], [[optional]], `needs`, the check command, and what status says about them."""

import os
import unittest

from fixture import ToolCase, tree_state

OPTIONAL_PARTS = '''
    [[optional]]
    name = "widgets"
    command = "no-such-widgets"
    note = "draws the widgets"
    hint = "install the widgets package"

    [[link]]
    src = "link"
    dest = "~/.config/widgets/link"
    needs = "widgets"

    [[copy]]
    src = "files/app.conf"
    dest = "~/.config/widgets/app.conf"
    needs = "widgets"

    [[process]]
    name = "widgets"
    start = ["no-such-widgets"]
    stop = ["true"]
    needs = "widgets"
'''


class RequirementTests(ToolCase):
    def test_a_missing_hard_requirement_stops_apply_before_any_change(self):
        self.append_toml("alpha", '''
            [[requires]]
            name = "compositor"
            command = "no-such-compositor"
            hint = "install it from your distribution"
        ''')
        before = self.whole_state()
        message = "requires what is missing here: compositor (install it from your distribution)"
        self.assertIn(message, self.ctl("apply", "alpha", "--dry-run", expect=1).stderr)
        self.assertEqual(self.whole_state(), before)
        self.assertIn(message, self.ctl("apply", "alpha", expect=1).stderr)
        # A refused apply leaves only its lock and its journal line in the state directory.
        self.assertEqual(sorted(os.listdir(self.state)), ["journal.log", "lock"])
        self.assertEqual({rel: entry for rel, entry in self.whole_state().items()
                          if not rel.startswith("home/.local")}, before)

    def test_present_requirements_let_apply_proceed(self):
        self.append_toml("alpha", '''
            [[requires]]
            name = "sway"
            [[requires]]
            name = "settings"
            command = "gsettings"
        ''')
        self.ctl("apply", "alpha")
        self.assertEqual(self.active(), "demo/alpha")

    def test_a_missing_optional_requirement_skips_the_entries_that_need_it(self):
        self.append_toml("alpha", OPTIONAL_PARTS)
        result = self.ctl("apply", "alpha")
        for line in ("skip link ~/.config/widgets/link: needs widgets",
                     "skip copy ~/.config/widgets/app.conf: needs widgets",
                     "skip process widgets: needs widgets"):
            self.assertEqual(result.stdout.count(line), 1, line)
        self.assertFalse(os.path.lexists(self.home / ".config/widgets"))
        self.assertEqual(self.app_conf(), "tag=alpha\n")
        self.assertEqual(self.ledger()["skipped"], ["link ~/.config/widgets/link (needs widgets)",
                                                    "copy ~/.config/widgets/app.conf (needs widgets)",
                                                    "process widgets (needs widgets)"])

    def test_a_present_optional_requirement_uses_the_entries(self):
        present = OPTIONAL_PARTS.replace('command = "no-such-widgets"', 'command = "sleep"').replace(
            'start = ["no-such-widgets"]\n    stop = ["true"]',
            f'start = ["{self.home}/bin/{self.comm("b")}", "300"]\n    stop = ["pkill", "-x", "{self.comm("b")}"]')
        self.assertIn(self.comm("b"), present)
        self.append_toml("alpha", present)
        result = self.ctl("apply", "alpha")
        self.assertNotIn("skip ", result.stdout)
        self.assertIn("started widgets", result.stdout)
        self.assertEqual(len(self.pids("b")), 1)
        self.assertTrue((self.home / ".config/widgets/link").is_symlink())
        self.assertEqual((self.home / ".config/widgets/app.conf").read_text(), "tag=alpha\n")
        self.assertEqual(self.ledger()["skipped"], [])

    def test_an_undeclared_need_is_looked_up_on_path(self):
        self.append_toml("alpha", '''
            [[copy]]
            src = "files/app.conf"
            dest = "~/.config/found/app.conf"
            needs = "swaymsg"
            [[copy]]
            src = "files/app.conf"
            dest = "~/.config/lost/app.conf"
            needs = "no-such-program"
        ''')
        result = self.ctl("apply", "alpha")
        self.assertTrue((self.home / ".config/found/app.conf").is_file())
        self.assertFalse(os.path.lexists(self.home / ".config/lost"))
        self.assertIn("skip copy ~/.config/lost/app.conf: needs no-such-program", result.stdout)

    def test_a_test_argv_decides_presence_when_no_command_is_given(self):
        self.append_toml("alpha", '''
            [[optional]]
            name = "yes-theme"
            test = ["sh", "-c", "test -f \\"$THEME_DIR/theme.toml\\""]
            [[optional]]
            name = "no-theme"
            test = ["false"]
            [[optional]]
            name = "both"
            command = "no-such-program"
            test = ["true"]
        ''')
        lines = self.ctl("check", "alpha").stdout.splitlines()
        self.assertEqual([line.split()[1:3] for line in lines],
                         [["yes-theme", "found"], ["no-theme", "missing"], ["both", "missing"]])

    def test_a_test_that_cannot_run_means_missing(self):
        self.append_toml("alpha", '''
            [[optional]]
            name = "ghost"
            test = ["/nonexistent/probe"]
        ''')
        self.assertIn("missing", self.ctl("check", "alpha").stdout)

    def test_a_child_redeclares_a_parent_requirement_by_name(self):
        self.append_toml("alpha", '''
            [[requires]]
            name = "widgets"
            command = "no-such-widgets"
        ''')
        self.make_child(toml='[[optional]]\nname = "widgets"\ncommand = "no-such-widgets"\n')
        self.ctl("apply", "alpha", expect=1)
        self.ctl("apply", "child")

    def test_malformed_requirement_tables_are_rejected(self):
        for body, message in (('[[requires]]\ncommand = "x"\n', "invalid requirement name"),
                              ('[[requires]]\nname = "x"\ntypo = 1\n', "unknown key"),
                              ('[[requires]]\nname = "x"\ntest = "true"\n', "'test' must be a non-empty list"),
                              ('[[requires]]\nname = "x"\n[[optional]]\nname = "x"\n', "declared more than once"),
                              ('[[link]]\nsrc = "link"\ndest = "~/.config/x"\nneeds = ""\n', "'needs' must name"),
                              ('packages = ["x"]\n', "unknown key")):
            self.make_theme("bad", extra_toml=body)
            self.assertIn(message, self.ctl("check", "bad", expect=1).stderr, body)


class CheckAndStatusTests(ToolCase):
    def setUp(self):
        super().setUp()
        self.append_toml("alpha", OPTIONAL_PARTS + '''
            [[requires]]
            name = "sway"
            note = "the compositor"
            [[optional]]
            name = "menu"
            command = "rofi"
        ''')

    def test_check_prints_one_line_per_requirement_required_first(self):
        result = self.ctl("check", "alpha")
        self.assertEqual(result.stdout.splitlines(), [
            "required  sway     found    the compositor",
            "optional  widgets  missing  skips link ~/.config/widgets/link, copy ~/.config/widgets/app.conf, "
            "process widgets; draws the widgets; install the widgets package",
            "optional  menu     found",
        ])

    def test_check_exits_non_zero_when_a_hard_requirement_is_missing(self):
        self.append_toml("alpha", '[[requires]]\nname = "compositor2"\nhint = "get it"\n')
        result = self.ctl("check", "alpha", expect=1)
        self.assertIn("required  compositor2  missing  apply stops; get it", result.stdout)

    def test_check_shows_an_undeclared_need(self):
        self.append_toml("beta", '[[copy]]\nsrc = "files/app.conf"\ndest = "~/.config/x/app.conf"\nneeds = "rofi"\n')
        self.assertEqual(self.ctl("check", "beta").stdout.splitlines(),
                         ["optional  rofi  found    enables copy ~/.config/x/app.conf; not declared; looked up on PATH"])

    def test_check_of_a_theme_without_requirements(self):
        self.assertIn("demo/beta declares no requirements", self.ctl("check", "beta").stdout)

    def test_check_changes_nothing(self):
        before = tree_state(self.root, skip=("stub.log",))
        self.ctl("check", "alpha")
        self.assertEqual(tree_state(self.root, skip=("stub.log",)), before)

    def test_status_shows_requirements_and_what_the_last_apply_skipped(self):
        self.ctl("apply", "alpha")
        out = self.ctl("status").stdout
        self.assertIn("  process widgets: skipped (needs widgets)", out)
        self.assertIn("requirements:\n  required  sway     found    the compositor\n", out)
        self.assertIn("skipped at the last apply:\n  link ~/.config/widgets/link (needs widgets)\n"
                      "  copy ~/.config/widgets/app.conf (needs widgets)\n  process widgets (needs widgets)\n", out)

    def test_status_without_an_active_theme(self):
        out = self.ctl("status").stdout
        self.assertIn("active: none", out)
        self.assertIn("skipped at the last apply: none", out)
        self.assertNotIn("requirements", out)


if __name__ == "__main__":
    unittest.main()
