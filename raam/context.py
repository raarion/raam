"""Konteks aplikasi RAAM: penggabungan seluruh layanan inti (§6.4).

MainWindow menerima AppContext sehingga bisa dibangun tanpa Gtk.Application
(memudahkan smoke test dan pengujian UI).

Fase 3: menambahkan DraftQueue (antrean Sinkron), StagingCache (copy lintas
provider), dan GDriveProvider — beserta rutinitas start:
- bersihkan berkas staging > 24 jam (§6.6.5);
- pulihkan entri draft 'running' tertinggal crash -> 'pending' (§6.5);
- paksa mode 0600 pada rclone.conf (§11.2.c).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from raam.config.settings import Settings, default_config_path
from raam.config.settings import load as load_settings
from raam.core.async_runner import AsyncRunner
from raam.core.credentials import GITHUB_ACCOUNT, CredentialManager
from raam.core.draft_queue import DraftQueue
from raam.core.metadata_cache import MetadataCache
from raam.core.plugin import PreviewProvider, StorageProvider
from raam.core.registry import Registry
from raam.core.staging import StagingCache, ensure_rclone_conf_mode
from raam.plugins.preview_image import PreviewImage
from raam.plugins.preview_text import PreviewText
from raam.providers.gdrive import GDriveProvider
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
    queue: DraftQueue
    staging: StagingCache
    gdrive: GDriveProvider
    rclone_conf_warning: str = ""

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

    def staged_summary(self) -> tuple[int, int]:
        """(jumlah pending, jumlah gagal) seluruh provider — bahan chip dashboard."""
        return self.queue.count_pending(), self.queue.count_failed()


def build_context(
    config_path: Path | None = None,
    cache_path: Path | None = None,
    drafts_path: Path | None = None,
    staging_dir: Path | None = None,
) -> AppContext:
    """Rakit konteks: registry Local + GitHub + Drive, preview plugin, antrean."""
    config_path = config_path or default_config_path()
    if cache_path is None:
        base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        cache_path = Path(base) / "raam" / DEFAULT_CACHE_FILENAME
    if drafts_path is None:
        from raam.core.draft_queue import default_drafts_path

        drafts_path = default_drafts_path()

    registry = Registry()
    registry.register_storage(LocalProvider())
    credentials = CredentialManager()
    github = GithubProvider(token_getter=lambda: credentials.get_token(GITHUB_ACCOUNT))
    registry.register_storage(github)

    settings = load_settings(config_path)
    queue = DraftQueue(drafts_path)
    staging = StagingCache(staging_dir)
    gdrive = GDriveProvider(queue=queue, remote=settings.gdrive_remote)
    registry.register_storage(gdrive)

    previews: list[PreviewProvider] = [PreviewText(), PreviewImage()]
    for plugin in previews:
        registry.register_preview(plugin)

    cache = MetadataCache(cache_path)
    runner = AsyncRunner(max_workers=4)

    # rutinitas start Fase 3 (§6.5, §6.6.5, §11.2.c)
    staging.ensure()
    staging.cleanup()
    queue.recover_running()
    peringatan = ensure_rclone_conf_mode()

    return AppContext(
        registry=registry,
        cache=cache,
        settings=settings,
        runner=runner,
        config_path=config_path,
        cache_path=cache_path,
        credentials=credentials,
        github=github,
        queue=queue,
        staging=staging,
        gdrive=gdrive,
        rclone_conf_warning=peringatan or "",
    )
