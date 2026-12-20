"""Test AsyncRunner dengan marshal tersuntik (tanpa GTK)."""

from __future__ import annotations

import threading

import pytest

from raam.core.async_runner import AsyncRunner


@pytest.fixture()
def sinkron_marshal():  # type: ignore[no-untyped-def]
    """Marshal sinkron: jalankan callback langsung (deterministik untuk test)."""
    return lambda cb: cb()


def test_sukses(sinkron_marshal) -> None:  # type: ignore[no-untyped-def]
    runner = AsyncRunner(marshal=sinkron_marshal)
    hasil: list = []
    event = threading.Event()
    handle = runner.submit(lambda: 40 + 2, on_success=hasil.append, on_error=lambda e: event.set())
    while not handle.done:
        pass
    assert hasil == [42]
    runner.shutdown()


def test_error_diteruskan(sinkron_marshal) -> None:  # type: ignore[no-untyped-def]
    runner = AsyncRunner(marshal=sinkron_marshal)
    kesalahan: list = []
    event = threading.Event()

    def kerja() -> None:
        raise ValueError("meledak")

    handle = runner.submit(kerja, on_success=lambda r: event.set(), on_error=kesalahan.append)
    while not handle.done:
        pass
    assert isinstance(kesalahan[0], ValueError)
    assert str(kesalahan[0]) == "meledak"
    runner.shutdown()


def test_cancel_sebelum_mulai() -> None:
    runner = AsyncRunner(max_workers=1, marshal=lambda cb: cb())
    diblokir = threading.Event()
    rilis = threading.Event()

    def kerja_blokir() -> None:
        diblokir.set()
        rilis.wait(timeout=5)

    runner.submit(kerja_blokir)
    while not diblokir.is_set():
        pass
    handle2 = runner.submit(lambda: 1)
    assert handle2.cancel() is True
    assert handle2.done
    rilis.set()
    runner.shutdown(wait=True)


def test_shutdown_bersih() -> None:
    runner = AsyncRunner(marshal=lambda cb: cb())
    handle = runner.submit(lambda: "ok")
    while not handle.done:
        pass
    runner.shutdown(wait=True)
