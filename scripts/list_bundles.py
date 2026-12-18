#!/usr/bin/env python3
"""Print published test-data bundle release and asset information."""

import argparse
import json
import shutil
import subprocess
import sys
from typing import Any


def gh_releases(repo: str | None, tag: str | None) -> list[dict[str, Any]]:
    endpoint = (
        f"repos/{repo}/releases/tags/{tag}"
        if repo is not None and tag is not None
        else f"repos/{repo}/releases"
        if repo is not None
        else f"repos/{{owner}}/{{repo}}/releases/tags/{tag}"
        if tag is not None
        else "repos/{owner}/{repo}/releases"
    )
    command = ["gh", "api", endpoint]
    if tag is None:
        command.extend(["--paginate", "--slurp"])
    result = subprocess.run(
        command,
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        message = result.stderr.strip() or "GitHub API request failed."
        raise RuntimeError(message)

    payload = json.loads(result.stdout)
    if tag is not None:
        return [payload]
    return [release for page in payload for release in page]


def sha256_digest(asset: dict[str, Any]) -> str | None:
    digest = asset.get("digest")
    if isinstance(digest, str) and digest.startswith("sha256:"):
        return digest.removeprefix("sha256:")
    return None


def asset_info(asset: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": asset["name"],
        "url": asset["browser_download_url"],
        "sha256": sha256_digest(asset),
        "size_bytes": asset["size"],
    }


def bundle_info(release: dict[str, Any]) -> dict[str, Any]:
    assets = [asset_info(asset) for asset in release.get("assets", [])]
    archives = [
        asset
        for asset in assets
        if asset["name"].endswith((".tar.gz", ".zip"))
    ]
    metadata = [
        asset for asset in assets if asset["name"].endswith(".metadata.json")
    ]
    return {
        "release_version": release["tag_name"],
        "release_url": release["html_url"],
        "is_prerelease": release["prerelease"],
        "published_at": release.get("published_at"),
        "archive": archives[0] if len(archives) == 1 else None,
        "metadata": metadata[0] if len(metadata) == 1 else None,
        "assets": assets,
    }


def select_releases(
    releases: list[dict[str, Any]], tag: str | None, include_prereleases: bool
) -> list[dict[str, Any]]:
    if tag is not None:
        return releases
    return [
        release
        for release in releases
        if not release["draft"]
        and (include_prereleases or not release["prerelease"])
    ]


def print_table(bundles: list[dict[str, Any]]) -> None:
    for bundle in bundles:
        archive = bundle["archive"]
        if archive is None:
            archive_summary = "archive unavailable"
        else:
            archive_summary = (
                f"{archive['size_bytes']} bytes, "
                f"sha256:{archive['sha256'] or 'unavailable'}"
            )
        print(
            f"{bundle['release_version']} "
            f"({'prerelease' if bundle['is_prerelease'] else 'release'})"
        )
        print(f"  release: {bundle['release_url']}")
        print(f"  archive: {archive_summary}")
        if archive is not None:
            print(f"    URL: {archive['url']}")
        if bundle["metadata"] is not None:
            print(f"  metadata: {bundle['metadata']['url']}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Print release URLs, SHA-256 digests, sizes, and metadata for "
            "published test-data bundles."
        )
    )
    parser.add_argument(
        "--repo",
        help="GitHub repository in OWNER/REPO form; defaults to the current repository.",
    )
    parser.add_argument(
        "--tag",
        help="Show one release tag instead of listing all stable releases.",
    )
    parser.add_argument(
        "--include-prereleases",
        action="store_true",
        help="Include development prereleases when listing releases.",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Print a human-readable summary instead of JSON.",
    )
    arguments = parser.parse_args()

    if shutil.which("gh") is None:
        print(
            "GitHub CLI (gh) is required but was not found on PATH.",
            file=sys.stderr,
        )
        return 1
    try:
        releases = gh_releases(arguments.repo, arguments.tag)
        releases = select_releases(
            releases, arguments.tag, arguments.include_prereleases
        )
        bundles = [bundle_info(release) for release in releases]
    except (OSError, RuntimeError, json.JSONDecodeError, KeyError) as error:
        print(f"Could not read published bundles: {error}", file=sys.stderr)
        return 1

    if arguments.pretty:
        print_table(bundles)
    else:
        print(json.dumps({"bundles": bundles}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
