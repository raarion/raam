"""Registry plugin sederhana (RAAM.md §6.3, §14 Fase 1).

Menyimpan plugin bawaan (providers/plugins) dan menjadi titik pemuatan
plugin pihak ketiga di Fase 4 (~/.local/share/raam/plugins/).
"""

from __future__ import annotations

from raam.core.errors import RaamError
from raam.core.plugin import ActionProvider, PreviewProvider, StorageProvider


class Registry:
    """Kumpulan plugin yang terdaftar, dikelompokkan per kontrak."""

    def __init__(self) -> None:
        self._storage: dict[str, StorageProvider] = {}
        self._previews: list[PreviewProvider] = []
        self._actions: list[ActionProvider] = []

    # -- storage -----------------------------------------------------------
    def register_storage(self, provider: StorageProvider) -> None:
        """Daftarkan storage provider; id ganda ditolak."""
        if provider.id in self._storage:
            raise RaamError(
                f"Provider '{provider.id}' gagal didaftarkan",
                "sudah ada provider dengan id yang sama di registry",
                "gunakan id unik atau hapus pendaftaran lama sebelum mendaftar ulang",
            )
        self._storage[provider.id] = provider

    def storage_ids(self) -> list[str]:
        """Id semua storage provider terdaftar."""
        return list(self._storage)

    def storage_by_id(self, provider_id: str) -> StorageProvider | None:
        """Ambil storage provider berdasar id, atau None."""
        return self._storage.get(provider_id)

    # -- preview -----------------------------------------------------------
    def register_preview(self, plugin: PreviewProvider) -> None:
        """Daftarkan preview provider."""
        self._previews.append(plugin)

    def preview_for(self, path: str, mime: str) -> PreviewProvider | None:
        """Preview provider pertama yang mampu menangani mime/path."""
        for plugin in self._previews:
            if plugin.can_handle(path, mime):
                return plugin
        return None

    # -- action ------------------------------------------------------------
    def register_action(self, plugin: ActionProvider) -> None:
        """Daftarkan action provider."""
        self._actions.append(plugin)

    def actions_for(self, paths: list[str], provider: StorageProvider) -> list[ActionProvider]:
        """Action provider yang relevan untuk path + provider aktif."""
        return [p for p in self._actions if p.can_handle(paths, provider)]
