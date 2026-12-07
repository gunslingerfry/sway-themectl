# sway-themectl

sway-themectl switches a sway desktop from one theme to another. A theme is a directory with a small manifest. The manifest says which files to link or copy into your home directory, which programs to run, which GTK settings to change, and which files your sway configuration includes. A switch points one symlink, `~/.config/themes/active`, at the new theme and puts each file in place.

It is one Python script that needs nothing outside the standard library.

## What it is, and what it is not

sway-themectl does these things:

- It builds each theme's generated files from templates and a JSON file of design tokens, such as colours, fonts, and sizes.
- It points `~/.config/themes/active` at the theme you choose, so any configuration file that includes a path under it follows the theme.
- It links or copies files from the theme into place. Before it replaces a file or directory that it did not put there, it renames it to `<name>.bak`. It never deletes one. A file it copied in earlier is its own to replace, even if you have edited it since, and it says so when it does: change the theme or your overlay, not the copy.
- It starts and stops the programs a theme runs, such as a bar or a notification daemon.
- It changes GTK settings with `gsettings`.
- It checks the new sway configuration with `sway -C` before the switch, and switches back if a later step fails.
- It can take itself off again: `rollback` removes what it wrote and puts back what was there.

It does not do these things:

- It does not edit your sway configuration. You add two include lines once, by hand, or `sway-themectl include` writes them to a file of its own that your configuration already takes in.
- It does not install packages. A theme lists the programs it needs, and the tool tells you which are missing and, where the theme says, which packages provide them.
- It never runs anything as root. For the login screen it prints the commands, and you run them.
- It does not come with themes. `examples/starter` is a small example set to learn from.

## Requirements

- Linux.
- Python 3.11 or newer.
- sway. `swaymsg` reloads it, and `sway -C` checks the configuration before a switch.
- `pgrep` and `pkill`, from procps, for the default process checks.

These are optional:

- `gsettings`, from GLib, for themes that change GTK settings. Without it, `apply` skips the gsettings step and says so. A theme can still declare it required, as the starter example's `dawn` does, and then `apply` stops without it.
- `rofi`, or another menu program, for `pick`.
- SDDM, for themes that set the login screen.

## Installation

```sh
install -Dm755 bin/sway-themectl ~/.local/bin/sway-themectl
```

Make sure `~/.local/bin` is on your `PATH`.

The script's first line is `#!/usr/bin/env -S python3 -I`, so it runs the first `python3` on your `PATH`. The `-I` flag runs Python in isolated mode, so `PYTHON*` environment variables and the current directory cannot change what it imports. That matters for a command you run from a key binding, where the environment is whatever sway started with. Passing a flag this way needs an `env` that understands `-S`, as GNU coreutils 8.30 and later do. If yours does not, run the tool as `python3 -I sway-themectl`.

## Directory layout

```
~/.config/themes/
    active -> <set>/<theme>        the switch point, a symlink
    <set>/                         a theme set, normally one git repository
        templates/                 templates for every theme in the set
        <theme>/
            theme.toml             the manifest
            tokens.json            design tokens (optional)
            generated/             written by the tool; never edit it
            ...                    any other files the theme uses

~/.config/sway-themectl/           the overlay: your own changes
    tokens.json                    merged over the tokens of every theme
    <theme>/                       files laid over the theme of that name
        tokens.json                merged into that theme's tokens

~/.local/state/sway-themectl/      the tool's own state
    ledger.json                    what the tool wrote, and what was there before
    journal.log                    one line per action, with a UTC time stamp
    current                        the active theme's name, written again at each switch
    lock                           keeps two runs from overlapping
    view/<set>/<theme>/            merged views (see "Inheritance and the overlay")
    process-logs/<name>.log        the output of each theme process
```

**Theme sets.** Every directory in `~/.config/themes` other than `active` is a theme set. A set holds theme directories and one `templates/` directory. Keep each set in its own git repository, and put `generated/` in its `.gitignore`.

**Theme names.** A theme's full name is `<set>/<theme>`. You can use the bare theme name when no other set has a theme of that name. When two sets do, the tool stops and lists the full names to choose from.

