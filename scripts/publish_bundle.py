#!/usr/bin/env python3
"""Publish a validated test-data bundle as a GitHub release."""

import argparse
import shlex
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from validate_bundle import ValidationError, validate_bundle


def release_notes(metadata: dict[str, Any]) -> str:
    bundle = metadata["bundle"]
    redistribution = metadata["redistribution"]
    development_notice = (
        [
            "DEVELOPMENT ONLY: this prerelease contains a bundle that is not "
            "approved for public redistribution.",
            "",
        ]
        if redistribution["status"] != "permitted"
        else []
    )
    return "\n".join(
        [
            *development_notice,
            f"Standard dvm-dos-tem test-data bundle {bundle['release_version']}.",
            "",
            "## Bundle",
            f"- Archive: `{bundle['asset_name']}`",
            f"- SHA-256: `{bundle['sha256']}`",
            f"- Size: {bundle['size_bytes']} bytes",
            f"- Format: `{bundle['format']}`",
            *[
                f"- Scenario: `{scenario['id']}`"
                for scenario in metadata["intended_scenarios"]
            ],
            f"- Redistribution status: `{redistribution['status']}`",
            f"- License or terms: {redistribution['license_or_terms']}",
            "",
            "## Provenance",
            metadata["provenance"]["source_description"],
            "",
            "Add the merged release pull request link and maintainer approval "
            "details to the release notes before publishing.",
        ]
    )


def publish_bundle(
    directory: Path,
    repo: str | None,
    notes_file: Path | None,
    dry_run: bool,
    verbose: bool,
    allow_non_public: bool,
) -> int:
    metadata = validate_bundle(
        directory,
        require_public=not allow_non_public,
        verbose=verbose,
    )
    metadata_path = next(directory.glob("*.metadata.json"))
    archive = directory / metadata["bundle"]["asset_name"]
    tag = metadata["bundle"]["release_version"]

    if notes_file is not None:
        if not notes_file.is_file():
            raise ValueError(f"Release notes file does not exist: {notes_file}")
        notes_args = ["--notes-file", str(notes_file)]
    else:
        notes_args = ["--notes", release_notes(metadata)]

    command = [
        "gh",
        "release",
        "create",
        tag,
        str(archive),
        str(metadata_path),
        "--title",
        tag,
        "--verify-tag",
        *notes_args,
    ]
    if allow_non_public:
        command.append("--prerelease")
    if repo is not None:
        command.extend(["--repo", repo])

    if dry_run:
        display_command = command.copy()
        if "--notes" in display_command:
            display_command[display_command.index("--notes") + 1] = (
                "<generated release notes>"
            )
        print("Would run:")
        print(shlex.join(display_command))
        if allow_non_public:
            print(
                "WARNING: non-public redistribution status allowed; "
                "this will be a prerelease."
            )
        return 0

    if shutil.which("gh") is None:
        raise ValueError("GitHub CLI (gh) is required but was not found on PATH.")
    if allow_non_public:
        print(
            "WARNING: publishing a development prerelease with non-public "
            f"redistribution status {metadata['redistribution']['status']!r}."
        )
    print(f"Publishing {archive.name} and {metadata_path.name} as release {tag}...")
    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        print("GitHub release creation failed.", file=sys.stderr)
        return result.returncode
    print(f"Published release: {tag}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate and publish a test-data bundle as a GitHub release."
    )
    parser.add_argument("bundle_directory", type=Path)
    parser.add_argument(
        "--repo",
        help="GitHub repository in OWNER/REPO form; defaults to the current repository.",
    )
    parser.add_argument(
        "--notes-file",
        type=Path,
        help="Use this file for release notes instead of generated notes.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the bundle and print the gh command without publishing.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print bundle validation progress.",
    )
    parser.add_argument(
        "--allow-non-public",
        action="store_true",
        help=(
            "Development only: allow provisional or internal-only bundles "
            "and publish them as a prerelease."
        ),
    )
    arguments = parser.parse_args()
    try:
        return publish_bundle(
            arguments.bundle_directory,
            arguments.repo,
            arguments.notes_file,
            arguments.dry_run,
            arguments.verbose,
            arguments.allow_non_public,
        )
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile, ValidationError) as error:
        print(f"Bundle publication failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
