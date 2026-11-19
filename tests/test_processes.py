"""start, stop, health checks, signal escalation, process logs, THEME_DIR, and the `reload` argv."""

import unittest

from fixture import SET, ToolCase


class ProcessTests(ToolCase):
    def test_start_and_stop_are_idempotent(self):
        self.ctl("apply", "alpha")
        self.ctl("stop")
        self.assertEqual((self.pids("a"), self.pids("s")), (set(), set()))
        self.ctl("stop")
        self.ctl("start")
        started = (self.pids("a"), self.pids("s"))
        self.assertEqual(tuple(map(len, started)), (1, 1))
        self.ctl("start")
        self.assertEqual((self.pids("a"), self.pids("s")), started)

    def test_stop_escalates_to_signals_when_the_stop_command_leaves_the_process_alive(self):
        self.make_theme("stubborn", processes=("a",), extra_toml=f'''
[[process]]
name = "stubborn"
start = ["{self.home}/bin/{self.comm("b")}", "300"]
stop = ["true"]
pid = ["pgrep", "-x", "{self.comm("b")}"]
''')
        self.ctl("apply", "stubborn")
        self.assertEqual(len(self.pids("b")), 1)
        result = self.ctl("stop")
        self.assertIn("survived its stop command; sending SIGTERM", result.stderr)
        self.assertEqual(self.pids("b"), set())

    def test_process_output_goes_to_the_process_log(self):
        self.ctl("apply", "alpha")
        self.assertTrue((self.state / "process-logs/dummy-a.log").is_file())

    def test_start_without_an_active_theme_is_an_error(self):
        self.assertIn("no active theme", self.ctl("start", expect=1).stderr)

    def test_theme_dir_is_exported_to_process_commands(self):
        self.make_child(toml=f'''
[[process]]
name = "env-dump"
start = ["sh", "-c", "env > \\"$HOME/process.env\\"; exec \\"$HOME/bin/{self.comm("b")}\\" 300"]
stop = ["pkill", "-x", "{self.comm("b")}"]
alive = ["pgrep", "-x", "{self.comm("b")}"]
''')
        self.ctl("apply", "child")
        env = dict(line.split("=", 1) for line in (self.home / "process.env").read_text().splitlines() if "=" in line)
        self.assertEqual(env["THEME_DIR"], str(self.state / "view" / SET / "child"))
        added = set(env) - set(self.env()) - {"PWD", "OLDPWD", "SHLVL", "_"}   # the last ones come from sh
        self.assertEqual(added, {"THEME_DIR"})


class ReloadTests(ToolCase):
    def reloading_theme(self, name, reload='["sh", "-c", "echo $THEME_DIR >> \\"$HOME/reloads\\""]'):
        return self.make_theme(name, extra_toml=self.process_toml("dummy-s", self.comm("s"), f"reload = {reload}\n"))

    def reloads(self):
        path = self.home / "reloads"
        return path.read_text().splitlines() if path.exists() else []

    def test_reload_runs_for_a_process_left_running_and_not_for_one_just_started(self):
        self.reloading_theme("gamma")
        self.reloading_theme("delta")
        self.ctl("apply", "gamma")
        self.assertEqual(self.reloads(), [])
        result = self.ctl("apply", "delta")
        self.assertIn("dummy-s: reloaded", result.stdout)
        self.assertEqual(self.reloads(), [str(self.themes / SET / "delta")])

    def test_reload_follows_an_apply_that_skips_the_process_step(self):
        self.reloading_theme("gamma")
        self.ctl("apply", "gamma")
        self.ctl("apply", "gamma", "--only", "sway")
        self.assertEqual(len(self.reloads()), 1)

    def test_no_reload_when_the_process_is_not_running(self):
        self.reloading_theme("gamma")
        self.ctl("apply", "gamma", "--only", "sway")
        self.assertEqual(self.reloads(), [])

    def test_a_failing_reload_is_only_a_warning(self):
        self.reloading_theme("gamma", reload='["false"]')
        self.ctl("apply", "gamma")
        result = self.ctl("apply", "gamma")
        self.assertIn("dummy-s: reload exited 1", result.stderr)
        self.assertEqual(self.active(), "demo/gamma")

    def test_a_dry_run_reloads_nothing(self):
        self.reloading_theme("gamma")
        self.ctl("apply", "gamma")
        self.ctl("apply", "gamma", "--dry-run")
        self.assertEqual(self.reloads(), [])


if __name__ == "__main__":
    unittest.main()
