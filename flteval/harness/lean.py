from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from flteval.harness.constants import (
    DOCKER_WORKDIR,
    END_TEST_OUTPUT,
    FAIL_TO_PASS,
    PASS_TO_PASS,
    START_TEST_OUTPUT,
)
from flteval.harness.images import resolve_instance_image
from flteval.harness.safeverify import read_safeverify_sources


@dataclass(frozen=True)
class LeanTestSpec:
    instance_id: str
    repo: str
    image: str
    test_patch: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    install_config: dict[str, Any]
    workdir: str = DOCKER_WORKDIR

    @property
    def FAIL_TO_PASS(self) -> list[str]:
        return self.fail_to_pass

    @property
    def PASS_TO_PASS(self) -> list[str]:
        return self.pass_to_pass

    @property
    def eval_script(self) -> str:
        return "\n".join(["#!/bin/bash", "set -uxo pipefail", *make_eval_script_list_lean(self)]) + "\n"


def image_for_instance(instance: Mapping[str, Any]) -> str:
    image = resolve_instance_image(instance)
    if not image:
        raise ValueError(f"{instance['instance_id']} has no eval_image/image_name/docker_image")
    return image


def make_test_spec(instance: Mapping[str, Any]) -> LeanTestSpec:
    return LeanTestSpec(
        instance_id=instance["instance_id"],
        repo=instance.get("repo", "ImperialCollegeLondon/FLT"),
        image=image_for_instance(instance),
        test_patch=instance["test_patch"],
        fail_to_pass=list(instance[FAIL_TO_PASS]),
        pass_to_pass=list(instance[PASS_TO_PASS]),
        install_config=dict(instance["install_config"]),
    )


def make_heredoc_delimiter(*contents: str, prefix: str = "FLTEVAL_HEREDOC") -> str:
    joined = "\n".join(contents)
    for index in range(1000):
        delimiter = f"{prefix}_{index}"
        if not any(line == delimiter for line in joined.splitlines()):
            return delimiter
    raise ValueError("Could not find a safe heredoc delimiter")


def heredoc_redirect(path: str, content: str, delimiter: str) -> str:
    return f"cat <<'{delimiter}' > {path}\n{content}\n{delimiter}"


def make_lake_build_and_move_command(
    name: str,
    cache_rev: str | None = None,
    cache_scope: str | None = None,
    skip_cache_get: bool = False,
) -> list[str]:
    if not skip_cache_get:
        cache_get_cmd = "time (lake exe cache get 2>&1 || true)"
    else:
        cache_get_cmd = (
            "if git diff --name-only HEAD | grep -qE '^(lakefile\\.toml|lakefile\\.lean|lean-toolchain)$'; then "
            "echo '>>>>>lakefile/toolchain changed, running lake exe cache get'; "
            "time (lake exe cache get 2>&1 || true); "
            "else "
            f"echo '>>>>>SKIPPING lake exe cache get for {name} (hot cache, no lakefile/toolchain changes)'; "
            "fi"
        )

    if cache_rev is not None:
        if cache_scope is None:
            raise ValueError("cache_scope is required when cache_rev is set")
        build_commands = [
            f": '>>>>>START OF {name.upper()} LAKE BUILD (WITH CACHE)'",
            f'time (curl --fail --silent --show-error -o cache.tar.gz "$LAKE_CACHE_ARTIFACT_ENDPOINT/{cache_scope}/{cache_rev}.tar.gz")',
            "mkdir -p .lake/build",
            "time (tar -xzf cache.tar.gz -C .lake/build)",
            "ls -la .lake/build",
            "rm cache.tar.gz",
            "unset LAKE_ARTIFACT_CACHE",
            cache_get_cmd,
            "time (lake build 2>&1)",
            f"echo '>>>>>{name.upper()} LAKE BUILD EXIT CODE: '$?",
            "export LAKE_ARTIFACT_CACHE=true",
        ]
    else:
        build_commands = [
            f": '>>>>>START OF {name.upper()} LAKE BUILD'",
            cache_get_cmd,
            "time (lake build 2>&1)",
            f"echo '>>>>>{name.upper()} LAKE BUILD EXIT CODE: '$?",
        ]

    return [
        *build_commands,
        f": '>>>>>END OF {name.upper()} LAKE BUILD'",
        f"mkdir -p ../{name}",
        f"mv .lake ../{name}/.lake",
        f'[ -f "lakefile.lean" ] && cp lakefile.lean ../{name}/',
        f'[ -f "lakefile.toml" ] && cp lakefile.toml ../{name}/',
        f"cp lean-toolchain lake-manifest.json ../{name}/",
        f"git diff --name-only HEAD > changed_files_{name}.txt",
        f"git ls-files --others --exclude-standard >> changed_files_{name}.txt",
        f"cp changed_files_{name}.txt ../",
    ]


