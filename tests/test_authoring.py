"""new, build (templates, theme.json, hooks), the automatic build in apply, pick, and the example set."""

import json
import os
import re
import shlex
import shutil
import unittest

from fixture import DOCS, EXAMPLES, SET, ToolCase, tree_state


class NewTests(ToolCase):
    def test_new_scaffolds_a_loadable_theme_in_the_only_set(self):
        self.ctl("new", "gamma")
        self.assertIn("  demo/gamma", self.ctl("list").stdout)
        self.ctl("build", "gamma")
        self.ctl("apply", "gamma", "--dry-run")
        self.ctl("new", "gamma", expect=1)

    def test_new_needs_a_set_name_when_there_are_several(self):
        self.make_set("other")
        self.assertIn("name the set for the new theme as <set>/gamma", self.ctl("new", "gamma", expect=1).stderr)
        self.ctl("new", "fresh/gamma")
        self.assertTrue((self.themes / "fresh/gamma/theme.toml").is_file())

    def test_new_from_copies_and_renames_into_the_sources_set(self):
        self.make_set("other")
        self.ctl("new", "delta", "--from", "alpha")
        manifest = (self.themes / SET / "delta/theme.toml").read_text()
        self.assertIn('name = "delta"', manifest)
        self.assertEqual((self.themes / SET / "delta/files/app.conf").read_text(), "tag=alpha\n")


class BuildTests(ToolCase):
    def test_build_renders_templates_into_generated(self):
        self.ctl("build", "alpha")
        generated = self.themes / SET / "alpha/generated"
        self.assertEqual(json.loads((generated / "theme.json").read_text())["color"]["accent"], "#alpha")
        self.assertIn("accent=#alpha", (generated / "colors.conf").read_text())
        self.assertEqual((generated / "sub/name.txt").read_text(), "alpha\n")

    def test_build_reports_undefined_tokens(self):
        self.write(self.themes / SET / "templates/extra.txt.tmpl", "$no_such_token\n")
        self.assertIn("no_such_token", self.ctl("build", "alpha", expect=1).stderr)

    def test_tokens_must_be_a_json_object(self):
        (self.themes / SET / "alpha/tokens.json").write_text("[1, 2]")
        self.assertIn("must hold a JSON object", self.ctl("build", "alpha", expect=1).stderr)

    def test_a_theme_without_tokens_cannot_be_built(self):
        (self.themes / SET / "alpha/tokens.json").unlink()
        self.assertIn("has no tokens.json", self.ctl("build", "alpha", expect=1).stderr)


class BuildHookTests(ToolCase):
    def hooked(self, name, post):
        return self.make_theme(name, extra_toml=f"\n[build]\npost = {json.dumps(post)}\n")

    def test_post_hooks_run_in_order_in_the_theme_dir_with_theme_dir_set(self):
        theme = self.hooked("hooked", [["sh", "-c", 'printf "%s\\n%s\\n" "$THEME_DIR" "$PWD" > generated/hook.txt'],
                                       ["sh", "-c", "echo second >> generated/hook.txt"]])
        self.ctl("build", "hooked")
        self.assertEqual((theme / "generated/hook.txt").read_text(), f"{theme}\n{theme}\nsecond\n")

    def test_a_failing_hook_is_a_build_error_and_stops_later_hooks(self):
        theme = self.hooked("hooked", [["sh", "-c", "echo boom >&2; exit 3"], ["touch", "generated/never"]])
        result = self.ctl("build", "hooked", expect=1)
        self.assertIn("exited 3", result.stderr)
        self.assertIn("boom", result.stderr)
        self.assertFalse((theme / "generated/never").exists())

    def test_a_missing_hook_program_is_a_build_error(self):
        self.hooked("hooked", [["/nonexistent/tool"]])
        self.assertIn("command not found", self.ctl("build", "hooked", expect=1).stderr)

    def test_malformed_build_tables_are_rejected(self):
        for body in ('post = "touch x"', 'post = [[]]', 'post = [["ok", 1]]', 'typo = 1'):
            self.make_theme("bad", extra_toml=f"\n[build]\n{body}\n")
            self.assertIn("[build]", self.ctl("build", "bad", expect=1).stderr, body)

    def test_a_child_inherits_the_parent_hooks_unless_it_has_its_own(self):
        self.hooked("hooked", [["sh", "-c", "echo parent > generated/who.txt"]])
        child = self.make_child(parent="hooked", tokens={})
        self.ctl("build", "child")
        self.assertEqual((child / "generated/who.txt").read_text(), "parent\n")


