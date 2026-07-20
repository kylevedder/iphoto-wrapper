from __future__ import annotations

from pathlib import Path

import pytest

from iphoto_wrapper import (
    AssetNotFoundError,
    DestinationConflictError,
    MaterializationError,
    MaterializationProgress,
    PhotosClient,
)

from tests.conftest import FakeBackend, PhotoFactory


def test_materialize_cloud_original_and_report_progress(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    data = b"underlying-video"
    preview = tmp_path / "preview.jpeg"
    preview.write_bytes(b"preview")
    photo = photo_factory(
        "CLOUD",
        original_filename="IMG_0001.MOV",
        ismovie=True,
        iscloudasset=True,
        incloud=True,
        derivatives=(preview,),
        original_filesize=len(data),
    )
    backend = FakeBackend([photo], exports=[("IMG_0001.MOV", data)])
    client = PhotosClient(_backend=backend)
    destination = tmp_path / "export"
    progress: list[MaterializationProgress] = []

    result = client.materialize("CLOUD", destination, progress=progress.append)

    assert result.downloaded_from_cloud is True
    assert result.resources[0].path.read_bytes() == data
    assert [item.phase for item in progress] == ["preparing", "downloading", "verifying", "complete"]
    assert not list(destination.glob(".iphoto-*"))


def test_materialize_local_original(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    original = tmp_path / "library.mov"
    original.write_bytes(b"local")
    photo = photo_factory("LOCAL", path=original, original_filesize=5, ismovie=True)
    client = PhotosClient(_backend=FakeBackend([photo], exports=[("IMG_LOCAL.MOV", b"local")]))

    result = client.materialize("LOCAL", tmp_path / "out")

    assert result.downloaded_from_cloud is False
    assert result.resources[0].byte_size == 5


def test_materialize_rejects_conflict_without_overwrite(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    original = tmp_path / "library.jpeg"
    original.write_bytes(b"data")
    photo = photo_factory("A", path=original, original_filesize=4)
    backend = FakeBackend([photo], exports=[("IMG_A.JPG", b"data")])
    destination = tmp_path / "out"
    destination.mkdir()
    existing = destination / "IMG_A.JPG"
    existing.write_bytes(b"keep")

    with pytest.raises(DestinationConflictError):
        PhotosClient(_backend=backend).materialize("A", destination)
    assert existing.read_bytes() == b"keep"
    assert not list(destination.glob(".iphoto-*"))


def test_materialize_overwrite_is_explicit(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    original = tmp_path / "library.jpeg"
    original.write_bytes(b"new")
    photo = photo_factory("A", path=original, original_filesize=3)
    backend = FakeBackend([photo], exports=[("IMG_A.JPG", b"new")])
    destination = tmp_path / "out"
    destination.mkdir()
    target = destination / "IMG_A.JPG"
    target.write_bytes(b"old")

    PhotosClient(_backend=backend).materialize("A", destination, overwrite=True)
    assert target.read_bytes() == b"new"


def test_materialize_rejects_wrong_size_and_cleans_staging(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    original = tmp_path / "library.jpeg"
    original.write_bytes(b"expected")
    photo = photo_factory("A", path=original, original_filesize=8)
    backend = FakeBackend([photo], exports=[("IMG_A.JPG", b"wrong")])
    destination = tmp_path / "out"

    with pytest.raises(MaterializationError, match="expected 8-byte"):
        PhotosClient(_backend=backend).materialize("A", destination)
    assert not (destination / "IMG_A.JPG").exists()
    assert not list(destination.glob(".iphoto-*"))


def test_materialize_rejects_export_outside_staging(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    original = tmp_path / "library.jpeg"
    original.write_bytes(b"data")
    outside = tmp_path / "outside.jpeg"
    photo = photo_factory("A", path=original, original_filesize=4)
    backend = FakeBackend([photo], export_outside=outside)

    with pytest.raises(MaterializationError, match="outside the staging"):
        PhotosClient(_backend=backend).materialize("A", tmp_path / "out")


def test_materialize_missing_and_unknown_fail_before_writes(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    missing = photo_factory("MISSING")
    client = PhotosClient(_backend=FakeBackend([missing]))
    with pytest.raises(MaterializationError, match="not recoverable"):
        client.materialize("MISSING", tmp_path / "out")
    with pytest.raises(AssetNotFoundError):
        client.materialize("UNKNOWN", tmp_path / "out")


def test_materialize_validates_timeout(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    client = PhotosClient(_backend=FakeBackend([photo_factory("A")]))
    with pytest.raises(ValueError, match="timeout"):
        client.materialize("A", tmp_path, timeout=0)
