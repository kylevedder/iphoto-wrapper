# iphoto-wrapper

`iphoto-wrapper` is a typed, read-only Python interface to Apple Photos metadata
with explicit export of local or iCloud-backed originals. It uses `osxphotos`
behind a small stable API and never writes Photos database rows.

## Development

```sh
uv sync --all-extras
uv run pytest
uv run mypy src tests
```

The committed `uv.lock` makes local and CI dependency resolution reproducible.
Live-library tests are opt-in because hosted CI runners do not have a Photos
library or the required macOS privacy grants.

## Python API

```python
from pathlib import Path

from iphoto_wrapper import PhotoQuery, PhotosClient

client = PhotosClient()
assets = client.search(PhotoQuery(text="vacation", media_types=("video",)))

for asset in assets:
    print(asset.uuid, asset.created_at, asset.availability, asset.preview_path)

# This is the only operation that may download an iCloud original.
result = client.materialize(assets[0].uuid, Path("/tmp/photos-export"))
print(result.resources)
```

## CLI

```sh
uv run iphoto search --text vacation --media-type video --format json
uv run iphoto get UUID --format json
uv run iphoto materialize UUID --to /tmp/photos-export --format json
uv run iphoto doctor --format json
```

Metadata reads require Full Disk Access for the process running Python.
Materialization may also require macOS Automation permission to control
Photos.app. Search and lookup never trigger iCloud downloads.

## Live integration tests

Read-only tests against the current System Photos Library are deliberately
disabled by default:

```sh
IPHOTO_WRAPPER_RUN_INTEGRATION=1 uv run pytest tests/test_live_library.py
```

Set `IPHOTO_WRAPPER_TEST_UUID` to exercise lookup and local materialization for
an explicitly selected asset. A real iCloud download additionally requires
both `IPHOTO_WRAPPER_ALLOW_CLOUD_DOWNLOAD=1` and
`IPHOTO_WRAPPER_CLOUD_UUID`; normal test and CI runs never download originals.

## Codex skill

The reusable `search-photos` skill lives under `skills/` in this repository.
Link it into Codex's global skill directory with:

```bash
./scripts/setup_skill_symlinks.sh
```

The setup is idempotent. An existing `search-photos` path is moved to
`$CODEX_HOME/skill-backups/` (or `~/.codex/skill-backups/`) before the symlink
is created. Verify the installation without changing it with:

```bash
./scripts/setup_skill_symlinks.sh --check
```
