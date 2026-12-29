from ..i18n import tr
import mimetypes
import shutil
import stat
import subprocess
import tarfile
import zipfile
from datetime import datetime
from pathlib import Path

from gi.repository import GdkPixbuf

from ..core.config import IMAGE_EXTS, MAX_PREVIEW_BYTES
from ..core.files import human_size, is_archive, is_text_file


class PreviewMixin:
    def update_preview(self, path: Path):
        self.insp_title.set_text(path.name)
        try:
            st = self.storage.stat(str(path))
        except OSError as exc:
            self.preview_meta.set_text(str(exc))
            self.preview_stack.set_visible_child_name("info")
            return

        mime, _ = mimetypes.guess_type(str(path))
        mtime = datetime.fromtimestamp(st.mtime).strftime("%Y-%m-%d %H:%M")
        mode = oct(st.mode)[-3:] if st.mode else "-"

        if st.is_dir:
            try:
                count = len(self.storage.list(str(path)))
            except OSError:
                count = 0
            self.preview_meta.set_text(tr('Folder  •  {} item  •  {}  •  {}').format(count, mtime, mode))
            self.preview_stack.set_visible_child_name("info")
            self.preview_fallback.set_text(str(path))
            return

        if st.mode and not stat.S_ISREG(st.mode):
            self.preview_stack.set_visible_child_name("info")
            self.preview_fallback.set_text(tr('File khusus (pipe/socket/device), tidak dipratinjau.'))
            return

        try:  # isi dibaca dari salinan di disk; untuk file lokal = file itu sendiri
            local = Path(self.storage.fetch(str(path)))
        except OSError as exc:
            self.preview_fallback.set_text(str(exc))
            self.preview_stack.set_visible_child_name("info")
            return

        size_str = human_size(st.size) if st.size >= 0 else "-"
        self.preview_meta.set_text(f"{mime or 'application/octet-stream'}  •  {size_str}  •  {mtime}  •  {mode}")

        # 1. Image
        if path.suffix.lower() in IMAGE_EXTS or (mime and mime.startswith("image/")):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(local), 460, 420, True)
                self.preview_image.set_from_pixbuf(pixbuf)
                self.preview_stack.set_visible_child_name("image")
                return
            except Exception as exc:
                self.preview_buf.set_text(tr('Gagal memuat gambar: {}').format(exc))
                self.preview_stack.set_visible_child_name("text")
                return

        # 2. Archive
        if is_archive(path):
            listing = self._archive_listing(local)
            if listing is not None:
                self.preview_buf.set_text(listing)
                self.preview_stack.set_visible_child_name("text")
                return

        # 3. Text / Editable
        if is_text_file(local):
            try:
                with open(local, "rb") as fh:
                    raw = fh.read(MAX_PREVIEW_BYTES)
                text = raw.decode("utf-8", errors="replace").replace("\0", "�")
                if st.size > MAX_PREVIEW_BYTES:
                    text += tr('\n\n[Dipangkas: menampilkan {} dari {}]').format(human_size(MAX_PREVIEW_BYTES), size_str)
                self.preview_buf.set_text(text)
                self.preview_stack.set_visible_child_name("text")
                self._load_into_editor(path, st.size)
                return
            except Exception as exc:
                self.preview_buf.set_text(tr('Gagal membaca teks: {}').format(exc))
                self.preview_stack.set_visible_child_name("text")
                return

        # 4. Media / PDF / Binary metadata + hex
        extras = []
        if mime and mime.startswith(("audio/", "video/")) and shutil.which("ffprobe"):
            try:
                r = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_format", str(local)],
                    capture_output=True, text=True, timeout=3,
                )
                if r.returncode == 0 and r.stdout.strip():
                    extras.append(r.stdout.strip()[:1200])
            except Exception:
                pass
        elif path.suffix.lower() == ".pdf" and shutil.which("pdfinfo"):
            try:
                r = subprocess.run(["pdfinfo", str(local)], capture_output=True, text=True, timeout=3)
                if r.returncode == 0 and r.stdout.strip():
                    extras.append(r.stdout.strip())
            except Exception:
                pass

        try:
            with open(local, "rb") as fh:
                chunk = fh.read(256)
            hex_lines = []
            for off in range(0, len(chunk), 16):
                part = chunk[off : off + 16]
                hex_part = " ".join(f"{b:02x}" for b in part)
                asc_part = "".join(chr(b) if 32 <= b < 127 else "." for b in part)
                hex_lines.append(f"{off:04x}  {hex_part:<47}  {asc_part}")
            body = "\n\n".join(extras + ["HEX HEADER\n" + "\n".join(hex_lines)])
        except Exception as exc:
            body = str(exc)

        self.preview_buf.set_text(body)
        self.preview_stack.set_visible_child_name("text")

    def _archive_listing(self, path: Path):
        try:
            if path.suffix.lower() == ".zip":
                with zipfile.ZipFile(path) as zf:
                    names = zf.namelist()[:300]
                return tr('ZIP ({} entri ditampilkan):\n\n').format(len(names)) + "\n".join(names)
            if path.name.lower().endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
                with tarfile.open(path) as tf:
                    names = [m.name for m in tf.getmembers()[:300]]
                return tr('TAR ({} entri ditampilkan):\n\n').format(len(names)) + "\n".join(names)
        except Exception as exc:
            return tr('Gagal membaca arsip: {}').format(exc)
        return None
