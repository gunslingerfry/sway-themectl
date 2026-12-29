# How it works

What the tool does and does not do, where it keeps things, what an apply and a rollback change, and the login screen.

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

- It does not edit your sway configuration. You add two include lines and a start line once, by hand, or `sway-themectl setup` writes a file of its own that your configuration already takes in. See [The theme's sway file](#the-themes-sway-file).
- It does not install packages. A theme lists the programs it needs, and the tool tells you which are missing and, where the theme says, which packages provide them.
- It never runs anything as root. For the login screen it prints the commands, and you run them.
- It does not come with themes. `examples/starter` is a small example set to learn from.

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
    offers.json                    the offers that are on in the theme's sway file, with their lines
    warned.json                    the warnings `start` has shown in this login
    lock                           keeps two runs from overlapping
    view/<set>/<theme>/            merged views (see [Inheritance and the overlay](writing-a-theme.md#inheritance-and-the-overlay))
    process-logs/<name>.log        the output of each theme process
```

**Theme sets.** Every directory in `~/.config/themes` other than `active` is a theme set. A set holds theme directories and one `templates/` directory. Keep each set in its own git repository, and put `generated/` in its `.gitignore`.

**Theme names.** A theme's full name is `<set>/<theme>`. You can use the bare theme name when no other set has a theme of that name. When two sets do, the tool stops and lists the full names to choose from.

**active.** `~/.config/themes/active` points at the active theme's directory. For a theme that inherits, or has an overlay, it points at the theme's merged view instead. It stays at this path because your configuration files include paths under it.

**The overlay.** `~/.config/sway-themectl/` holds your own changes, so you never need to edit a theme set to make it yours. See [Inheritance and the overlay](writing-a-theme.md#inheritance-and-the-overlay).

**State.** The tool keeps its ledger, journal, lock, views, and process logs in `~/.local/state/sway-themectl/`.

These paths are fixed. The tool does not read `XDG_CONFIG_HOME` or `XDG_STATE_HOME`, because your configuration refers to `~/.config/themes/active` by name.

## What apply does

`apply <theme>` works in this order:

1. **Preflight.** It checks the hard requirements and builds the theme. It checks that every source file exists, that each `[[copy]]` source is a file, and that nothing on the way to a destination is a file where a directory has to be. It checks that the theme's view holds nothing the overlay cannot take (see [Inheritance and the overlay](writing-a-theme.md#inheritance-and-the-overlay)). Then it runs `sway -C` against a temporary copy of your sway configuration whose `active` already points at the new theme. sway exits with status 0 for some errors in included files, so any `[ERROR]` line also fails the check. When `~/.config/sway/config` does not exist, or `sway` is not on your `PATH`, the check is skipped with a warning. If anything fails here, nothing outside the theme's `generated/` has changed.
2. **link** first renames aside what each `[[aside]]` names, if it is there, and puts back what an earlier theme's `[[aside]]` moved that this theme does not name. Then it puts each `[[link]]` in place. A link that an earlier apply made, and that the new theme does not declare, is removed if it still points where the tool pointed it. If that link had replaced something of yours, your original is renamed back from `<dest>.bak` at once, and the ledger forgets the destination.
3. **copy** puts each `[[copy]]` in place. A copy that the new theme does not declare stays where it is until `rollback`.
4. **sway** rewrites [the theme's sway file](#the-themes-sway-file) for the new theme, if there is one, and prints the bars it hides and each offer, on or off. Then it points `active` at the new theme and runs `swaymsg reload`. The reload happens only when `SWAYSOCK` is set, which it is inside sway, and `--no-reload` was not given.
5. **processes** stops the old theme's processes that the new theme does not declare, or declares with a different `start` command. Then it starts the new theme's processes that are not running, except one held back by an offer that is off, and waits up to 3 seconds for each one to come alive.
6. **gsettings** sets each key. Without `gsettings` on your `PATH`, the step is skipped, and the apply says so in one line. A theme that declares a requirement named `gsettings` uses that requirement's check instead.
7. **system** prints the login screen commands. It runs only with `--system`.

Last, it runs `reload` for each process that was running already and was left running, and prints each other bar sway shows (see below).

If a step fails after `active` has moved, the tool points `active` back at the old theme, reloads sway, and restores the old theme's processes. The files it already linked or copied stay, and the message tells you to apply the old theme again to rewrite them. Ctrl-C does the same, and the exit status is 130.

### What apply backs up

Before apply puts something at a destination, it asks the ledger whether the tool wrote what is there now.

- **Nothing is there.** The ledger records the destination as `absent`.
- **Something the tool did not write is there**, whether a file, a directory, or a symlink. The tool renames it to `<dest>.bak`, beside it, and the ledger records that name. If `<dest>.bak` already exists, it is never overwritten: the tool adds another `.bak`, as in `<dest>.bak.bak`, until the name is free. Nothing of yours is ever deleted to make room.
- **What the tool wrote is there, unchanged.** It is replaced, and nothing is saved.
- **Something else is where the tool wrote.** A copy has changed since, a link points somewhere else, or a file or a symlink has taken the place of what the tool wrote. It is replaced with a one-line notice, and nothing is saved. To keep a change of your own, put it in the overlay. A directory there is the exception: the tool never deletes a directory, so it renames it aside to the first free backup name and says so. That directory is your later work, not the original, so rollback leaves it where it was put.

The ledger records, once for each destination, either `absent` or the name the original was renamed to, and never changes it, so the first original is the one rollback puts back. The one exception is a link that a later theme drops: its original goes back at once, as described in [What apply does](#what-apply-does), and the ledger forgets that destination. The ledger also lists the directories the tool creates to hold destinations.

Before the gsettings step first changes a key, the ledger records the key's old value, from `gsettings get`. This also happens once.

The tool saves the ledger before each change it makes. So if an apply is killed part way, with `kill` for example, the ledger still knows everything that apply wrote, and the next apply or `rollback` treats it as the tool's.

## The theme's sway file

`setup` writes `~/.config/sway/config.d/zz-sway-themectl.conf`. It is the tool's own, so there is nothing to back up: undoing it is deleting it. It holds, in order:

1. A header that says what it is.
2. An `include` line for each `[sway]` file of the theme, through `active`. The `fx` file is included only when `sway --version` says swayfx.
3. The line that starts the theme's programs.
4. For a theme with `[frame] bar = true`, `bar <id> mode invisible` for each bar sway reports. Without a running sway, these lines stay as they were.
5. A block per offer, from its `# --- <name>:` line to the next: what it does, then its lines, commented out. An offer with a process also gets `#set $sway_themectl_<name> on`, which only records the choice. An offer with a bus name gets a comment for each D-Bus service file here that claims the name, with the `systemctl --user mask --now <unit>` line that stops it. The tool never runs that line.

An offer is on when a line of its block is not a comment. A rewrite keeps an offer that is on as you left it, and writes one that is off fresh. `offers.json` keeps the ones that are on, so that an offer one theme lacks comes back with a theme that has it. A line outside the blocks that the tool does not write stops the rewrite until `setup --force` drops it. A process an offer names runs only while the offer is on; without this file every process runs, as before. `generated/theme.json` says which offers are on. The file that `include` wrote before 0.3.0, `config.d/sway-themectl.conf`, is removed when `setup` writes this one, if it is still as written.

Another bar is a layer surface on the top or bottom layer that the theme's `[frame] surfaces` do not name, along a screen edge: at least half the edge long, at most 15% of the screen thick, and touching it, or lying against the theme's own bar there, which pushes a second bar inwards. For a theme that draws its own bar, `apply` names each one, and `start` shows a `swaynag` warning for it, a few seconds after it starts the processes and again some twenty seconds later, once per login. `start` also warns when a program other than the offer's process owns the bus name of an offer that is on. Nothing is stopped. sway tells the tool of these surfaces only when it is swayfx; stock sway does not list them. Where the list names no bar, the tool asks the theme itself, if its `[frame]` has a `taken` command: that prints a JSON list of `{"screen", "width", "height"}`, the pixels of each screen's width and height that programs other than the theme have reserved. Anything of 1 px or more is told as a bar that takes that much, without a name. A theme's frame can measure this on any sway, by comparing what a surface that reserves nothing is given with the screen less what the frame itself reserves. The command is not asked while a `swaynag` of the session is up, since that reserves space too: `apply` then says that it did not look, and a look after `start` is skipped. When the command gives no answer, as from a frame that is still starting, it is asked again for a few seconds.

## Rollback

`sway-themectl rollback` takes the tool off:

1. It stops the active theme's processes.
2. It removes each link and copied file in the ledger, and the theme's sway file, but only where it is still what the tool wrote (the sway file may also hold the offers you turned on): a link that still points where the tool pointed it, or a file whose content still matches. Anything else stays in place, and the tool says so.
3. It removes the directories it created to hold destinations, if they are now empty.
4. For each destination whose original the ledger recorded, and each thing an `[[aside]]` moved, it renames the backup back to `<dest>`. If something is still at `<dest>`, the backup stays where it is, and the tool says so.
5. It sets each recorded gsettings key back to its old value. If that fails, it prints the command to run by hand.
6. It removes `~/.config/themes/active` and the merged views, and clears the ledger. Files that others put in a view go to the overlay first, as described in [Inheritance and the overlay](writing-a-theme.md#inheritance-and-the-overlay).

It asks before it starts, unless you give `--yes`. With `--dry-run`, it prints each step and writes nothing.

Last, it prints the root commands that undo the login screen step, if that step was applied, without running them. It also reminds you that your sway configuration may still include files under `~/.config/themes/active/`. Remove those lines, or apply a theme again.

Rollback does not start the programs that ran before the first apply. It leaves your theme sets, your overlay, the `generated/` directories, the journal, and the process logs in place. The only change it makes to the overlay is to add the files it moves out of the views. After a rollback, the next apply starts a fresh ledger.

A `.bak` that was already beside a destination before the tool first wrote there is not the tool's. Rollback leaves it untouched and puts the original back from the longer name it was given.

## The login screen

A theme can set the SDDM login screen theme with `[system] sddm_theme = "<name>"`. If the theme has a directory `sddm/<name>/`, that is an SDDM theme it ships. The tool never runs anything as root. `apply --system` prints the commands, and you run them:

```sh
sudo rm -f /usr/share/sddm/themes/<name>/<file>...
sudo cp -rTL <theme directory>/sddm/<name> /usr/share/sddm/themes/<name>
printf '[Theme]\nCurrent=%s\n' <name> | sudo tee /etc/sddm.conf.d/zz-sway-themectl.conf >/dev/null
```

The copy command appears only when the theme ships the directory, `/usr/share/sddm/themes/<name>` did not exist when `apply --system` first printed it, and the copy there is missing or differs from what the theme ships now. The copy does not follow a switch between themes that share the name, such as a theme and its variants, or a rebuild after a token change, so run the command again then. The copy adds and replaces files and removes none, so after a switch the last theme's own files, such as a font, would stay. The ledger lists the files each printed copy command puts there, with their checksums, and the first command removes those that the theme does not ship. It appears only when there are any. A file that no such command put there, such as a `theme.conf.user` of yours, or that has changed since, is never named. Files left over from before the ledger kept this list are not known to be the tool's, so they stay; the command that `rollback` prints removes the whole directory. A login screen theme the system already has is never copied over, since that would mix two themes' files with no way back. The apply warns instead: give the theme's login screen a name of its own. The last command appears only when SDDM would use a different theme now. SDDM reads `/etc/sddm.conf`, then `/etc/sddm.conf.d/*.conf` in name order, and the last `Current=` in a `[Theme]` section wins. The tool works out the theme SDDM will use in the same way. Without `--system`, `apply` says when any of them is due, and `status` shows it and why.

`rollback` prints `sudo rm -f /etc/sddm.conf.d/zz-sway-themectl.conf` when that file exists. It also prints `sudo rm -r /usr/share/sddm/themes/<name>` for a theme directory that did not exist when `apply --system` first printed its copy command.

## Environment

- `HOME` is where everything lives: the tool finds `~/.config/themes`, `~/.config/sway-themectl`, and `~/.local/state/sway-themectl` under it, and ignores `XDG_CONFIG_HOME` and `XDG_STATE_HOME`.
- `SWAY_THEMECTL_MENU` is the menu command for `pick`, split like a shell command line. The default is `rofi -dmenu -p Theme`.
- `SWAY_THEMECTL_SYSTEM_ROOT` is the directory the tool treats as `/` when it reads `/etc/sddm.conf`, `/etc/sddm.conf.d/`, and `/usr/share/sddm/themes/`. The default is `/`. The tests use it.
- `SWAYSOCK` is set by sway. Without it, `apply` does not reload sway, and nothing asks sway about its bars.
- `XDG_DATA_HOME` is where the tool looks for your own D-Bus service files, under `dbus-1/services`. The default is `~/.local/share`.
- `SWAY_THEMECTL_CHECK_DELAYS` replaces the seconds `start` waits before its two looks for other bars, as in `3,20`. The tests use it.
- `THEME_DIR` is set by the tool for the commands a theme runs.
