"""Theme sets, `extends`, the merged view, the user overlay, and the notice tokens templates get."""

import json
import os
import unittest

from fixture import INTERFACE, SET, ToolCase, tree_state


class SetTests(ToolCase):
    def add_other_set(self):
        self.make_set("other", template="other-set $color_accent\n")
        return self.make_theme("alpha", set_name="other", tag="otheralpha")

    def test_bare_and_qualified_names_address_the_same_theme(self):
        self.ctl("apply", "alpha")
        self.assertEqual(self.active(), "demo/alpha")
        self.ctl("apply", "demo/beta")
        self.assertEqual(self.ctl("current").stdout.strip(), "demo/beta")

    def test_an_ambiguous_bare_name_lists_the_qualified_names(self):
        self.add_other_set()
        result = self.ctl("apply", "alpha", expect=1)
        self.assertIn("theme 'alpha' is in more than one set; name one of: demo/alpha, other/alpha", result.stderr)
        self.ctl("apply", "other/alpha")
        self.assertEqual(self.app_conf(), "tag=otheralpha\n")
        self.ctl("apply", "beta")    # still unique

    def test_extends_names_a_theme_in_the_same_set(self):
        self.add_other_set()
        self.make_child(set_name="other")
        self.ctl("apply", "child")
        self.assertEqual(self.settings_ini().read_text(), "[Settings]\ngtk-theme-name=otheralpha\n")

    def test_extends_must_not_name_a_set(self):
        self.make_child(parent="other/alpha")
        self.assertIn("'extends' names a theme in the same set", self.ctl("apply", "child", expect=1).stderr)

    def test_templates_come_from_the_theme_set(self):
        theme = self.add_other_set()
        self.ctl("build", "other/alpha")
        self.assertEqual((theme / "generated/colors.conf").read_text(), "other-set #otheralpha\n")
        self.ctl("build", "demo/alpha")
        self.assertIn("accent=#alpha", (self.themes / SET / "alpha/generated/colors.conf").read_text())

    def test_list_shows_qualified_names(self):
        self.add_other_set()
        self.ctl("apply", "beta")
        self.assertEqual(self.ctl("list").stdout.splitlines(), ["  demo/alpha", "* demo/beta", "  other/alpha"])

    def test_unknown_theme_and_unknown_set(self):
        self.assertIn("theme 'nope' not found in any theme set", self.ctl("apply", "nope", expect=1).stderr)
        self.assertIn("theme 'nope/alpha' not found", self.ctl("apply", "nope/alpha", expect=1).stderr)
        self.assertIn("'active' is the switch point, not a theme set", self.ctl("apply", "active/alpha", expect=1).stderr)

    def test_extends_cycle_is_rejected(self):
        (self.themes / SET / "alpha/theme.toml").write_text('schema = 1\nname = "alpha"\nextends = "alpha"\n')
        self.assertIn("cycle", self.ctl("apply", "alpha", expect=1).stderr)


