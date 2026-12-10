"""[frame] and [[offer]] in the manifest: parsing, errors, and merging over `extends`."""

import textwrap
import unittest

from fixture import ToolCase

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


if __name__ == "__main__":
    unittest.main()
