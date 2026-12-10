"""[frame] and [[offer]] in the manifest, the processes offers hold back, and `offers` in theme.json."""

import json
import textwrap
import unittest

from fixture import SET, SwayFileCase, ToolCase

LAUNCHER = '''
[[offer]]
name = "launcher"
about = "Open the theme's launcher with a key."
sway = ["bindsym --no-warn $mod+d exec launch"]
'''


class OfferManifestTests(ToolCase):
    def offered(self, name, toml, **kwargs):
        return self.make_theme(name, extra_toml=textwrap.dedent(toml), **kwargs)

    def test_a_theme_with_a_frame_and_offers_loads(self):
        self.offered("gamma", LAUNCHER + self.process_toml("notify", self.comm("b")) + '''
[[offer]]
name = "notifications"
about = "Use the theme's notification service."
note = ["Remove whatever starts your own first.", ""]
process = "notify"
bus_name = "org.freedesktop.Notifications"

[frame]
bar = true
surfaces = ["gamma-*"]
''')
        self.ctl("check", "gamma")

    def test_malformed_offers_and_frames_are_rejected(self):
        cases = {
            'name = "x y"\nabout = "a"\nsway = ["exec a"]': "invalid offer name",
            'name = "x"\nsway = ["exec a"]': "'about' must be one line",
            'name = "x"\nabout = "a\\nb"\nsway = ["exec a"]': "'about' must be one line",
            'name = "x"\nabout = "a"': "needs 'sway' lines, a 'process', or both",
            'name = "x"\nabout = "a"\nsway = []': "'sway' must not be empty",
            'name = "x"\nabout = "a"\nsway = "exec a"': "'sway' must be a list of one-line strings",
            'name = "x"\nabout = "a"\nsway = ["#exec a"]': "not blank or a comment",
            'name = "x"\nabout = "a"\nsway = [" exec a"]': "not blank or a comment",
            'name = "x"\nabout = "a"\nsway = ["exec a"]\nnote = "one"': "'note' must be a list",
            'name = "x"\nabout = "a"\nsway = ["exec a"]\nbus_name = "org.example.X"': "'bus_name' needs 'process'",
            'name = "x"\nabout = "a"\nprocess = "dummy-a"\nbus_name = "notabusname"': "is not a well-known bus name",
            'name = "x"\nabout = "a"\nsway = ["exec a"]\ntypo = 1': "unknown key(s): typo",
            'name = "x"\nabout = "a"\nprocess = "nope"': "names process 'nope', which is not a [[process]]",
        }
        for body, message in cases.items():
            with self.subTest(body=body):
                self.offered("bad", f"\n[[offer]]\n{body}\n", processes=("a",))
                self.assertIn(message, self.ctl("check", "bad", expect=1).stderr)
        for body, message in {"bar = 1": "'bar' must be true or false", 'surfaces = "x"': "'surfaces' must be a list",
                              'surfaces = [""]': "must not hold an empty name", "size = 3": "unknown key(s): size"}.items():
            with self.subTest(body=body):
                self.offered("bad", f"\n[frame]\n{body}\n")
                self.assertIn("[frame]", self.ctl("check", "bad", expect=1).stderr)
                self.assertIn(message, self.ctl("check", "bad", expect=1).stderr)

    def test_an_offer_name_is_declared_once_and_a_process_offered_once(self):
        self.offered("bad", LAUNCHER + LAUNCHER)
        self.assertIn("offer(s) declared more than once: launcher", self.ctl("check", "bad", expect=1).stderr)
        self.offered("bad", '''
[[offer]]
name = "one"
about = "a"
process = "dummy-a"
[[offer]]
name = "two"
about = "b"
process = "dummy-a"
''', processes=("a",))
        self.assertIn("offers 'one' and 'two' both name process 'dummy-a'", self.ctl("check", "bad", expect=1).stderr)

    def test_an_offer_may_name_a_process_its_parent_declares(self):
        self.make_child(toml=textwrap.dedent('''
            [[offer]]
            name = "a-on-demand"
            about = "Run dummy a."
            process = "dummy-a"
        '''))
        self.ctl("check", "child")

    def test_sway_fx_is_a_known_key(self):
        theme = self.make_theme("gamma")
        manifest = theme / "theme.toml"
        manifest.write_text(manifest.read_text().replace('theme = "sway/theme.conf"\n',
                                                         'theme = "sway/theme.conf"\nfx = "sway/fx.conf"\n'))
        self.ctl("check", "gamma")
        manifest.write_text(manifest.read_text().replace('fx = ', 'effects = '))
        self.assertIn("[sway]: unknown key(s): effects", self.ctl("check", "gamma", expect=1).stderr)

    def test_a_sway_file_name_with_a_space_is_refused(self):
        theme = self.make_theme("gamma")
        manifest = theme / "theme.toml"
        manifest.write_text(manifest.read_text().replace('vars = "sway/vars.conf"', 'vars = "sway/my vars.conf"'))
        self.assertIn("[sway] vars = 'sway/my vars.conf': a file name with a space cannot be included from sway",
                      self.ctl("check", "gamma", expect=1).stderr)


