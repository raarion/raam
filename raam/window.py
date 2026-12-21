"""MainWindow RAAM: HeaderBar + Gtk.Stack (dashboard <-> storage <-> editor).

Semua aksi didefinisikan sebagai Gio action `win.*` sehingga bisa dipicu
keyboard accel (§7.4), context menu, dan smoke test secara terprogram.
"""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from raam.context import AppContext
from raam.core.errors import RaamError
from raam.core.toolcheck import ToolInfo, check_rclone, check_tools
from raam.dialogs.drive_dialogs import CopyToDialog, SetupRemoteDialog, SyncDialog
from raam.dialogs.github_dialogs import (
    BranchDialog,
    CloneDialog,
    CommitDialog,
    CreateRepoDialog,
    PRDialog,
)
from raam.dialogs.manage_token_dialog import ManageTokenDialog
from raam.models.file_entry import FileEntry
from raam.providers.gdrive import GDriveProvider
from raam.providers.github import GithubProvider
from raam.providers.local import LocalProvider
from raam.ui.dashboard import Dashboard
from raam.ui.popover_menu import ContextMenuController
from raam.ui.storage_page import StoragePage


class MainWindow(Gtk.ApplicationWindow):
    """Jendela utama; bisa dibangun tanpa Gtk.Application (untuk smoke test)."""

    def __init__(self, ctx: AppContext, application=None, **kwargs) -> None:  # type: ignore[no-untyped-def]
        if application is not None:
            kwargs["application"] = application
        super().__init__(**kwargs)
        self._ctx = ctx
        self.set_title("RAAM")
        self._install_actions()

        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.set_title("RAAM")
        self._subtitle = Gtk.Label(label="Dashboard")
        header.set_custom_title(self._subtitle)

        self._btn_back = Gtk.Button.new_from_icon_name("go-previous-symbolic", Gtk.IconSize.MENU)
        self._btn_back.set_tooltip_text("Kembali ke dashboard")
        self._btn_back.set_no_show_all(True)
        self._btn_back.connect("clicked", lambda _b: self.show_dashboard())
        header.pack_start(self._btn_back)

        self._btn_hidden = Gtk.ToggleButton(label="Hidden")
        self._btn_hidden.set_tooltip_text("Tampilkan/sembunyikan berkas tersembunyi (Ctrl+H)")
        self._btn_hidden.set_active(ctx.settings.show_hidden)
        self._btn_hidden.connect("toggled", lambda _b: self.toggle_hidden())
        header.pack_start(self._btn_hidden)

        self._btn_refresh = Gtk.Button.new_from_icon_name(
            "view-refresh-symbolic", Gtk.IconSize.MENU
        )
        self._btn_refresh.set_tooltip_text("Refresh (Ctrl+R)")
        self._btn_refresh.connect("clicked", lambda _b: self.refresh_current())
        header.pack_start(self._btn_refresh)

        self._btn_icon = Gtk.RadioButton(label="Ikon")
        self._btn_icon.set_tooltip_text("Tampilan ikon (Ctrl+1)")
        self._btn_list = Gtk.RadioButton(group=self._btn_icon, label="Daftar")
        self._btn_list.set_tooltip_text("Tampilan daftar (Ctrl+2)")
        self._btn_icon.connect("toggled", self._on_view_toggled)
        header.pack_end(self._btn_list)
        header.pack_end(self._btn_icon)

        menu_btn = Gtk.MenuButton()
        menu_btn.set_tooltip_text("Tentang RAAM")
        popover = Gtk.Popover()
        popover.set_transitions_enabled(False)  # hindari Gtk-CRITICAL gtk_render_frame_gap
        about = Gtk.Button(label="Tentang RAAM")
        about.set_relief(Gtk.ReliefStyle.NONE)
        about.connect("clicked", self._on_about)
        popover.add(about)
        popover.show_all()
        menu_btn.set_popover(popover)
        header.pack_end(menu_btn)

        self._btn_github = Gtk.MenuButton(label="GitHub")
        self._btn_github.set_tooltip_text("Menu GitHub: token, repo, clone, commit, branch, PR")
        self._github_popover = self._build_github_popover()
        self._btn_github.set_popover(self._github_popover)
        header.pack_end(self._btn_github)

        self._btn_drive = Gtk.MenuButton(label="Drive")
        self._btn_drive.set_tooltip_text("Menu Drive: setup remote rclone, Sinkron antrean draft")
        self._drive_popover = self._build_drive_popover()
        self._btn_drive.set_popover(self._drive_popover)
        header.pack_end(self._btn_drive)

        self.set_titlebar(header)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(200)  # peralihan halaman ≤300ms (§4)
        self.add(self._stack)

        self._pages: dict[str, StoragePage] = {}
        self._dashboard = Dashboard(ctx, self.open_storage)
        self._stack.add_named(self._dashboard, "dashboard")
        self._editor_page: Gtk.Box | None = None

        self._menu = ContextMenuController(self, self._stack, self._run_menu_action)

        self.show_all()
        self._btn_back.hide()
        self._stack.set_visible_child_name("dashboard")
        self._tools_warning = ""
        self._drive_warning = ""
        self._refresh_staged()

    # -- menu GitHub -------------------------------------------------------------
    def _build_github_popover(self) -> Gtk.Popover:
        """Popover menu GitHub (§14 Fase 2): semua alur utama GitHub."""
        popover = Gtk.Popover()
        popover.set_transitions_enabled(False)  # hindari Gtk-CRITICAL gtk_render_frame_gap
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        item_list: list[tuple[str, str]] = [
            ("github-token", "Kelola Token…"),
            ("github-create-repo", "Buat Repo…"),
            ("github-clone", "Clone Repo…"),
            ("github-commit", "Commit & Push…"),
            ("github-branch", "Branch…"),
            ("github-pr", "Pull Request…"),
        ]
        for action_name, label in item_list:
            btn = Gtk.Button(label=label)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_halign(Gtk.Align.FILL)
            btn.connect("clicked", self._github_menu_click, action_name)
            box.pack_start(btn, False, False, 0)
        popover.add(box)
        popover.show_all()
        return popover

    def _github_menu_click(self, _btn: Gtk.Button, action_name: str) -> None:
        self._github_popover.popdown()
        action = self.lookup_action(action_name)
        if action is not None:
            action.activate(None)

    def _github_provider(self) -> GithubProvider | None:
        provider = self._ctx.registry.storage_by_id("github")
        return provider if isinstance(provider, GithubProvider) else None

    # -- menu Drive (§14 Fase 3) --------------------------------------------------
    def _build_drive_popover(self) -> Gtk.Popover:
        """Popover menu Drive: setup remote rclone + Sinkron antrean draft."""
        popover = Gtk.Popover()
        popover.set_transitions_enabled(False)  # hindari Gtk-CRITICAL gtk_render_frame_gap
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)
        for action_name, label in (
            ("drive-setup", "Setup Remote…"),
            ("drive-sync", "Sinkron…"),
        ):
            btn = Gtk.Button(label=label)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_halign(Gtk.Align.FILL)
            btn.connect("clicked", self._drive_menu_click, action_name)
            box.pack_start(btn, False, False, 0)
        popover.add(box)
        popover.show_all()
        return popover

    def _drive_menu_click(self, _btn: Gtk.Button, action_name: str) -> None:
        self._drive_popover.popdown()
        action = self.lookup_action(action_name)
        if action is not None:
            action.activate(None)

    def _drive_provider(self) -> GDriveProvider | None:
        provider = self._ctx.registry.storage_by_id("gdrive")
        return provider if isinstance(provider, GDriveProvider) else None

    # -- actions ---------------------------------------------------------------
    def _install_actions(self) -> None:
        daftar: list[str] = [
            "toggle-hidden",
            "refresh",
            "view-icon",
            "view-list",
            "focus-location",
            "rename",
            "trash-selected",
            "delete-selected",
            "new-folder",
            "open-selected",
            "preview-selected",
            "edit-selected",
            "save-editor",
            "close-tab",
            "github-token",
            "github-create-repo",
            "github-clone",
            "github-commit",
            "github-branch",
            "github-pr",
            "drive-setup",
            "drive-sync",
            "copy-to",
        ]
        for nama in daftar:
            action = Gio.SimpleAction.new(nama, None)
            action.connect("activate", self._dispatch_action, nama)
            self.add_action(action)

    def _dispatch_action(self, action: Gio.SimpleAction, _param, nama: str) -> None:
        handler = getattr(self, f"_act_{nama}", None)
        if handler is not None:
            handler()

    def _active_page(self) -> StoragePage | None:
        child = self._stack.get_visible_child()
        if isinstance(child, StoragePage):
            return self._pages.get(child.provider.id)
        return None

    # -- navigasi ------------------------------------------------------------
    def open_storage(self, provider_id: str) -> None:
        """Masuk halaman provider; dibuat sekali lalu di-cache."""
        provider = self._ctx.registry.storage_by_id(provider_id)
        if provider is None:
            self._show_error(
                RaamError(
                    f"Penyimpanan '{provider_id}' tidak ada",
                    "provider belum terdaftar di registry",
                    "buka dashboard dan pilih kartu yang tersedia.",
                )
            )
            return
        if provider_id not in self._pages:
            page = StoragePage(
                self._ctx,
                provider,
                on_error=self._show_error,
                show_editor=self.show_editor,
                hide_editor=self.close_editor,
                on_queue_changed=self._refresh_staged,
                on_sync=self._act_drive_sync,
            )
            self._stack.add_named(page, f"storage:{provider_id}")
            self._pages[provider_id] = page
        self._stack.set_visible_child_name(f"storage:{provider_id}")
        self._subtitle.set_text(provider.label)
        self._btn_back.show()
        page = self._pages[provider_id]
        page.navigate(page.current_path or GLib.get_home_dir())
        self._refresh_staged()

    def show_dashboard(self) -> None:
        """Kembali ke dashboard."""
        self.close_editor()
        self._stack.set_visible_child_name("dashboard")
        self._subtitle.set_text("Dashboard")
        self._btn_back.hide()
        self.refresh_dashboard_counts()

    def refresh_dashboard_counts(self) -> None:
        """Hitung berkas lokal + Drive di thread; update kartu via marshal (§6.7)."""
        provider = self._ctx.registry.storage_by_id("local")
        if isinstance(provider, LocalProvider):
            root = str(GLib.get_home_dir())
            cached = self._ctx.cache.get_file_count("local", root)
            if cached is not None:
                count, truncated = cached
                self._dashboard.set_file_count("local", count, truncated)

            def work() -> tuple[int, bool]:
                return provider.count_files(root)

            def sukses(hasil: tuple[int, bool]) -> None:
                count, truncated = hasil
                self._ctx.cache.set_file_count("local", root, count, truncated)
                self._dashboard.set_file_count("local", count, truncated)

            def gagal(exc: Exception) -> None:
                self._show_error(exc)

            self._ctx.runner.submit(work, on_success=sukses, on_error=gagal)

        drive = self._ctx.registry.storage_by_id("gdrive")
        if isinstance(drive, GDriveProvider):
            self._drive_count_async(drive)

    def _drive_count_async(self, drive: GDriveProvider) -> None:
        """Jumlah berkas Drive dengan cache 24 jam (§6.7); gagal = catatan jujur."""
        cache = self._ctx.cache

        def work() -> tuple[int, bool]:
            return drive.file_count_cached(cache)

        def sukses(hasil: tuple[int, bool]) -> None:
            count, truncated = hasil
            self._dashboard.set_file_count("gdrive", count, truncated)

        def gagal(_exc: Exception) -> None:
            # rclone belum terpasang / remote belum ada — kartu jujur, bukan dialog
            self._dashboard.set_provider_note("gdrive", "belum siap — Setup Remote di menu Drive")

        self._ctx.runner.submit(work, on_success=sukses, on_error=gagal)

    # -- editor ---------------------------------------------------------------
    def show_editor(self, widget: Gtk.Widget) -> None:
        """Pasang/aktifkan halaman editor milik storage page aktif."""
        if self._editor_page is None:
            self._stack.add_named(widget, "editor")
            self._editor_page = widget
        elif self._editor_page is not widget:
            self._stack.remove(self._editor_page)
            self._stack.add_named(widget, "editor")
            self._editor_page = widget
        self._stack.set_visible_child_name("editor")
        self._subtitle.set_text("Editor")

    def close_editor(self) -> None:
        """Kembali ke halaman storage sumber editor."""
        for page in self._pages.values():
            if page.editor is self._editor_page:
                self._stack.set_visible_child(page)
                self._subtitle.set_text(page.provider.label)
                return
        self._stack.set_visible_child_name("dashboard")

    # -- accessor publik (smoke test & test UI) --------------------------------
    def visible_page(self) -> str:
        """Nama halaman Gtk.Stack aktif: dashboard / storage:<id> / editor."""
        return self._stack.get_visible_child_name() or ""

    def storage_page(self, provider_id: str) -> StoragePage | None:
        """Halaman storage per provider id (None bila belum dibuat)."""
        return self._pages.get(provider_id)

    # -- handler UI -------------------------------------------------------------
    def _on_view_toggled(self, _btn: Gtk.RadioButton) -> None:
        page = self._active_page()
        if page is None:
            return
        mode = "icon" if self._btn_icon.get_active() else "list"
        page.file_view.set_view_mode(mode)

    def _on_about(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.AboutDialog(
            title="Tentang RAAM",
            program_name="RAAM",
            comments="One room, every storage. File manager & hub lintas penyimpanan.",
            website="https://github.com/raarion/raam",
        )
        dialog.run()
        dialog.destroy()

    def _show_error(self, exc: Exception) -> None:
        """Dialog error tiga komponen (§11.4.f); tanpa stack trace."""
        if isinstance(exc, RaamError):
            what, why, action = exc.what, exc.why, exc.action
        else:
            what = "Operasi gagal"
            why = str(exc)
            action = "coba lagi, atau lihat dokumentasi."
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=what,
        )
        dialog.format_secondary_text(f"{why} — {action}")
        dialog.run()
        dialog.destroy()

    # -- aksi win.* -----------------------------------------------------------
    def toggle_hidden(self) -> None:
        page = self._active_page()
        if page is not None:
            self._btn_hidden.set_active(page.toggle_hidden())
            self._ctx.save_settings()

    def refresh_current(self) -> None:
        page = self._active_page()
        if page is not None:
            page.refresh()

    def _sel_entries(self) -> list[FileEntry]:
        page = self._active_page()
        return [] if page is None else page.file_view.selected_entries()

    def _act_open_selected(self) -> None:
        for entry in self._sel_entries()[:1]:
            page = self._active_page()
            if page is not None:
                page._on_open_entry(entry)  # noqa: SLF001 - pemilik internal

    def _act_preview_selected(self) -> None:
        for entry in self._sel_entries()[:1]:
            page = self._active_page()
            if page is not None:
                page.preview.show_entry(entry.path, entry.mime)

    def _act_edit_selected(self) -> None:
        for entry in self._sel_entries()[:1]:
            page = self._active_page()
            if page is not None and not entry.is_dir:
                page.open_editor(entry.path)

    def _act_view_icon(self) -> None:
        self._btn_icon.set_active(True)

    def _act_view_list(self) -> None:
        self._btn_list.set_active(True)

    def _act_refresh(self) -> None:
        self.refresh_current()

    def _act_toggle_hidden(self) -> None:
        self.toggle_hidden()

    def _act_focus_location(self) -> None:
        page = self._active_page()
        if page is not None:
            page.path_bar.grab_focus()

    def _act_rename(self) -> None:
        entries = self._sel_entries()
        page = self._active_page()
        if not entries or page is None:
            return
        self._rename_dialog(page, entries[0])

    def _rename_dialog(self, page: StoragePage, entry: FileEntry) -> None:
        dialog = Gtk.Dialog(title="Ganti Nama", transient_for=self, modal=True)
        dialog.add_buttons("Batal", Gtk.ResponseType.CANCEL, "Simpan", Gtk.ResponseType.OK)
        entry_box = Gtk.Entry()
        entry_box.set_text(entry.name)
        entry_box.set_activates_default(True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.add(entry_box)
        dialog.show_all()
        resp = dialog.run()
        new_name = entry_box.get_text().strip()
        dialog.destroy()
        if resp != Gtk.ResponseType.OK or new_name == entry.name:
            return
        dst = os.path.join(os.path.dirname(entry.path), new_name)

        def rename_work() -> None:
            page.provider.rename(entry.path, dst)

        def sukses_rename(_r: object) -> None:
            page.refresh()

        def gagal(exc: Exception) -> None:
            self._show_error(exc)

        self._ctx.runner.submit(rename_work, on_success=sukses_rename, on_error=gagal)

    def _act_trash_selected(self) -> None:
        page = self._active_page()
        if page is None:
            return
        for entry in self._sel_entries():

            def trash_work(p: str = entry.path, is_dir: bool = entry.is_dir) -> None:
                page.provider.delete(p, is_dir=is_dir)

            def sukses_trash(_r: object) -> None:
                page.refresh()
                self._refresh_staged()

            self._ctx.runner.submit(trash_work, on_success=sukses_trash, on_error=self._show_error)

    def _act_delete_selected(self) -> None:
        page = self._active_page()
        entries = self._sel_entries()
        if page is None or not entries:
            return
        provider = page.provider
        if not isinstance(provider, LocalProvider):
            self._show_error(
                RaamError(
                    "Hapus permanen tidak tersedia",
                    "aksi ini hanya ada pada penyimpanan lokal",
                    "gunakan Pindah ke Trash, atau pilih penyimpanan lokal.",
                )
            )
            return
        if not self._confirm_permanent(entries):
            return
        for entry in entries:

            def delete_work(p: str = entry.path) -> None:
                provider.delete_permanent(p)

            def sukses_delete(_r: object) -> None:
                page.refresh()

            self._ctx.runner.submit(
                delete_work, on_success=sukses_delete, on_error=self._show_error
            )

    def _confirm_permanent(self, entries: list[FileEntry]) -> bool:
        """Konfirmasi hapus permanen (Shift+Delete wajib konfirmasi, §10)."""
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            message_type=Gtk.MessageType.WARNING,
            text=f"Hapus permanen {len(entries)} entri?",
        )
        dialog.format_secondary_text("Entri tidak bisa dikembalikan dari trash.")
        dialog.add_buttons("Batal", Gtk.ResponseType.CANCEL, "Hapus Permanen", Gtk.ResponseType.OK)
        resp = dialog.run()
        dialog.destroy()
        return resp == Gtk.ResponseType.OK

    def _act_new_folder(self) -> None:
        page = self._active_page()
        if page is None:
            return
        dialog = Gtk.Dialog(title="Folder Baru", transient_for=self, modal=True)
        dialog.add_buttons("Batal", Gtk.ResponseType.CANCEL, "Buat", Gtk.ResponseType.OK)
        entry_box = Gtk.Entry()
        entry_box.set_placeholder_text("nama folder baru")
        entry_box.set_activates_default(True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.add(entry_box)
        dialog.show_all()
        resp = dialog.run()
        name = entry_box.get_text().strip()
        dialog.destroy()
        if resp != Gtk.ResponseType.OK or not name:
            return
        target = os.path.join(page.current_path, name)

        def mkdir_work() -> None:
            page.provider.mkdir(target)

        def sukses_mkdir(_r: object) -> None:
            page.refresh()

        def gagal(exc: Exception) -> None:
            self._show_error(exc)

        self._ctx.runner.submit(mkdir_work, on_success=sukses_mkdir, on_error=gagal)

    def _act_save_editor(self) -> None:
        page = self._active_page()
        if page is not None and self._stack.get_visible_child() is page.editor:
            page.editor.save()

    def _act_close_tab(self) -> None:
        if self._stack.get_visible_child_name() == "editor":
            self.close_editor()
        else:
            self.show_dashboard()

    # -- aksi win.github-* (§14 Fase 2) ------------------------------------------
    def _act_github_token(self) -> None:
        dialog = ManageTokenDialog(self, self._ctx.credentials)
        dialog.run()
        dialog.destroy()

    def _act_github_create_repo(self) -> None:
        provider = self._github_provider()
        if provider is None:
            return
        dialog = CreateRepoDialog(self, self._ctx, provider, self._show_error)
        dialog.run()
        dialog.destroy()

    def _act_github_clone(self) -> None:
        provider = self._github_provider()
        if provider is None:
            return
        dialog = CloneDialog(self, self._ctx, provider, self._show_error)
        dialog.run()
        dialog.destroy()

    def _act_github_commit(self) -> None:
        provider = self._github_provider()
        if provider is None:
            return
        dialog = CommitDialog(self, self._ctx, provider.git_client(), self._show_error)
        dialog.run()
        dialog.destroy()

    def _act_github_branch(self) -> None:
        provider = self._github_provider()
        if provider is None:
            return
        dialog = BranchDialog(self, self._ctx, provider.git_client(), self._show_error)
        dialog.run()
        dialog.destroy()

    def _act_github_pr(self) -> None:
        provider = self._github_provider()
        if provider is None:
            return
        dialog = PRDialog(self, self._ctx, provider, self._show_error)
        dialog.run()
        dialog.destroy()

    # -- aksi win.drive-* + win.copy-to (§14 Fase 3) -------------------------------
    def _act_drive_setup(self) -> None:
        provider = self._drive_provider()
        if provider is None:
            return
        dialog = SetupRemoteDialog(
            self, self._ctx, provider, self._show_error, on_saved=self._refresh_staged
        )
        dialog.run()
        dialog.destroy()

    def _act_drive_sync(self) -> None:
        provider = self._drive_provider()
        if provider is None:
            return
        dialog = SyncDialog(
            self,
            self._ctx,
            provider,
            self._show_error,
            on_done=lambda _s, _g: self._setelah_sinkron(),
        )
        dialog.run()
        dialog.destroy()

    def _setelah_sinkron(self) -> None:
        """Setelah Sinkron: badge antrean, kartu dashboard, dan halaman aktif."""
        self._refresh_staged()
        self.refresh_dashboard_counts()
        page = self._active_page()
        if page is not None and page.provider.id == "gdrive":
            page.refresh()

    def _act_copy_to(self) -> None:
        page = self._active_page()
        entries = self._sel_entries()
        if page is None or not entries:
            self._show_error(
                RaamError(
                    "Tidak ada entri terpilih",
                    "Salin ke… butuh satu entri yang dipilih di halaman penyimpanan",
                    "pilih berkas/folder dulu, lalu klik kanan -> Salin ke…",
                )
            )
            return
        dialog = CopyToDialog(
            self,
            self._ctx,
            page.provider.id,
            entries[0],
            self._show_error,
            on_staged=self._setelah_stage,
        )
        dialog.run()
        dialog.destroy()

    def _setelah_stage(self, _jumlah: int) -> None:
        """Setelah menambahkan draft: badge + refresh status bar halaman aktif."""
        self._refresh_staged()
        page = self._active_page()
        if page is not None:
            page.refresh()

    def _refresh_staged(self) -> None:
        """Perbarui chip antrean draft di dashboard (badge staged, §9.3)."""
        pending, gagal = self._ctx.staged_summary()
        self._dashboard.set_staged_count(pending, gagal)

    def check_tools_async(self, on_done=None) -> None:  # type: ignore[no-untyped-def]
        """Deteksi git/gh di thread latar (RENCANA §5: versi minimal).

        Hasil disimpan: bila alat hilang/terlalu lama, tooltip tombol GitHub
        memuat peringatan singkat; pesan penuh tampil saat menu dibuka.
        """

        def kerja() -> tuple[ToolInfo, ToolInfo]:
            return check_tools()

        def sukses(infos: tuple[ToolInfo, ToolInfo]) -> None:
            git_info, gh_info = infos
            self._tools_warning = ""
            self._btn_github.set_tooltip_text(
                f"git {git_info.version_text.split()[-1]} · "
                f"gh {gh_info.version_text.split()[-1]} — menu GitHub"
            )
            if on_done is not None:
                on_done()

        def gagal(exc: Exception) -> None:
            pesan = exc.message() if isinstance(exc, RaamError) else str(exc)
            self._tools_warning = pesan
            self._btn_github.set_tooltip_text(f"GitHub belum siap: {pesan}")
            if on_done is not None:
                on_done()

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def github_ready(self) -> bool:
        """True bila deteksi git/gh lolos (dipakai smoke/test)."""
        return self._tools_warning == ""

    @property
    def github_menu(self) -> Gtk.MenuButton:
        """Tombol menu GitHub (aksesor publik untuk smoke/test)."""
        return self._btn_github

    @property
    def drive_menu(self) -> Gtk.MenuButton:
        """Tombol menu Drive (aksesor publik untuk smoke/test)."""
        return self._btn_drive

    def drive_ready(self) -> bool:
        """True bila deteksi rclone lolos (dipakai smoke/test)."""
        return self._drive_warning == ""

    def check_drive_async(self, on_done=None) -> None:  # type: ignore[no-untyped-def]
        """Deteksi rclone >= 1.60 di thread latar (§9.1, Fase 3).

        Bila rclone hilang/terlalu lama, tooltip tombol Drive memuat peringatan;
        alur GitHub tetap bekerja karena deteksinya terpisah.
        """

        def kerja() -> ToolInfo:
            return check_rclone()

        def sukses(info: ToolInfo) -> None:
            self._drive_warning = ""
            self._btn_drive.set_tooltip_text(f"rclone {info.version_text.split()[-1]} — menu Drive")
            if on_done is not None:
                on_done()

        def gagal(exc: Exception) -> None:
            pesan = exc.message() if isinstance(exc, RaamError) else str(exc)
            self._drive_warning = pesan
            self._btn_drive.set_tooltip_text(f"Drive belum siap: {pesan}")
            if on_done is not None:
                on_done()

        self._ctx.runner.submit(kerja, on_success=sukses, on_error=gagal)

    def _run_menu_action(self, action_name: str) -> None:
        action = self.lookup_action(action_name.replace("win.", ""))
        if action is not None:
            action.activate(None)
