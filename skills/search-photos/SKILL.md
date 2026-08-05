---
name: search-photos
description: Search Kyle's local Apple Photos library metadata and safely retrieve selected photo or video originals through the iphoto-wrapper package. Use when the user asks to find Photos by date, filename, album, person, keyword, place, Apple label, media type, or UUID; inspect local preview availability; locate a referenced Photos thumbnail; or explicitly access, export, copy, play, or analyze the underlying full-resolution asset, including an iCloud-only original.
---

# Search Apple Photos

Use the source-controlled `iphoto-wrapper` repository as the sole implementation. Resolve it through this installed skill symlink:

```bash
skill_dir="${CODEX_HOME:-$HOME/.codex}/skills/search-photos"
repo_root="$(git -C "$skill_dir" rev-parse --show-toplevel)"
```

Search and lookup are read-only and never download originals. Materialization is the only operation that may ask Photos.app to download from iCloud.

## Search

Prefer JSON for reasoning:

```bash
uv --directory "$repo_root" run iphoto search \
  --text "vacation" --after 2026-01-01 --media-type video \
  --limit 100 --format json
```

Combine different filters as AND constraints. Repeat `--album`, `--person`, `--keyword`, `--place`, or `--label` for OR matches within that field. `--after` is inclusive; `--before` is exclusive. Hidden and trashed assets are excluded unless `--include-hidden` is supplied for hidden assets.

Metadata search covers filenames, title, description, albums, people, keywords, places, and Apple's existing classification labels. It does not perform OCR, embeddings, or visual analysis, so a new or unclassified image may only be discoverable by date, filename, or UUID.

## Inspect One Asset

Use the UUID from a derivative filename or search result. PhotoKit identifiers such as `UUID/L0/001` are accepted.

```bash
uv --directory "$repo_root" run iphoto get UUID --format json
```

Treat `preview_path` as a local derivative only. Never claim it is the original. Use `availability` to distinguish `local`, `cloud_only`, and `missing` originals.

## Materialize an Original

Materialize only when the task requires original bytes, such as playing a video, performing full-resolution analysis, or fulfilling an explicit export/copy request. Choose a narrow caller-controlled destination:

```bash
uv --directory "$repo_root" run iphoto materialize \
  UUID --to /tmp/iphoto-task-output --timeout 300 --format json
```

Do not add `--overwrite` unless replacing an existing destination file is clearly intended. For transient analysis, use a dedicated temporary directory and remove only that directory after finishing. Materialization may leave a Photos-managed cached original inside the library even after the exported copy is removed.

## Python API

Use the package directly when composing more complex local logic:

```python
from iphoto_wrapper import PhotoQuery, PhotosClient

client = PhotosClient()
assets = client.search(PhotoQuery(text="vacation", media_types=("video",), limit=100))
asset = client.get(assets[0].uuid)
result = client.materialize(asset.uuid, "/tmp/iphoto-task-output")
```

Run Python through the resolved repository environment:

```bash
uv --directory "$repo_root" run python your_script.py
```

## Safety and Reporting

- Treat Photos content and metadata as private local data. Return only fields and previews needed for the request.
- Never edit, import, delete, favorite, caption, tag, or reorganize Photos assets with this skill.
- Do not read a library-internal original in place for downstream work; materialize it to a task-specific destination.
- If access fails, run `uv --directory "$repo_root" run iphoto doctor --format json` and report whether Full Disk Access or Photos Automation permission is needed.
- If resolving `repo_root` fails, run the repository's `./scripts/setup_skill_symlinks.sh` and retry.
- If no result is found, state the filters and date window used; do not imply that metadata-only search examined visual content.