**active.** `~/.config/themes/active` points at the active theme's directory. For a theme that inherits, or has an overlay, it points at the theme's merged view instead. It stays at this path because your configuration files include paths under it.

**The overlay.** `~/.config/sway-themectl/` holds your own changes, so you never need to edit a theme set to make it yours. See "Inheritance and the overlay".

**State.** The tool keeps its ledger, journal, lock, views, and process logs in `~/.local/state/sway-themectl/`.

These paths are fixed. The tool does not read `XDG_CONFIG_HOME` or `XDG_STATE_HOME`, because your configuration refers to `~/.config/themes/active` by name.

## Hooking a theme into your configuration

sway-themectl never edits your own configuration. Your configuration reads the active theme through the `active` symlink instead. You set this up once.

### sway

A theme's `[sway]` table names two files. `vars` defines variables, and `theme` sets the look. Include `vars` near the top of your sway configuration and `theme` near the end:

```
# ~/.config/sway/config
include ~/.config/themes/active/sway/vars.conf

# ... the rest of your configuration, which may use the theme's variables ...

include ~/.config/themes/active/sway/theme.conf
exec sway-themectl start
```

If you have no `~/.config/sway/config` yet, sway is running from `/etc/sway/config`. Copy that file to `~/.config/sway/config` first and add the lines to the copy: a file with only these lines in it would leave you no key bindings.

Write the paths with `~` or `$HOME`. Before a switch, the tool copies `~/.config/sway` into a temporary home directory whose `active` already points at the new theme, and runs `sway -C` there. A path written out in full would make that check read the old theme. When a theme has a `[sway]` table and no file under `~/.config/sway` mentions `themes/active/`, `apply` warns that sway will not follow the theme.

**Or let the tool write them.** If your configuration already includes a directory of your own, as many do with a last line like `include ~/.config/sway/config.d/*`, this puts the three lines in a file there and leaves your configuration as it is:

```sh
sway-themectl include dawn
```

The file is `~/.config/sway/config.d/sway-themectl.conf`. `rollback` removes it, and so does `sway-themectl include --remove`. Know what it cannot do for you: both includes then come at the place where your configuration takes the directory in, so a line of your own above that place cannot use the theme's variables. If yours does, add the two lines by hand instead. `include` writes nothing when the directory is missing, when your configuration does not include it, or when your configuration already names a file under `~/.config/themes/active/`; in each case it says what to do.

The `exec sway-themectl start` line starts the active theme's programs each time sway starts. Nothing else starts them at login. sway runs the line with the `PATH` your session began with, which may lack `~/.local/bin` even when your shell has it. If nothing starts at login, write the full path: `exec ~/.local/bin/sway-themectl start`.

### Other programs

Any program whose configuration can include or read another file can follow the theme the same way. Point it at a file under `~/.config/themes/active/`, usually one in `generated/`. For example, the example set builds `generated/colors.sh`, which a shell script or your shell's startup file can source:

```sh
. ~/.config/themes/active/generated/colors.sh
printf '%s\n' "$THEME_ACCENT"
```

For a program that cannot include a file, the theme puts the file in place with a `[[link]]` or a `[[copy]]` entry. Use a link when the program never writes its own configuration. Use a copy when it does, as GTK does with `settings.ini`. A program that writes through a link would change the theme itself.

Some programs load such a file once and then watch it for changes, and miss a switch: the switch points `active` somewhere new, and the file they watch has not changed. For those the tool keeps `~/.local/state/sway-themectl/current`, a plain file that holds the active theme's name and is written again at every switch. Have the program watch that file as well. WezTerm is one such program: `wezterm.add_to_config_reload_watch_list(wezterm.home_dir .. '/.local/state/sway-themectl/current')` makes its open windows follow a switch. The file has to exist when the program starts to watch it, which it does after the first `apply`.

## A worked example

`examples/starter` is a theme set with two themes. `dawn` is a light theme. `dusk` extends `dawn` and changes the colours, and with them the GTK colour scheme.

