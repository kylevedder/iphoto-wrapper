from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from iphoto_wrapper import AssetAvailability, MediaType, PhotoAsset, PhotoQuery


def test_photo_query_normalizes_media_types() -> None:
    query = PhotoQuery(media_types=("photo", MediaType.VIDEO))
    assert query.media_types == (MediaType.PHOTO, MediaType.VIDEO)
    assert query.to_dict()["media_types"] == ["photo", "video"]


@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"sort": "sideways"}, {"media_types": ("audio",)}])
def test_photo_query_rejects_invalid_values(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        PhotoQuery(**kwargs)  # type: ignore[arg-type]


def test_photo_asset_serializes_paths_dates_and_enums() -> None:
    created = datetime(2026, 7, 19, tzinfo=timezone.utc)
    asset = PhotoAsset(
        uuid="A",
        filename="A.jpeg",
        original_filename="IMG_A.JPG",
        media_type=MediaType.PHOTO,
        created_at=created,
        added_at=None,
        modified_at=None,
        width=10,
        height=20,
        duration=None,
        title=None,
        description=None,
        favorite=False,
        hidden=False,
        edited=False,
        live_photo=False,
        has_raw=False,
        albums=(),
        people=(),
        keywords=(),
        labels=(),
        place=None,
        uti="public.jpeg",
        original_filesize=12,
        availability=AssetAvailability.CLOUD_ONLY,
        preview_path=Path("/tmp/preview.jpeg"),
        local_original_path=None,
    )
    payload = asset.to_dict()
    assert payload["media_type"] == "photo"
    assert payload["availability"] == "cloud_only"
    assert payload["created_at"] == "2026-07-19T00:00:00+00:00"
    assert payload["preview_path"] == "/tmp/preview.jpeg"
