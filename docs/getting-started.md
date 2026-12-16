# Getting started

What sway-themectl needs, how to install it, how to hook a theme into your configuration, and a walk through the example set.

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

The script's first line is `#!/usr/bin/python3 -I`: your distribution's Python, not the first one on your `PATH`. A version manager such as pyenv puts a project's own Python first, and in a directory that asks for an old one the tool could not start. The `-I` flag runs Python in isolated mode, so `PYTHON*` environment variables and the current directory cannot change what it imports. If your distribution's Python is older than 3.11, or is somewhere else, run the tool with the one you have: `python3.12 -I sway-themectl`.

## Hooking a theme into your configuration

sway-themectl never edits your own configuration. Your configuration reads the active theme through the `active` symlink instead. You set this up once.

### sway

```sh
sway-themectl setup dawn
```

`setup` writes one file of the tool's own, `~/.config/sway/config.d/zz-sway-themectl.conf`, and switches to the theme. sway reads the file last, so what it says wins. It includes the theme's sway files through `active`, starts the theme's programs, hides sway's own bar when the theme draws its own, and ends with what the theme offers, such as a launcher key, each turned off. Turn an offer on by answering yes when `setup` asks, with `setup --on <name>`, or by removing the `#` from its lines and applying the theme again. A switch rewrites the file and keeps what you turned on. `sway-themectl setup --remove` deletes it.

Your configuration has to take that directory in, as many do with a last line like `include ~/.config/sway/config.d/*`. When it does not, or when it already names a file under `~/.config/themes/active/`, `setup` writes nothing and says what to do. A line of your own above that `include` cannot use the theme's variables; if yours does, add the lines by hand instead.

If you have no `~/.config/sway/config` yet, sway is running from `/etc/sway/config`. Copy that file to `~/.config/sway/config` first: a configuration with only the theme's lines in it would leave you no key bindings.

**By hand.** A theme's `[sway]` table names two files. `vars` defines variables, and `theme` sets the look. Include `vars` near the top of your sway configuration and `theme` near the end:

```
# ~/.config/sway/config
include ~/.config/themes/active/sway/vars.conf

# ... the rest of your configuration, which may use the theme's variables ...

include ~/.config/themes/active/sway/theme.conf
exec sway-themectl start
```

Write the paths with `~` or `$HOME`. Before a switch, the tool copies `~/.config/sway` into a temporary home directory whose `active` already points at the new theme, and runs `sway -C` there. A path written out in full would make that check read the old theme. When a theme has a `[sway]` table and no file under `~/.config/sway` mentions `themes/active/`, `apply` warns that sway will not follow the theme.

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

A theme can also name the package that provides each requirement, per package repository, and `packages` prints the ones this machine misses, one to a line, ready for your package manager:

```sh
sudo pacman -S --needed $(sway-themectl packages dawn arch)
```

Name the repository as the theme does (`arch`, `aur`, `debian`, and so on), or name none and the tool reads `/etc/os-release`. A requirement that the named repositories do not carry is told on standard error, with the repositories that do.

Hook the set into sway with `sway-themectl setup dawn --no-apply`, or add the lines by hand. `setup` asks whether to turn on dawn's one offer, a key for `pick`. Then build the theme, see what a switch would do, and do it:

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
sway-themectl uninstall --dry-run
sway-themectl uninstall
```

Then remove the include lines from your sway configuration, if you added them by hand. The file that `setup` wrote is gone with the rest.