class OfferedProcessTests(SwayFileCase):
    def offers_json(self):
        return json.loads((self.themes / SET / "gamma/generated/theme.json").read_text())["offers"]

    def test_without_the_tools_file_every_process_starts_and_every_offer_counts_as_on(self):
        self.gamma()
        self.ctl("apply", "gamma")
        self.assertEqual((len(self.pids("a")), len(self.pids("b"))), (1, 1))
        self.assertEqual(self.offers_json(), {"launcher": True, "notifications": True})

    def test_a_process_an_offer_names_runs_only_while_the_offer_is_on(self):
        self.gamma()
        result = self.ctl("setup", "gamma")
        self.assertIn("skip process notify: offer notifications is off", result.stdout)
        self.assertEqual((len(self.pids("a")), self.pids("b")), (1, set()))
        self.assertEqual(self.offers_json(), {"launcher": False, "notifications": False})
        self.assertIn("process notify: off (offer notifications is off)", self.ctl("status").stdout)
        self.ctl("setup", "gamma", "--on", "notifications")
        self.assertEqual(len(self.pids("b")), 1)
        self.assertEqual(self.offers_json(), {"launcher": False, "notifications": True})
        self.ctl("stop")
        self.ctl("start")
        self.assertEqual(len(self.pids("b")), 1)
        self.target.write_text(self.text().replace("\nset $sway_themectl_notifications on", "\n#set $sway_themectl_notifications on"))
        self.ctl("start")
        self.assertIn("process notify: off (offer notifications is off), but alive", self.ctl("status").stdout)
        self.ctl("apply", "gamma")             # the apply stops it
        self.assertEqual(self.pids("b"), set())
        self.ctl("stop")
        self.ctl("start")
        self.assertEqual(self.pids("b"), set())

    def test_start_brings_theme_json_in_step_with_a_file_edited_by_hand(self):
        self.gamma()
        self.ctl("setup", "gamma", "--on", "notifications")
        self.target.write_text(self.text().replace("\nset $sway_themectl_notifications on", "\n#set $sway_themectl_notifications on"))
        self.assertEqual(self.offers_json()["notifications"], True)
        self.ctl("start")
        self.assertEqual(self.offers_json(), {"launcher": False, "notifications": False})
        self.target.write_text(self.text().replace("\n#set $sway_themectl_notifications on", "\nset $sway_themectl_notifications on"))
        self.ctl("start")
        self.assertEqual(self.offers_json(), {"launcher": False, "notifications": True})
        self.assertEqual(len(self.pids("b")), 1)

    def test_setup_without_apply_still_updates_theme_json(self):
        self.gamma()
        self.ctl("setup", "gamma")
        self.ctl("setup", "gamma", "--no-apply", "--on", "launcher")
        self.assertEqual(self.offers_json(), {"launcher": True, "notifications": False})

    def test_a_theme_without_offers_gets_no_offers_key(self):
        self.ctl("build", "alpha")
        self.assertNotIn("offers", json.loads((self.themes / SET / "alpha/generated/theme.json").read_text()))

    def test_templates_do_not_see_the_offers(self):
        self.gamma()
        self.write(self.themes / SET / "templates/offers.txt.tmpl", "$offers_launcher\n")
        self.assertIn("offers_launcher", self.ctl("build", "gamma", expect=1).stderr)


if __name__ == "__main__":
    unittest.main()
