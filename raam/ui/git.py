"""Ruang kerja GitHub: daftar repo, bilah git di atas panel file, dan aksinya."""
from gi.repository import Gtk

from ..core import git
from ..core.files import human_size


class GitMixin:
    def _build_repos(self):
        self._busy, self._repos, self._sizes = 0, [], {}
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=16)
        top = Gtk.Box(spacing=8)
        self.repo_filter = Gtk.SearchEntry(placeholder_text="Cari repo…")
        self.repo_filter.connect("search-changed", lambda *_: self._fill_repos())
        top.pack_start(self.repo_filter, True, True, 0)
        for label, cb in (("Repo baru", self.new_repo), ("Segarkan", self.show_repos)):
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, c=cb: c())
            top.pack_start(button, False, False, 0)
        box.pack_start(top, False, False, 0)
        self.repo_status = Gtk.Label(xalign=0)
        box.pack_start(self.repo_status, False, False, 0)
        self.repo_store = Gtk.ListStore(str, str, str)  # ikon, nama, keterangan
        view = Gtk.TreeView(model=self.repo_store, headers_visible=False, activate_on_single_click=False)
        column = Gtk.TreeViewColumn()
        icon, name, note = Gtk.CellRendererPixbuf(ypad=8, xpad=8), Gtk.CellRendererText(), Gtk.CellRendererText()
        column.pack_start(icon, False)
        column.pack_start(name, True)
        column.pack_start(note, False)
        column.add_attribute(icon, "icon-name", 0)
        column.add_attribute(name, "text", 1)
        column.add_attribute(note, "text", 2)
        view.append_column(column)
        view.connect("row-activated", lambda _v, row, _c: self.browse_online(self.repo_store[row][1]))
        scroll = Gtk.ScrolledWindow()
        scroll.add(view)
        box.pack_start(scroll, True, True, 0)
        return box

    def _build_gitbar(self):
        self.gitbar = Gtk.Box(spacing=8, margin=8, no_show_all=True)
        self.git_label = Gtk.Label(xalign=0, ellipsize=3)
        self.gitbar.pack_start(self.git_label, True, True, 4)
        for label, cb in self.git_actions():
            button = Gtk.Button(label=label)
            button.connect("clicked", lambda _b, c=cb: c())
            button.show()
            self.gitbar.pack_start(button, False, False, 0)
        self.git_label.show()
        root = self.get_child()
        root.pack_start(self.gitbar, False, False, 0)
        root.reorder_child(self.gitbar, 1)

    def git_actions(self):
        return (("Sinkronkan", self.git_sync), ("Tarik", self.git_pull), ("Perubahan", self.git_diff),
                ("Branch…", self.git_branch), ("Daftar repo", self.show_repos))

    def current_repo(self):
        return git.find_repo(self.current_path) if self.in_local() else None

    def update_gitbar(self):
        if not hasattr(self, "gitbar"):
            return
        repo = self.current_repo()
        self.gitbar.set_visible(bool(repo))
        if repo:
            try:
                count = len(git.changes(repo))
                state = f"{count} perubahan belum dikirim" if count else "bersih"
                self.git_label.set_text(f"{repo.parent.name}/{repo.name}  •  {git.branch(repo)}  •  {state}")
            except OSError as exc:
                self.git_label.set_text(str(exc))

    def refresh(self, *args):
        super().refresh(*args)
        self.update_gitbar()

    def _github(self):
        github = self.plugins.providers.get("github")
        if github and github.user:
            return github
        self._error("Hubungkan GitHub dulu lewat Dashboard.")

    def show_repos(self):
        github = self._github()
        if not github:
            return
        self.show_view("repos")
        self.repo_status.set_text("Memuat daftar repo…")

        def done(entries):
            self._repos = [e.name for e in entries]
            self._sizes = {e.name: e.size for e in entries}
            self.repo_status.set_text("Klik dua kali untuk menjelajah online.")
            self._fill_repos()

        self.background(lambda: github.list(""), done, lambda: self.repo_status.set_text("Gagal memuat."))

    def _fill_repos(self):
        query = self.repo_filter.get_text().lower()
        self.repo_store.clear()
        for full in self._repos:
            if query in full.lower():
                local = (git.WORKSPACE / full / ".git").is_dir()
                self.repo_store.append(["raam-github-symbolic", full, human_size(self._sizes[full]) + ("  •  tersimpan offline" if local else "")
                                        + ("  •  ada draft" if full in self.online.drafts.changes else "")])

    def open_repo(self, full):
        github = self._github()
        if not github or self._busy or self._transfer or self._task:
            return
        self.repo_status.set_text(f"Mengunduh {full}…")
        token = github.token

        def done(folder):
            self.show_view("local")
            self.navigate(folder)

        self.run_transfer(f"Mengunduh {full}",
                          lambda: git.clone(f"https://github.com/{full}.git", git.WORKSPACE / full, token),
                          done, lambda: self.repo_status.set_text("Gagal mengunduh."), cancellable=False)

    def _git_ready(self):
        """Repo aktif, atau None jika sedang sibuk / editor belum beres."""
        repo = self.current_repo()
        if not repo:
            self._error("Buka folder repo dulu.")
        elif self._busy or self._task:
            self._error("Tunggu proses yang sedang berjalan.")
        elif self._resolve_unsaved():
            return repo

    def _git_job(self, label, job):
        self.git_label.set_text(f"{label}…")
        self.gitbar.set_sensitive(False)

        def end(*_):
            self.gitbar.set_sensitive(True)
            if self.in_local():
                if not self.current_path.is_dir():  # folder tidak ada di branch ini
                    self.navigate(git.find_repo(self.current_path) or git.WORKSPACE)
                else:
                    self.refresh()

        if not self.run_transfer(label, job, end, end, cancellable=False):
            self.gitbar.set_sensitive(True)

    def git_sync(self):
        repo, github = self._git_ready(), None
        if repo:
            github = self._github()
        if not github:
            return
        changed = git.changes(repo)
        message = "Sinkron dari RAAM"
        if changed:
            listing = "\n".join(changed[:12]) + ("\n…" if len(changed) > 12 else "")
            message = self._ask("Commit dan kirim", f"{listing}\n\nPesan commit:", "Perbarui lewat RAAM")
            if not message:
                return
        token, user = github.token, github.user
        self._git_job("Menyinkronkan", lambda: git.sync(repo, message, user, token))

    def git_pull(self):
        repo = self._git_ready()
        github = self._github() if repo else None
        if github:
            token = github.token
            self._git_job("Menarik", lambda: git.pull(repo, token))

    def git_diff(self):
        repo = self.current_repo()
        if repo:
            self.preview_buf.set_text(git.diff(repo)[:200_000])
            self.preview_stack.set_visible_child_name("text")
            self.insp_title.set_text("Perubahan")
            self.preview_meta.set_text(str(repo))
            self.insp_notebook.set_current_page(0)
            self.btn_inspector.set_active(True)

    def git_branch(self):
        repo = self._git_ready()
        github = self._github() if repo else None
        if not github:
            return
        names = ", ".join(git.branches(repo))
        name = self._ask("Ganti atau buat branch", f"Ada: {names}\nKetik nama branch:", git.branch(repo))
        if not name or name == git.branch(repo):
            return
        create = name not in git.branches(repo)
        if create and not self._confirm("Branch baru", f"Buat branch '{name}'?"):
            return
        token = github.token
        self._git_job("Berpindah branch", lambda: git.switch(repo, name, create, token))
