# Settings

`general-tools` reads settings from environment variables and env files, and persists user edits with the `settings` command. The command shape and file layout mirror the sibling repo [git-tools](https://github.com/davidyytan/git-tools).

## Where Settings Live

- `~/.general-tools/settings.env`
  Written by `general-tools settings`. Stores user-level overrides. Delete `~/.general-tools/` to reset all user settings from scratch. (A legacy `~/.config/general-tools/config.env` is migrated to this location automatically on first run.)
- `./general-tools.env`
  Optional repo-local env override file for the current working directory. Copy `general-tools.env.example` to get started.

Precedence, highest first:

1. Environment variables, e.g. `GENERAL_TOOLS_RECURSE=false general-tools ./docs`
2. `~/.general-tools/settings.env`
3. `./general-tools.env`

## Editing Settings

Bare `general-tools settings` opens an interactive picker:

```
❯ Select setting to edit:
  Extract media: true
  Recurse subfolders: true
  Console width offset: -2
› Done
```

Navigation follows the shared git-tools contract:

- Press **Esc** (or pick `← Back`) in any submenu to go up one level.
- The last row of the top-level menu is `Done`; when settings is entered from the main interactive menu it reads `← Back` instead, because leaving it returns to that menu.
- **Ctrl+C** exits the whole command.

You can also edit a single setting directly, which works without an interactive terminal when a value is passed:

```bash
general-tools settings extract-media false
general-tools settings recurse true
general-tools settings console-width-offset -2
```

## Available Settings

| Name | Environment variable | Default | Meaning |
|------|----------------------|---------|---------|
| `extract-media` | `GENERAL_TOOLS_EXTRACT_MEDIA` | `true` | Extract embedded images into a per-file media folder |
| `recurse` | `GENERAL_TOOLS_RECURSE` | `true` | Recurse into subfolders when converting a folder |
| `console-width-offset` | `GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET` | `-2` | Offset for console width to prevent border wrapping (Rich issue #7) |

Per-run flags override saved settings for that invocation only:

```bash
general-tools convert ./docs --no-media
general-tools convert ./docs --no-recurse
```