def make_eval_script_list_lean(test_spec: LeanTestSpec) -> list[str]:
    install_config = test_spec.install_config
    lean_version = str(install_config["lean_version"]).removeprefix("v")
    axiom_list = str(install_config["axiom_list"])
    allow_negation = bool(install_config.get("allow_negation", False))
    safe_verify_script, safe_verify_lakefile = read_safeverify_sources(lean_version)
    delimiter = make_heredoc_delimiter(
        test_spec.test_patch,
        safe_verify_script,
        safe_verify_lakefile,
        axiom_list,
    )

    apply_test_patch_command = (
        f"git apply --verbose --reject - <<'{delimiter}'\n"
        f"{test_spec.test_patch}\n"
        f"{delimiter}"
    )

    is_mathlib = test_spec.instance_id.startswith("leanprover-community__mathlib4-")
    agent_olean_commands = make_lake_build_and_move_command("agent", skip_cache_get=is_mathlib)
    cache_rev = install_config.get("cache_rev")
    cache_scope = install_config.get("cache_scope")
    if cache_rev is not None:
        target_olean_commands = make_lake_build_and_move_command("target", cache_rev, cache_scope)
    else:
        target_olean_commands = make_lake_build_and_move_command("target")

    repo_directory = test_spec.workdir
    return [
        f"cd {repo_directory}",
        f"git config --global --add safe.directory {repo_directory}",
        f": '{START_TEST_OUTPUT}'",
        "export LAKE_CACHE_ARTIFACT_ENDPOINT=https://lake-cache.cwobject.com",
        "export LAKE_CACHE_REVISION_ENDPOINT=https://lake-cache.cwobject.com",
        "export LAKE_ARTIFACT_CACHE=true",
        "time cp -R .lake ../.lake",
        *agent_olean_commands,
        "time cp -R ../.lake .lake",
        "git reset --hard HEAD",
        'while IFS= read -r file; do if ! git ls-files --error-unmatch "$file" >/dev/null 2>&1; then rm -f "$file"; fi; done < changed_files_agent.txt',
        apply_test_patch_command,
        *target_olean_commands,
        "time mv ../.lake .lake",
        "time (lake exe cache get 2>&1 || true)",
        "time (lake build 2>&1)",
        "rm -rf /safe_verify && mkdir -p /safe_verify",
        "cd /safe_verify",
        heredoc_redirect("Main.lean", safe_verify_script, delimiter),
        heredoc_redirect("lakefile.lean", safe_verify_lakefile, delimiter),
        heredoc_redirect("axiom_list.txt", axiom_list, delimiter),
        f"cp {repo_directory}/lean-toolchain /safe_verify",
        "lake build safe_verify",
        f"cd {repo_directory}",
        f"LEAN_VERSION={lean_version}",
        f"NEGATION_FLAG={'--allow-negation' if allow_negation else ''}",
        r"""
version_leq() {
    local v1=$(echo "$1" | sed 's/-.*//')
    local v2=$2
    [ "$v1" = "$(echo -e "$v1\n$v2" | sort -V | head -n1)" ]
}

if version_leq "$LEAN_VERSION" "4.17.0"; then
    lib_dir=".lake/build/lib"
else
    lib_dir=".lake/build/lib/lean"
fi
echo "$lib_dir"

axiom_list=$(cat /safe_verify/axiom_list.txt)
safe_verify_bin="/safe_verify/.lake/build/bin/safe_verify"

: '>>>>>START OF TARGET COMPARISON'
while IFS= read -r file; do
    if [[ $file == *.lean ]]; then
        base_name=$(basename "$file" .lean)
        dir_name=$(dirname "$file")

        test_olean="../target/$lib_dir/$dir_name/$base_name.olean"
        agent_olean="../agent/$lib_dir/$dir_name/$base_name.olean"

        if [[ ! -f "$test_olean" ]]; then
            echo "Test .olean missing for $file"
            exit 1
        fi

        if [[ ! -f "$agent_olean" ]]; then
            echo "Agent .olean missing for $file when comparing with target"
            continue
        fi

        echo "Verifying $file..."
        time (lake env $safe_verify_bin $NEGATION_FLAG "$test_olean" "$agent_olean" "$axiom_list" 2>&1)
        exit_code=$?
        if [ $exit_code -ne 0 ]; then
            echo "Verification failed for $file with exit code $exit_code"
        fi
    fi
done < ../changed_files_target.txt

: '>>>>>END OF TARGET COMPARISON'
: '>>>>>START OF NEW AGENT FILE CHECK'
while IFS= read -r file; do
    if [[ $file == *.lean ]] && ! grep -q "^$file$" ../changed_files_target.txt; then
        base_name=$(basename "$file" .lean)
        dir_name=$(dirname "$file")

        agent_olean="../agent/$lib_dir/$dir_name/$base_name.olean"

        if [[ ! -f "$agent_olean" ]]; then
            echo "Agent .olean missing for $file in single olean setting"
            continue
        fi

        echo "Verifying $file..."
        time (lake env $safe_verify_bin $NEGATION_FLAG "$agent_olean" 2>&1)
        exit_code=$?
        if [ $exit_code -ne 0 ]; then
            echo "Verification failed for $file with exit code $exit_code"
        fi
    fi
done < ../changed_files_agent.txt
: '>>>>>END OF NEW AGENT FILE CHECK'
""",
        f": '{END_TEST_OUTPUT}'",
    ]


def safe_container_name(instance_id: str, run_id: str) -> str:
    raw = f"flteval.{instance_id}.{run_id}".lower()
    name = re.sub(r"[^a-z0-9_.-]", "-", raw)
    return name[:120].strip(".-") or "flteval-container"
