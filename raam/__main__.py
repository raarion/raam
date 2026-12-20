"""Entry point: ``python -m raam`` — jalankan aplikasi GUI RAAM."""

import sys

from raam import __version__


def main() -> int:
    """Delegasi ke raam.app.main (Gtk.Application + shortcut §7.4)."""
    from raam.app import main as app_main

    return app_main()


if __name__ == "__main__":
    sys.exit(main())
