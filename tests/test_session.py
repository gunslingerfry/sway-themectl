"""What a running session shows: other bars beside the theme's, who owns an offer's bus name, the
warnings `start` shows from a detached child, and the lines apply prints about them."""

import json
import subprocess
import time
import unittest
from pathlib import Path

from fixture import FRAME, SwayFileCase

BUS = "org.freedesktop.Notifications"
TOP = (0, 0, 1920, 30)


def surface(name, extent, layer="top"):
    x, y, width, height = extent
    return {"namespace": name, "layer": layer, "extent": {"x": x, "y": y, "width": width, "height": height}}


class SessionCase(SwayFileCase):
    def outputs(self, *screens):
        """get_outputs: each screen as (rect, surfaces)."""
        data = [{"name": f"OUT-{index}", "rect": dict(zip(("x", "y", "width", "height"), rect)),
                 "layer_shell_surfaces": list(surfaces)} for index, (rect, surfaces) in enumerate(screens)]
        (self.stub_data / "get_outputs.json").write_text(json.dumps(data))

    def other_bars(self, *screens):
        """The `another bar` lines apply prints for these screens."""
        self.outputs(*screens)
        out = self.ctl("apply", "gamma", SWAYSOCK="sandbox").stdout
        return [line for line in out.splitlines() if line.startswith("another bar: ")]

    def nags(self, timeout=10):
        """The swaynag calls, once the stand-in has logged as many as the tool's journal says it showed: the
        tool does not wait for swaynag."""
        journal = self.state / "journal.log"
        shown = journal.read_text().count(" swaynag ") if journal.exists() else 0
        deadline = time.monotonic() + timeout
        while True:
            calls = [line for line in self.stub_calls() if line.startswith("swaynag|")]
            if len(calls) >= shown or time.monotonic() > deadline:
                return calls
            time.sleep(0.05)

    def checks_done(self, count, timeout=15):
        """Wait until the detached child of `start` has finished `count` times in all."""
        journal = self.state / "journal.log"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if journal.exists() and journal.read_text().count(" start.checks.done") >= count:
                return
            time.sleep(0.05)
        self.fail(f"the checks after `start` did not finish {count} time(s)")

    def start(self, **env):
        return self.ctl("start", SWAYSOCK=env.pop("SWAYSOCK", "sandbox"), SWAY_THEMECTL_CHECK_DELAYS="0,0", **env)


