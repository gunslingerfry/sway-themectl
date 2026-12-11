# Writing a theme

The manifest, tokens and templates, build hooks, inheritance, the overlay, and requirements.

## The manifest

`theme.toml` is a TOML file. An unknown key is an error, so a typo is caught.

```toml
schema = 1                       # required; always 1
name = "dawn"                    # required; the same as the directory's name
description = "A light theme."
extends = ""                     # a theme in the same set to inherit from

[[requires]]                     # a hard requirement; apply stops without it
name = "sway"
note = "the compositor"

[[optional]]                     # a program the theme uses when it is there
name = "mako"
hint = "install mako"
packages = { arch = "mako" }     # what provides it, per package repository

[[aside]]                        # something that must be out of the way while the theme is on
path = "~/.config/mako/config.old"
note = "why it cannot stay"

[sway]
vars = "sway/vars.conf"          # the files your sway configuration includes
theme = "sway/theme.conf"
fx = "sway/fx.conf"              # lines only the swayfx compositor understands

[frame]
bar = true                       # the theme draws its own bar
surfaces = ["dawn-*"]            # names of its own layer surfaces
taken = ["dawn-frame", "taken"]  # optional: prints what other programs have reserved of each screen

[[offer]]                        # something the person turns on, or not
name = "launcher"
about = "Open the theme's launcher with a key."
note = ["Your own launcher keeps its key unless you choose the same one here."]
sway = ["bindsym --no-warn $mod+d exec ~/.config/themes/active/bin/launch.sh"]

[[link]]
src = "generated/mako.conf"      # a path inside the theme
dest = "~/.config/mako/config"   # a path inside your home directory
needs = "mako"                   # optional; skip this entry without mako

[[copy]]
src = "generated/gtk-settings.ini"
dest = "~/.config/gtk-3.0/settings.ini"

[[process]]
name = "mako"
start = ["mako"]
stop = ["pkill", "-x", "mako"]
reload = ["makoctl", "reload"]
needs = "mako"

[gsettings."org.gnome.desktop.interface"]
color-scheme = "prefer-light"

[system]
sddm_theme = "dawn"              # the login screen theme

[build]
post = [["rsvg-convert", "-o", "generated/wallpaper.png", "generated/wallpaper.svg"]]
```