```
examples/starter/
    templates/
        sway-colors.conf.tmpl    sway variables for the colours, the border, and the gaps
        gtk-settings.ini.tmpl    GTK 3 settings
        mako.conf.tmpl           notification popups
        colors.sh.tmpl           colours for shell scripts
    dawn/
        theme.toml
        tokens.json
        sway/vars.conf           includes generated/sway-colors.conf
        sway/theme.conf          borders and gaps, made from those variables
    dusk/
        theme.toml               extends = "dawn"
        tokens.json              only the colours
```

Install the set, and look at it:

```sh
mkdir -p ~/.config/themes
cp -r examples/starter ~/.config/themes/
sway-themectl list
sway-themectl check dawn
```

`check` prints one line per requirement, hard requirements first. On a machine without mako, it prints this:

```
required  sway       found    the compositor these themes are for
required  gsettings  found    switches GTK applications between light and dark
optional  mako       missing  skips link ~/.config/mako/config, process mako; notification popups; install mako to get themed notifications
```

A theme can also name the package that provides each requirement, per repository, and `packages` prints the ones this machine misses, one to a line, ready for your package manager:

```sh
sudo pacman -S --needed $(sway-themectl packages dawn arch)
```

Name the repository as the theme does (`arch`, `aur`, `debian`, and so on), or name none and the tool reads `/etc/os-release`. A requirement that the named repositories do not carry is told on standard error, with the repositories that do.

Add the include lines from the sway section above to your sway configuration, or run `sway-themectl include dawn`. Then build the theme, see what a switch would do, and do it:

```sh
sway-themectl build dawn
sway-themectl apply dawn --dry-run
sway-themectl apply dawn
sway-themectl apply dusk
```

`build` renders `dawn/generated/` from the templates. A dry run writes nothing, so its `sway -C` check needs those files to be there already. The apply builds the theme again, which changes nothing when nothing changed. If you have a `~/.config/gtk-3.0/settings.ini`, it renames it to `settings.ini.bak`, and copies the theme's file in its place. It points `active` at `starter/dawn`, reloads sway, starts mako if it is installed, and sets `color-scheme` with `gsettings`.

The switch to `dusk` builds `dusk/generated/` from dusk's tokens merged over dawn's. Everything else comes from dawn. mako keeps running, and `makoctl reload` makes it read the new colours.

To make the gaps wider in every theme, use the overlay:

```sh
mkdir -p ~/.config/sway-themectl
printf '{"gaps": 12}\n' > ~/.config/sway-themectl/tokens.json
sway-themectl apply dusk
```

To take it all off again:

```sh
sway-themectl rollback --dry-run
sway-themectl rollback
```

Then remove the include lines from your sway configuration, if you added them by hand. A file that `include` wrote is gone with the rollback.

## Commands

```
sway-themectl list
sway-themectl current
sway-themectl status
sway-themectl check <theme>
sway-themectl packages <theme> [<repository>...] [--all]
sway-themectl include [<theme>] [--remove] [--dry-run] [--force]
sway-themectl apply <theme> [--only STEPS] [--system] [--dry-run] [--no-reload]
sway-themectl start
sway-themectl stop
sway-themectl rollback [--dry-run] [--yes]
sway-themectl new <theme> [--from <theme>]
sway-themectl build <theme>
sway-themectl pick
sway-themectl --version
```

`<theme>` is a bare theme name or `<set>/<theme>`.

On a machine with no `~/.config/themes` yet, the first command you run makes that empty directory and says so, so that there is a place to put your first theme set. A dry run does not.

