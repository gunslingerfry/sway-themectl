# sway-themectl

sway-themectl switches a sway desktop from one theme to another. A theme is a directory with a small manifest. The manifest says which files to link or copy into your home directory, which programs to run, which GTK settings to change, and which files your sway configuration includes. A switch points one symlink, `~/.config/themes/active`, at the new theme and puts each file in place.

It is one Python script that needs nothing outside the standard library. It backs up what it replaces, never edits your sway configuration, never runs anything as root, and can take itself off again with `rollback`.

## Quick start

From a clone of this repository:

```sh
install -Dm755 bin/sway-themectl ~/.local/bin/sway-themectl
mkdir -p ~/.config/themes && cp -r examples/starter ~/.config/themes/   # a small example set

sway-themectl list                 # starter/dawn and starter/dusk
sway-themectl check dawn           # what the theme needs, and what this machine has
sway-themectl setup dawn           # hook it into sway from a file of the tool's own, and switch to it
sway-themectl apply dusk           # switch to another
sway-themectl uninstall            # take everything off again
```

It needs Linux, Python 3.11 or newer, and sway. It comes with no themes but that example set; [lcars](https://gitlab.com/slop-machine/sway-themectl/lcars) is a full one. For a set that names its packages, `sway-themectl packages <theme>` prints what to install.

## Documentation

- [Getting started](docs/getting-started.md): requirements, installation, hooking a theme into your configuration, and a worked example.
- [Commands](docs/commands.md): every command and its options.
- [Writing a theme](docs/writing-a-theme.md): the manifest, tokens and templates, inheritance, the overlay, and requirements.
- [How it works](docs/how-it-works.md): what it does and does not do, where it keeps things, what apply and rollback change, and the login screen.
- [Development](docs/development.md): running the tests.

## Where it lives

The home of this project is <https://gitlab.com/slop-machine/sway-themectl/sway-themectl>. A copy anywhere else, such as on GitHub, is a mirror: please open issues and merge requests on GitLab.

## Contributing

Merge requests are welcome on GitLab. If you have made a theme set and want a link to it here, create an issue.

## License

MIT. See `LICENSE`.
