"""Progres dan pembatalan transfer. Terikat ke thread yang menjalankan transfer,
sehingga pratinjau kecil di latar tidak ikut dibatalkan."""
from ..i18n import tr
import threading
from contextlib import contextmanager

_local = threading.local()


class Cancelled(OSError):
    def __init__(self):
        super().__init__(tr('Dibatalkan.'))


class Progress:
    def __init__(self, label):
        self.label, self.detail, self.fraction = label, "", None
        self.cancel = threading.Event()

    def step(self, detail="", fraction=None):
        self.check()
        self.detail, self.fraction = detail, fraction

    def check(self):
        if self.cancel.is_set():
            raise Cancelled()


def current():
    return getattr(_local, "progress", None)


def step(detail="", fraction=None):
    if current():
        current().step(detail, fraction)


@contextmanager
def bind(progress):
    _local.progress = progress
    try:
        yield progress
    finally:
        _local.progress = None