- `list` prints every theme as `<set>/<theme>`. A `*` marks the active one.
- `current` prints the active theme as `<set>/<theme>`, or `none`.
- `status` shows the active theme and its parent, whether each of its processes is running, its requirements as `check` prints them, the entries the last apply skipped, the copied files that are missing or changed since the tool wrote them ("ledger drift"), and whether the login screen step is pending.
- `check <theme>` prints one line per requirement: its kind, its name, `found` or `missing`, and what follows from that. It changes nothing of yours. It exits with status 1 when a hard requirement is missing.
- `packages <theme>` prints the packages that provide what the theme misses on this machine, one to a line and nothing else, so the output can go straight to a package manager. Each `<repository>` is a name the theme's manifest uses; several are tried in order, and the first that has a requirement's package wins, as in `packages <theme> arch aur`. With none named, the tool takes the `ID` of `/etc/os-release` and then the words of its `ID_LIKE`. A missing requirement with no package in those repositories gets a line on standard error that names the repositories that do have it. `--all` lists the packages for every requirement, present or not.
- `include [<theme>]` writes `~/.config/sway/config.d/sway-themectl.conf`, which includes the theme's `[sway]` files through `active` and starts the theme's programs with sway. The default theme is the active one. It reads your sway configuration and never writes to it. See "Hooking a theme into your configuration".
  - `--remove` takes the file off again, if it is still as the tool wrote it.
  - `--dry-run` prints what would happen and writes nothing.
  - `--force` writes the file even when your configuration does not seem to include the directory, which the tool can only tell for plain paths and file-name patterns, or when it already names a file under `active`.
- `apply <theme>` switches to the theme. See "What apply does".
  - `--only STEPS` runs only the named steps, given as a comma list of `link`, `copy`, `sway`, `processes`, `gsettings`, and `system`. It is meant for repairs. For example, `--only copy` puts the copies in place and leaves `active` alone.
  - `--system` also prints the root commands for the login screen.
  - `--dry-run` prints what would happen and writes nothing. The `sway -C` check reads the theme's `generated/` as it is now, so for a theme you have never built, run `build` first. A dry run that sway rejects for that reason says so.
  - `--no-reload` skips `swaymsg reload`.
- `start` starts the active theme's processes that are not running. `stop` stops the ones that are. You can run either one again safely.
- `rollback` takes the tool off. See "Rollback".
- `new <theme>` creates a small skeleton theme. Name it as `<set>/<theme>` unless there is only one set. With `--from <theme>`, it copies an existing theme's own directory instead, and renames it. With `--from` and a bare name, the new theme goes into the same set as the one it copies.
- `build <theme>` renders the set's templates with the theme's tokens into `<theme>/generated/`, and runs the build hooks. `apply` builds by itself, so you need this only to look at the result first.
- `--version` prints the tool's name and version, such as `sway-themectl 0.2.1`.
- `pick` shows the themes in a menu and applies the one you choose. The menu is `rofi -dmenu -p Theme`, unless `SWAY_THEMECTL_MENU` names another command. The menu command reads the theme names on its standard input and prints the choice. You can bind it to a key, for example `bindsym $mod+Shift+t exec sway-themectl pick`.

The exit status is 0 on success, 1 on an error, 2 on a usage error, and 130 when you interrupt it. An error's first line starts with `sway-themectl: error:`. A failed `apply` prints what it undid after that line, and a sway configuration that `sway -C` rejects prints sway's own messages.

`apply`, `pick`, `include`, and `rollback` take the lock in the state directory. A second run that starts while one is still going stops with an error, so a double-tapped key binding does no harm. Dry runs do not take the lock.

## Writing a theme

### The manifest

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
packages = { arch = "mako" }     # what provides it, per repository

[[aside]]                        # something that must be out of the way while the theme is on
path = "~/.config/mako/config.old"
note = "why it cannot stay"

[sway]
vars = "sway/vars.conf"          # the files your sway configuration includes
theme = "sway/theme.conf"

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

