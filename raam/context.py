"""Konteks aplikasi RAAM: penggabungan seluruh layanan inti (§6.4).

MainWindow menerima AppContext sehingga bisa dibangun tanpa Gtk.Application
(memudahkan smoke test dan pengujian UI).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from raam.config.settings import Settings, default_config_path
from raam.config.settings import load as load_settings
from raam.core.async_runner import AsyncRunner
from raam.core.credentials import GITHUB_ACCOUNT, CredentialManager
from raam.core.metadata_cache import MetadataCache
from raam.core.plugin import PreviewProvider, StorageProvider
from raam.core.registry import Registry
from raam.plugins.preview_image import PreviewImage
from raam.plugins.preview_text import PreviewText
from raam.providers.github import GithubProvider
from raam.providers.local import LocalProvider

DEFAULT_CACHE_FILENAME = "metadata.sqlite"


@dataclass
class AppContext:
    """Wadah layanan inti yang dipakai UI."""

    registry: Registry
    cache: MetadataCache
    settings: Settings
    runner: AsyncRunner
    config_path: Path
    cache_path: Path
    credentials: CredentialManager
    github: GithubProvider

    def save_settings(self) -> None:
        """Simpan preferensi atomik 0600 (§6.4)."""
        from raam.config.settings import save as save_settings

        save_settings(self.settings, self.config_path)

    def storage_providers(self) -> list[StorageProvider]:
        """Daftar storage provider dalam urutan id (dashboard)."""
        hasil: list[StorageProvider] = []
        for provider_id in sorted(self.registry.storage_ids()):
            provider = self.registry.storage_by_id(provider_id)
            if provider is not None:
                hasil.append(provider)
        return hasil


def build_context(
    config_path: Path | None = None,
    cache_path: Path | None = None,
) -> AppContext:
    """Rakit konteks: registry LocalProvider + GithubProvider + preview plugin."""
    config_path = config_path or default_config_path()
    if cache_path is None:
        base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        cache_path = Path(base) / "raam" / DEFAULT_CACHE_FILENAME

    registry = Registry()
    registry.register_storage(LocalProvider())
    credentials = CredentialManager()
    github = GithubProvider(token_getter=lambda: credentials.get_token(GITHUB_ACCOUNT))
    registry.register_storage(github)
    previews: list[PreviewProvider] = [PreviewText(), PreviewImage()]
    for plugin in previews:
        registry.register_preview(plugin)

    settings = load_settings(config_path)
    cache = MetadataCache(cache_path)
    runner = AsyncRunner(max_workers=4)
    return AppContext(
        registry=registry,
        cache=cache,
        settings=settings,
        runner=runner,
        config_path=config_path,
        cache_path=cache_path,
        credentials=credentials,
        github=github,
    )