class TakenTests(SessionCase):
    """A theme whose [frame] names a `taken` command: what other programs have reserved of each screen."""
    THIRTY = [{"screen": "OUT-0", "width": 0, "height": 30}]

    def setUp(self):
        super().setUp()
        self.gamma(frame=FRAME + 'taken = ["frame_taken"]\n')
        self.ctl("setup", "gamma", "--no-apply")

    def taken(self, answer):
        (self.stub_data / "taken.json").write_text(answer if isinstance(answer, str) else json.dumps(answer))

    def lines(self, **env):
        out = self.ctl("apply", "gamma", SWAYSOCK="sandbox", **env).stdout
        return [line for line in out.splitlines() if line.startswith("another bar: ")]

    def test_where_sway_lists_no_surfaces_the_frame_says_what_is_taken(self):
        (self.stub_data / "get_outputs.json").write_text(json.dumps([{"name": "OUT-0", "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080}}]))
        self.taken(self.THIRTY + [{"screen": "OUT-1", "width": 40.4, "height": 0.4}])
        self.assertEqual(self.lines(), ["another bar: it takes 30 px of the height of OUT-0",
                                        "another bar: it takes 40 px of the width of OUT-1"])

    def test_a_bar_sway_names_is_told_by_name_alone(self):
        self.taken(self.THIRTY)
        self.assertEqual(self.other_bars(((0, 0, 1920, 1080), [surface("waybar", TOP)])), ["another bar: waybar, along the top edge"])

    def test_surfaces_listed_with_no_bar_among_them_leave_it_to_the_frame(self):
        self.taken(self.THIRTY)
        self.assertEqual(self.other_bars(((0, 0, 1920, 1080), [surface("menu", TOP, layer="overlay"), surface("gamma-bar", TOP)])),
                         ["another bar: it takes 30 px of the height of OUT-0"])

    def test_no_answer_a_bad_answer_or_nothing_taken_says_nothing(self):
        self.ctl("apply", "gamma", SWAYSOCK="sandbox")      # the processes start here: later applies ask once
        answers = ("", "not json", "{}", "[7]", [{"screen": "OUT 0; rm", "height": 30}], [{"height": 30}],
                   [{"screen": "OUT-0", "width": 0, "height": 0}], [{"screen": "OUT-0", "height": "30"}], [{"screen": "OUT-0", "height": True}])
        for answer in answers:
            with self.subTest(answer=answer):
                self.taken(answer)
                self.assertEqual(self.lines(), [])
        (self.stub_data / "taken.json").unlink()            # the command fails
        self.assertEqual(self.lines(), [])

    def test_a_frame_this_apply_started_is_asked_again_and_one_already_running_only_once(self):
        self.taken(self.THIRTY)
        self.assertEqual(self.lines(STUB_TAKEN_SKIP="1"), ["another bar: it takes 30 px of the height of OUT-0"])
        (self.stub_data / "taken.calls").unlink()
        self.assertEqual(self.lines(STUB_TAKEN_SKIP="1"), [])
        self.assertEqual((self.stub_data / "taken.calls").read_text().strip(), "1")

    def test_a_swaynag_of_this_session_is_not_counted_as_a_bar(self):
        self.taken(self.THIRTY)
        nag = self.root / "nag/swaynag"                     # a program of that name, as the kernel tells it
        self.write(nag, "#!/bin/sh\nsleep 60\n")
        nag.chmod(0o755)
        for sock, expected in (("elsewhere", ["another bar: it takes 30 px of the height of OUT-0"]), ("sandbox", [])):
            with self.subTest(sock=sock):
                showing = subprocess.Popen([str(nag)], env={"PATH": "/usr/bin:/bin", "SWAYSOCK": sock}, start_new_session=True)
                self.addCleanup(showing.wait)
                self.addCleanup(showing.kill)
                deadline = time.monotonic() + 5
                while "swaynag" not in Path(f"/proc/{showing.pid}/comm").read_text() and time.monotonic() < deadline:
                    time.sleep(0.02)
                out = self.ctl("apply", "gamma", SWAYSOCK="sandbox").stdout
                self.assertEqual([line for line in out.splitlines() if line.startswith("another bar: ")], expected)
                self.assertEqual("other bars: not looked for while a swaynag warning is up" in out, not expected)
                showing.kill()

    def test_a_command_that_hangs_is_asked_once_and_says_nothing(self):
        self.taken(self.THIRTY)
        started = time.monotonic()
        self.assertEqual(self.lines(STUB_TAKEN_SLEEP="30"), [])      # this apply starts the processes, so it would ask again
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual((self.stub_data / "taken.calls").read_text().strip(), "1")

    def test_a_theme_that_extends_another_asks_its_parents_command(self):
        self.make_child("delta", parent="gamma")
        self.taken(self.THIRTY)
        out = self.ctl("apply", "delta", SWAYSOCK="sandbox").stdout
        self.assertIn("another bar: it takes 30 px of the height of OUT-0", out)

    def test_a_theme_that_draws_no_bar_never_asks(self):
        manifest = self.themes / "demo/gamma/theme.toml"
        manifest.write_text(manifest.read_text().replace("bar = true", "bar = false"))
        self.taken(self.THIRTY)
        self.assertEqual(self.lines(), [])
        self.assertFalse((self.stub_data / "taken.calls").exists())

    def test_start_warns_of_what_is_taken_once_per_login(self):
        self.ctl("apply", "gamma", SWAYSOCK="sandbox")
        self.taken(self.THIRTY)
        for done in (1, 2):
            self.start()
            self.checks_done(done)
        told = [call for call in self.nags() if "Another bar is showing beside the theme's: it takes 30 px of the height of OUT-0." in call]
        self.assertEqual(len(told), 1)

    def test_a_taken_command_must_be_a_list_of_strings(self):
        manifest = self.themes / "demo/gamma/theme.toml"
        manifest.write_text(manifest.read_text().replace('taken = ["frame_taken"]', 'taken = "frame_taken"'))
        self.assertIn("'taken' must be a non-empty list of strings", self.ctl("check", "gamma", expect=1).stderr)


class OtherBarTests(SessionCase):
    def setUp(self):
        super().setUp()
        self.gamma()
        self.ctl("setup", "gamma", "--no-apply")

    def test_a_strip_along_any_edge_is_another_bar(self):
        lines = self.other_bars(((0, 0, 1920, 1080), [
            surface("waybar", TOP), surface("panel", (0, 1050, 1920, 30), layer="bottom"),
            surface("dock", (1880, 0, 40, 1080)), surface("side", (0, 100, 60, 800), layer=2)]))
        self.assertEqual(lines, ["another bar: waybar, along the top edge", "another bar: panel, along the bottom edge",
                                 "another bar: dock, along the right edge", "another bar: side, along the left edge"])

    def test_other_shapes_layers_and_the_themes_own_surfaces_are_not(self):
        self.assertEqual(self.other_bars(((0, 0, 1920, 1080), [
            surface("wallpaper", (0, 0, 1920, 1080), layer="bottom"), surface("popup", (800, 0, 300, 200)),
            surface("short", (0, 0, 900, 30)), surface("thick", (0, 0, 1920, 200)), surface("floating", (0, 10, 1920, 30)), surface("midway", (0, 500, 1920, 30)), surface("swaynag", TOP),
            surface("lockish", TOP, layer="overlay"), surface("backdrop", TOP, layer="background"),
            surface("gamma-bar", TOP)])), [])

    def test_an_extent_is_taken_as_relative_to_its_screen_or_as_absolute(self):
        lines = self.other_bars(((0, 0, 1920, 1080), []), ((1920, 0, 2560, 1440), [
            surface("absolute", (1920, 0, 2560, 40)), surface("relative", (0, 1400, 2560, 40))]))
        self.assertEqual(lines, ["another bar: absolute, along the top edge", "another bar: relative, along the bottom edge"])

    def test_a_bar_pushed_in_from_the_edge_by_the_themes_own_bars_is_still_a_bar(self):
        # As sway reported waybar under a frame of the theme's that holds 192 px of the left edge and 28 px of the top.
        own = [surface("gamma-frame", (0, 0, 1920, 1080)), surface("gamma-spacer", (192, 0, 1728, 28)),
               surface("gamma-spacer", (0, 0, 192, 1080)), surface("gamma-spacer", (192, 1052, 1728, 28))]
        lines = self.other_bars(((0, 0, 1920, 1080), own + [
            surface("waybar", (192, 28, 1728, 30), layer="bottom"), surface("dock", (192, 1012, 1728, 40)),
            surface("rail", (192, 28, 40, 1024))]))
        self.assertEqual(lines, ["another bar: waybar, along the top edge", "another bar: dock, along the bottom edge",
                                 "another bar: rail, along the left edge"])

    def test_a_strip_that_lies_against_neither_the_edge_nor_the_themes_own_bar_is_not_a_bar(self):
        own = [surface("gamma-spacer", (0, 0, 1920, 28))]
        self.assertEqual(self.other_bars(((0, 0, 1920, 1080), own + [
            surface("band", (0, 40, 1920, 30)), surface("low", (0, 200, 1920, 30)), surface("pushed", (192, 28, 40, 1052))])), [])

    def test_an_absolute_extent_on_a_screen_far_from_the_origin_gets_its_own_edge(self):
        # Read as relative, these would lie off the screen and pass for strips along its far edges.
        lines = self.other_bars(((0, 0, 1920, 1080), []), ((1920, 1080, 2560, 1440), [
            surface("upper", (1920, 1080, 2560, 40)), surface("lefthand", (1920, 1080, 40, 1440))]))
        self.assertEqual(lines, ["another bar: upper, along the top edge", "another bar: lefthand, along the left edge"])

    def test_without_sway_or_without_the_tools_file_nothing_is_looked_for(self):
        # (TakenTests below covers a theme whose frame says what is taken.)
        self.outputs(((0, 0, 1920, 1080), [surface("waybar", TOP)]))
        self.assertNotIn("another bar", self.ctl("apply", "gamma").stdout)
        self.ctl("setup", "--remove")
        self.assertNotIn("another bar", self.ctl("apply", "gamma", SWAYSOCK="sandbox").stdout)


class ApplyOutputTests(SessionCase):
    def test_apply_says_what_the_file_holds(self):
        self.gamma()
        self.bars("bar-0")
        self.ctl("setup", "gamma", "--on", "launcher")
        self.outputs(((0, 0, 1920, 1080), [surface("waybar", TOP)]))
        out = self.ctl("apply", "gamma", SWAYSOCK="sandbox").stdout.splitlines()
        wanted = ["hide sway's own bar bar-0", "offer launcher: on", "offer notifications: off",
                  "another bar: waybar, along the top edge"]
        self.assertEqual([line for line in out if line in wanted], wanted)
        self.assertIn("rewrite ~/.config/sway/config.d/zz-sway-themectl.conf for demo/gamma", out)  # the bar line is new
        self.assertNotIn("rewrite", self.ctl("apply", "gamma", SWAYSOCK="sandbox").stdout)


class StartCheckTests(SessionCase):
    def setUp(self):
        super().setUp()
        self.gamma()
        self.ctl("setup", "gamma", "--on", "notifications")
        self.outputs(((0, 0, 1920, 1080), [surface("waybar", TOP), surface("gamma-bar", TOP)]))
        self.write(self.sysroot / f"usr/share/dbus-1/services/{BUS}.service",
                   f"[D-BUS Service]\nName={BUS}\nExec=/usr/bin/mako\nSystemdService=mako.service\n")

    def owner(self, pid, program="mako"):
        self.write(self.stub_data / f"busctl-{BUS}", f"PID={pid}\nComm={program}\nExe=/usr/bin/{program}\n")

    def test_start_returns_at_once_and_its_child_warns_once_per_name_per_login(self):
        self.owner(1)
        self.ctl("start", SWAYSOCK="sandbox", SWAY_THEMECTL_CHECK_DELAYS="1,0")
        self.assertEqual(self.nags(), [])            # the child is still waiting
        self.checks_done(1)
        self.assertEqual(self.nags(), [
            "swaynag|-t|warning|-m|Another bar is showing beside the theme's: waybar, along the top edge.",
            f"swaynag|-t|warning|-m|/usr/bin/mako owns {BUS}, not the theme's notify, so the theme's notifications "
            "cannot work. Run: systemctl --user mask --now mako.service"])
        self.start()
        self.checks_done(2)
        self.assertEqual(len(self.nags()), 2)
        self.start(SWAYSOCK="another-login")
        self.checks_done(3)
        self.assertEqual(len(self.nags()), 4)

    def test_the_offers_own_process_owning_the_name_is_no_cause_for_a_warning(self):
        self.owner(next(iter(self.pids("b"))))
        self.outputs()
        self.start()
        self.checks_done(1)
        self.assertEqual(self.nags(), [])

    def test_no_owner_or_no_busctl_is_skipped_quietly(self):
        self.outputs()
        self.start()
        self.checks_done(1)
        self.owner(1)
        (self.stubs / "busctl").unlink()
        self.start()
        self.checks_done(2)
        self.assertEqual(self.nags(), [])

    def test_an_offer_that_is_off_is_not_checked(self):
        self.ctl("setup", "gamma", "--off", "notifications")
        self.owner(1)
        self.outputs()
        self.start()
        self.checks_done(1)
        self.assertEqual(self.nags(), [])

    def test_without_sway_swaynag_or_the_tools_file_there_is_no_child(self):
        self.owner(1)
        self.ctl("start", SWAY_THEMECTL_CHECK_DELAYS="0,0")
        (self.stubs / "swaynag").unlink()
        self.start()
        self.write(self.stubs / "swaynag", "#!/bin/sh\n").chmod(0o755)
        self.ctl("setup", "--remove")
        self.start()
        time.sleep(0.5)
        self.assertNotIn("start.checks.done", (self.state / "journal.log").read_text())
        self.assertEqual(self.nags(), [])


if __name__ == "__main__":
    unittest.main()
