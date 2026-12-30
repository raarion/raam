"""Terminal interaktif di bawah jendela RAAM (butuh gir1.2-vte-2.91). Ctrl+Shift+F12 untuk buka/tutup."""
import os
import shlex
import signal
from pathlib import Path

from gi.repository import Gdk, GLib, Gtk, Pango

PLUGIN = {"id": "terminal_panel", "name": "Terminal Panel",
          "description": "Terminal di bawah jendela / Bottom terminal (Ctrl+Shift+F12)"}

CSS = b"""
.raam-term { background: #1d1216; border-top: 2px solid #a80f37; }
.raam-term label { color: #f3dfe4; }
.raam-term .term-head { padding: 4px 10px; }
.raam-term .term-note { color: #c9a3ad; }
"""


def T(indonesia, english):
    from raam.i18n import lang
    return english if lang == "en" else indonesia


def target(path):
    """(folder untuk shell atau None, catatan) bagi path yang sedang dibuka."""
    from raam.core import git
    from raam.core.online import DRIVE_ROOT, ROOT, is_drive, is_online
    text = str(path)
    if not is_online(text):
        return text, ""
    if is_drive(text):
        inside = text[len(DRIVE_ROOT):].strip("/")
        return None, T("Drive tidak punya folder lokal. Pakai rclone: ", "Drive has no local folder. Use rclone: ") + \
            f"rclone lsf {shlex.quote('gdrive:' + inside)}"
    if "@" in "/".join(text[len(ROOT):].strip("/").split("/")[:2]):
        return None, T("Branch online tidak punya folder lokal.", "An online branch has no local folder.")
    local = git.WORKSPACE / text[len(ROOT):].strip("/")
    if local.is_dir() and git.find_repo(local):
        return str(local), T("Salinan offline, bukan tampilan online", "Offline copy, not the online view")
    return None, T("Repo online. Simpan offline dulu agar terminal bisa masuk.",
                   "Online repository. Save it offline so the terminal can enter it.")


class TerminalPanel(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window, self.pid, self.wanted, self.typed = window, None, None, False
        self.get_style_context().add_class("raam-term")
        self.set_size_request(-1, 120)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        head = Gtk.Box(spacing=10)
        head.get_style_context().add_class("term-head")
        head.pack_start(Gtk.Label(label="Terminal"), False, False, 0)
        self.note = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, selectable=True)
        self.note.get_style_context().add_class("term-note")
        self.note.set_can_focus(False)
        head.pack_start(self.note, True, True, 0)
        self.jump = Gtk.Button(label=T("Pindah ke folder ini", "Go to this folder"), no_show_all=True)
        self.jump.connect("clicked", lambda *_: self._cd(force=True))
        head.pack_start(self.jump, False, False, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        close.set_tooltip_text(T("Tutup (Ctrl+Shift+F12)", "Close (Ctrl+Shift+F12)"))
        close.connect("clicked", lambda *_: window.toggle_panel(window.panel_info))
        head.pack_start(close, False, False, 0)
        self.pack_start(head, False, False, 0)
        try:
            import gi
            gi.require_version("Vte", "2.91")
            from gi.repository import Vte
        except (ValueError, ImportError):
            self.term = None
            self.note.set_text(T("Pasang dulu: ", "Install first: ") + "sudo apt install gir1.2-vte-2.91")
            return
        self.term = Vte.Terminal(scrollback_lines=5000)
        colors = []
        for code in ("#f3dfe4", "#1d1216", "#2b1d22", "#e5596f", "#7fbf7f", "#e0b35c", "#7aa2e3",
                     "#c586c0", "#63c2c2", "#d8c8cc", "#6e5a60", "#ff7a90", "#9fdf9f", "#ffd27a",
                     "#9cc0ff", "#e2a6dd", "#8ee0e0", "#ffffff"):
            color = Gdk.RGBA()
            color.parse(code)
            colors.append(color)
        self.term.set_colors(colors[0], colors[1], colors[2:])
        self.term.connect("commit", self._on_commit)
        self.term.connect("key-press-event", self._on_key)
        self.term.connect("child-exited", lambda *_: GLib.idle_add(self._exited))
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.term)
        self.pack_start(scroll, True, True, 0)
        start = target(window.current_path)[0] or str(Path.home())
        self.wanted = start
        shell = os.environ.get("SHELL") or "/bin/bash"
        self.term.spawn_async(Vte.PtyFlags.DEFAULT, start, [shell], None, GLib.SpawnFlags.DEFAULT,
                              None, None, -1, None, self._spawned)

    def _spawned(self, _term, pid, error, *_):
        if error or pid <= 0:
            self.note.set_text(str(error))
        elif self.term is None:  # ditutup sebelum shell sempat jalan
            os.killpg(pid, signal.SIGHUP)
        else:
            self.pid = pid

    def busy(self):
        if not self.pid or not self.term or not self.term.get_pty():
            return False
        try:
            return os.tcgetpgrp(self.term.get_pty().get_fd()) != self.pid
        except OSError:
            return False

    def _on_commit(self, _term, text, _size):
        self.typed = not text.endswith(("\r", "\n", "\x03", "\x15"))  # ada ketikan belum dijalankan

    def _on_key(self, _term, event):
        wanted = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK
        if event.state & wanted == wanted and Gdk.keyval_to_lower(event.keyval) in (Gdk.KEY_c, Gdk.KEY_v):
            if Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_c:
                self.term.copy_clipboard()
            else:
                self.term.paste_clipboard()
            return True
        return False

    def focus_panel(self):
        if self.term:
            self.term.grab_focus()
        return bool(self.term)

    def follow(self, path):
        folder, note = target(path)
        self.note.set_text(note or folder)
        if folder != self.wanted:
            self.wanted = folder
            self._cd()

    def _cd(self, force=False):
        if not self.wanted or not self.term:
            return
        unsafe = self.busy() or (self.typed and not force)
        self.jump.set_visible(unsafe)
        if unsafe or not self.pid:
            return  # jangan menyelipkan perintah ke program atau ketikan yang belum selesai
        clear = "\x15" if force else ""
        # spasi di depan: tidak masuk riwayat (HISTCONTROL=ignorespace)
        self.term.feed_child(f"{clear} cd -- {shlex.quote(self.wanted)}\n".encode())
        self.typed = False

    def _exited(self):
        if self.window.panel_widget is self:
            self.window.close_panel()
        return False

    def close(self):
        pid, self.pid, self.term = self.pid, None, None
        if pid:
            try:
                os.killpg(pid, signal.SIGHUP)
            except ProcessLookupError:
                pass


def register(api):
    api.add_panel("Terminal", TerminalPanel, "<Control><Shift>F12")
