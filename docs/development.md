# Development

Running the tests, and releasing.

## Running the tests

From the repository's root directory:

```sh
python3 -I -m unittest discover -s tests
```

Each test builds its own fixture in a new temporary directory. The fixture has a fake home directory with a theme set, a parent theme, a child theme, templates, and an overlay. Stand-in scripts replace `gsettings`, `swaymsg`, `sway`, `rofi`, `sudo`, `swaynag`, `busctl`, and `systemctl`; what `swaymsg`, `busctl`, and `systemctl` answer comes from files a test writes. The tool runs with `PATH` set to those stand-ins and a few basic programs: `sh`, `cat`, `env`, `mkdir`, `readlink`, `sleep`, `touch`, `true`, `false`, `pgrep`, and `pkill`. So a test cannot reach your desktop session or read your home directory. The theme processes are copies of `sleep` with names that are new for each test, so two runs of the suite at once never see or stop each other's processes. Each test kills its own when it ends. The suite also checks, applies, and rolls back the example set. It takes about a minute.

## Releasing

1. Raise `VERSION` near the top of `bin/sway-themectl`, and the version `docs/commands.md` quotes, in the commit you tag.
2. Tag that commit `v` and the same number, as in `v0.3.0`.

`tests/test_version.py` fails when `VERSION` is lower than the newest `v*` tag.
