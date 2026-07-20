from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Protocol, cast

from .errors import (
    MaterializationError,
    MaterializationTimeoutError,
    PhotosAccessError,
    UnsupportedLibraryError,
)


class PhotosBackend(Protocol):
    @property
    def library_path(self) -> Path: ...

    @property
    def database_path(self) -> Path: ...

    @property
    def database_version(self) -> str: ...

    @property
    def photos_version(self) -> float: ...

    def photos(self) -> Iterable[Any]: ...

    def get_photo(self, uuid: str) -> Any | None: ...

    def export_original(self, photo: Any, destination: Path, timeout: float) -> list[Path]: ...


def _message(error: BaseException) -> str:
    return " ".join(str(error).split())


def translate_read_error(error: BaseException) -> Exception:
    message = _message(error)
    lowered = message.casefold()
    if isinstance(error, PermissionError) or any(
        token in lowered
        for token in ("not authorized", "operation not permitted", "permission", "unable to open database file")
    ):
        return PhotosAccessError(
            "Cannot read the Photos library. Grant Full Disk Access to the process running iphoto-wrapper."
        )
    return UnsupportedLibraryError(f"Unable to read the Photos library safely: {message or type(error).__name__}")


def translate_export_error(error: BaseException) -> Exception:
    message = _message(error)
    lowered = message.casefold()
    if "timed out" in lowered or "timeout" in lowered:
        return MaterializationTimeoutError(f"Photos export timed out: {message}")
    if any(token in lowered for token in ("not authorized", "not permitted", "automation", "-1743")):
        return PhotosAccessError(
            "Cannot control Photos.app. Grant Automation access to the process running iphoto-wrapper."
        )
    if any(token in lowered for token in ("network", "icloud", "offline")):
        return MaterializationError(f"Photos could not retrieve the iCloud original: {message}")
    return MaterializationError(f"Photos could not export the original: {message or type(error).__name__}")


class OsxPhotosBackend:
    def __init__(self, library_path: str | Path | None = None) -> None:
        try:
            import osxphotos

            self._database = (
                osxphotos.PhotosDB(dbfile=str(Path(library_path).expanduser()))
                if library_path is not None
                else osxphotos.PhotosDB()
            )
        except Exception as error:
            raise translate_read_error(error) from error

    @property
    def library_path(self) -> Path:
        return Path(self._database.library_path)

    @property
    def database_path(self) -> Path:
        return Path(self._database.db_path)

    @property
    def database_version(self) -> str:
        return str(self._database.db_version)

    @property
    def photos_version(self) -> float:
        return float(self._database.photos_version)

    def photos(self) -> Iterable[Any]:
        try:
            return cast(Iterable[Any], self._database.photos(intrash=False))
        except Exception as error:
            raise translate_read_error(error) from error

    def get_photo(self, uuid: str) -> Any | None:
        try:
            return self._database.get_photo(uuid)
        except Exception as error:
            raise translate_read_error(error) from error

    def export_original(self, photo: Any, destination: Path, timeout: float) -> list[Path]:
        try:
            exported = photo.export(
                str(destination),
                edited=False,
                live_photo=bool(getattr(photo, "live_photo", False)),
                raw_photo=bool(getattr(photo, "has_raw", False)),
                use_photos_export=True,
                timeout=max(1, int(timeout)),
            )
            return [Path(path) for path in exported]
        except Exception as error:
            raise translate_export_error(error) from error
