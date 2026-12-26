import os
from pathlib import Path

HOME = Path.home()
TRASH = HOME / ".local/share/Trash/files"
TRASH_INFO = HOME / ".local/share/Trash/info"
BOOKMARK_FILE = HOME / ".minifm_bookmarks.txt"
TERMINAL = os.environ.get("TERMINAL", "xfce4-terminal")

TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".py", ".js", ".ts", ".jsx", ".tsx",
    ".html", ".htm", ".css", ".scss", ".json", ".toml", ".yaml", ".yml",
    ".ini", ".cfg", ".conf", ".sh", ".bash", ".zsh", ".c", ".h", ".cpp",
    ".rs", ".go", ".java", ".sql", ".csv", ".tsv", ".log", ".xml", ".svg",
    ".desktop", ".gitignore", ".env",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".ico"}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".xz", ".bz2", ".rar", ".7z"}
MAX_PREVIEW_BYTES = 512 * 1024
MAX_EDITOR_BYTES = 2 * 1024 * 1024
