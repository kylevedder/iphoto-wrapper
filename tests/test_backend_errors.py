from __future__ import annotations

from iphoto_wrapper import (
    MaterializationError,
    MaterializationTimeoutError,
    PhotosAccessError,
    UnsupportedLibraryError,
)
from iphoto_wrapper._backend import translate_export_error, translate_read_error


def test_read_error_translation() -> None:
    assert isinstance(translate_read_error(PermissionError("denied")), PhotosAccessError)
    assert isinstance(translate_read_error(RuntimeError("unable to open database file")), PhotosAccessError)
    assert isinstance(translate_read_error(RuntimeError("bad schema")), UnsupportedLibraryError)


def test_export_error_translation() -> None:
    assert isinstance(translate_export_error(RuntimeError("timed out")), MaterializationTimeoutError)
    assert isinstance(translate_export_error(RuntimeError("Not authorized to send Apple events")), PhotosAccessError)
    assert isinstance(translate_export_error(RuntimeError("iCloud network unavailable")), MaterializationError)
