# sway-themectl

sway-themectl switches a sway desktop from one theme to another. A theme is a directory with a small manifest. The manifest says which files to link or copy into your home directory, which programs to run, which GTK settings to change, and which files your sway configuration includes. A switch points one symlink, `~/.config/themes/active`, at the new theme and puts each file in place.

It is one Python script that needs nothing outside the standard library. It backs up what it replaces, never edits your sway configuration, never runs anything as root, and can take itself off again with `rollback`.

## Quick start

```sh
install -Dm755 bin/sway-themectl ~/.local/bin/sway-themectl

sway-themectl list                 # themes live in ~/.config/themes/<set>/<theme>
sway-themectl check <theme>        # what the theme needs, and what this machine has
sway-themectl packages <theme>     # the packages that provide what is missing
sway-themectl include <theme>      # hook it into sway from a file of the tool's own
sway-themectl apply <theme>        # switch to it
sway-themectl rollback             # take everything off again
```

It needs Linux, Python 3.11 or newer, and sway. It does not come with themes: `examples/starter` is a small set to learn from, and [lcars](https://gitlab.com/slop-machine/sway-themectl/lcars) is a full one.

## Documentation

- [Getting started](docs/getting-started.md): requirements, installation, hooking a theme into your configuration, and a worked example.
- [Commands](docs/commands.md): every command and its options.
- [Writing a theme](docs/writing-a-theme.md): the manifest, tokens and templates, inheritance, the overlay, and requirements.
- [How it works](docs/how-it-works.md): what it does and does not do, where it keeps things, what apply and rollback change, and the login screen.
- [Development](docs/development.md): running the tests.

## Where it lives

The home of this project is <https://gitlab.com/slop-machine/sway-themectl/sway-themectl>. A copy anywhere else, such as on GitHub, is a mirror: please open issues and merge requests on GitLab.

## License

MIT. See `LICENSE`.
