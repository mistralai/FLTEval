#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flteval.harness.images import resolve_instance_image  # noqa: E402


def make_delimiter(content: str, prefix: str = "FLTEVAL_STARTUP_PATCH") -> str:
    lines = set(content.splitlines())
    for index in range(1000):
        delimiter = f"{prefix}_{index}"
        if delimiter not in lines:
            return delimiter
    raise ValueError("Could not find a safe startup patch heredoc delimiter")


def iter_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def convert_row(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    install_config = dict(out.get("install_config") or {})
    startup_patch = install_config.get("startup_patch") or ""
    out["startup_patch"] = startup_patch
    out["startup_patch_delimiter"] = make_delimiter(startup_patch)

    image = resolve_instance_image(out)
    if image:
        out["image_name"] = image
        out["docker_image"] = image
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare FLT JSONL for FLTEval/mini-swe-agent.")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    rows = [convert_row(row) for row in iter_jsonl(args.input)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} rows to {args.output}")


if __name__ == "__main__":
    main()
