"""Test fixture: a fake HOME with one theme set, and stand-ins for every external program.

Every test runs the real script in a fresh temporary directory. The script's PATH holds only the
stand-in scripts and a few basic tools (sh, sleep, pgrep, pkill, and the like), so nothing can reach
the desktop session, and nothing is read from the real home directory.
"""

import fcntl
import json
import os
import pty
import secrets
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "bin" / "sway-themectl"
EXAMPLES = REPO / "examples"
README = REPO / "README.md"
DOCS = (README, *sorted((REPO / "docs").glob("*.md")))   # the front page, and the pages it leads to
DUMMIES = ("a", "b", "s")
BASIC_TOOLS = ("sh", "cat", "env", "mkdir", "readlink", "sleep", "touch", "true", "false", "pgrep", "pkill")
SET = "demo"
STATE = ".local/state/sway-themectl"

# Each call is logged as one line, name|arg|arg, in one write: stand-ins that run at the same time
# (a swaynag the tool does not wait for, and the next thing it asks) must not cut into each other's lines.
STUB_HEADER = 'stub_line=${0##*/}; for a in "$@"; do stub_line="$stub_line|$a"; done; printf \'%s\\n\' "$stub_line" >> "$STUB_LOG"\n'
STUB_BODIES = {
    "sway": '[ "$1" = --version ] && { echo "${STUB_SWAY_VERSION:-sway version 1.10}"; exit 0; }\n'
            'printf \'sway-check|HOME=%s|active=%s|vars=%s\\n\' "$HOME" "$(readlink "$HOME/.config/themes/active")" '
            '"$(cat "$HOME/.config/themes/active/sway/vars.conf" 2>/dev/null)" >> "$STUB_LOG"\n'
            '[ -n "$STUB_SWAY_OUTPUT" ] && echo "$STUB_SWAY_OUTPUT"\n',
    # A tiny settings store: one file per key under $STUB_GSETTINGS_DB/<schema>/<key>.
    "gsettings": 'case "$1" in\n'
                 '  get) if [ -f "$STUB_GSETTINGS_DB/$2/$3" ]; then cat "$STUB_GSETTINGS_DB/$2/$3"; '
                 'else echo "\'factory\'"; fi ;;\n'
                 '  set) [ -n "$STUB_EXIT_GSETTINGS" ] || { mkdir -p "$STUB_GSETTINGS_DB/$2" && '
                 'printf \'%s\\n\' "$4" > "$STUB_GSETTINGS_DB/$2/$3"; }\n'
                 # STUB_KILL_TOOL: kill the tool itself with SIGTERM, so no cleanup code runs, right after the set.
                 '       [ -z "$STUB_KILL_TOOL" ] || kill -TERM "$PPID" ;;\n'
                 'esac\n',
    "rofi": 'cat >/dev/null\n[ -n "$STUB_MENU_CHOICE" ] && echo "$STUB_MENU_CHOICE"\n',
    # What sway reports: $STUB_DATA/get_bar_config.json and $STUB_DATA/get_outputs.json, or an empty list.
    "swaymsg": 'for a in "$@"; do case "$a" in get_bar_config|get_outputs) '
               'cat "$STUB_DATA/$a.json" 2>/dev/null || echo "[]" ;; esac; done\n',
    # `busctl --user status <name>`: $STUB_DATA/busctl-<name>, or no owner.
    "busctl": 'cat "$STUB_DATA/busctl-$3" 2>/dev/null || { echo "Failed to get credentials" >&2; exit 1; }\n',
    # A theme's [frame] `taken` command: $STUB_DATA/taken.json, or no answer; none either for its first
    # $STUB_TAKEN_SKIP calls, as from a frame that is still starting; it hangs for $STUB_TAKEN_SLEEP seconds.
    "frame_taken": 'n=$(cat "$STUB_DATA/taken.calls" 2>/dev/null || echo 0); echo $((n + 1)) > "$STUB_DATA/taken.calls"\n'
                   '[ -n "$STUB_TAKEN_SLEEP" ] && exec sleep "$STUB_TAKEN_SLEEP"\n'
                   '[ "$n" -ge "${STUB_TAKEN_SKIP:-0}" ] || exit 1\n'
                   'cat "$STUB_DATA/taken.json" 2>/dev/null || exit 1\n',
    # `systemctl --user is-enabled <unit>`: $STUB_DATA/systemctl-<unit>, or enabled.
    "systemctl": 'cat "$STUB_DATA/systemctl-$3" 2>/dev/null || echo enabled\n',
}
STUB_NAMES = ("gsettings", "swaymsg", "sway", "rofi", "sudo", "swaynag", "busctl", "systemctl", "frame_taken")
INTERFACE = "org.gnome.desktop.interface"

