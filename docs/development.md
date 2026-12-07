# Development

Running the tests.

## Running the tests

From the repository's root directory:

```sh
python3 -I -m unittest discover -s tests
```

Each test builds its own fixture in a new temporary directory. The fixture has a fake home directory with a theme set, a parent theme, a child theme, templates, and an overlay. Stand-in scripts replace `gsettings`, `swaymsg`, `sway`, `rofi`, and `sudo`. The tool runs with `PATH` set to those stand-ins and a few basic programs: `sh`, `cat`, `env`, `mkdir`, `readlink`, `sleep`, `touch`, `true`, `false`, `pgrep`, and `pkill`. So a test cannot reach your desktop session or read your home directory. The theme processes are copies of `sleep` with names that are new for each test, so two runs of the suite at once never see or stop each other's processes. Each test kills its own when it ends. The suite also checks, applies, and rolls back the example set. It takes about a minute.
