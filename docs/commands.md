# Commands

Every command, its options, and its exit status.

```
sway-themectl list
sway-themectl current
sway-themectl status
sway-themectl check <theme>
sway-themectl packages <theme> [<repository>...] [--all]
sway-themectl setup [<theme>] [--yes] [--on NAME]... [--off NAME]... [--no-questions] [--no-apply] [--dry-run] [--force]
sway-themectl setup --remove [--dry-run]
sway-themectl include ...
sway-themectl apply <theme> [--only STEPS] [--system] [--dry-run] [--no-reload]
sway-themectl start
sway-themectl stop
sway-themectl rollback [--dry-run] [--yes]
sway-themectl uninstall [--dry-run] [--yes]
sway-themectl new <theme> [--from <theme>]
sway-themectl build <theme>
sway-themectl pick
sway-themectl --version
```

`<theme>` is a bare theme name or `<set>/<theme>`.

On a machine with no `~/.config/themes` yet, the first command you run makes that empty directory and says so, so that there is a place to put your first theme set. A dry run does not.

- `list` prints every theme as `<set>/<theme>`. A `*` marks the active one.
- `current` prints the active theme as `<set>/<theme>`, or `none`.
- `status` shows the active theme and its parent, whether each of its processes is running, its requirements as `check` prints them, the entries the last apply skipped, the copied files that are missing or changed since the tool wrote them ("ledger drift"), and whether the login screen step is pending: SDDM would use another theme, or its copy of this one is missing, is out of date, or has files of an earlier copy that this theme does not ship.
- `check <theme>` prints one line per requirement: its kind, its name, `found` or `missing`, and what follows from that. It changes nothing of yours. It exits with status 1 when a hard requirement is missing.
- `packages <theme>` prints the packages that provide what the theme misses on this machine, one to a line and nothing else, so the output can go straight to a package manager. Each `<repository>` is a name the theme's manifest uses; several are tried in order, and the first that has a requirement's package wins, as in `packages <theme> arch aur`. With none named, the tool takes the `ID` of `/etc/os-release` and then the words of its `ID_LIKE`. A missing requirement with no package in those repositories gets a line on standard error that names the repositories that do have it. `--all` lists the packages for every requirement, present or not.
- `setup [<theme>]` writes the theme's sway file, `~/.config/sway/config.d/zz-sway-themectl.conf`, then applies the theme. The default theme is the active one. It reads your sway configuration and never writes to it. See [The theme's sway file](how-it-works.md#the-themes-sway-file).
  - On a terminal, it asks about each offer that is off. The answer is no unless you type `y`. It asks nothing with `--no-questions`, without a terminal, or in a dry run.
  - `--yes` turns every offer on. `--on NAME` and `--off NAME` turn one on or off without asking. A name the theme does not offer is an error.
  - `--no-apply` writes the file and does not apply the theme.
  - `--dry-run` prints the file and what would happen, and writes nothing.
  - `--force` writes the file even when your configuration does not seem to include the directory, which the tool can only tell for plain paths and file-name patterns, when it already names a file under `active`, or when the include file of an older release has changed. It also drops lines of the file that the tool does not write.
  - `--remove` deletes the file, and the include file of an older release, where each is still the tool's.
- `include` is `setup` as it was before 0.3: it writes the file, asks nothing, and applies nothing.
- `apply <theme>` switches to the theme. See [What apply does](how-it-works.md#what-apply-does).
  - `--only STEPS` runs only the named steps, given as a comma list of `link`, `copy`, `sway`, `processes`, `gsettings`, and `system`. It is meant for repairs. For example, `--only copy` puts the copies in place and leaves `active` alone.
  - `--system` also prints the root commands for the login screen.
  - `--dry-run` prints what would happen and writes nothing. The `sway -C` check reads the theme's `generated/` as it is now, so for a theme you have never built, run `build` first. A dry run that sway rejects for that reason says so.
  - `--no-reload` skips `swaymsg reload`.
- `start` starts the active theme's processes that are not running, except one held back by an offer that is off. `stop` stops the ones that are. You can run either one again safely. With the tool's sway file, `start` also warns of another bar beside the theme's, and of a bus name taken; see [The theme's sway file](how-it-works.md#the-themes-sway-file).
- `rollback` takes the tool off. See [Rollback](how-it-works.md#rollback).
- `uninstall` runs `rollback`, then `setup --remove`.
- `new <theme>` creates a small skeleton theme. Name it as `<set>/<theme>` unless there is only one set. With `--from <theme>`, it copies an existing theme's own directory instead, and renames it. With `--from` and a bare name, the new theme goes into the same set as the one it copies.
- `build <theme>` renders the set's templates with the theme's tokens into `<theme>/generated/`, and runs the build hooks. `apply` builds by itself, so you need this only to look at the result first.
- `--version` prints the tool's name and version, such as `sway-themectl 0.3.0`.
- `pick` shows the themes in a menu and applies the one you choose. The menu is `rofi -dmenu -p Theme`, unless `SWAY_THEMECTL_MENU` names another command. The menu command reads the theme names on its standard input and prints the choice. You can bind it to a key, for example `bindsym $mod+Shift+t exec sway-themectl pick`.

The exit status is 0 on success, 1 on an error, 2 on a usage error, and 130 when you interrupt it. An error's first line starts with `sway-themectl: error:`. A failed `apply` prints what it undid after that line, and a sway configuration that `sway -C` rejects prints sway's own messages.

`apply`, `pick`, `setup`, `include`, `rollback`, and `uninstall` take the lock in the state directory. A second run that starts while one is still going stops with an error, so a double-tapped key binding does no harm. Dry runs do not take the lock.
