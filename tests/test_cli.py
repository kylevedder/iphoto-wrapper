from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from iphoto_wrapper import (
    AssetAvailability,
    LibraryInfo,
    MaterializationResult,
    MaterializedResource,
    MediaType,
    PhotoAsset,
)
from iphoto_wrapper import cli


def asset() -> PhotoAsset:
    return PhotoAsset(
        uuid="A",
        filename="A.mov",
        original_filename="IMG_A.MOV",
        media_type=MediaType.VIDEO,
        created_at=datetime(2026, 7, 19, tzinfo=timezone.utc),
        added_at=None,
        modified_at=None,
        width=1920,
        height=1080,
        duration=12.0,
        title="Trip",
        description=None,
        favorite=False,
        hidden=False,
        edited=False,
        live_photo=False,
        has_raw=False,
        albums=("Travel",),
        people=(),
        keywords=(),
        labels=(),
        place=None,
        uti="com.apple.quicktime-movie",
        original_filesize=3,
        availability=AssetAvailability.LOCAL,
        preview_path=Path("/tmp/A.jpeg"),
        local_original_path=Path("/tmp/A.mov"),
    )


class FakeClient:
    def __init__(self, library_path: str | Path | None = None) -> None:
        self.library_path = library_path

    def search(self, query: Any) -> list[PhotoAsset]:
        return [asset()]

    def get(self, uuid: str) -> PhotoAsset | None:
        return asset() if uuid == "A" else None

    def materialize(
        self,
        uuid: str,
        destination: str | Path,
        *,
        overwrite: bool = False,
        timeout: float = 300,
    ) -> MaterializationResult:
        return MaterializationResult(
            uuid=uuid,
            resources=(MaterializedResource(Path(destination) / "IMG_A.MOV", 3),),
            downloaded_from_cloud=False,
            elapsed_seconds=0.1,
        )

    def info(self) -> LibraryInfo:
        return LibraryInfo(Path("/Photos.photoslibrary"), Path("/Photos.sqlite"), "5001", 11.1, 1)


def test_search_json_uses_public_model(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cli, "PhotosClient", FakeClient)
    assert cli.main(["search", "--text", "trip", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["assets"][0]["uuid"] == "A"
    assert payload["assets"][0]["availability"] == "local"


def test_get_missing_returns_one(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cli, "PhotosClient", FakeClient)
    assert cli.main(["get", "MISSING", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["found"] is False


def test_materialize_and_doctor_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(cli, "PhotosClient", FakeClient)
    assert cli.main(["materialize", "A", "--to", str(tmp_path), "--format", "json"]) == 0
    materialized = json.loads(capsys.readouterr().out)
    assert materialized["resources"][0]["byte_size"] == 3
    assert cli.main(["doctor", "--format", "json"]) == 0
    doctor = json.loads(capsys.readouterr().out)
    assert doctor["ok"] is True
    assert doctor["library"]["asset_count"] == 1
