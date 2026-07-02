from __future__ import annotations

import io
import logging
import os
import signal
import tarfile
import threading
import time
import traceback
from pathlib import Path, PurePosixPath

import docker
from docker.models.containers import Container


def setup_logger(name: str, log_file: Path) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False
    handler = logging.FileHandler(log_file)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    return logger


def close_logger(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


def copy_to_container(container: Container, src: Path, dst: PurePosixPath) -> None:
    if not dst.parent:
        raise ValueError(f"Destination path parent cannot be empty: {dst}")
    tar_stream = io.BytesIO()
    with tarfile.open(fileobj=tar_stream, mode="w") as tar:
        tar.add(src, arcname=dst.name)
    tar_stream.seek(0)
    container.exec_run(f"mkdir -p {dst.parent}")
    container.put_archive(str(dst.parent), tar_stream.read())


def cleanup_container(container: Container | None, logger: logging.Logger | None = None) -> None:
    if container is None:
        return
    log = logger.info if logger else print
    try:
        log(f"Stopping container {container.name}")
        container.stop(timeout=15)
    except Exception as exc:
        log(f"Failed to stop container {container.name}: {exc}. Trying SIGKILL.")
        try:
            info = container.client.api.inspect_container(container.id)
            pid = info["State"].get("Pid", 0)
            if pid:
                os.kill(pid, signal.SIGKILL)
        except Exception:
            log(traceback.format_exc())
    try:
        log(f"Removing container {container.name}")
        container.remove(force=True)
    except Exception:
        log(traceback.format_exc())


def exec_run_with_timeout(container: Container, cmd: str, timeout: int | None) -> tuple[str, bool, float]:
    exec_result = b""
    exec_id = None
    exception = None
    timed_out = False

    def run_command() -> None:
        nonlocal exec_result, exec_id, exception
        try:
            exec_id = container.client.api.exec_create(container.id, cmd)["Id"]
            exec_stream = container.client.api.exec_start(exec_id, stream=True)
            for chunk in exec_stream:
                exec_result += chunk
        except Exception as exc:
            exception = exc

    thread = threading.Thread(target=run_command)
    start = time.time()
    thread.start()
    thread.join(timeout)

    if exception:
        raise exception

    if thread.is_alive():
        if exec_id is not None:
            exec_pid = container.client.api.exec_inspect(exec_id)["Pid"]
            container.exec_run(f"kill -TERM {exec_pid}", detach=True)
        timed_out = True
    return exec_result.decode(errors="replace"), timed_out, time.time() - start


def remove_existing_container(client: docker.DockerClient, name: str) -> None:
    try:
        container = client.containers.get(name)
    except docker.errors.NotFound:
        return
    container.remove(force=True)