class AutoBuildTests(ToolCase):
    def generated(self, name):
        return self.themes / SET / name / "generated/theme.json"

    def test_apply_builds_generated_files_idempotently(self):
        self.ctl("apply", "alpha")
        first = self.generated("alpha").read_bytes()
        self.assertEqual(json.loads(first)["color"]["accent"], "#alpha")
        self.ctl("apply", "alpha")
        self.assertEqual(self.generated("alpha").read_bytes(), first)

    def test_apply_picks_up_token_changes(self):
        self.ctl("apply", "alpha")
        (self.themes / SET / "alpha/tokens.json").write_text(json.dumps({"color": {
            "background": "#000", "foreground": "#fff", "accent": "#new"}}))
        self.ctl("apply", "alpha")
        self.assertEqual(json.loads(self.generated("alpha").read_text())["color"]["accent"], "#new")

    def test_a_theme_without_tokens_is_not_built(self):
        (self.themes / SET / "alpha/tokens.json").unlink()
        self.ctl("apply", "alpha")
        self.assertFalse((self.themes / SET / "alpha/generated").exists())

    def test_a_failed_build_fails_preflight_before_any_change(self):
        self.ctl("apply", "beta")
        self.write(self.themes / SET / "templates/extra.txt.tmpl", "$no_such_token\n")
        state = tree_state(self.home / ".config")
        result = self.ctl("apply", "alpha", expect=1)
        self.assertIn("no_such_token", result.stderr)
        self.assertEqual(self.active(), "demo/beta")
        self.assertEqual(tree_state(self.home / ".config"), state)

    def test_a_failed_post_hook_fails_preflight(self):
        self.make_theme("hooked", extra_toml='\n[build]\npost = [["false"]]\n')
        self.assertIn("build hook", self.ctl("apply", "hooked", expect=1).stderr)
        self.assertFalse(os.path.lexists(self.themes / "active"))

    def test_dry_run_validates_the_build_without_writing(self):
        extra = self.write(self.themes / SET / "templates/extra.txt.tmpl", "$no_such_token\n")
        self.assertIn("no_such_token", self.ctl("apply", "alpha", "--dry-run", expect=1).stderr)
        extra.unlink()
        self.ctl("apply", "alpha", "--dry-run")
        self.assertFalse((self.themes / SET / "alpha/generated").exists())


class PickTests(ToolCase):
    def test_pick_applies_the_menu_choice(self):
        self.ctl("pick", STUB_MENU_CHOICE="demo/beta")
        self.assertEqual(self.active(), "demo/beta")
        self.assertEqual(self.app_conf(), "tag=beta\n")
        self.assertIn("rofi|-dmenu|-p|Theme", self.stub_calls())

    def test_pick_uses_the_menu_command_from_the_environment(self):
        menu = self.write(self.stubs / "my-menu", "#!/bin/sh\ncat > \"$HOME/offered\"\necho demo/alpha\n")
        menu.chmod(0o755)
        self.ctl("pick", SWAY_THEMECTL_MENU="my-menu --prompt 'Pick one'")
        self.assertEqual(self.active(), "demo/alpha")
        self.assertEqual((self.home / "offered").read_text(), "demo/alpha\ndemo/beta\n")

    def test_pick_cancelled_changes_nothing(self):
        self.ctl("pick", STUB_EXIT_ROFI="1")
        self.assertFalse(os.path.lexists(self.themes / "active"))


class ExampleSetTests(ToolCase):
    """The example set in examples/ checks, builds, applies, and rolls back in the fixture."""

    def setUp(self):
        super().setUp()
        for example in EXAMPLES.iterdir():
            shutil.copytree(example, self.themes / example.name,
                            ignore=shutil.ignore_patterns("generated", "__pycache__"))
        (self.home / ".config/sway/config").write_text(
            "include ~/.config/themes/active/sway/vars.conf\ninclude ~/.config/themes/active/sway/theme.conf\n")

    def readme_block(self, first_words):
        """The lines of the documentation's fenced block that starts with `first_words`."""
        text = "\n".join(page.read_text() for page in DOCS)
        found = re.search(r"^```[a-z]*\n(" + re.escape(first_words) + r".*?)\n```$", text, re.M | re.S)
        self.assertIsNotNone(found, f"no block in README.md or docs/ starts with {first_words!r}")
        return found.group(1).splitlines()

    def test_check_prints_what_the_readme_shows(self):
        expected = self.readme_block("required  sway ")
        self.assertEqual(len(expected), 3)
        for name in ("dawn", "dusk"):
            self.assertEqual(self.ctl("check", name).stdout.splitlines(), expected, name)

    def test_the_readme_walkthrough_builds_before_its_dry_run_and_runs_as_written(self):
        before = self.home_state()
        commands = [shlex.split(line) for line in self.readme_block("sway-themectl build dawn")]
        self.assertEqual(commands[1], ["sway-themectl", "apply", "dawn", "--dry-run"])
        for argv in commands:
            self.assertEqual(argv[0], "sway-themectl")
            self.ctl(*argv[1:])
        self.assertEqual(self.ctl("current").stdout.strip(), "starter/dusk")
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), before)

    def test_every_example_theme_applies_and_rolls_back(self):
        before = self.home_state()
        names = [name for name in self.ctl("list").stdout.split() if name.startswith("starter/")]
        self.assertGreaterEqual(len(names), 2)
        for name in names:
            self.ctl("check", name)
            self.ctl("build", name)
            self.ctl("apply", name, "--dry-run")
            self.ctl("apply", name)
            self.assertEqual(self.ctl("current").stdout.strip(), name)
        self.ctl("rollback", "--yes")
        self.assertEqual(self.home_state(), before)

    def test_setup_holds_the_example_offer_off_until_it_is_turned_on(self):
        (self.home / ".config/sway/config.d").mkdir()
        (self.home / ".config/sway/config").write_text("set $mod Mod4\ninclude ~/.config/sway/config.d/*\n")
        before = self.home_state()
        sway_file = self.home / ".config/sway/config.d/zz-sway-themectl.conf"
        self.ctl("setup", "dawn", "--no-apply")
        self.assertIn("# --- pick-key: Choose a theme from a menu with $mod+Shift+t.\n#bindsym ", sway_file.read_text())
        self.ctl("setup", "dusk", "--on", "pick-key")          # dusk has it from dawn
        self.assertIn("\nbindsym --no-warn $mod+Shift+t exec sway-themectl pick\n", sway_file.read_text())
        self.assertEqual(self.ctl("current").stdout.strip(), "starter/dusk")
        self.ctl("uninstall", "--yes")
        self.assertEqual(self.home_state(), before)


if __name__ == "__main__":
    unittest.main()