# A theme's offers and frame, for SwayFileCase.gamma.
LAUNCHER = '''
[[offer]]
name = "launcher"
about = "Open the theme's launcher with a key."
note = ["Your own launcher keeps its key unless you choose the same one here."]
sway = ["bindsym --no-warn $mod+d exec launch"]
'''
NOTIFY = '''
[[offer]]
name = "notifications"
about = "Use the theme's notification service."
note = ["Remove whatever starts your own notification daemon first."]
process = "notify"
bus_name = "org.freedesktop.Notifications"
'''
FRAME = '''
[frame]
bar = true
surfaces = ["gamma-*"]
'''
LAUNCHER_OFF = ("# --- launcher: Open the theme's launcher with a key.\n"
                "# Your own launcher keeps its key unless you choose the same one here.\n"
                "#bindsym --no-warn $mod+d exec launch\n")
LAUNCHER_ON = LAUNCHER_OFF.replace("#bindsym", "bindsym")
NOTIFY_OFF = ("# --- notifications: Use the theme's notification service.\n"
              "# Remove whatever starts your own notification daemon first.\n"
              "#set $sway_themectl_notifications on\n")


def tree_state(root: Path, skip: tuple[str, ...] = ()) -> dict:
    """Path -> (kind, content or link target) for every entry under root, minus paths starting with `skip`."""
    state = {}
    for current, dirnames, filenames in os.walk(root):
        for name in (*dirnames, *filenames):
            path = Path(current) / name
            rel = str(path.relative_to(root))
            if rel.startswith(skip):
                continue
            if path.is_symlink():
                state[rel] = ("link", os.readlink(path))
            elif path.is_dir():
                state[rel] = ("dir", "")
            else:
                state[rel] = ("file", path.read_bytes())
    return state


def _basic_tool_paths() -> dict[str, str]:
    """Where each basic tool is, looked for in the system directories first, then on PATH."""
    search = os.pathsep.join(filter(None, (os.defpath, os.environ.get("PATH"))))
    found = {name: shutil.which(name, path=search) for name in BASIC_TOOLS}
    missing = [name for name, path in found.items() if path is None]
    if missing:
        raise unittest.SkipTest(f"the tests need these programs: {', '.join(missing)}")
    return found


