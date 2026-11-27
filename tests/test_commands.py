import logging
import re

import pytest

from vm_herd_vm.commands import CommandError, run


@pytest.mark.anyio
async def test_output_of_a_successful_command_is_returned() -> None:
    assert await run(["echo", "hi"]) == "hi\n"


@pytest.mark.anyio
async def test_failed_command_raises_with_command_exit_code_and_output() -> None:
    with pytest.raises(CommandError) as info:
        await run(["sh", "-c", "echo out; echo err >&2; exit 3"])

    message = str(info.value)
    assert "sh -c" in message
    assert "exited with code 3" in message
    assert "out" in message
    assert "err" in message
    assert info.value.exit_code == 3
    assert info.value.stderr == "err\n"


def exit_line(caplog: pytest.LogCaptureFixture, head: str) -> str:
    first, output = caplog.messages[-1].split("\n", 1)
    assert re.fullmatch(re.escape(head) + r" in \d+\.\d\d s", first)
    return output


@pytest.mark.anyio
async def test_command_and_its_output_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    await run(["sh", "-c", "echo out; echo err >&2"])

    assert caplog.messages[0] == "run: sh -c 'echo out; echo err >&2'"
    output = exit_line(caplog, "sh -c 'echo out; echo err >&2' exited with code 0")
    assert output == "stdout:\nout\n\nstderr:\nerr\n"


@pytest.mark.anyio
async def test_failed_command_and_its_output_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    with pytest.raises(CommandError):
        await run(["sh", "-c", "echo out; echo err >&2; exit 3"])

    output = exit_line(caplog, "sh -c 'echo out; echo err >&2; exit 3' exited with code 3")
    assert output == "stdout:\nout\n\nstderr:\nerr\n"


@pytest.mark.anyio
async def test_logged_command_is_shell_quoted(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    await run(["echo", "--basefolder", "/home/themylogin/VirtualBox VMs"])

    assert caplog.messages[0] == "run: echo --basefolder '/home/themylogin/VirtualBox VMs'"


@pytest.mark.anyio
async def test_stdout_is_not_logged_on_request(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="vm_herd_vm")

    assert await run(["sh", "-c", "echo out; echo err >&2"], log_stdout=False) == "out\n"

    assert exit_line(caplog, "sh -c 'echo out; echo err >&2' exited with code 0") == "stderr:\nerr\n"
