"""The include command: a file of the tool's own under ~/.config/sway/config.d, never the user's config."""

from fixture import ToolCase

import sys

from fixture import TOOL

LINES = ("include ~/.config/themes/active/sway/vars.conf\n"
         "include ~/.config/themes/active/sway/theme.conf\n"
         f"exec {TOOL} start\n")


class IncludeTests(ToolCase):
    def setUp(self):
        super().setUp()
        self.sway = self.home / ".config/sway"
        self.config = self.sway / "config"
        self.target = self.sway / "config.d/zz-sway-themectl.conf"
        (self.sway / "config.d").mkdir()
        self.config.write_text("# mine\nset $mod Mod4\ninclude ~/.config/sway/config.d/*\n")

    def test_it_writes_the_two_lines_to_a_file_of_its_own(self):
        own = self.config.read_text()
        result = self.ctl("include", "alpha")
        self.assertIn("write ~/.config/sway/config.d/zz-sway-themectl.conf", result.stdout)
        text = self.target.read_text()
        self.assertTrue(text.endswith(LINES), text)
        self.assertTrue(all(line.startswith("#") for line in text[:-len(LINES)].splitlines()))
        self.assertEqual(self.config.read_text(), own)
        self.assertIn("~/.config/sway/config.d/zz-sway-themectl.conf", self.ledger()["copies"])
        self.assertIn("already in place", self.ctl("include", "alpha").stdout)

    def test_apply_then_finds_sway_following_the_theme_and_rollback_takes_the_file_off(self):
        self.assertIn("nothing under ~/.config/sway includes", self.ctl("apply", "alpha", "--dry-run").stderr)
        self.ctl("include", "alpha")
        self.assertNotIn("nothing under ~/.config/sway includes", self.ctl("apply", "alpha").stderr)
        self.ctl("rollback", "--yes")
        self.assertFalse(self.target.exists())
        self.assertTrue((self.sway / "config.d").is_dir())

    def test_with_no_name_it_takes_the_active_theme(self):
        self.assertIn("no theme is active", self.ctl("include", expect=1).stderr)
        self.ctl("apply", "alpha")
        self.ctl("include")
        self.assertTrue(self.target.read_text().endswith(LINES))

    def test_a_configuration_that_does_not_include_the_directory_is_told_the_line(self):
        self.config.write_text("# mine\ninclude /etc/sway/config.d/*\n")
        result = self.ctl("include", "alpha", expect=1)
        self.assertIn("does not seem to include ~/.config/sway/config.d/", result.stderr)
        self.assertIn("\n  include ~/.config/sway/config.d/*", result.stderr)
        self.assertFalse(self.target.exists())
        self.ctl("include", "alpha", "--force")
        self.assertTrue(self.target.is_file())

    def test_the_include_line_is_found_however_it_is_spelled(self):
        for line in ("include config.d/*", "include $HOME/.config/sway/config.d/*.conf", 'include "~/.config/sway/config.d/*"',
                     "    include   ${XDG_CONFIG_HOME}/sway/config.d/zz-sway-themectl.conf", "include ~/.config/sway/more.conf"):
            with self.subTest(line=line):
                self.config.write_text(f"# mine\n{line}\n")
                (self.sway / "more.conf").write_text("include config.d/*\n")      # reached only through the last spelling
                self.ctl("include", "alpha")
                self.ctl("include", "--remove")
        (self.sway / "more.conf").unlink()
        for line in ("# include ~/.config/sway/config.d/*", "include ~/.config/sway/config.d/*.txt", "include ~/.config/sway/*"):
            with self.subTest(line=line):
                self.config.write_text(f"{line}\n")
                self.ctl("include", "alpha", expect=1)

    def test_without_the_directory_or_the_configuration_it_writes_nothing(self):
        (self.sway / "config.d").rmdir()
        result = self.ctl("include", "alpha", expect=1)
        self.assertIn("no ~/.config/sway/config.d/; make that directory", result.stderr)
        self.assertFalse((self.sway / "config.d").exists())
        self.config.unlink()
        self.assertIn("no ~/.config/sway/config", self.ctl("include", "alpha", expect=1).stderr)

    def test_a_configuration_that_already_names_the_theme_is_not_given_a_second_include(self):
        self.config.write_text("include ~/.config/themes/active/sway/vars.conf\ninclude ~/.config/sway/config.d/*\n")
        self.assertIn("already includes files under ~/.config/themes/active/", self.ctl("include", "alpha", expect=1).stderr)
        self.assertFalse(self.target.exists())

    def test_remove_takes_off_only_a_file_still_as_written(self):
        self.assertIn("no ~/.config/sway/config.d/zz-sway-themectl.conf to remove", self.ctl("include", "--remove").stdout)
        self.ctl("include", "alpha")
        self.ctl("include", "--remove")
        self.assertFalse(self.target.exists())
        self.assertNotIn("~/.config/sway/config.d/zz-sway-themectl.conf", self.ledger().get("copies", {}))
        self.ctl("include", "alpha")
        self.target.write_text(self.target.read_text() + "# my own line\n")
        self.assertIn("is not as sway-themectl wrote it", self.ctl("include", "--remove", expect=1).stderr)
        self.assertIn("is not as sway-themectl wrote it", self.ctl("include", "alpha", expect=1).stderr)
        self.assertTrue(self.target.read_text().endswith("# my own line\n"))

    def test_a_file_of_someone_elses_by_that_name_is_left_alone(self):
        self.target.write_text("# not the tool's\n")
        self.assertIn("exists and is not as sway-themectl wrote it", self.ctl("include", "alpha", expect=1).stderr)
        self.assertEqual(self.target.read_text(), "# not the tool's\n")

    def test_a_dry_run_writes_nothing(self):
        before = self.whole_state()
        self.assertIn("[dry-run] write ~/.config/sway/config.d/zz-sway-themectl.conf", self.ctl("include", "alpha", "--dry-run").stdout)
        self.assertEqual(self.whole_state(), before)

    def test_apply_rewrites_the_file_for_a_theme_whose_sway_files_are_named_otherwise(self):
        theme = self.make_theme("gamma")
        (theme / "sway/look.conf").write_text("# gamma\n")
        manifest = theme / "theme.toml"
        manifest.write_text(manifest.read_text().replace('theme = "sway/theme.conf"', 'theme = "sway/look.conf"'))
        self.ctl("include", "alpha")
        self.ctl("apply", "alpha")
        self.assertIn("rewrite ~/.config/sway/config.d/zz-sway-themectl.conf for demo/gamma", self.ctl("apply", "gamma").stdout)
        self.assertIn("include ~/.config/themes/active/sway/look.conf\nexec ", self.target.read_text())
        self.assertEqual(self.ctl("status").stdout.count("ledger drift: none"), 1)

    def test_the_start_line_names_the_tool_in_a_way_sh_can_run(self):
        import shutil
        import subprocess
        for place, spelled in ((".local/bin/sway-themectl", "exec ~/.local/bin/sway-themectl start"),
                               ("my tools/sway-themectl", f"exec '{self.home}/my tools/sway-themectl' start")):
            with self.subTest(place=place):
                tool = self.home / place
                tool.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(TOOL, tool)
                subprocess.run([sys.executable, "-I", str(tool), "include", "alpha"], check=True, env=self.env(),
                               capture_output=True)
                line = self.target.read_text().splitlines()[-1]
                self.assertEqual(line, spelled)
                # sh, as sway runs the line, finds the very file.
                word = line[len("exec "):-len(" start")]
                found = subprocess.run(["sh", "-c", f'[ {word} -ef "$1" ] && echo same', "sh", str(tool)], env=self.env(),
                                       capture_output=True, text=True)
                self.assertEqual(found.stdout.strip(), "same", found.stderr)
                subprocess.run([sys.executable, "-I", str(tool), "include", "--remove"], check=True, env=self.env(),
                               capture_output=True)

    def test_a_theme_with_no_sway_files_has_nothing_to_include(self):
        theme = self.make_theme("gamma")
        manifest = theme / "theme.toml"
        manifest.write_text(manifest.read_text().replace('[sway]\nvars = "sway/vars.conf"\ntheme = "sway/theme.conf"\n', ""))
        self.assertIn("has no [sway] files to include", self.ctl("include", "gamma", expect=1).stderr)