class ToolCase(unittest.TestCase):
    """A fresh fixture per test: a fake HOME with set `demo` holding themes `alpha` and `beta`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sway-themectl-test-")
        self.addCleanup(tmp.cleanup)
        self.run_tag = secrets.token_hex(3)
        self.addCleanup(self.kill_dummies)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.stubs = self.root / "stubs"
        self.sysbin = self.root / "sysbin"
        self.sysroot = self.root / "sysroot"
        self.stub_log = self.root / "stub.log"
        self.stub_data = self.root / "stub-data"
        self.gsettings_db = self.root / "gsettings"
        self.themes = self.home / ".config/themes"
        self.state = self.home / ".local/state/sway-themectl"
        self.overlay = self.home / ".config/sway-themectl"
        self.write_programs()
        self.write_home()
        self.make_set(SET)
        self.make_theme("alpha", processes=("a", "s"), extra_files={"sddm/alpha/Main.qml": "// alpha\n"})
        self.make_theme("beta", processes=("b", "s"))

    # -- fixture building ----------------------------------------------------

    def write_programs(self):
        self.stubs.mkdir()
        for name in STUB_NAMES:
            script = self.stubs / name
            script.write_text("#!/bin/sh\n" + STUB_HEADER + STUB_BODIES.get(name, "")
                              + f'exit "${{STUB_EXIT_{name.upper()}:-0}}"\n')
            script.chmod(0o755)
        self.sysbin.mkdir()
        for name, path in _basic_tool_paths().items():
            os.symlink(path, self.sysbin / name)
        self.stub_log.write_text("")
        self.stub_data.mkdir()
        (self.gsettings_db / INTERFACE).mkdir(parents=True)
        (self.gsettings_db / INTERFACE / "gtk-theme").write_text("'Adwaita'\n")
        (self.gsettings_db / INTERFACE / "cursor-size").write_text("24\n")

    def write_home(self):
        sway = self.home / ".config/sway"
        sway.mkdir(parents=True)
        (sway / "config").write_text("include ~/.config/themes/active/sway/vars.conf\n"
                                     "include ~/.config/themes/active/sway/theme.conf\n")
        gtk = self.home / ".config/gtk-3.0"
        gtk.mkdir()
        (gtk / "settings.ini").write_text("[Settings]\ngtk-theme-name=MyOwn\n")
        bin_dir = self.home / "bin"
        bin_dir.mkdir()
        for letter in DUMMIES:
            shutil.copy(_basic_tool_paths()["sleep"], bin_dir / self.comm(letter))
        (self.sysroot / "etc/sddm.conf.d").mkdir(parents=True)
        (self.sysroot / "etc/sddm.conf.d/10-test.conf").write_text("[General]\n")

    def make_set(self, set_name, template=None):
        templates = self.themes / set_name / "templates"
        templates.mkdir(parents=True)
        (templates / "colors.conf.tmpl").write_text(template or (
            "# from $source_template; edit $source_tokens or $source_overlay\n"
            "bg=$color_background\nfg=$color_foreground\naccent=$color_accent\n"))
        (templates / "sub").mkdir()
        (templates / "sub/name.txt.tmpl").write_text("$theme_name\n")
        return self.themes / set_name

    def make_theme(self, name, *, set_name=SET, tag=None, processes=(), extra_files=None, extra_toml=""):
        """A root theme with one link, two copies, sway files, gsettings, an sddm theme, and dummy processes."""
        tag = tag or name
        theme = self.themes / set_name / name
        files = {
            "files/app.conf": f"tag={tag}\n",
            "gtk-3.0/settings.ini": f"[Settings]\ngtk-theme-name={tag}\n",
            "link/payload.txt": f"payload {tag}\n",
            "sway/vars.conf": f"set $theme_tag {tag}\n",
            "sway/theme.conf": f"# {tag}\n",
            "tokens.json": json.dumps({"color": {"background": "#000", "foreground": "#fff", "accent": f"#{tag}"}}),
            **(extra_files or {}),
        }
        for rel, text in files.items():
            (theme / rel).parent.mkdir(parents=True, exist_ok=True)
            (theme / rel).write_text(text)
        procs = "".join(self.process_toml(f"dummy-{p}", self.comm(p)) for p in processes)
        (theme / "theme.toml").write_text(textwrap.dedent(f'''
            schema = 1
            name = "{name}"
            [[link]]
            src = "link"
            dest = "~/.config/ctl-link"
            [[copy]]
            src = "files/app.conf"
            dest = "~/.config/ctl-app/app.conf"
            [[copy]]
            src = "gtk-3.0/settings.ini"
            dest = "~/.config/gtk-3.0/settings.ini"
            [sway]
            vars = "sway/vars.conf"
            theme = "sway/theme.conf"
            [gsettings."{INTERFACE}"]
            gtk-theme = "{tag}-Dark"
            cursor-size = 28
            font-name = "Sans 10"
            [system]
            sddm_theme = "{name}"
        ''') + procs + extra_toml)
        return theme

    def process_toml(self, name, comm, extra=""):
        return textwrap.dedent(f'''
            [[process]]
            name = "{name}"
            start = ["{self.home}/bin/{comm}", "300"]
            stop = ["pkill", "-x", "{comm}"]
        ''') + extra

    def make_child(self, name="child", parent="alpha", set_name=SET, tokens=None, toml=""):
        child = self.themes / set_name / name
        (child / "files").mkdir(parents=True)
        (child / "files/app.conf").write_text(f"tag={name}\n")
        if tokens is not False:
            (child / "tokens.json").write_text(json.dumps(tokens or {"color": {"accent": "#c0ffee"}}))
        (child / "theme.toml").write_text(f'schema = 1\nname = "{name}"\nextends = "{parent}"\n' + toml)
        return child

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def append_toml(self, theme, text):
        manifest = self.themes / SET / theme / "theme.toml"
        manifest.write_text(manifest.read_text() + textwrap.dedent(text))

    # -- running the tool ----------------------------------------------------

    def env(self, **extra):
        env = {"HOME": str(self.home), "PATH": f"{self.stubs}:{self.sysbin}", "LANG": "C.UTF-8",
               "STUB_LOG": str(self.stub_log), "STUB_GSETTINGS_DB": str(self.gsettings_db), "STUB_DATA": str(self.stub_data),
               "SWAY_THEMECTL_SYSTEM_ROOT": str(self.sysroot), "PYTHONDONTWRITEBYTECODE": "1"}
        env.update(extra)
        return env

    def argv(self, *args):
        return [sys.executable, "-I", str(TOOL), *args]

    def ctl(self, *args, expect=0, **env_extra):
        result = subprocess.run(self.argv(*args), capture_output=True, text=True, env=self.env(**env_extra),
                                stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(result.returncode, expect,
                         f"sway-themectl {' '.join(args)}\n--- stdout\n{result.stdout}\n--- stderr\n{result.stderr}")
        return result

    def hold_lock(self):
        """Take the tool's lock from the test process; released at cleanup."""
        self.state.mkdir(parents=True, exist_ok=True)
        handle = (self.state / "lock").open("w")
        self.addCleanup(handle.close)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

    # -- the dummy processes -------------------------------------------------

    def comm(self, letter):
        """The process name of dummy `letter`. It is unique to this test, so that runs of the suite
        side by side never see or kill each other's processes."""
        return f"swt{self.run_tag}_{letter}"

    def pids(self, letter):
        result = subprocess.run(["pgrep", "-x", self.comm(letter)], capture_output=True, text=True)
        return set(result.stdout.split())

    def kill_dummies(self):
        for letter in DUMMIES:
            subprocess.run(["pkill", "-x", self.comm(letter)], check=False)

    # -- reading results -----------------------------------------------------

    def stub_calls(self):
        return self.stub_log.read_text().splitlines()

    def active(self):
        return os.readlink(self.themes / "active")

    def ledger(self):
        return json.loads((self.state / "ledger.json").read_text())

    def gsetting(self, key):
        path = self.gsettings_db / INTERFACE / key
        return path.read_text().strip() if path.is_file() else None

    def home_state(self):
        """The fake HOME, minus the tool's state directory (and the two directories that hold it), the
        dummy binaries, and the generated/ directories that builds write."""
        return {rel: entry for rel, entry in tree_state(self.home, skip=(STATE, "bin/")).items()
                if rel not in (".local", ".local/state", "bin") and "generated" not in Path(rel).parts}

    def whole_state(self):
        """Everything in the fixture except the stand-ins' call log: for runs that must write nothing."""
        return tree_state(self.root, skip=("stub.log",))

    def config_state(self):
        """~/.config as a tree, minus generated/ (apply rebuilds it as a side effect of preflight)."""
        return {rel: entry for rel, entry in tree_state(self.home / ".config").items()
                if "generated" not in Path(rel).parts}

    def app_conf(self):
        return (self.home / ".config/ctl-app/app.conf").read_text()

    def settings_ini(self):
        return self.home / ".config/gtk-3.0/settings.ini"


