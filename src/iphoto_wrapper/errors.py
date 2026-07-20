from __future__ import annotations


class PhotosWrapperError(RuntimeError):
    """Base error raised by iphoto-wrapper."""


class PhotosAccessError(PhotosWrapperError):
    """Raised when macOS denies access to Photos data or automation."""


class UnsupportedLibraryError(PhotosWrapperError):
    """Raised when the Photos library cannot be parsed safely."""


class AssetNotFoundError(PhotosWrapperError):
    """Raised when an asset UUID is not present in the selected library."""


class MaterializationError(PhotosWrapperError):
    """Raised when an original cannot be exported safely."""


class MaterializationTimeoutError(MaterializationError):
    """Raised when Photos does not finish an export before the deadline."""


class DestinationConflictError(MaterializationError):
    """Raised when a materialized filename already exists."""
