
from ..i18n import tr
from gi.repository import Gdk, Gtk

from .theme import CSS, PALETTES, THEME_FILE


class AppearanceMixin:
    @staticmethod
    def _icon_fallback(button):
        image = button.get_image() if isinstance(button, Gtk.Button) else None
        if not image or image.get_storage_type() != Gtk.ImageType.ICON_NAME:
            return
        name = image.get_icon_name()[0]
        texts = {"raam-hidden-symbolic": tr('Tersembunyi'), "raam-panel-symbolic": "Panel",
                 "raam-theme-symbolic": tr('Tema')}
        if name in texts and not Gtk.IconTheme.get_default().lookup_icon(name, 16, 0):
            button.set_image(None)
            button.set_label(texts[name])

    def _apply_css(self):
        try:
            self.dark = THEME_FILE.read_text().strip() == "dark"
        except OSError:
            self.dark = bool(Gtk.Settings.get_default().props.gtk_application_prefer_dark_theme)
        self._css = Gtk.CssProvider()
        self._load_palette()
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self._css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def _load_palette(self):
        names = "bg side fg muted line hover accent soft card on_accent danger".split()
        colors = "".join(f"@define-color {n} {c};\n" for n, c in zip(names, PALETTES[self.dark].split()))
        self._css.load_from_data((colors + CSS).encode())

    def _toggle_theme(self, *_):
        self.dark = not self.dark
        self._load_palette()
        try:
            THEME_FILE.write_text("dark" if self.dark else "light")
        except OSError:
            pass