class SwayFileCase(ToolCase):
    """A sway configuration that includes ~/.config/sway/config.d, and a theme `gamma` with offers."""

    def setUp(self):
        super().setUp()
        self.sway = self.home / ".config/sway"
        self.config = self.sway / "config"
        self.target = self.sway / "config.d/zz-sway-themectl.conf"
        self.old = self.sway / "config.d/sway-themectl.conf"
        (self.sway / "config.d").mkdir()
        self.config.write_text("# mine\nset $mod Mod4\ninclude ~/.config/sway/config.d/*\n")

    def gamma(self, name="gamma", *, offers=LAUNCHER + NOTIFY, frame=FRAME, fx=False):
        theme = self.make_theme(name, processes=("a",), extra_files={"sway/fx.conf": "blur enable\n"},
                                extra_toml=self.process_toml("notify", self.comm("b")) + textwrap.dedent(offers + frame))
        if fx:
            manifest = theme / "theme.toml"
            manifest.write_text(manifest.read_text().replace('theme = "sway/theme.conf"\n',
                                                             'theme = "sway/theme.conf"\nfx = "sway/fx.conf"\n'))
        return theme

    def text(self):
        return self.target.read_text()

    def body(self):
        """The file less its four header lines."""
        return self.text().split("\n", 4)[4]

    def saved(self):
        path = self.state / "offers.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def bars(self, *ids):
        (self.stub_data / "get_bar_config.json").write_text(json.dumps(list(ids)))

    def ctl_tty(self, *args, answers):
        """Run the tool with a pseudo-terminal as its standard input, the answers already typed."""
        main, side = pty.openpty()
        try:
            os.write(main, answers.encode())
            return subprocess.run(self.argv(*args), stdin=side, capture_output=True, text=True, env=self.env(),
                                  timeout=60)
        finally:
            os.close(side)
            os.close(main)
