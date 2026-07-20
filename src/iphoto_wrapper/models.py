from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Literal, Mapping, Sequence


class AssetAvailability(str, Enum):
    LOCAL = "local"
    CLOUD_ONLY = "cloud_only"
    MISSING = "missing"


class MediaType(str, Enum):
    PHOTO = "photo"
    VIDEO = "video"


SortOrder = Literal["newest", "oldest"]


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, tuple):
        return [_json_value(item) for item in value]
    if isinstance(value, list):
        return [_json_value(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    return value


class JsonModel:
    def to_dict(self) -> dict[str, Any]:
        return {name: _json_value(value) for name, value in vars(self).items()}


@dataclass(frozen=True)
class PhotoQuery(JsonModel):
    text: str | None = None
    after: datetime | None = None
    before: datetime | None = None
    media_types: tuple[MediaType | str, ...] = ()
    albums: tuple[str, ...] = ()
    people: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    places: tuple[str, ...] = ()
    labels: tuple[str, ...] = ()
    favorite: bool | None = None
    include_hidden: bool = False
    limit: int = 100
    sort: SortOrder = "newest"

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise ValueError("limit must be >= 1")
        if self.sort not in ("newest", "oldest"):
            raise ValueError("sort must be 'newest' or 'oldest'")
        normalized_media: list[MediaType] = []
        for media_type in self.media_types:
            try:
                normalized_media.append(MediaType(media_type))
            except ValueError as error:
                raise ValueError(f"unsupported media type: {media_type}") from error
        object.__setattr__(self, "media_types", tuple(normalized_media))


@dataclass(frozen=True)
class PhotoAsset(JsonModel):
    uuid: str
    filename: str
    original_filename: str
    media_type: MediaType
    created_at: datetime | None
    added_at: datetime | None
    modified_at: datetime | None
    width: int | None
    height: int | None
    duration: float | None
    title: str | None
    description: str | None
    favorite: bool
    hidden: bool
    edited: bool
    live_photo: bool
    has_raw: bool
    albums: tuple[str, ...]
    people: tuple[str, ...]
    keywords: tuple[str, ...]
    labels: tuple[str, ...]
    place: str | None
    uti: str | None
    original_filesize: int | None
    availability: AssetAvailability
    preview_path: Path | None
    local_original_path: Path | None


@dataclass(frozen=True)
class MaterializedResource(JsonModel):
    path: Path
    byte_size: int


@dataclass(frozen=True)
class MaterializationResult(JsonModel):
    uuid: str
    resources: tuple[MaterializedResource, ...]
    downloaded_from_cloud: bool
    elapsed_seconds: float


@dataclass(frozen=True)
class MaterializationProgress(JsonModel):
    uuid: str
    phase: Literal["preparing", "downloading", "exporting", "verifying", "complete"]
    bytes_written: int | None = None
    bytes_total: int | None = None
    detail: str | None = None


ProgressCallback = Callable[[MaterializationProgress], None]


@dataclass(frozen=True)
class LibraryInfo(JsonModel):
    library_path: Path
    database_path: Path
    database_version: str
    photos_version: float
    asset_count: int


def compact_strings(values: Sequence[Any] | None) -> tuple[str, ...]:
    if not values:
        return ()
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        text = str(value).strip()
        folded = text.casefold()
        if text and folded not in seen:
            seen.add(folded)
            output.append(text)
    return tuple(output)
