import asyncio
from collections.abc import Awaitable, Callable
import shlex

Run = Callable[[list[str]], Awaitable[str]]


class CommandError(RuntimeError):
    def __init__(self, command: list[str], exit_code: int, stdout: str, stderr: str) -> None:
        super().__init__(f"{shlex.join(command)} exited with code {exit_code}\nstdout:\n{stdout}\nstderr:\n{stderr}")
        self.command = command
        self.exit_code = exit_code
        self.stdout = stdout
        self.stderr = stderr


async def run(command: list[str]) -> str:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    exit_code = await process.wait()
    if exit_code != 0:
        raise CommandError(command, exit_code, stdout.decode(errors="replace"), stderr.decode(errors="replace"))
    return stdout.decode(errors="replace")
