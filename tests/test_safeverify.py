from pathlib import Path

from flteval.harness.safeverify import (
    DEFAULT_SAFE_VERIFY_REPO,
    SAFE_VERIFY_FILES,
    default_safeverify_checkout_path,
    load_safeverify_manifest,
    safeverify_entry,
)


def test_safeverify_manifest_entries_are_commit_pinned():
    manifest = load_safeverify_manifest()
    assert manifest["repo_url"] == DEFAULT_SAFE_VERIFY_REPO
    assert manifest["files"] == list(SAFE_VERIFY_FILES)
    entry = safeverify_entry("v4.12.0", manifest)
    assert entry["tag"] == "v1.0.7-lean-4.12.0"
    assert len(entry["commit"]) == 40


def test_default_safeverify_checkout_path_uses_xdg_cache(monkeypatch):
    monkeypatch.delenv("FLTEVAL_SAFEVERIFY_PATH", raising=False)
    monkeypatch.setenv("HOME", "/home/example")
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)

    assert default_safeverify_checkout_path() == Path(
        "/home/example/.cache/flteval/LeanstralSafeVerify"
    )