- `[sway]`: `vars` and `theme` are paths inside the theme, and `apply` checks that they exist. The tool does not copy them anywhere. Your sway configuration includes them through `active`.
- `[[link]]` makes `dest` a symlink into the theme. `[[copy]]` makes `dest` a copy of the file `src`. `src` is relative to the theme and may not leave it. `dest` starts with `~/` or `/`, and must be inside your home directory.
- `[[aside]]` names a file or a directory in your home directory that the theme cannot work beside, such as a file that makes a program ignore the configuration the theme links next to it. `apply` renames it to `<path>.bak`, exactly as it makes room at a destination, and `rollback` renames it back. So does an apply of a theme that does not name it. `note` says why. `check` shows whether it is in the way.
- `[[process]]` is a program the theme runs while it is active:
  - `start` is the command that starts it, as a list of strings. It runs detached, from your home directory, and its output is appended to `~/.local/state/sway-themectl/process-logs/<name>.log`.
  - `stop` is the command that stops it.
  - `alive` is a command that exits 0 while the process runs. By default it is `pgrep -x` on the file name of the first word of `start`, cut to 15 characters as the kernel does. Set `alive` when `start` runs a shell or a wrapper, or the default looks for the wrong program.
  - `pid` is a command that prints the process ids to signal when the process outlives its `stop` command. By default it is the same `pgrep`. A process that is still alive 3 seconds after `stop` gets SIGTERM, then SIGKILL.
  - `reload` is a command that asks the process to read its configuration again. It runs after an apply that left the process running. Programs often miss a change that comes from a retargeted symlink, and this tells them. A failed reload is only a warning.
  - `needs` names a requirement. See "Requirements".
- `[gsettings."<schema>"]` sets each key with `gsettings set`. Strings, numbers, booleans, and lists are written as GVariant values.
- `[system] sddm_theme` is described in "The login screen".
- `[build] post` is described in "Build hooks".

Every command a theme runs gets `THEME_DIR` in its environment. For process commands, it is the directory that `active` points at for this theme. For build hooks and requirement tests, it is the theme's own directory.

### Tokens and templates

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

Each build also writes `generated/theme.json`. It holds the merged tokens, plus `"name"`. A program that reads JSON can use it directly, and nested or optional tokens reach it without a template. It has no notice, because JSON has no comments.

`apply` builds the theme first whenever the theme, or a theme it extends, has a `tokens.json`. The output depends only on the inputs, so a rebuild changes nothing when nothing changed. If the build fails, the apply stops before anything outside `generated/` changes. With `--dry-run`, the templates are rendered in memory only, and the hooks do not run.

### Build hooks

`[build] post` is a list of commands that run in order after the templates are rendered. Each one runs in the theme's directory, with `THEME_DIR` set to it, so it can use relative paths such as `generated/`. Use hooks for what a template cannot do, such as turning an SVG into a PNG. A command that exits with a non-zero status, or cannot be found, is a build error, and the later hooks do not run.

### Inheritance and the overlay

`extends = "<theme>"` names a theme in the same set. The child uses the parent's files wherever it has none of its own. A child can have children of its own.

Manifests merge like this. The child wins any conflict. Requirements merge by name, processes by name, and links and copies by destination. gsettings keys merge one by one. `description`, the `[sway]` paths, and `sddm_theme` come from the child when it sets them. `[build] post` comes from the child when it has any hooks, and from the parent otherwise.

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

### Requirements

`[[requires]]` lists what a theme cannot work without. `[[optional]]` lists programs it uses when they are there. Each entry has these keys:

- `name` is required. Other entries refer to it with `needs`.
- `command` is the program to find on `PATH`. It defaults to `name`.
- `test` is a command that exits 0 when the thing is present. It is for things a `PATH` lookup cannot decide, such as a font or a GTK theme. It runs in the theme's directory, and may take up to 10 seconds. With a `test` and no `command`, only the test decides. With both, both must pass.
- `note` says what it is for.
- `hint` says what to do when it is missing, such as the package to install.
- `packages` is a table from a repository's name to the package that provides the requirement there, or a list of packages when it takes several: `packages = { arch = ["kvantum", "kvantum-qt5"], debian = "qt-style-kvantum" }`. The names of the repositories are the theme author's to choose; the name of a distribution as its `/etc/os-release` gives it (`arch`, `debian`, `ubuntu`, `fedora`) lets `packages` find it unasked. Leave a repository out where it does not carry the thing. The `packages` command prints from this table.

A `[[link]]`, `[[copy]]`, or `[[process]]` entry with `needs = "<name>"` is used only when that requirement is present. Otherwise, the apply skips it and says so in one line. A name that the theme does not declare is looked up as a command on `PATH`.

Before it changes anything, `apply` checks every hard requirement. When one is missing, it stops and names it, with its hint. `check` shows the same for any theme, and `status` shows it for the active theme.

## What apply does

`apply <theme>` works in this order:

