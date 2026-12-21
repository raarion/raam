"""Test kontrak plugin + Registry."""

from __future__ import annotations

import pytest

from raam.core.errors import RaamError
from raam.core.plugin import ActionProvider, PreviewProvider, StorageProvider
from raam.core.registry import Registry
from raam.models.file_entry import FileEntry


class DummyStorage(StorageProvider):
    id = "dummy"
    label = "Dummy"
    icon_name = "folder"

    def list(self, path: str, show_hidden: bool = False) -> list[FileEntry]:
        return []

    def read(self, path: str) -> bytes:
        return b""

    def write(self, path: str, data: bytes) -> None:
        return None

    def stat(self, path: str) -> FileEntry:
        return FileEntry(name="x", path=path)

    def delete(self, path: str, is_dir: bool = False) -> None:
        return None

    def rename(self, src: str, dst: str) -> None:
        return None

    def mkdir(self, path: str) -> None:
        return None


class DummyPreview(PreviewProvider):
    def __init__(self, accepts: bool) -> None:
        self.accepts = accepts

    def can_handle(self, path: str, mime: str) -> bool:
        return self.accepts

    def render(self, path: str):  # type: ignore[no-untyped-def]
        raise NotImplementedError


class DummyAction(ActionProvider):
    def can_handle(self, paths: list[str], provider: StorageProvider) -> bool:
        return True

    def label(self) -> str:
        return "Aksi Dummy"

    def run(self, paths: list[str], provider: StorageProvider) -> None:
        return None


def test_register_storage_dan_lookup() -> None:
    reg = Registry()
    provider = DummyStorage()
    reg.register_storage(provider)
    assert reg.storage_by_id("dummy") is provider
    assert reg.storage_by_id("tidak-ada") is None
    assert reg.storage_ids() == ["dummy"]


def test_register_storage_ganda_ditolak() -> None:
    reg = Registry()
    reg.register_storage(DummyStorage())
    with pytest.raises(RaamError):
        reg.register_storage(DummyStorage())


def test_preview_pilih_yang_mampu() -> None:
    reg = Registry()
    tidak = DummyPreview(accepts=False)
    ya = DummyPreview(accepts=True)
    reg.register_preview(tidak)
    reg.register_preview(ya)
    assert reg.preview_for("/a/x.png", "image/png") is ya
    reg.register_preview(DummyPreview(accepts=False))
    assert reg.preview_for("/a/x.png", "image/png") is ya


def test_actions_for() -> None:
    reg = Registry()
    action = DummyAction()
    reg.register_action(action)
    provider = DummyStorage()
    hasil = reg.actions_for(["/a"], provider)
    assert hasil == [action]
