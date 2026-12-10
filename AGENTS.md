# For agents working in this repository

sway-themectl is one Python script, `bin/sway-themectl`. It needs Python 3.11 or newer and nothing outside the standard library. The tests are under `tests/`, an example theme set under `examples/starter/`, and the documentation in `README.md` and `docs/`.

## Run the tests

```sh
python3 -I -m unittest discover -s tests
```

It takes about a minute. Each test runs the real script in a new temporary home directory, with stand-in scripts for sway, swaymsg, swaynag, busctl, systemctl, gsettings, rofi, and sudo, so nothing reaches the desktop or the real home directory. `tests/fixture.py` is where that is set up.

## What not to do

- Do not run the tool against a real home directory to try a change. It links and copies files, moves others aside, and starts and stops programs. Use the test fixture, or point `HOME` at a temporary directory and `SWAY_THEMECTL_SYSTEM_ROOT` at a made-up system root.
- Do not add a dependency outside the standard library.
- Do not break the promises the README makes: the tool never edits the user's sway configuration, never deletes something it did not write, and never runs anything as root.

## Where things are

| To learn about | Read |
|---|---|
| Installing, hooking a theme into sway, a worked example | `docs/getting-started.md` |
| Every command and option | `docs/commands.md` |
| The manifest, tokens, templates, inheritance, the overlay, requirements | `docs/writing-a-theme.md` |
| What apply and rollback change, the ledger, the directory layout | `docs/how-it-works.md` |

## Things that are easy to miss

- An unknown key in a `theme.toml` is an error. A new key needs parsing in `parse_manifest`, merging in `merge_manifests`, an entry in `docs/writing-a-theme.md`, and tests.
- `tests/test_authoring.py` runs the fenced examples it finds in `README.md` and `docs/*.md`, so a documented example has to keep working as written.
- The ledger (`~/.local/state/sway-themectl/ledger.json`) is saved before each change it records. Keep that order: it is what lets a killed apply be rolled back.
- A dry run writes nothing at all, not even a directory.
- The version is `VERSION` near the top of the script, and `docs/commands.md` quotes it.
- A release raises `VERSION` in the commit that is tagged, and the tag is `v` plus that number (see `docs/development.md`).
- Links between `README.md` and `docs/` are relative, so that they also work on a mirror.
