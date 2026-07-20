from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterable

import pytest


class FakePhoto(SimpleNamespace):
    pass


PhotoFactory = Callable[..., FakePhoto]


def make_photo(
    uuid: str,
    *,
    filename: str | None = None,
    original_filename: str | None = None,
    path: str | Path | None = None,
    derivatives: Iterable[str | Path] = (),
    ismovie: bool = False,
    iscloudasset: bool = False,
    incloud: bool | None = None,
    intrash: bool = False,
    hidden: bool = False,
    favorite: bool = False,
    title: str | None = None,
    description: str | None = None,
    albums: Iterable[str] = (),
    persons: Iterable[str] = (),
    keywords: Iterable[str] = (),
    labels: Iterable[str] = (),
    place: str | None = None,
    date: Any = None,
    date_added: Any = None,
    date_modified: Any = None,
    original_filesize: int | None = None,
    duration: float | None = None,
) -> FakePhoto:
    suffix = ".mov" if ismovie else ".jpeg"
    return FakePhoto(
        uuid=uuid,
        filename=filename or f"{uuid}{suffix}",
        original_filename=original_filename or f"IMG_{uuid[-4:]}{suffix.upper()}",
        path=str(path) if path is not None else None,
        path_derivatives=[str(value) for value in derivatives],
        ismovie=ismovie,
        isphoto=not ismovie,
        iscloudasset=iscloudasset,
        incloud=incloud,
        intrash=intrash,
        hidden=hidden,
        favorite=favorite,
        title=title,
        description=description,
        albums=list(albums),
        persons=list(persons),
        keywords=list(keywords),
        search_info=SimpleNamespace(labels=list(labels)),
        place=SimpleNamespace(name=place) if place else None,
        date=date,
        date_added=date_added,
        date_modified=date_modified,
        original_width=1920,
        original_height=1080,
        width=1920,
        height=1080,
        original_filesize=original_filesize,
        exif_info=SimpleNamespace(duration=duration),
        hasadjustments=False,
        live_photo=False,
        has_raw=False,
        uti="com.apple.quicktime-movie" if ismovie else "public.jpeg",
    )


class FakeBackend:
    def __init__(
        self,
        photos: Iterable[FakePhoto],
        *,
        exports: Iterable[tuple[str, bytes]] = (),
        export_error: Exception | None = None,
        export_outside: Path | None = None,
    ) -> None:
        self.items = list(photos)
        self.exports = list(exports)
        self.export_error = export_error
        self.export_outside = export_outside
        self.library_path = Path("/tmp/Fake.photoslibrary")
        self.database_path = self.library_path / "database" / "Photos.sqlite"
        self.database_version = "5001"
        self.photos_version = 11.1

    def photos(self) -> Iterable[FakePhoto]:
        return list(self.items)

    def get_photo(self, uuid: str) -> FakePhoto | None:
        return next((photo for photo in self.items if photo.uuid == uuid), None)

    def export_original(self, photo: Any, destination: Path, timeout: float) -> list[Path]:
        if self.export_error:
            raise self.export_error
        if self.export_outside is not None:
            self.export_outside.write_bytes(b"outside")
            return [self.export_outside]
        output: list[Path] = []
        for name, data in self.exports:
            path = destination / name
            path.write_bytes(data)
            output.append(path)
        return output


@pytest.fixture
def photo_factory() -> PhotoFactory:
    return make_photo
