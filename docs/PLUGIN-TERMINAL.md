# Terminal Panel plugin

A real terminal at the bottom of the RAAM window. It also shows how RAAM plugins work.

## Install

1. `sudo apt install gir1.2-vte-2.91`
2. Download [`terminal_panel.py`](../contrib/terminal_panel.py).
3. In RAAM: **Tools → Manage plugins → Install from file**, then choose the file.
4. Reopen RAAM and press **Ctrl+Shift+F12** (or use the **View** menu).

A plugin runs with your account's permissions. Install only files you trust.

## Use

- Ctrl+Shift+F12 opens and closes it. Closing ends the shell; nothing keeps running.
- An online branch view has no local folder, so the terminal stays where it is.
- It follows the folder you open. If a command or unfinished input is present, a button appears instead.
- GitHub: it follows only repositories saved offline. Google Drive has no local folder.
- Copy and paste: Ctrl+Shift+C and Ctrl+Shift+V.

## Update or remove

**Tools → Manage plugins → Remove**, reopen RAAM, then install the new file.

## Write a panel plugin

```python
from gi.repository import Gtk

PLUGIN = {"id": "hello_panel", "name": "Hello", "description": "Example"}


def register(api):
    api.add_panel("Hello", lambda window: Gtk.Label(label="Hello"), "F6")
```

`PLUGIN` must be a plain literal. The widget may define `follow(path)`, `busy()`, `close()` and `focus_panel()`.