- `[sway]`: `vars` and `theme` are paths inside the theme, and `apply` checks that they exist. The tool does not copy them anywhere. Your sway configuration includes them through `active`. `fx` is included only when the compositor is swayfx, and only by the file `setup` writes.
- `[frame]`: `bar = true` says the theme draws its own bar, so the file `setup` writes hides sway's own. `surfaces` are shell patterns that name the theme's own layer surfaces; any other bar along a screen edge gets a warning. `taken` is a command for where sway cannot name one: it prints a JSON list of `{"screen", "width", "height"}`, the pixels of each screen that programs other than the theme have reserved. See [The theme's sway file](how-it-works.md#the-themes-sway-file).
- `[[offer]]` is something the theme offers and the person turns on: `sway` lines, a `process`, or both. `name` follows the rules of other names, `about` is one line that says what it does, and `note` holds more comment lines. The file `setup` writes holds each offer commented out. `process` names a `[[process]]` that then runs only while the offer is on. `bus_name`, which needs `process`, is the session bus name that process must own, such as `org.freedesktop.Notifications`; the file then lists what else on the machine claims it.
- `[[link]]` makes `dest` a symlink into the theme. `[[copy]]` makes `dest` a copy of the file `src`. `src` is relative to the theme and may not leave it. `dest` starts with `~/` or `/`, and must be inside your home directory.
- `[[aside]]` names a file or a directory in your home directory that the theme cannot work beside, such as a file that makes a program ignore the configuration the theme links next to it. `apply` renames it to `<path>.bak`, exactly as it makes room at a destination, and `rollback` renames it back. So does an apply of a theme that does not name it. `note` says why. `check` shows whether it is in the way.
- `[[process]]` is a program the theme runs while it is active:
  - `start` is the command that starts it, as a list of strings. It runs detached, from your home directory, and its output is appended to `~/.local/state/sway-themectl/process-logs/<name>.log`.
  - `stop` is the command that stops it.
  - `alive` is a command that exits 0 while the process runs. By default it is `pgrep -x` on the file name of the first word of `start`, cut to 15 characters as the kernel does. Set `alive` when `start` runs a shell or a wrapper, or the default looks for the wrong program.
  - `pid` is a command that prints the process ids to signal when the process outlives its `stop` command. By default it is the same `pgrep`. A process that is still alive 3 seconds after `stop` gets SIGTERM, then SIGKILL.
  - `reload` is a command that asks the process to read its configuration again. It runs after an apply that left the process running. Programs often miss a change that comes from a retargeted symlink, and this tells them. A failed reload is only a warning.
  - `needs` names a requirement. See [Requirements](#requirements).
- `[gsettings."<schema>"]` sets each key with `gsettings set`. Strings, numbers, booleans, and lists are written as GVariant values.
- `[system] sddm_theme` is described in [The login screen](how-it-works.md#the-login-screen).
- `[build] post` is described in [Build hooks](#build-hooks).

Every command a theme runs gets `THEME_DIR` in its environment. For process commands, it is the directory that `active` points at for this theme. For build hooks and requirement tests, it is the theme's own directory.

## Tokens and templates

`tokens.json` holds a JSON object of design tokens. Templates see the tokens flattened, with `_` between the levels, so `{"color": {"accent": "#c4562a"}}` is `$color_accent`. A character that cannot be part of a name becomes `_`. A value that is not a string, such as a number, `true`, or a list, is written as JSON text.

Every file under `<set>/templates/` whose name ends in `.tmpl` is a template. A build renders each one with Python's `string.Template` into `<theme>/generated/`, at the same relative path without `.tmpl`. Write `$$` for a literal `$`. A token that is not defined is an error, and when any template fails, no file is written.

Besides the tokens, every template gets these four:

- `$theme_name`: the theme's name.
- `$source_tokens`: the theme's `tokens.json`, or the nearest parent's when the theme has none of its own.
- `$source_overlay`: the overlay `tokens.json` that applies to every theme.
- `$source_template`: the template being rendered.

The paths start with `~` when they are inside your home directory. Use them to open each generated file with a notice that says what to edit instead:

```
# Generated by sway-themectl from $source_template.
# Do not edit this file. Change $source_tokens (this theme)
# or $source_overlay (every theme), then run: sway-themectl build $theme_name
```

These four always win over a token of the same name.

Each build also writes `generated/theme.json`. It holds the merged tokens, plus `"name"`, and, for a theme with offers, `"offers"`: whether each is on. A program that reads JSON can use it directly, and nested or optional tokens reach it without a template. It has no notice, because JSON has no comments.

`apply` builds the theme first whenever the theme, or a theme it extends, has a `tokens.json`. The output depends only on the inputs, so a rebuild changes nothing when nothing changed. If the build fails, the apply stops before anything outside `generated/` changes. With `--dry-run`, the templates are rendered in memory only, and the hooks do not run.

## Build hooks

`[build] post` is a list of commands that run in order after the templates are rendered. Each one runs in the theme's directory, with `THEME_DIR` set to it, so it can use relative paths such as `generated/`. Use hooks for what a template cannot do, such as turning an SVG into a PNG. A command that exits with a non-zero status, or cannot be found, is a build error, and the later hooks do not run.

## Inheritance and the overlay

`extends = "<theme>"` names a theme in the same set. The child uses the parent's files wherever it has none of its own. A child can have children of its own.

Manifests merge like this. The child wins any conflict. Requirements merge by name, processes by name, and links and copies by destination. gsettings keys merge one by one. Offers merge by name, and `[frame]` key by key. `description`, the `[sway]` paths, and `sddm_theme` come from the child when it sets them. `[build] post` comes from the child when it has any hooks, and from the parent otherwise.

Tokens merge too. Nested objects merge key by key, and any other value is replaced.

The overlay adds your own layers. The directory `~/.config/sway-themectl/<theme>/` lies directly over the theme of that name, in every set that has one. For a theme B that extends A, the layers are, lowest first:

1. A
2. the overlay of A, `~/.config/sway-themectl/A/`
3. B
4. the overlay of B, `~/.config/sway-themectl/B/`

The highest layer that has a file wins. So an overlay on a parent also reaches its children, and a child's own files still win over its parent's overlay. Tokens follow the same order, and `~/.config/sway-themectl/tokens.json` is merged last of all, over every theme.

`generated/` is the one exception. It always comes from the theme itself, never from a parent or an overlay, because each theme is built from its own merged tokens.

A theme that extends another, or has an overlay directory, is read through a merged view at `~/.local/state/sway-themectl/view/<set>/<theme>/`, and `active` points there. In the view, a name that only one layer holds, or whose winner is a file or a symlink, is a symlink to the winner, so a file you add inside it shows up at once. A directory that several layers hold is merged entry by entry, and a file you add inside it shows up after the next `apply` or `build`, which rebuild the view. `.git` and `__pycache__` are left out. `[[link]]` entries point into the view, so a link to a directory sees the files of every layer.

A view is made only of directories and of symlinks into the layers. Anything else in it was put there by someone else. For example, a program saved a file through a link into a merged directory, or an editor saved a file by renaming a new one over it, as `sed -i` does. Before `apply`, `build`, or `rollback` rebuilds or removes a view, it moves each such file into the overlay of the view's theme, at the same place: `~/.config/sway-themectl/<theme>/...`. So the file is kept, and it still shows up where it was. If the overlay already has something at that place, `apply` and `build` stop before they change anything and name both, so you can choose. `rollback` leaves the views in place in that case.

## Requirements

`[[requires]]` lists what a theme cannot work without. `[[optional]]` lists programs it uses when they are there. Each entry has these keys:

- `name` is required. Other entries refer to it with `needs`.
- `command` is the program to find on `PATH`. It defaults to `name`.
- `test` is a command that exits 0 when the thing is present. It is for things a `PATH` lookup cannot decide, such as a font or a GTK theme. It runs in the theme's directory, and may take up to 10 seconds. With a `test` and no `command`, only the test decides. With both, both must pass.
- `note` says what it is for.
- `hint` says what to do when it is missing, such as the package to install.
- `packages` is a table from a package repository's name to the package that provides the requirement there, or a list of packages when it takes several: `packages = { arch = ["kvantum", "kvantum-qt5"], debian = "qt-style-kvantum" }`. The names of the repositories are the theme author's to choose; the name of a distribution as its `/etc/os-release` gives it (`arch`, `debian`, `ubuntu`, `fedora`) lets `packages` find it unasked. Leave a repository out where it does not carry the thing. The `packages` command prints from this table.

A `[[link]]`, `[[copy]]`, or `[[process]]` entry with `needs = "<name>"` is used only when that requirement is present. Otherwise, the apply skips it and says so in one line. A name that the theme does not declare is looked up as a command on `PATH`.

Before it changes anything, `apply` checks every hard requirement. When one is missing, it stops and names it, with its hint. `check` shows the same for any theme, and `status` shows it for the active theme.
