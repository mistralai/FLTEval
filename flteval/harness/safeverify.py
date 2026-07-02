from __future__ import annotations

import json
import os
import subprocess
from importlib import resources
from pathlib import Path
from typing import Any

SAFE_VERIFY_RESOURCE_PACKAGE = "flteval.resources.safeverify"
MANIFEST_FILE = "manifest.json"
DEFAULT_SAFE_VERIFY_REPO = "https://github.com/mistralai/LeanstralSafeVerify.git"
SAFE_VERIFY_FILES = ("Main.lean", "lakefile.lean")


def load_safeverify_manifest() -> dict[str, Any]:
    root = resources.files(SAFE_VERIFY_RESOURCE_PACKAGE)
    return json.loads((root / MANIFEST_FILE).read_text())


def safeverify_entry(lean_version: str, manifest: dict[str, Any] | None = None) -> dict[str, str]:
    manifest = manifest or load_safeverify_manifest()
    normalized = lean_version.removeprefix("v")
    try:
        entry = manifest["versions"][normalized]
    except KeyError as exc:
        available = ", ".join(sorted(manifest.get("versions", {})))
        raise KeyError(
            f"SafeVerify manifest has no entry for Lean {normalized}. Available: {available}"
        ) from exc
    return {"tag": str(entry["tag"]), "commit": str(entry["commit"])}


def safeverify_repo_url(manifest: dict[str, Any] | None = None) -> str:
    manifest = manifest or load_safeverify_manifest()
    return os.environ.get(
        "FLTEVAL_SAFEVERIFY_REPO",
        str(manifest.get("repo_url") or DEFAULT_SAFE_VERIFY_REPO),
    )


def default_safeverify_checkout_path() -> Path:
    if configured := os.environ.get("FLTEVAL_SAFEVERIFY_PATH"):
        return Path(configured).expanduser()

    cache_home = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser()
    return cache_home / "flteval" / "LeanstralSafeVerify"


def _git(
    args: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=check,
    )


def ensure_safeverify_checkout(path: Path, repo_url: str) -> None:
    if path.exists():
        if not (path / ".git").exists():
            raise FileNotFoundError(f"SafeVerify path exists but is not a git checkout: {path}")
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    _git(["clone", "--no-checkout", repo_url, str(path)])


def _has_commit(repo: Path, commit: str) -> bool:
    result = _git(["cat-file", "-e", f"{commit}^{{commit}}"], cwd=repo, check=False)
    return result.returncode == 0


def _tag_commit(repo: Path, tag: str) -> str | None:
    result = _git(["rev-parse", f"{tag}^{{commit}}"], cwd=repo, check=False)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def ensure_safeverify_commit(repo: Path, commit: str, tag: str) -> None:
    current_tag_commit = _tag_commit(repo, tag)
    if current_tag_commit and current_tag_commit != commit:
        raise RuntimeError(
            f"SafeVerify manifest pins {tag} to {commit}, but the checkout resolves it to "
            f"{current_tag_commit}. If this retag is intentional, update the manifest."
        )

    if _has_commit(repo, commit):
        return

    _git(["fetch", "--tags", "origin"], cwd=repo, check=False)
    if _has_commit(repo, commit):
        return

    current_tag_commit = _tag_commit(repo, tag)
    if current_tag_commit and current_tag_commit != commit:
        raise RuntimeError(
            f"SafeVerify manifest pins {tag} to {commit}, but the checkout resolves it to "
            f"{current_tag_commit}. If this retag is intentional, update the manifest."
        )
    raise RuntimeError(
        f"SafeVerify commit {commit} for {tag} is not available in {repo}. "
        "Fetch the repository or update the manifest."
    )


def git_show_file(repo: Path, commit: str, file_path: str) -> str:
    result = _git(["show", f"{commit}:{file_path}"], cwd=repo)
    return result.stdout


def read_safeverify_sources(lean_version: str) -> tuple[str, str]:
    manifest = load_safeverify_manifest()
    entry = safeverify_entry(lean_version, manifest)
    checkout_path = default_safeverify_checkout_path()

    ensure_safeverify_checkout(checkout_path, safeverify_repo_url(manifest))
    ensure_safeverify_commit(checkout_path, entry["commit"], entry["tag"])

    return (
        git_show_file(checkout_path, entry["commit"], "Main.lean"),
        git_show_file(checkout_path, entry["commit"], "lakefile.lean"),
    )
