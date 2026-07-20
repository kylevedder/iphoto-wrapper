from __future__ import annotations

import os
import shlex
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Iterable

from ._backend import OsxPhotosBackend, PhotosBackend
from .errors import (
    AssetNotFoundError,
    DestinationConflictError,
    MaterializationError,
)
from .models import (
    AssetAvailability,
    LibraryInfo,
    MaterializationProgress,
    MaterializationResult,
    MaterializedResource,
    MediaType,
    PhotoAsset,
    PhotoQuery,
    ProgressCallback,
    compact_strings,
)


def _safe_attr(item: Any, name: str, default: Any = None) -> Any:
    try:
        return getattr(item, name)
    except Exception:
        return default


def _safe_nested(item: Any, *names: str, default: Any = None) -> Any:
    current = item
    for name in names:
        current = _safe_attr(current, name, default)
        if current is default:
            return default
    return current


def _existing_file(value: Any) -> Path | None:
    if not value:
        return None
    path = Path(str(value)).expanduser()
    try:
        return path if path.is_file() else None
    except OSError:
        return None


def _best_preview(paths: Iterable[Any]) -> Path | None:
    candidates: list[tuple[int, str, Path]] = []
    for value in paths:
        path = _existing_file(value)
        if path is None:
            continue
        try:
            candidates.append((path.stat().st_size, path.name.casefold(), path))
        except OSError:
            continue
    return max(candidates, default=(0, "", None))[2]


def _availability(photo: Any, local_original: Path | None) -> AssetAvailability:
    if local_original is not None:
        return AssetAvailability.LOCAL
    is_cloud = bool(_safe_attr(photo, "iscloudasset", False))
    in_cloud = _safe_attr(photo, "incloud", None)
    if is_cloud and in_cloud is not False:
        return AssetAvailability.CLOUD_ONLY
    return AssetAvailability.MISSING


def _optional_int(value: Any) -> int | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _optional_float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.astimezone().astimezone(timezone.utc)
    return value.astimezone(timezone.utc)


def _date_in_range(value: datetime | None, after: datetime | None, before: datetime | None) -> bool:
    if value is None:
        return after is None and before is None
    comparable = _as_utc(value)
    if after is not None and comparable < _as_utc(after):
        return False
    if before is not None and comparable >= _as_utc(before):
        return False
    return True


def _matches_any_exact(values: Iterable[str], requested: Iterable[str]) -> bool:
    wanted = {value.strip().casefold() for value in requested if value.strip()}
    if not wanted:
        return True
    available = {value.strip().casefold() for value in values if value.strip()}
    return bool(wanted & available)


def _matches_any_substring(values: Iterable[str], requested: Iterable[str]) -> bool:
    wanted = [value.strip().casefold() for value in requested if value.strip()]
    if not wanted:
        return True
    available = [value.strip().casefold() for value in values if value.strip()]
    return any(needle in value for needle in wanted for value in available)


def _search_values(asset: PhotoAsset) -> tuple[str, ...]:
    return compact_strings(
        (
            asset.uuid,
            asset.filename,
            asset.original_filename,
            asset.title,
            asset.description,
            asset.place,
            *asset.albums,
            *asset.people,
            *asset.keywords,
            *asset.labels,
        )
    )


def _text_rank(asset: PhotoAsset, text: str | None) -> int | None:
    query = (text or "").strip().casefold()
    if not query:
        return 0
    try:
        tokens = [token.casefold() for token in shlex.split(query) if token.strip()]
    except ValueError:
        tokens = query.split()
    values = tuple(value.casefold() for value in _search_values(asset))
    haystack = "\n".join(values)
    if not tokens or not all(token in haystack for token in tokens):
        return None
    primary = (
        asset.uuid.casefold(),
        asset.filename.casefold(),
        asset.original_filename.casefold(),
        (asset.title or "").casefold(),
    )
    if query in primary:
        return 3
    if any(query in value for value in values):
        return 2
    return 1