class ExtendsTests(ToolCase):
    def view(self, name="child"):
        return self.state / "view" / SET / name

    def test_child_falls_back_to_the_parent_and_overrides_its_own_files(self):
        self.make_child()
        self.ctl("apply", "child")
        self.assertEqual(self.app_conf(), "tag=child\n")
        self.assertEqual(self.settings_ini().read_text(), "[Settings]\ngtk-theme-name=alpha\n")
        self.assertEqual(os.readlink(self.home / ".config/ctl-link"), str(self.view() / "link"))
        self.assertEqual((self.home / ".config/ctl-link/payload.txt").read_text(), "payload alpha\n")
        self.assertEqual(len(self.pids("a")), 1)
        self.assertEqual((self.themes / "active/sway/vars.conf").read_text(), "set $theme_tag alpha\n")
        self.assertIn(f"gsettings|set|{INTERFACE}|gtk-theme|'alpha-Dark'", self.stub_calls())

    def test_child_is_read_through_a_view_and_its_own_dir_stays_untouched(self):
        child = self.make_child()
        before = tree_state(child)
        self.ctl("apply", "child")
        self.assertEqual(self.active(), str(self.view()))
        self.assertEqual(self.ctl("current").stdout.strip(), "demo/child")
        after = {rel: entry for rel, entry in tree_state(child).items() if not rel.startswith("generated")}
        self.assertEqual(after, before)
        # A directory only the parent holds is one link, so a file added there needs no rebuild.
        self.assertEqual(os.readlink(self.view() / "sway"), str(self.themes / SET / "alpha/sway"))
        (self.themes / SET / "alpha/sway/late.conf").write_text("late\n")
        self.assertEqual((self.themes / "active/sway/late.conf").read_text(), "late\n")
        # A directory both hold is merged, the child winning; generated/ is the child's alone.
        self.assertEqual((self.view() / "files/app.conf").read_text(), "tag=child\n")
        self.assertEqual(os.readlink(self.view() / "generated"), str(child / "generated"))
        self.assertEqual(os.readlink(self.view() / "tokens.json"), str(child / "tokens.json"))

    def test_view_is_rebuilt_on_build_and_drops_what_the_parent_lost(self):
        child = self.make_child()
        parent_only = self.write(self.themes / SET / "alpha/files/parent-only.conf", "p\n")
        self.ctl("apply", "child")
        self.assertTrue((self.view() / "files/parent-only.conf").exists())
        parent_only.unlink()
        (child / "files/new.conf").write_text("n\n")
        self.ctl("build", "child")
        self.assertFalse(os.path.lexists(self.view() / "files/parent-only.conf"))
        self.assertEqual((self.view() / "files/new.conf").read_text(), "n\n")

    def test_switching_back_to_a_root_theme_points_active_at_its_dir(self):
        self.make_child()
        self.ctl("apply", "child")
        self.ctl("apply", "beta")
        self.assertEqual(self.active(), "demo/beta")

    def test_preflight_sees_inherited_sway_files(self):
        self.make_child()
        self.ctl("apply", "child")
        check = next(line for line in self.stub_calls() if line.startswith("sway-check|"))
        self.assertIn("sway-themectl-preflight-", check)
        self.assertTrue(check.endswith("|vars=set $theme_tag alpha"))

    def test_build_merges_parent_and_child_tokens(self):
        child = self.make_child()
        self.ctl("build", "child")
        built = json.loads((child / "generated/theme.json").read_text())
        self.assertEqual(built, {"name": "child", "color": {"background": "#000", "foreground": "#fff", "accent": "#c0ffee"}})

    def test_a_child_without_tokens_is_built_from_its_parents_tokens(self):
        child = self.make_child(tokens=False)
        self.ctl("apply", "child")
        self.assertIn("accent=#alpha", (child / "generated/colors.conf").read_text())
        self.assertIn("accent=#alpha", (self.themes / "active/generated/colors.conf").read_text())


