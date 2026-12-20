"""AsyncRunner: thread latar + penyediaan callback ke main loop GTK.

Kontrak RAAM.md §14 Fase 1: thread + GLib.idle_add. Agar testable tanpa GTK,
`marshal` dapat disuntik; default memakai GLib.idle_add bila gi tersedia,
dan menjalankan callback langsung (sinkron) bila tidak.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

Marshal = Callable[[Callable[[], Any]], None]


def _default_marshal(callback: Callable[[], Any]) -> None:
    """Marshal default: GLib.idle_add bila ada; langsung bila tidak."""
    try:
        import gi  # noqa: PLC0415

        gi.require_version("GLib", "2.0")
        from gi.repository import GLib  # noqa: PLC0415

        GLib.idle_add(callback)
    except Exception:  # pragma: no cover - jalur tanpa GTK (test/env headless)
        callback()


class AsyncHandle:
    """Pegangan operasi latar: bisa dibatalkan selama belum mulai."""

    def __init__(self, future: Future) -> None:
        self._future = future

    def cancel(self) -> bool:
        """Batalkan operasi; True bila berhasil sebelum mulai."""
        return self._future.cancel()

    @property
    def done(self) -> bool:
        """True bila operasi selesai atau dibatalkan."""
        return self._future.done()


class AsyncRunner:
    """Jalankan pekerjaan di thread pool, callback di main loop."""

    def __init__(self, max_workers: int = 4, marshal: Marshal | None = None) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="raam")
        self._marshal: Marshal = marshal if marshal is not None else _default_marshal

    def submit(
        self,
        work: Callable[[], Any],
        on_success: Callable[[Any], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
    ) -> AsyncHandle:
        """Jalankan `work` di thread latar.

        Hasil dikirim via marshal ke `on_success`, atau `on_error` menerima
        exception. Callback boleh None.
        """
        future = self._executor.submit(self._run_work, work, on_success, on_error)
        return AsyncHandle(future)

    def _run_work(
        self,
        work: Callable[[], Any],
        on_success: Callable[[Any], None] | None,
        on_error: Callable[[Exception], None] | None,
    ) -> None:
        try:
            result = work()
        except Exception as exc:  # noqa: BLE001 - diteruskan ke on_error
            err = exc  # variabel exception dihapus usai blok; ikat dulu (closure)
            if on_error is not None:

                def kirim_error() -> None:
                    handler = on_error
                    handler(err)

                self._marshal(kirim_error)
            return
        if on_success is not None:

            def kirim_sukses() -> None:
                handler = on_success
                handler(result)

            self._marshal(kirim_sukses)

    def shutdown(self, wait: bool = True) -> None:
        """Matikan pool thread."""
        self._executor.shutdown(wait=wait)