class PhotosClient:
    def __init__(
        self,
        library_path: str | Path | None = None,
        *,
        _backend: PhotosBackend | None = None,
    ) -> None:
        self._backend = _backend or OsxPhotosBackend(library_path)

    @property
    def library_path(self) -> Path:
        return self._backend.library_path

    def get(self, uuid: str) -> PhotoAsset | None:
        normalized = uuid.strip().split("/", 1)[0]
        if not normalized:
            raise ValueError("uuid must not be empty")
        photo = self._backend.get_photo(normalized)
        if photo is None or bool(_safe_attr(photo, "intrash", False)):
            return None
        return self._to_asset(photo)

    def search(self, query: PhotoQuery | None = None) -> list[PhotoAsset]:
        query = query or PhotoQuery()
        matches: list[tuple[int, PhotoAsset]] = []
        media_types = {MediaType(value) for value in query.media_types}
        for photo in self._backend.photos():
            if bool(_safe_attr(photo, "intrash", False)):
                continue
            asset = self._to_asset(photo)
            if asset.hidden and not query.include_hidden:
                continue
            if media_types and asset.media_type not in media_types:
                continue
            if query.favorite is not None and asset.favorite is not query.favorite:
                continue
            if not _date_in_range(asset.created_at, query.after, query.before):
                continue
            if not _matches_any_exact(asset.albums, query.albums):
                continue
            if not _matches_any_exact(asset.people, query.people):
                continue
            if not _matches_any_exact(asset.keywords, query.keywords):
                continue
            if not _matches_any_exact(asset.labels, query.labels):
                continue
            if not _matches_any_substring((asset.place or "",), query.places):
                continue
            rank = _text_rank(asset, query.text)
            if rank is None:
                continue
            matches.append((rank, asset))

        if query.sort == "newest":
            matches.sort(
                key=lambda item: (
                    item[1].created_at.timestamp() if item[1].created_at else float("-inf"),
                    item[1].uuid,
                ),
                reverse=True,
            )
        else:
            matches.sort(
                key=lambda item: (
                    item[1].created_at is None,
                    item[1].created_at.timestamp() if item[1].created_at else float("inf"),
                    item[1].uuid,
                )
            )
        matches.sort(key=lambda item: item[0], reverse=True)
        return [asset for _, asset in matches[: query.limit]]

    def info(self) -> LibraryInfo:
        count = sum(1 for _ in self._backend.photos())
        return LibraryInfo(
            library_path=self._backend.library_path,
            database_path=self._backend.database_path,
            database_version=self._backend.database_version,
            photos_version=self._backend.photos_version,
            asset_count=count,
        )

    def materialize(
        self,
        uuid: str,
        destination: str | Path,
        *,
        overwrite: bool = False,
        timeout: float = 300,
        progress: ProgressCallback | None = None,
    ) -> MaterializationResult:
        if timeout <= 0:
            raise ValueError("timeout must be > 0")
        normalized = uuid.strip().split("/", 1)[0]
        photo = self._backend.get_photo(normalized)
        if photo is None or bool(_safe_attr(photo, "intrash", False)):
            raise AssetNotFoundError(f"No Photos asset found for UUID {normalized}")
        asset = self._to_asset(photo)
        if asset.availability is AssetAvailability.MISSING:
            raise MaterializationError(
                f"The original for {normalized} is unavailable locally and is not recoverable from iCloud"
            )

        destination_path = Path(destination).expanduser().resolve()
        if destination_path.exists() and not destination_path.is_dir():
            raise MaterializationError(f"Destination is not a directory: {destination_path}")
        destination_path.mkdir(parents=True, exist_ok=True)
        started = perf_counter()
        self._notify(progress, normalized, "preparing", bytes_total=asset.original_filesize)

        with tempfile.TemporaryDirectory(prefix=".iphoto-", dir=destination_path) as staging_value:
            staging = Path(staging_value)
            phase = "downloading" if asset.availability is AssetAvailability.CLOUD_ONLY else "exporting"
            self._notify(progress, normalized, phase, bytes_total=asset.original_filesize)
            exported = self._backend.export_original(photo, staging, timeout)
            self._notify(progress, normalized, "verifying", bytes_total=asset.original_filesize)
            verified = self._verify_exports(exported, staging, asset)
            targets = [destination_path / source.name for source in verified]
            if len({target.name.casefold() for target in targets}) != len(targets):
                raise MaterializationError("Photos exported duplicate filenames")
            conflicts = [target for target in targets if target.exists()]
            if conflicts and not overwrite:
                names = ", ".join(target.name for target in conflicts)
                raise DestinationConflictError(f"Destination already contains: {names}")

            resources: list[MaterializedResource] = []
            for source, target in zip(verified, targets):
                if overwrite:
                    os.replace(source, target)
                else:
                    os.link(source, target)
                    source.unlink()
                resources.append(MaterializedResource(path=target, byte_size=target.stat().st_size))

        elapsed = perf_counter() - started
        total_bytes = sum(resource.byte_size for resource in resources)
        self._notify(
            progress,
            normalized,
            "complete",
            bytes_written=total_bytes,
            bytes_total=asset.original_filesize,
        )
        return MaterializationResult(
            uuid=normalized,
            resources=tuple(resources),
            downloaded_from_cloud=asset.availability is AssetAvailability.CLOUD_ONLY,
            elapsed_seconds=elapsed,
        )

    @staticmethod
    def _notify(
        progress: ProgressCallback | None,
        uuid: str,
        phase: str,
        *,
        bytes_written: int | None = None,
        bytes_total: int | None = None,
    ) -> None:
        if progress is None:
            return
        progress(
            MaterializationProgress(
                uuid=uuid,
                phase=phase,  # type: ignore[arg-type]
                bytes_written=bytes_written,
                bytes_total=bytes_total,
            )
        )

    @staticmethod
    def _verify_exports(exported: Iterable[Path], staging: Path, asset: PhotoAsset) -> list[Path]:
        root = staging.resolve()
        verified: list[Path] = []
        for value in exported:
            path = Path(value).resolve()
            try:
                path.relative_to(root)
            except ValueError as error:
                raise MaterializationError(f"Photos exported outside the staging directory: {path}") from error
            if not path.is_file():
                raise MaterializationError(f"Photos reported a missing export: {path}")
            if path.stat().st_size <= 0:
                raise MaterializationError(f"Photos exported an empty file: {path.name}")
            verified.append(path)
        if not verified:
            raise MaterializationError("Photos did not export any files")
        if asset.original_filesize is not None:
            sizes = {path.stat().st_size for path in verified}
            if asset.original_filesize not in sizes:
                raise MaterializationError(
                    f"Exported resources do not contain the expected {asset.original_filesize}-byte original"
                )
        return verified

    @staticmethod
    def _to_asset(photo: Any) -> PhotoAsset:
        local_original = _existing_file(_safe_attr(photo, "path"))
        place = _safe_nested(photo, "place", "name")
        duration = _optional_float(_safe_nested(photo, "exif_info", "duration"))
        media_type = MediaType.VIDEO if bool(_safe_attr(photo, "ismovie", False)) else MediaType.PHOTO
        return PhotoAsset(
            uuid=str(_safe_attr(photo, "uuid", "")),
            filename=str(_safe_attr(photo, "filename", "")),
            original_filename=str(_safe_attr(photo, "original_filename", "")),
            media_type=media_type,
            created_at=_safe_attr(photo, "date"),
            added_at=_safe_attr(photo, "date_added"),
            modified_at=_safe_attr(photo, "date_modified"),
            width=_optional_int(_safe_attr(photo, "original_width", _safe_attr(photo, "width"))),
            height=_optional_int(_safe_attr(photo, "original_height", _safe_attr(photo, "height"))),
            duration=duration,
            title=_safe_attr(photo, "title"),
            description=_safe_attr(photo, "description"),
            favorite=bool(_safe_attr(photo, "favorite", False)),
            hidden=bool(_safe_attr(photo, "hidden", False)),
            edited=bool(_safe_attr(photo, "hasadjustments", False)),
            live_photo=bool(_safe_attr(photo, "live_photo", False)),
            has_raw=bool(_safe_attr(photo, "has_raw", False)),
            albums=compact_strings(_safe_attr(photo, "albums", ())),
            people=compact_strings(_safe_attr(photo, "persons", ())),
            keywords=compact_strings(_safe_attr(photo, "keywords", ())),
            labels=compact_strings(_safe_nested(photo, "search_info", "labels", default=())),
            place=str(place) if place else None,
            uti=_safe_attr(photo, "uti"),
            original_filesize=_optional_int(_safe_attr(photo, "original_filesize")),
            availability=_availability(photo, local_original),
            preview_path=_best_preview(_safe_attr(photo, "path_derivatives", ())),
            local_original_path=local_original,
        )
