from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DEFAULT_IMAGE_REPOSITORY = "docker.io/romasoletskyi/flteval"


def image_from_default_registry(instance_id: str) -> str:
    return f"{DEFAULT_IMAGE_REPOSITORY}:{instance_id}".lower()


def resolve_instance_image(instance: Mapping[str, Any]) -> str | None:
    image = (
        instance.get("eval_image")
        or instance.get("image_name")
        or instance.get("docker_image")
        or instance.get("instance_image_tag")
    )
    if image is None:
        return image_from_default_registry(instance["instance_id"])
    return str(image)
