"""Test model FileEntry."""

from raam.models.file_entry import EntryKind, FileEntry


def test_file_entry_default_berkas() -> None:
    entry = FileEntry(name="a.txt", path="/tmp/a.txt")
    assert entry.kind == EntryKind.FILE
    assert not entry.is_dir
    assert not entry.is_symlink


def test_file_entry_imutabel() -> None:
    entry = FileEntry(name="a", path="/a")
    try:
        entry.name = "b"  # type: ignore[misc]
    except Exception:
        return
    raise AssertionError("FileEntry seharusnya frozen")


def test_display_size() -> None:
    assert FileEntry(name="x", path="/x", size=512).display_size() == "512 B"
    assert FileEntry(name="x", path="/x", size=2048).display_size() == "2.0 KB"
    assert FileEntry(name="x", path="/x", kind=EntryKind.DIRECTORY).display_size() == "-"


def test_symlink_flag() -> None:
    entry = FileEntry(name="link", path="/link", kind=EntryKind.SYMLINK, target="/a")
    assert entry.is_symlink
    assert entry.target == "/a"
