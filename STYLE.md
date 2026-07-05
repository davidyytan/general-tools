# General-Tools Style Guide

The console conventions here mirror [git-tools](https://github.com/davidyytan/git-tools) exactly so the two CLIs feel identical. Shared rules live in `general_tools/converters/base.py`.

## Console Width

Auto-detect terminal width and apply configurable offset to prevent border wrapping on some terminals (Rich issue #7).

```python
# base.py
_auto_width = Console(force_terminal=True).width
_width_offset = settings.console_width_offset  # default: -2
console = Console(soft_wrap=True, force_terminal=True, width=_auto_width + _width_offset if _auto_width else None)

# cli.py
_typer_width = Console(force_terminal=True).width
_width_offset = settings.console_width_offset
typer.rich_utils.MAX_WIDTH = _typer_width + _width_offset if _typer_width else 80
```

- `force_terminal=True` ensures consistent TTY detection across interactive and non-interactive modes
- `soft_wrap=True` prevents trailing spaces from creating phantom lines
- `console_width_offset` (default: -2) fixes off-by-one terminal width issue
- Configurable via `GENERAL_TOOLS_CONSOLE_WIDTH_OFFSET` environment variable

## Panel Styling

All panels use consistent styling from `base.py`:

```python
STYLE_BORDER = "dim"
ALIGN_PANEL = "left"
```

## Message Styling

```python
STYLE_PRIMARY = "bold cyan"   # Primary info, paths, counts
STYLE_SUCCESS = "bold cyan"   # Success messages (✓)
STYLE_WARNING = "yellow"      # Warnings
STYLE_ERROR = "red"           # Errors
STYLE_DIM = "dim"             # Secondary info, metadata
```

## Spacing Rules

**Core principle:** Elements print only themselves. Blank lines separate different element types, not consecutive elements of the same type.

### Element Spacing

- Elements (panels, display functions) print only their content
- Elements do NOT add `console.print()` before or after
- Text helpers (`info`, `success`, `warning`, `error`) print only their message
- Consecutive panels stack directly with NO blank lines between them

```python
# Panel elements - no spacing
def print_panel(content):
    console.print(Panel(content))  # ✅ Just the panel, no blank lines

# Text helpers - no spacing
def info(message):
    console.print(f"• {message}")  # ✅ Just the message, no blank lines
```

### Workflow Responsibility

Workflow adds blank lines only when transitioning between element types:

```python
# Prompt → Panel: add blank line
user_input = prompt_text("Enter value")
console.print()                  # Blank line before panels
print_panel("First panel")       # Panel prints itself only
print_panel("Second panel")      # NO blank line between panels
console.print()                  # Blank line after panels
# Panel → Prompt: add blank line
next_input = prompt_text("Next value")
```

### Special Elements

Progress bars and success messages are special elements with specific spacing rules:

```python
# Progress bar - blank line before; transient=True so it disappears when done
info(f"Files:   {len(files)}")
console.print()                          # Blank line before progress
with Progress(..., transient=True) as progress:
    ...
# No console.print() after - progress disappears, next element appears in its place

# Success message - blank line before
console.print()                          # Blank line before success
success(f"Wrote {output_path}")
```

### Transition Summary

| From | To | Spacing |
|------|----|---------|
| Questionary | Panel | `console.print()` |
| Panel | Panel | None |
| Panel | Questionary | `console.print()` |
| Text | Panel | `console.print()` |
| Panel | Text | `console.print()` |
| Questionary | Text | `console.print()` |
| Text | Questionary | `console.print()` |
| Text | Progress | `console.print()` |
| Progress | Panel | None (progress disappears) |
| Panel | Success | `console.print()` |

## Interactive vs Non-Interactive

- `general-tools` (no command) → Interactive mode via menu
- `general-tools convert <path>` → Non-interactive, uses defaults
- `general-tools convert <path> --no-media` → Non-interactive, overrides specific defaults
- `general-tools <path>` → Bare-path shortcut, routed to `convert`

Pass `interactive=True` when invoking commands from the main menu.

### CLI Output Spacing

In CLI (non-interactive) mode, add a leading blank line before output to separate from the command:

```python
# CLI command - add blank line before first output
console.print()                          # Separates command from output
info(f"Source:  {src}")
info(f"Output:  {out_base}")
...
```

Interactive mode (via menu) does not need this leading blank line since prompts already provide visual separation.

## Menu Navigation

Settings menus follow the shared git-tools navigation contract:

- Every submenu prompt is asked through `_ask_with_back`, which binds **Esc** to return one menu level (the prompt resolves to `None`, treated like "← Back"). **Ctrl+C** still exits the whole command.
- Every submenu offers an explicit `← Back` row (`_back_choice()`) as its last choice.
- The top-level settings menu ends with a `Done` row. When settings is entered as a detour from the main interactive menu, the label becomes `← Back` (`done_label="← Back"`) because leaving it returns to the menu rather than exiting.
- After the settings detour, the caller runs `reload_settings()` so content commands in the same process pick up the edits.
- `general-tools settings <name> [value]` edits one setting directly; with a `value` it works without a terminal, without one it opens just that setting's prompt.

## Console Flow Reference

### convert - CLI Single File Path
```
$ general-tools convert report.docx
                                    <- CLI leading blank line
• Source:  /path/report.docx        <- Text (info)
• Output:  /path/report-md-1a2b3c4d
                                    <- Text → Success
✓ Wrote /path/report-md-1a2b3c4d/report-docx.md
┌─ Conversion Summary ─────────────┐
│ • report-docx.md (+3 media)      │
│                                  │
│ Converted: 1   Media: 3          │
│ Output: /path/report-md-1a2b3c4d │
└──────────────────────────────────┘
                                    <- Panel → Success
✓ Conversion complete.
```

### convert - CLI Folder Path
```
$ general-tools convert ./docs
                                    <- CLI leading blank line
• Source:  /path/docs               <- Text (info)
• Output:  /path/docs-md-1a2b3c4d
• Files:   12
                                    <- Text → Progress
⠋ Converting deck.pptx ━━━━━ 5/12   <- Progress (transient, disappears)
┌─ Conversion Summary ─────────────┐
│ ...                              │
└──────────────────────────────────┘
                                    <- Panel → Success
✓ Conversion complete.
```

### convert - Interactive Path
```
❯ Select command: convert           <- Questionary (main menu)
❯ Path to a file or folder to convert: ./docs
                                    <- Questionary → Text
• Source:  /path/docs
• Output:  /path/docs-md-1a2b3c4d
• Files:   12
                                    <- Text → Progress
⠋ Converting deck.pptx ━━━━━ 5/12   <- Progress (transient, disappears)
┌─ Conversion Summary ─────────────┐
│ ...                              │
└──────────────────────────────────┘
                                    <- Panel → Success
✓ Conversion complete.
```

### settings - Interactive Settings
```
❯ Select setting to edit:           <- Questionary (select)
  Extract media: true
  Recurse subfolders: true
  Console width offset: -2
› Done
❯ Extract media                     <- User selects extract media
❯ Extract media (current: true, default: true):
  Yes
  No
  ← Back                            <- Esc also goes back
                                    <- Questionary → Success
✓ Extract media set to false
                                    <- Success → Questionary
❯ Select setting to edit:           <- Next iteration
  ...
› Done
```
