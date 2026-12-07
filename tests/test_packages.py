"""`packages` on a requirement, and the packages command that lists what to install."""

from fixture import ToolCase

REQUIREMENTS = '''
    [[requires]]
    name = "sway"
    packages = { arch = "swayfx", debian = "sway" }

    [[optional]]
    name = "widgets"
    command = "no-such-widgets"
    hint = "install the widgets"
    packages = { arch = "widgets", debian = ["libwidgets1", "widgets-bin"], fedora = "widgets" }

    [[optional]]
    name = "font-wide"
    command = "no-such-font-tool"
    hint = "install the Wide font"
    packages = { aur = "ttf-wide", debian = "fonts-wide" }

    [[optional]]
    name = "gadget"
    command = "no-such-gadget"
    packages = { arch = ["gadget", "widgets"] }

    [[optional]]
    name = "homemade"
    command = "no-such-homemade"
    hint = "build it yourself"
'''


class PackagesTests(ToolCase):
    def setUp(self):
        super().setUp()
        self.append_toml("alpha", REQUIREMENTS)

    def os_release(self, text):
        self.write(self.sysroot / "etc/os-release", text)

    def test_it_lists_the_packages_of_what_is_missing_one_to_a_line(self):
        result = self.ctl("packages", "alpha", "arch")
        self.assertEqual(result.stdout.splitlines(), ["widgets", "gadget"])     # sway is here; no name twice
        self.assertIn("no package for font-wide in arch (in aur: ttf-wide; debian: fonts-wide); install the Wide font",
                      result.stderr)
        self.assertIn("no package for homemade in arch; build it yourself", result.stderr)

    def test_all_lists_the_packages_of_what_is_present_too(self):
        self.assertEqual(self.ctl("packages", "alpha", "arch", "--all").stdout.splitlines(), ["swayfx", "widgets", "gadget"])

    def test_several_repositories_are_tried_in_the_order_given(self):
        self.assertEqual(self.ctl("packages", "alpha", "arch", "aur").stdout.splitlines(), ["widgets", "ttf-wide", "gadget"])
        self.assertEqual(self.ctl("packages", "alpha", "fedora", "debian").stdout.splitlines(), ["widgets", "fonts-wide"])
        self.assertEqual(self.ctl("packages", "alpha", "debian").stdout.splitlines(),
                         ["libwidgets1", "widgets-bin", "fonts-wide"])

    def test_with_no_repository_named_the_system_says_which(self):
        self.os_release('NAME="Some Linux"\nID=mint\nID_LIKE="ubuntu debian"\n')
        self.assertEqual(self.ctl("packages", "alpha").stdout.splitlines(), ["libwidgets1", "widgets-bin", "fonts-wide"])
        self.os_release("ID=arch\n")
        self.assertEqual(self.ctl("packages", "alpha").stdout.splitlines(), ["widgets", "gadget"])

    def test_a_system_it_cannot_tell_is_an_error_that_names_the_repositories(self):
        message = "it names packages for: arch, aur, debian, fedora"
        self.assertIn(message, self.ctl("packages", "alpha", expect=1).stderr)                 # no os-release at all
        self.os_release("ID=plan9\n")
        self.assertIn(message, self.ctl("packages", "alpha", expect=1).stderr)
        result = self.ctl("packages", "alpha", "arch", "gentoo", expect=1)
        self.assertIn("names no packages for gentoo; " + message, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_with_nothing_missing_it_prints_no_package_and_says_so_aside(self):
        self.make_theme("gamma", extra_toml='\n[[requires]]\nname = "sway"\npackages = { arch = "swayfx" }\n')
        result = self.ctl("packages", "gamma", "arch")
        self.assertEqual(result.stdout, "")
        self.assertIn("nothing that 'demo/gamma' uses is missing here", result.stderr)

    def test_a_theme_that_names_no_packages_says_so(self):
        self.assertIn("names no packages", self.ctl("packages", "beta", "arch", expect=1).stderr)

    def test_a_child_theme_has_its_parents_packages(self):
        self.make_child("child", "alpha")
        self.assertEqual(self.ctl("packages", "child", "arch").stdout.splitlines(), ["widgets", "gadget"])

    def test_check_points_at_the_command_when_something_missing_has_a_package(self):
        self.assertIn("packages for what is missing: sway-themectl packages alpha", self.ctl("check", "alpha").stdout)
        self.assertNotIn("packages for what is missing", self.ctl("check", "beta").stdout)

    def test_a_malformed_packages_table_is_refused(self):
        for bad in ('packages = "widgets"', 'packages = { arch = 5 }', 'packages = { arch = [] }',
                    'packages = { arch = "two words" }', 'packages = { "bad repo" = "x" }',
                    'packages = { arch = ["ok", "-rf"] }', 'packages = { arch = "name\\n" }', 'packages = { "arch\\n" = "name" }',
                    'packages = { arch = "a;b" }', 'packages = { arch = "$(x)" }'):
            with self.subTest(bad=bad):
                self.make_theme("gamma", extra_toml=f'\n[[optional]]\nname = "thing"\n{bad}\n')
                self.assertIn("gamma/theme.toml", self.ctl("packages", "gamma", "arch", expect=1).stderr)
