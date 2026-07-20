from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from iphoto_wrapper import AssetAvailability, MediaType, PhotoQuery, PhotosClient

from tests.conftest import FakeBackend, PhotoFactory


def test_search_tokens_rank_and_filters(photo_factory: PhotoFactory, tmp_path: Path) -> None:
    small = tmp_path / "small.jpeg"
    large = tmp_path / "large.jpeg"
    small.write_bytes(b"x")
    large.write_bytes(b"x" * 20)
    now = datetime(2026, 7, 19, tzinfo=timezone.utc)
    exact = photo_factory(
        "EXACT",
        title="Family trip",
        albums=("Vacation",),
        persons=("Alice",),
        keywords=("Beach",),
        labels=("Ocean",),
        place="San Diego, California",
        date=now - timedelta(days=3),
        derivatives=(small, large),
        iscloudasset=True,
        incloud=True,
    )
    token_match = photo_factory(
        "TOKEN",
        title="Family portrait",
        albums=("Trip",),
        persons=("Alice",),
        date=now,
    )
    hidden = photo_factory("HIDDEN", title="Family trip", hidden=True, date=now + timedelta(days=1))
    trashed = photo_factory("TRASH", title="Family trip", intrash=True, date=now + timedelta(days=2))
    client = PhotosClient(_backend=FakeBackend([token_match, hidden, exact, trashed]))

    results = client.search(
        PhotoQuery(
            text="family trip",
            people=("alice", "bob"),
            limit=10,
        )
    )

    assert [asset.uuid for asset in results] == ["EXACT", "TOKEN"]
    assert results[0].preview_path == large
    assert results[0].availability is AssetAvailability.CLOUD_ONLY


def test_search_explicit_fields_are_and_across_or_within(photo_factory: PhotoFactory) -> None:
    first = photo_factory("A", albums=("Trips",), labels=("Bicycle",), place="San Francisco")
    second = photo_factory("B", albums=("Trips",), labels=("Dog",), place="Oakland")
    third = photo_factory("C", albums=("Work",), labels=("Bicycle",), place="San Francisco")
    client = PhotosClient(_backend=FakeBackend([first, second, third]))

    results = client.search(
        PhotoQuery(albums=("Trips", "Favorites"), labels=("Bicycle",), places=("Francisco",))
    )
    assert [asset.uuid for asset in results] == ["A"]


def test_search_date_media_favorite_and_sort(photo_factory: PhotoFactory) -> None:
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    older = photo_factory("OLD", date=base, favorite=True, ismovie=True)
    newer = photo_factory("NEW", date=base + timedelta(days=2), favorite=True, ismovie=True)
    photo = photo_factory("PHOTO", date=base + timedelta(days=1), favorite=True)
    client = PhotosClient(_backend=FakeBackend([older, newer, photo]))

    results = client.search(
        PhotoQuery(
            after=base,
            before=base + timedelta(days=3),
            media_types=(MediaType.VIDEO,),
            favorite=True,
            sort="oldest",
        )
    )
    assert [asset.uuid for asset in results] == ["OLD", "NEW"]


def test_oldest_sort_keeps_unknown_dates_last(photo_factory: PhotoFactory) -> None:
    dated = photo_factory("DATED", date=datetime(2026, 1, 1, tzinfo=timezone.utc))
    unknown = photo_factory("UNKNOWN")
    client = PhotosClient(_backend=FakeBackend([unknown, dated]))
    assert [asset.uuid for asset in client.search(PhotoQuery(sort="oldest"))] == ["DATED", "UNKNOWN"]


def test_get_accepts_photokit_identifier_and_excludes_trash(photo_factory: PhotoFactory) -> None:
    visible = photo_factory("UUID")
    trashed = photo_factory("TRASH", intrash=True)
    client = PhotosClient(_backend=FakeBackend([visible, trashed]))

    assert client.get("UUID/L0/001").uuid == "UUID"  # type: ignore[union-attr]
    assert client.get("TRASH") is None
    assert client.get("MISSING") is None


def test_info_uses_backend_metadata(photo_factory: PhotoFactory) -> None:
    client = PhotosClient(_backend=FakeBackend([photo_factory("A"), photo_factory("B")]))
    info = client.info()
    assert info.asset_count == 2
    assert info.database_version == "5001"
