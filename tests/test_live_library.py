from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from iphoto_wrapper import AssetAvailability, PhotoQuery, PhotosClient


pytestmark = pytest.mark.integration


def integration_enabled() -> bool:
    return os.environ.get("IPHOTO_WRAPPER_RUN_INTEGRATION") == "1"


def configured_test_uuid() -> str:
    uuid = os.environ.get("IPHOTO_WRAPPER_TEST_UUID")
    if not uuid:
        pytest.skip("set IPHOTO_WRAPPER_TEST_UUID to an explicitly selected local asset")
    return uuid


@pytest.fixture(scope="module")
def client() -> PhotosClient:
    if not integration_enabled():
        pytest.skip("set IPHOTO_WRAPPER_RUN_INTEGRATION=1 to read the live Photos library")
    return PhotosClient()


def test_library_lookup_round_trip(client: PhotosClient) -> None:
    assets = client.search(PhotoQuery(limit=1))
    assert assets
    asset = client.get(assets[0].uuid)
    assert asset is not None
    assert asset.uuid == assets[0].uuid


def test_cloud_only_assets_keep_local_previews(client: PhotosClient) -> None:
    assets = client.search(PhotoQuery(limit=10_000))
    cloud_only = [asset for asset in assets if asset.availability is AssetAvailability.CLOUD_ONLY]
    if not cloud_only:
        pytest.skip("this Photos library has no cloud-only assets")
    previews = [asset.preview_path for asset in cloud_only if asset.preview_path is not None]
    if not previews:
        pytest.skip("this Photos library has no local previews for cloud-only assets")
    assert all(preview.is_file() for preview in previews)


def test_materialize_configured_local_asset(client: PhotosClient) -> None:
    uuid = configured_test_uuid()
    asset = client.get(uuid)
    assert asset is not None
    if asset.availability is not AssetAvailability.LOCAL:
        pytest.skip("IPHOTO_WRAPPER_TEST_UUID does not identify a locally available asset")
    with TemporaryDirectory(prefix="iphoto-wrapper-integration-") as directory:
        result = client.materialize(uuid, directory)
        assert result.resources
        assert all(resource.byte_size > 0 for resource in result.resources)
        assert all(resource.path.is_file() for resource in result.resources)
        if asset.original_filesize is not None:
            assert any(
                resource.byte_size == asset.original_filesize for resource in result.resources
            )


@pytest.mark.cloud
def test_opt_in_cloud_download(client: PhotosClient) -> None:
    if os.environ.get("IPHOTO_WRAPPER_ALLOW_CLOUD_DOWNLOAD") != "1":
        pytest.skip("set IPHOTO_WRAPPER_ALLOW_CLOUD_DOWNLOAD=1 for a live iCloud download")
    uuid = os.environ.get("IPHOTO_WRAPPER_CLOUD_UUID")
    if not uuid:
        pytest.skip("set IPHOTO_WRAPPER_CLOUD_UUID to an explicitly approved cloud-only asset")
    asset = client.get(uuid)
    assert asset is not None and asset.availability is AssetAvailability.CLOUD_ONLY
    with TemporaryDirectory(prefix="iphoto-wrapper-cloud-") as directory:
        result = client.materialize(uuid, Path(directory))
        assert result.downloaded_from_cloud is True
        assert all(resource.path.is_file() and resource.byte_size > 0 for resource in result.resources)