class OverlayTests(ToolCase):
    def built(self, theme):
        return json.loads((self.themes / SET / theme / "generated/theme.json").read_text())

    def test_the_overlay_tokens_merge_last_over_every_theme(self):
        self.write(self.overlay / "tokens.json", json.dumps({"color": {"foreground": "#010203"}}))
        self.make_child()
        for theme in ("alpha", "beta", "child"):
            self.ctl("build", theme)
            self.assertEqual(self.built(theme)["color"]["foreground"], "#010203", theme)
        self.assertEqual(self.built("child")["color"]["accent"], "#c0ffee")

    def test_a_theme_overlay_tokens_file_reaches_that_theme_only(self):
        self.write(self.overlay / "alpha/tokens.json", json.dumps({"color": {"accent": "#ffffff"}}))
        self.ctl("build", "alpha")
        self.ctl("build", "beta")
        self.assertEqual(self.built("alpha")["color"]["accent"], "#ffffff")
        self.assertEqual(self.built("beta")["color"]["accent"], "#beta")

    def test_token_layers_are_ordered_parent_its_overlay_child_its_overlay_then_all(self):
        self.write(self.themes / SET / "alpha/tokens.json", json.dumps({"order": {k: "alpha" for k in "abcde"}}))
        self.write(self.overlay / "alpha/tokens.json", json.dumps({"order": {k: "alpha-overlay" for k in "bcde"}}))
        self.make_child(tokens={"order": {k: "child" for k in "cde"}})
        self.write(self.overlay / "child/tokens.json", json.dumps({"order": {k: "child-overlay" for k in "de"}}))
        self.write(self.overlay / "tokens.json", json.dumps({"order": {"e": "all"}}))
        (self.themes / SET / "templates/colors.conf.tmpl").unlink()
        self.ctl("build", "child")
        self.assertEqual(self.built("child")["order"],
                         {"a": "alpha", "b": "alpha-overlay", "c": "child", "d": "child-overlay", "e": "all"})

    def test_overlay_files_lay_over_a_root_theme_through_a_view(self):
        self.write(self.overlay / "alpha/sway/vars.conf", "set $theme_tag mine\n")
        self.write(self.overlay / "alpha/files/app.conf", "tag=mine\n")
        self.ctl("apply", "alpha")
        self.assertEqual(self.active(), str(self.state / "view" / SET / "alpha"))
        self.assertEqual((self.themes / "active/sway/vars.conf").read_text(), "set $theme_tag mine\n")
        self.assertEqual((self.themes / "active/sway/theme.conf").read_text(), "# alpha\n")
        self.assertEqual(self.app_conf(), "tag=mine\n")
        self.assertEqual((self.themes / SET / "alpha/files/app.conf").read_text(), "tag=alpha\n")

    def test_a_parent_overlay_reaches_the_child_but_the_childs_own_files_win(self):
        self.write(self.overlay / "alpha/files/app.conf", "tag=alpha-overlay\n")
        self.write(self.overlay / "alpha/sway/theme.conf", "# alpha overlay\n")
        self.write(self.overlay / "child/sway/vars.conf", "set $theme_tag child-overlay\n")
        self.make_child()
        self.ctl("apply", "child")
        self.assertEqual(self.app_conf(), "tag=child\n")
        self.assertEqual((self.themes / "active/sway/theme.conf").read_text(), "# alpha overlay\n")
        self.assertEqual((self.themes / "active/sway/vars.conf").read_text(), "set $theme_tag child-overlay\n")

    def test_generated_comes_from_the_theme_even_with_an_overlay(self):
        self.write(self.overlay / "alpha/generated/colors.conf", "from the overlay\n")
        self.ctl("apply", "alpha")
        self.assertIn("accent=#alpha", (self.themes / "active/generated/colors.conf").read_text())

    def test_a_link_into_a_partly_overlaid_directory_sees_every_file(self):
        self.write(self.overlay / "alpha/link/extra.txt", "extra\n")
        self.ctl("apply", "alpha")
        linked = self.home / ".config/ctl-link"
        self.assertEqual(sorted(os.listdir(linked)), ["extra.txt", "payload.txt"])

    def test_the_old_local_json_is_not_read(self):
        self.write(self.themes / "local.json", json.dumps({"color": {"foreground": "#010203"}}))
        self.ctl("build", "alpha")
        self.assertEqual(self.built("alpha")["color"]["foreground"], "#fff")