1. **Preflight.** It checks the hard requirements and builds the theme. It checks that every source file exists, that each `[[copy]]` source is a file, and that nothing on the way to a destination is a file where a directory has to be. It checks that the theme's view holds nothing the overlay cannot take (see "Inheritance and the overlay"). Then it runs `sway -C` against a temporary copy of your sway configuration whose `active` already points at the new theme. sway exits with status 0 for some errors in included files, so any `[ERROR]` line also fails the check. When `~/.config/sway/config` does not exist, or `sway` is not on your `PATH`, the check is skipped with a warning. If anything fails here, nothing outside the theme's `generated/` has changed.
2. **link** first renames aside what each `[[aside]]` names, if it is there, and puts back what an earlier theme's `[[aside]]` moved that this theme does not name. Then it puts each `[[link]]` in place. A link that an earlier apply made, and that the new theme does not declare, is removed if it still points where the tool pointed it. If that link had replaced something of yours, your original is renamed back from `<dest>.bak` at once, and the ledger forgets the destination.
3. **copy** puts each `[[copy]]` in place. A copy that the new theme does not declare stays where it is until `rollback`.
4. **sway** rewrites the file that `include` wrote, if there is one and the new theme's `[sway]` files have other names. Then it points `active` at the new theme and runs `swaymsg reload`. The reload happens only when `SWAYSOCK` is set, which it is inside sway, and `--no-reload` was not given.
5. **processes** stops the old theme's processes that the new theme does not declare, or declares with a different `start` command. Then it starts the new theme's processes that are not running, and waits up to 3 seconds for each one to come alive.
6. **gsettings** sets each key. Without `gsettings` on your `PATH`, the step is skipped, and the apply says so in one line. A theme that declares a requirement named `gsettings` uses that requirement's check instead.
7. **system** prints the login screen commands. It runs only with `--system`.

Last, it runs `reload` for each process that was running already and was left running.

If a step fails after `active` has moved, the tool points `active` back at the old theme, reloads sway, and restores the old theme's processes. The files it already linked or copied stay, and the message tells you to apply the old theme again to rewrite them. Ctrl-C does the same, and the exit status is 130.

### What apply backs up

Before apply puts something at a destination, it asks the ledger whether the tool wrote what is there now.

- **Nothing is there.** The ledger records the destination as `absent`.
- **Something the tool did not write is there**, whether a file, a directory, or a symlink. The tool renames it to `<dest>.bak`, beside it, and the ledger records that name. If `<dest>.bak` already exists, it is never overwritten: the tool adds another `.bak`, as in `<dest>.bak.bak`, until the name is free. Nothing of yours is ever deleted to make room.
- **What the tool wrote is there, unchanged.** It is replaced, and nothing is saved.
- **Something else is where the tool wrote.** A copy has changed since, a link points somewhere else, or a file or a symlink has taken the place of what the tool wrote. It is replaced with a one-line notice, and nothing is saved. To keep a change of your own, put it in the overlay. A directory there is the exception: the tool never deletes a directory, so it renames it aside to the first free backup name and says so. That directory is your later work, not the original, so rollback leaves it where it was put.

The ledger records, once for each destination, either `absent` or the name the original was renamed to, and never changes it, so the first original is the one rollback puts back. The one exception is a link that a later theme drops: its original goes back at once, as described in "What apply does", and the ledger forgets that destination. The ledger also lists the directories the tool creates to hold destinations.

Before the gsettings step first changes a key, the ledger records the key's old value, from `gsettings get`. This also happens once.

The tool saves the ledger before each change it makes. So if an apply is killed part way, with `kill` for example, the ledger still knows everything that apply wrote, and the next apply or `rollback` treats it as the tool's.

## Rollback

`sway-themectl rollback` takes the tool off:

1. It stops the active theme's processes.
2. It removes each link and copied file in the ledger, and the file that `include` wrote, but only where it is still what the tool wrote: a link that still points where the tool pointed it, or a file whose content still matches. Anything else stays in place, and the tool says so.
3. It removes the directories it created to hold destinations, if they are now empty.
4. For each destination whose original the ledger recorded, and each thing an `[[aside]]` moved, it renames the backup back to `<dest>`. If something is still at `<dest>`, the backup stays where it is, and the tool says so.
5. It sets each recorded gsettings key back to its old value. If that fails, it prints the command to run by hand.
6. It removes `~/.config/themes/active` and the merged views, and clears the ledger. Files that others put in a view go to the overlay first, as described in "Inheritance and the overlay".

