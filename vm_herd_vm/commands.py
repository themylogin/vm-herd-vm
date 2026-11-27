import asyncio
import logging
import shlex
import time
from typing import Protocol

log = logging.getLogger(__name__)


class Run(Protocol):
    async def __call__(self, command: list[str], log_stdout: bool = True) -> str: ...


class CommandError(RuntimeError):
    def __init__(self, command: list[str], exit_code: int, stdout: str, stderr: str) -> None:
        super().__init__(f"{shlex.join(command)} exited with code {exit_code}\nstdout:\n{stdout}\nstderr:\n{stderr}")
        self.command = command
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr


async def run(command: list[str], log_stdout: bool = True) -> str:
    line = shlex.join(command)
    log.debug("run: %s", line)
    started = time.monotonic()
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await process.communicate()
    exit_code = await process.wait()
    seconds = time.monotonic() - started
    stdout = stdout_bytes.decode(errors="replace")
    stderr = stderr_bytes.decode(errors="replace")
    if log_stdout:
        log.debug(
            "%s exited with code %d in %.2f s\nstdout:\n%s\nstderr:\n%s", line, exit_code, seconds, stdout, stderr
        )
    else:
        log.debug("%s exited with code %d in %.2f s\nstderr:\n%s", line, exit_code, seconds, stderr)
    if exit_code != 0:
        raise CommandError(command, exit_code, stdout, stderr)
    return stdout