class ViewStrayTests(ToolCase):
    """Files that land in a merged view, through a [[link]] into a directory two layers hold, are kept."""

    NOTES_MOVE = ("move ~/.local/state/sway-themectl/view/demo/alpha/link/notes.txt into the overlay: "
                  "~/.config/sway-themectl/alpha/link/notes.txt")

    def setUp(self):
        super().setUp()
        self.write(self.overlay / "alpha/link/extra.txt", "extra\n")    # so `link` is merged in the view
        self.linked = self.home / ".config/ctl-link"
        self.view_link = self.state / "view" / SET / "alpha/link"
        self.ctl("apply", "alpha")
        self.assertEqual(os.readlink(self.linked), str(self.view_link))

    def save_by_renaming(self, name, text):
        """What `sed -i` and many editors do: write a new file, then rename it over the old one."""
        (self.linked / name).unlink()
        (self.linked / name).write_text(text)

    def test_a_file_saved_through_the_link_moves_to_the_overlay_and_stays_in_effect(self):
        (self.linked / "notes.txt").write_text("my notes\n")
        self.assertTrue((self.view_link / "notes.txt").is_file())
        self.assertIn(self.NOTES_MOVE, self.ctl("apply", "alpha").stdout)
        self.assertEqual((self.overlay / "alpha/link/notes.txt").read_text(), "my notes\n")
        self.assertEqual((self.linked / "notes.txt").read_text(), "my notes\n")
        self.ctl("build", "alpha")
        self.assertEqual((self.linked / "notes.txt").read_text(), "my notes\n")

    def test_an_edit_saved_by_renaming_over_a_theme_file_moves_to_the_overlay(self):
        self.save_by_renaming("payload.txt", "edited\n")
        self.ctl("build", "alpha")
        self.assertEqual((self.overlay / "alpha/link/payload.txt").read_text(), "edited\n")
        self.assertEqual((self.themes / SET / "alpha/link/payload.txt").read_text(), "payload alpha\n")
        self.assertEqual((self.linked / "payload.txt").read_text(), "edited\n")

    def test_a_stray_the_overlay_cannot_take_stops_apply_and_build_and_nothing_moves(self):
        self.save_by_renaming("extra.txt", "edited extra\n")
        before = self.home_state()
        for args in (("apply", "alpha"), ("apply", "alpha", "--dry-run"), ("build", "alpha")):
            result = self.ctl(*args, expect=1)
            self.assertIn("~/.local/state/sway-themectl/view/demo/alpha/link/extra.txt "
                          "(the overlay has ~/.config/sway-themectl/alpha/link/extra.txt)", result.stderr)
            self.assertEqual((self.view_link / "extra.txt").read_text(), "edited extra\n")
            self.assertEqual(self.home_state(), before)

    def test_a_dry_run_lists_what_would_move_and_moves_nothing(self):
        (self.linked / "notes.txt").write_text("my notes\n")
        before = self.whole_state()
        self.assertIn(f"[dry-run] {self.NOTES_MOVE}", self.ctl("apply", "alpha", "--dry-run").stdout)
        self.assertEqual(self.whole_state(), before)

    def test_rollback_moves_strays_to_the_overlay_before_it_removes_the_views(self):
        (self.linked / "notes.txt").write_text("my notes\n")
        before = self.whole_state()
        self.assertIn(f"[dry-run] {self.NOTES_MOVE}", self.ctl("rollback", "--dry-run").stdout)
        self.assertEqual(self.whole_state(), before)
        self.assertIn(self.NOTES_MOVE, self.ctl("rollback", "--yes").stdout)
        self.assertEqual((self.overlay / "alpha/link/notes.txt").read_text(), "my notes\n")
        self.assertFalse(os.path.lexists(self.state / "view"))

    def test_rollback_keeps_the_views_when_the_overlay_cannot_take_a_stray(self):
        self.save_by_renaming("extra.txt", "edited extra\n")
        result = self.ctl("rollback", "--yes")
        self.assertIn("leave the merged views in ~/.local/state/sway-themectl/view in place", result.stdout)
        self.assertEqual((self.view_link / "extra.txt").read_text(), "edited extra\n")
        self.assertEqual((self.overlay / "alpha/link/extra.txt").read_text(), "extra\n")
        self.assertFalse(os.path.lexists(self.themes / "active"))


class NoticeTokenTests(ToolCase):
    def test_templates_get_the_notice_paths_with_a_tilde(self):
        self.ctl("build", "alpha")
        first = (self.themes / SET / "alpha/generated/colors.conf").read_text().splitlines()[0]
        self.assertEqual(first, "# from ~/.config/themes/demo/templates/colors.conf.tmpl; "
                                "edit ~/.config/themes/demo/alpha/tokens.json or ~/.config/sway-themectl/tokens.json")

    def test_a_theme_with_no_tokens_of_its_own_is_pointed_at_its_parents(self):
        self.make_child(tokens=False)
        self.ctl("build", "child")
        first = (self.themes / SET / "child/generated/colors.conf").read_text().splitlines()[0]
        self.assertIn("edit ~/.config/themes/demo/alpha/tokens.json or", first)

    def test_theme_json_gets_no_notice_tokens(self):
        self.ctl("build", "alpha")
        built = json.loads((self.themes / SET / "alpha/generated/theme.json").read_text())
        self.assertFalse({"source_tokens", "source_overlay", "source_template", "source"} & set(built))

    def test_tokens_cannot_override_the_notice_paths(self):
        self.write(self.overlay / "tokens.json", json.dumps({"source": {"tokens": "forged"}}))
        self.ctl("build", "alpha")
        self.assertNotIn("forged", (self.themes / SET / "alpha/generated/colors.conf").read_text())


if __name__ == "__main__":
    unittest.main()
