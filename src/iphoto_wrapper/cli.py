from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Sequence

from .client import PhotosClient
from .errors import PhotosWrapperError
from .models import MediaType, PhotoQuery


def _datetime(value: str) -> datetime:
    raw = value.strip()
    try:
        if len(raw) == 10:
            return datetime.combine(date.fromisoformat(raw), time.min).astimezone()
        parsed = datetime.fromisoformat(raw)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"invalid date or datetime: {value}") from error
    return parsed.astimezone() if parsed.tzinfo is None else parsed


def _format_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("text", "json"), default="text")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="iphoto", description="Read and explicitly export Apple Photos assets.")
    parser.add_argument("--library", help="Photos library path; defaults to the current/System library.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search = subparsers.add_parser("search", help="Search Photos metadata without downloading originals.")
    search.add_argument("--text")
    search.add_argument("--after", type=_datetime, help="Inclusive local date or ISO datetime.")
    search.add_argument("--before", type=_datetime, help="Exclusive local date or ISO datetime.")
    search.add_argument("--media-type", action="append", choices=("photo", "video"), default=[])
    search.add_argument("--album", action="append", default=[])
    search.add_argument("--person", action="append", default=[])
    search.add_argument("--keyword", action="append", default=[])
    search.add_argument("--place", action="append", default=[])
    search.add_argument("--label", action="append", default=[])
    favorite = search.add_mutually_exclusive_group()
    favorite.add_argument("--favorite", action="store_true", dest="favorite", default=None)
    favorite.add_argument("--not-favorite", action="store_false", dest="favorite")
    search.add_argument("--include-hidden", action="store_true")
    search.add_argument("--limit", type=int, default=100)
    search.add_argument("--sort", choices=("newest", "oldest"), default="newest")
    _format_parser(search)

    get = subparsers.add_parser("get", help="Look up one non-trashed asset by UUID.")
    get.add_argument("uuid")
    _format_parser(get)

    materialize = subparsers.add_parser(
        "materialize",
        help="Explicitly export an original, downloading from iCloud when needed.",
    )
    materialize.add_argument("uuid")
    materialize.add_argument("--to", required=True, type=Path, dest="destination")
    materialize.add_argument("--overwrite", action="store_true")
    materialize.add_argument("--timeout", type=float, default=300)
    _format_parser(materialize)

    doctor = subparsers.add_parser("doctor", help="Validate read-only Photos library access.")
    _format_parser(doctor)
    return parser


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _text_asset(payload: dict[str, Any]) -> None:
    print(
        f"{payload['uuid']} | {payload['media_type']} | {payload['created_at']} | "
        f"{payload['availability']} | {payload['original_filename']}"
    )
    if payload.get("preview_path"):
        print(f"  preview: {payload['preview_path']}")


def _run(args: argparse.Namespace) -> int:
    client = PhotosClient(library_path=args.library)
    if args.command == "search":
        query = PhotoQuery(
            text=args.text,
            after=args.after,
            before=args.before,
            media_types=tuple(MediaType(value) for value in args.media_type),
            albums=tuple(args.album),
            people=tuple(args.person),
            keywords=tuple(args.keyword),
            places=tuple(args.place),
            labels=tuple(args.label),
            favorite=args.favorite,
            include_hidden=args.include_hidden,
            limit=args.limit,
            sort=args.sort,
        )
        assets = client.search(query)
        asset_payloads: list[dict[str, Any]] = [asset.to_dict() for asset in assets]
        payload: dict[str, Any] = {"query": query.to_dict(), "count": len(assets), "assets": asset_payloads}
        if args.format == "json":
            _print_json(payload)
        else:
            print(f"count={len(assets)}")
            for asset_payload in asset_payloads:
                _text_asset(asset_payload)
        return 0

    if args.command == "get":
        asset = client.get(args.uuid)
        if asset is None:
            payload = {"found": False, "uuid": args.uuid}
            if args.format == "json":
                _print_json(payload)
            else:
                print(f"No asset found for {args.uuid}")
            return 1
        asset_payload = asset.to_dict()
        payload = {"found": True, "asset": asset_payload}
        if args.format == "json":
            _print_json(payload)
        else:
            _text_asset(asset_payload)
        return 0

    if args.command == "materialize":
        result = client.materialize(
            args.uuid,
            args.destination,
            overwrite=args.overwrite,
            timeout=args.timeout,
        )
        payload = result.to_dict()
        if args.format == "json":
            _print_json(payload)
        else:
            print(f"uuid={result.uuid} downloaded_from_cloud={result.downloaded_from_cloud}")
            for resource in result.resources:
                print(f"- {resource.path} ({resource.byte_size} bytes)")
        return 0

    if args.command == "doctor":
        info = client.info()
        payload = {"ok": True, "library": info.to_dict()}
        if args.format == "json":
            _print_json(payload)
        else:
            print(f"ok library={info.library_path} assets={info.asset_count} db_version={info.database_version}")
        return 0
    raise AssertionError(f"unknown command: {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (PhotosWrapperError, ValueError, OSError) as error:
        if getattr(args, "format", "text") == "json":
            print(
                json.dumps({"ok": False, "error": {"type": type(error).__name__, "message": str(error)}}),
                file=sys.stderr,
            )
        else:
            print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
