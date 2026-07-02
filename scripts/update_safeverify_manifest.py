#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flteval.harness.dataset import load_flt_dataset  # noqa: E402
from flteval.harness.safeverify import (  # noqa: E402
    DEFAULT_SAFE_VERIFY_REPO,
    SAFE_VERIFY_FILES,
    default_safeverify_checkout_path,
    ensure_safeverify_checkout,
)


def lean_versions_from_dataset(path: str, split: str) -> list[str]:
    versions = set()
    for row in load_flt_dataset(path, split=split):
        version = str(row["install_config"]["lean_version"]).removeprefix("v")
        versions.add(version)
    return sorted(versions)


def git_rev_parse(repo: Path, ref: str) -> str:
    result = subprocess.run(
        ["git", "rev-parse", f"{ref}^{{commit}}"],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


def git_fetch_tags(repo: Path) -> None:
    subprocess.run(
        ["git", "fetch", "--tags", "--force", "origin"],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    )


def load_existing_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text())


def build_manifest(
    *,
    versions: list[str],
    safeverify_path: Path,
    safeverify_version: str,
    repo_url: str,
    existing_manifest: dict[str, Any],
    accept_retags: bool,
) -> dict[str, Any]:
    manifest_versions = {}
    existing_versions = existing_manifest.get("versions", {})
    for version in versions:
        tag = f"{safeverify_version}-lean-{version}"
        commit = git_rev_parse(safeverify_path, tag)
        existing = existing_versions.get(version)
        if existing and existing.get("tag") == tag and existing.get("commit") != commit:
            if not accept_retags:
                raise RuntimeError(
                    f"{tag} moved from {existing['commit']} to {commit}. "
                    "Pass --accept-retags if this is intentional."
                )
        manifest_versions[version] = {"tag": tag, "commit": commit}

    return {
        "safeverify_version": safeverify_version,
        "repo_url": repo_url,
        "files": list(SAFE_VERIFY_FILES),
        "versions": manifest_versions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Update the SafeVerify manifest.")
    parser.add_argument("dataset_name", help="HF dataset name, JSON/JSONL file, or local dataset directory.")
    parser.add_argument("--split", default="test")
    parser.add_argument(
        "--safeverify-path",
        type=Path,
        default=default_safeverify_checkout_path(),
    )
    parser.add_argument("--safeverify-version", default="v1.0.7")
    parser.add_argument("--repo-url", default=DEFAULT_SAFE_VERIFY_REPO)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("flteval/resources/safeverify/manifest.json"),
    )
    parser.add_argument("--accept-retags", action="store_true")
    args = parser.parse_args()

    repo_url = args.repo_url
    safeverify_path = args.safeverify_path.expanduser()
    output_path = args.output if args.output.is_absolute() else ROOT / args.output

    ensure_safeverify_checkout(safeverify_path, repo_url)
    git_fetch_tags(safeverify_path)

    existing_manifest = load_existing_manifest(output_path)
    manifest = build_manifest(
        versions=lean_versions_from_dataset(args.dataset_name, args.split),
        safeverify_path=safeverify_path,
        safeverify_version=args.safeverify_version,
        repo_url=repo_url,
        existing_manifest=existing_manifest,
        accept_retags=args.accept_retags,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Wrote SafeVerify manifest with {len(manifest['versions'])} Lean versions")


if __name__ == "__main__":
    main()