It asks before it starts, unless you give `--yes`. With `--dry-run`, it prints each step and writes nothing.

Last, it prints the root commands that undo the login screen step, if that step was applied, without running them. It also reminds you that your sway configuration may still include files under `~/.config/themes/active/`. Remove those lines, or apply a theme again.

Rollback does not start the programs that ran before the first apply. It leaves your theme sets, your overlay, the `generated/` directories, the journal, and the process logs in place. The only change it makes to the overlay is to add the files it moves out of the views. After a rollback, the next apply starts a fresh ledger.

A `.bak` that was already beside a destination before the tool first wrote there is not the tool's. Rollback leaves it untouched and puts the original back from the longer name it was given.

## The login screen

A theme can set the SDDM login screen theme with `[system] sddm_theme = "<name>"`. If the theme has a directory `sddm/<name>/`, that is an SDDM theme it ships. The tool never runs anything as root. `apply --system` prints the commands, and you run them:

```sh
sudo cp -rTL <theme directory>/sddm/<name> /usr/share/sddm/themes/<name>
printf '[Theme]\nCurrent=%s\n' <name> | sudo tee /etc/sddm.conf.d/zz-sway-themectl.conf >/dev/null
```

The first command appears only when the theme ships the directory, and `/usr/share/sddm/themes/<name>` did not exist when `apply --system` first printed it. A login screen theme the system already has is never copied over, since that would mix two themes' files with no way back. The apply warns instead: give the theme's login screen a name of its own. The second command appears only when SDDM would use a different theme now. SDDM reads `/etc/sddm.conf`, then `/etc/sddm.conf.d/*.conf` in name order, and the last `Current=` in a `[Theme]` section wins. The tool works out the theme SDDM will use in the same way. Without `--system`, `apply` says when this step is pending, and `status` shows it.

`rollback` prints `sudo rm -f /etc/sddm.conf.d/zz-sway-themectl.conf` when that file exists. It also prints `sudo rm -r /usr/share/sddm/themes/<name>` for a theme directory that did not exist when `apply --system` first printed its copy command.

## Environment

- `HOME` is where everything lives: the tool finds `~/.config/themes`, `~/.config/sway-themectl`, and `~/.local/state/sway-themectl` under it, and ignores `XDG_CONFIG_HOME` and `XDG_STATE_HOME`.
- `SWAY_THEMECTL_MENU` is the menu command for `pick`, split like a shell command line. The default is `rofi -dmenu -p Theme`.
- `SWAY_THEMECTL_SYSTEM_ROOT` is the directory the tool treats as `/` when it reads `/etc/sddm.conf`, `/etc/sddm.conf.d/`, and `/usr/share/sddm/themes/`. The default is `/`. The tests use it.
- `SWAYSOCK` is set by sway. Without it, `apply` does not reload sway.
- `THEME_DIR` is set by the tool for the commands a theme runs.

## Running the tests

From the repository's root directory:

```sh
python3 -I -m unittest discover -s tests
```

Each test builds its own fixture in a new temporary directory. The fixture has a fake home directory with a theme set, a parent theme, a child theme, templates, and an overlay. Stand-in scripts replace `gsettings`, `swaymsg`, `sway`, `rofi`, and `sudo`. The tool runs with `PATH` set to those stand-ins and a few basic programs: `sh`, `cat`, `env`, `mkdir`, `readlink`, `sleep`, `touch`, `true`, `false`, `pgrep`, and `pkill`. So a test cannot reach your desktop session or read your home directory. The theme processes are copies of `sleep` with names that are new for each test, so two runs of the suite at once never see or stop each other's processes. Each test kills its own when it ends. The suite also checks, applies, and rolls back the example set. It takes about a minute.

## License

MIT. See `LICENSE`.
